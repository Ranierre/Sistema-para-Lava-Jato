import os
from functools import wraps
from dotenv import load_dotenv
from flask import (
    Flask,
    Response,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash

from database import get_connection, init_db
from services.fipe import listar_marcas, listar_modelos
from services.pdf_generator import gerar_pdf_orcamento

load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "troque-esta-chave-em-producao")


def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if "usuario_id" not in session:
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapper


def parse_valor(texto: str) -> float:
    """Converte string monetária brasileira (ex: '150,50') para float."""
    limpo = (texto or "0").strip().replace("R$", "").replace(" ", "")
    if "," in limpo and "." in limpo:
        limpo = limpo.replace(".", "").replace(",", ".")
    elif "," in limpo:
        limpo = limpo.replace(",", ".")
    return round(float(limpo), 2)


# =========================================================
# AUTENTICAÇÃO E PAINEL
# =========================================================
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        usuario_login = request.form.get("login", "").strip()
        senha = request.form.get("senha", "")

        with get_connection() as conn:
            user = conn.execute(
                "SELECT * FROM usuarios WHERE login = ?", (usuario_login,)
            ).fetchone()

        if user and check_password_hash(user["senha_hash"], senha):
            session["usuario_id"] = user["id"]
            session["usuario_nome"] = user["nome"]
            return redirect(url_for("dashboard"))

        flash("Login ou senha inválidos.", "erro")

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/")
@login_required
def dashboard():
    with get_connection() as conn:
        total_clientes = conn.execute("SELECT COUNT(*) FROM clientes").fetchone()[0]
        os_andamento = conn.execute(
            "SELECT COUNT(*) FROM ordens_servico WHERE status = 'EM_ANDAMENTO'"
        ).fetchone()[0]
        orcamentos_abertos = conn.execute(
            "SELECT COUNT(*) FROM ordens_servico WHERE status = 'ORCAMENTO'"
        ).fetchone()[0]

    return render_template(
        "dashboard.html",
        total_clientes=total_clientes,
        os_andamento=os_andamento,
        orcamentos_abertos=orcamentos_abertos,
    )


# =========================================================
# API FIPE (MARCAS E MODELOS)
# =========================================================
@app.route("/api/fipe/<tipo>/marcas")
@login_required
def api_fipe_marcas(tipo):
    return jsonify(listar_marcas(tipo))


@app.route("/api/fipe/<tipo>/marcas/<codigo_marca>/modelos")
@login_required
def api_fipe_modelos(tipo, codigo_marca):
    return jsonify(listar_modelos(tipo, codigo_marca))


