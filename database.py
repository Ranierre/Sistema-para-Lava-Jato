import sqlite3
from pathlib import Path
from werkzeug.security import generate_password_hash

DB_PATH = Path(__file__).parent / "lavajato.db"

def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn

def init_db() -> None:
    with get_connection() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS usuarios (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nome TEXT NOT NULL,
                login TEXT NOT NULL UNIQUE,
                senha_hash TEXT NOT NULL,
                criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS clientes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nome TEXT NOT NULL,
                telefone TEXT NOT NULL,
                endereco TEXT,
                cpf TEXT UNIQUE,
                criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS veiculos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                cliente_id INTEGER NOT NULL,
                tipo TEXT NOT NULL CHECK(tipo IN ('carros', 'motos')),
                marca TEXT NOT NULL,
                modelo TEXT NOT NULL,
                placa TEXT NOT NULL,
                FOREIGN KEY (cliente_id) REFERENCES clientes(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS catalogo_servicos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nome TEXT NOT NULL,
                valor_padrao REAL NOT NULL DEFAULT 0.0
            );

            CREATE TABLE IF NOT EXISTS ordens_servico (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                cliente_id INTEGER NOT NULL,
                veiculo_id INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'ORCAMENTO'
                    CHECK(status IN('ORCAMENTO', 'EM_ANDAMENTO', 'CONCLUIDO', 'CANCELADO')),
                data_entrada TEXT,
                data_saida TEXT,
                valor_total REAL NOT NULL DEFAULT 0.0,
                observacoes TEXT,
                goggle_event_id TEXT,
                criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                concluido_em TIMESTAMP,
                FOREIGN KEY (cliente_id) REFERENCES clientes(id),
                FOREIGN KEY (veiculo_id) REFERENCES veiculos(id)
            );

            CREATE TABLE IF NOT EXISTS itens_os (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                os_id INTEGER NOT NULL,
                descricao TEXT NOT NULL,
                valor REAL NOT NULL,
                FOREIGN KEY (os_id) REFERENCES ordens_servico(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS pagamentos(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                os_id INTEGER NOT NULL,
                modalidade TEXT NOT NULL CHECK(modalidade IN ('A_VISTA', 'ENTRADA', 'SALDO_FINAL')),
                forma_pagamento TEXT NOT NULL,
                valor REAL NOT NULL,
                pago_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (os_id) REFERENCES ordens_servico(id) ON DELETE CASCADE
            );
            """
        )

        #CRIA UM USUARIO ADMINISTRADOR INICIAL
        existe_admin = conn.execute(
            "SELECT id FROM usuarios WHERE login = ?", ("admin",)
        ).fetchone()

        if not existe_admin:
            conn.execute(
                "INSERT INTO usuarios (nome, login, senha_hash) VALUES (?, ?, ?)",
                ("Administrador", "admin", generate_password_hash("admin123")),
            )

        qtd_servicos = conn.execute("SELECT COUNT(*) FROM catalogo_servicos").fetchone()[0]
        if qtd_servicos == 0:
            servicos_iniciais = [
                ("Lavagem Simples", 60.00),
                ("Lavagem Técnica Detalhada", 120.00),
                ("Higienização Interna Completa", 280.00),
                ("Polimento Comercial", 450.00),
                ("Lavagem de Motor", 90.00),
                ("Lavagem de Moto", 45.00),
            ]
            conn.executemany(
                "INSERT INTO catalogo_servicos (nome, valor_padrao) VALUES (?, ?)",
                servicos_iniciais,
            )