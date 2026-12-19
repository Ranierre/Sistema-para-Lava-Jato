import os
from functools import wraps
from dotenv import load_dotenv
from flask import (
    Flask,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
    flash,
)
from werkzeug.security import check_password_hash
from database import get_connection, init_db
from services.fipe import listar_marcas, listar_modelos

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

        flash("Login ou senha inválidos.", "danger")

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
        os_andamentos = conn.execute(
            "SELECT COUNT(*) FROM ordens_servico WHERE status = 'EM_ANDAMENTO'"
        ).fetchone()[0]
        orcamentos_abertos = conn.execute(
            "SELECT COUNT(*) FROM ordens_servico WHERE status = 'ORCAMENTO'"
        ).fetchone()[0]

    return render_template("dashboard.html", 
        total_clientes=total_clientes, 
        os_andamentos=os_andamentos, 
        orcamentos_abertos=orcamentos_abertos
    )

@app.route("/api/fipe/<tipo>/marcas")
@login_required
def api_fipe_marcas(tipo):
    return jsonify(listar_marcas(tipo))

@app.route("/api/fipe/<tipo>/<codigo_marca>/modelos")
@login_required
def api_fipe_modelos(tipo, codigo_marca):
    return jsonify(listar_modelos(tipo, codigo_marca))

if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=5000, debug=True)

    