# =========================================================
# FASE 1 — CLIENTES E VEÍCULOS
# =========================================================
@app.route("/clientes", methods=["GET", "POST"])
@login_required
def clientes():
    with get_connection() as conn:
        if request.method == "POST":
            nome = request.form.get("nome", "").strip()
            telefone = request.form.get("telefone", "").strip()
            endereco = request.form.get("endereco", "").strip()
            cpf = request.form.get("cpf", "").strip() or None

            tipo = request.form.get("tipo", "carros")
            marca = request.form.get("marca", "").strip()
            modelo = request.form.get("modelo", "").strip()
            placa = request.form.get("placa", "").strip().upper()

            if not nome or not telefone or not marca or not modelo or not placa:
                flash("Preencha todos os campos obrigatórios do cliente e do veículo.", "erro")
                return redirect(url_for("clientes"))

            try:
                cur = conn.execute(
                    "INSERT INTO clientes (nome, telefone, endereco, cpf) VALUES (?, ?, ?, ?)",
                    (nome, telefone, endereco, cpf),
                )
                cliente_id = cur.lastrowid
                conn.execute(
                    """
                    INSERT INTO veiculos (cliente_id, tipo, marca, modelo, placa)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (cliente_id, tipo, marca, modelo, placa),
                )
                flash("Cliente e veículo cadastrados com sucesso!", "sucesso")
            except Exception as e:
                flash(f"Não foi possível cadastrar (verifique se o CPF já existe): {e}", "erro")

            return redirect(url_for("clientes"))

        lista_clientes = conn.execute(
            """
            SELECT c.*,
                   GROUP_CONCAT(v.marca || ' ' || v.modelo || ' (' || v.placa || ')', ', ') AS veiculos_resumo
            FROM clientes c
            LEFT JOIN veiculos v ON v.cliente_id = c.id
            GROUP BY c.id
            ORDER BY c.nome
            """
        ).fetchall()

    return render_template("clientes.html", clientes=lista_clientes)


# =========================================================
# FASE 2 — CATÁLOGO DE SERVIÇOS
# =========================================================
@app.route("/servicos", methods=["GET", "POST"])
@login_required
def servicos():
    with get_connection() as conn:
        if request.method == "POST":
            nome = request.form.get("nome", "").strip()
            valor_str = request.form.get("valor_padrao", "0")
            if nome:
                try:
                    valor = parse_valor(valor_str)
                    conn.execute(
                        "INSERT INTO catalogo_servicos (nome, valor_padrao) VALUES (?, ?)",
                        (nome, valor),
                    )
                    flash("Serviço cadastrado com sucesso.", "sucesso")
                except ValueError:
                    flash("Valor inválido. Use formato como 120,00 ou 120.00.", "erro")
            return redirect(url_for("servicos"))

        lista = conn.execute(
            "SELECT * FROM catalogo_servicos ORDER BY nome"
        ).fetchall()

    return render_template("servicos.html", servicos=lista)


@app.route("/servicos/<int:servico_id>/excluir", methods=["POST"])
@login_required
def excluir_servico(servico_id):
    with get_connection() as conn:
        conn.execute("DELETE FROM catalogo_servicos WHERE id = ?", (servico_id,))
    flash("Serviço removido do catálogo com sucesso.", "sucesso")
    return redirect(url_for("servicos"))


# =========================================================
# FASE 2 — API DE BUSCA RÁPIDA (NOME, CPF OU PLACA)
# =========================================================
@app.route("/api/buscar-clientes")
@login_required
def api_buscar_clientes():
    termo = request.args.get("q", "").strip()
    if len(termo) < 2:
        return jsonify([])

    like = f"%{termo}%"
    with get_connection() as conn:
        clientes_rows = conn.execute(
            """
            SELECT DISTINCT c.id, c.nome, c.telefone, c.cpf
            FROM clientes c
            LEFT JOIN veiculos v ON v.cliente_id = c.id
            WHERE c.nome LIKE ? OR c.cpf LIKE ? OR v.placa LIKE ?
            ORDER BY c.nome
            LIMIT 10
            """,
            (like, like, like),
        ).fetchall()

        resultado = []
        for cli in clientes_rows:
            veiculos_rows = conn.execute(
                "SELECT id, tipo, marca, modelo, placa FROM veiculos WHERE cliente_id = ?",
                (cli["id"],),
            ).fetchall()
            resultado.append(
                {
                    "id": cli["id"],
                    "nome": cli["nome"],
                    "telefone": cli["telefone"],
                    "cpf": cli["cpf"] or "",
                    "veiculos": [dict(v) for v in veiculos_rows],
                }
            )

    return jsonify(resultado)


# =========================================================
# FASE 2 — CARD DE ORÇAMENTO, HISTÓRICO E PDF
# =========================================================
@app.route("/orcamentos/novo", methods=["GET", "POST"])
@login_required
def novo_orcamento():
    with get_connection() as conn:
        catalogo = conn.execute(
            "SELECT * FROM catalogo_servicos ORDER BY nome"
        ).fetchall()

        if request.method == "POST":
            cliente_id = request.form.get("cliente_id")
            veiculo_id = request.form.get("veiculo_id")
            observacoes = request.form.get("observacoes", "").strip()
            acao = request.form.get("acao", "ORCAMENTO")  # ORCAMENTO ou OS

            descricoes = request.form.getlist("item_descricao[]")
            valores = request.form.getlist("item_valor[]")

            if not cliente_id or not veiculo_id:
                flash("Selecione um cliente e um veículo cadastrados.", "erro")
                return redirect(url_for("novo_orcamento"))

            itens_validos = []
            total = 0.0
            for desc, val_str in zip(descricoes, valores):
                desc = desc.strip()
                if not desc:
                    continue
                try:
                    val = parse_valor(val_str)
                except ValueError:
                    flash(f"Valor inválido no item '{desc}'.", "erro")
                    return redirect(url_for("novo_orcamento"))
                itens_validos.append((desc, val))
                total += val

            if not itens_validos:
                flash("Adicione pelo menos um serviço ao orçamento.", "erro")
                return redirect(url_for("novo_orcamento"))

            status_inicial = "EM_ANDAMENTO" if acao == "OS" else "ORCAMENTO"

            cur = conn.execute(
                """
                INSERT INTO ordens_servico (cliente_id, veiculo_id, status, valor_total, observacoes)
                VALUES (?, ?, ?, ?, ?)
                """,
                (cliente_id, veiculo_id, status_inicial, round(total, 2), observacoes),
            )
            os_id = cur.lastrowid

            conn.executemany(
                "INSERT INTO itens_os (os_id, descricao, valor) VALUES (?, ?, ?)",
                [(os_id, d, v) for d, v in itens_validos],
            )
            flash(f"Orçamento #{os_id:04d} salvo com sucesso!", "sucesso")
            return redirect(url_for("cliente_historico", cliente_id=cliente_id))

    return render_template("orcamento_novo.html", catalogo=catalogo)


@app.route("/clientes/<int:cliente_id>/historico")
@login_required
def cliente_historico(cliente_id):
    with get_connection() as conn:
        cliente = conn.execute(
            "SELECT * FROM clientes WHERE id = ?", (cliente_id,)
        ).fetchone()
        if not cliente:
            flash("Cliente não encontrado.", "erro")
            return redirect(url_for("dashboard"))

        veiculos = conn.execute(
            "SELECT * FROM veiculos WHERE cliente_id = ?", (cliente_id,)
        ).fetchall()

        registros = conn.execute(
            """
            SELECT os.*, v.marca, v.modelo, v.placa, v.tipo
            FROM ordens_servico os
            JOIN veiculos v ON v.id = os.veiculo_id
            WHERE os.cliente_id = ?
            ORDER BY os.criado_em DESC
            """,
            (cliente_id,),
        ).fetchall()

    return render_template(
        "cliente_historico.html",
        cliente=cliente,
        veiculos=veiculos,
        registros=registros,
    )


@app.route("/orcamentos/<int:os_id>/pdf")
@login_required
def baixar_pdf_orcamento(os_id):
    with get_connection() as conn:
        orcamento = conn.execute(
            """
            SELECT os.*,
                   c.nome AS cliente_nome, c.telefone AS cliente_telefone,
                   c.cpf AS cliente_cpf, c.endereco AS cliente_endereco,
                   v.tipo AS veiculo_tipo, v.marca AS veiculo_marca,
                   v.modelo AS veiculo_modelo, v.placa AS veiculo_placa
            FROM ordens_servico os
            JOIN clientes c ON c.id = os.cliente_id
            JOIN veiculos v ON v.id = os.veiculo_id
            WHERE os.id = ?
            """,
            (os_id,),
        ).fetchone()

        if not orcamento:
            flash("Orçamento não encontrado.", "erro")
            return redirect(url_for("dashboard"))

        itens = conn.execute(
            "SELECT descricao, valor FROM itens_os WHERE os_id = ?", (os_id,)
        ).fetchall()

    pdf_bytes = gerar_pdf_orcamento(dict(orcamento), [dict(i) for i in itens])
    nome_arquivo = f"orcamento_{os_id:04d}.pdf"

    return Response(
        pdf_bytes,
        mimetype="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={nome_arquivo}"},
    )


if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=5000, debug=True)
