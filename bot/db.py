import sqlite3
from pathlib import Path

CAMINHO_PADRAO = Path(__file__).resolve().parent.parent / "dados.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS pedidos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    loja TEXT NOT NULL,
    cliente TEXT NOT NULL,          -- identificador do cliente (telefone no WhatsApp)
    nome TEXT NOT NULL,
    itens TEXT NOT NULL,            -- JSON
    tipo_entrega TEXT NOT NULL,     -- entrega | retirada
    regiao TEXT,
    endereco TEXT,
    subtotal REAL NOT NULL,
    frete REAL NOT NULL,
    total REAL NOT NULL,
    status TEXT NOT NULL,           -- aguardando_pagamento | pago | cancelado
    link_pagamento TEXT,
    criado_em TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS agendamentos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    loja TEXT NOT NULL,
    cliente TEXT NOT NULL,
    nome TEXT NOT NULL,
    pet TEXT NOT NULL,
    servico TEXT NOT NULL,
    data TEXT NOT NULL,             -- AAAA-MM-DD
    hora TEXT NOT NULL,             -- HH:MM
    status TEXT NOT NULL DEFAULT 'agendado',
    criado_em TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS conversas (
    loja TEXT NOT NULL,
    cliente TEXT NOT NULL,
    nome TEXT,
    modo TEXT NOT NULL DEFAULT 'bot',   -- bot | humano (atendente assumiu; bot fica em silêncio)
    motivo TEXT,                         -- por que chamou o atendente
    atualizado_em TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (loja, cliente)
);

CREATE TABLE IF NOT EXISTS mensagens (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    loja TEXT NOT NULL,
    cliente TEXT NOT NULL,
    autor TEXT NOT NULL,                 -- cliente | bot | atendente
    texto TEXT NOT NULL,
    criado_em TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_mensagens_conversa ON mensagens (loja, cliente, id);
"""


def conectar(caminho: str | Path = CAMINHO_PADRAO) -> sqlite3.Connection:
    # check_same_thread=False: no servidor a mesma conexão é usada por threads diferentes
    # (uma de cada vez, protegida pelo lock do cliente em bot/whatsapp.py).
    con = sqlite3.connect(caminho, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    return con
