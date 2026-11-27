"""Registro das conversas e modo de atendimento (bot ou humano)."""
import sqlite3


def registrar(con: sqlite3.Connection, loja: str, cliente: str, autor: str, texto: str, nome: str | None = None) -> None:
    con.execute(
        "INSERT INTO conversas (loja, cliente, nome) VALUES (?, ?, ?)"
        " ON CONFLICT (loja, cliente) DO UPDATE SET atualizado_em = datetime('now'),"
        " nome = COALESCE(excluded.nome, conversas.nome)",
        (loja, cliente, nome),
    )
    con.execute("INSERT INTO mensagens (loja, cliente, autor, texto) VALUES (?, ?, ?, ?)", (loja, cliente, autor, texto))
    con.commit()


def modo(con: sqlite3.Connection, loja: str, cliente: str) -> str:
    row = con.execute("SELECT modo FROM conversas WHERE loja = ? AND cliente = ?", (loja, cliente)).fetchone()
    return row["modo"] if row else "bot"


def definir_modo(con: sqlite3.Connection, loja: str, cliente: str, novo: str, motivo: str | None = None) -> None:
    con.execute(
        "INSERT INTO conversas (loja, cliente, modo, motivo) VALUES (?, ?, ?, ?)"
        " ON CONFLICT (loja, cliente) DO UPDATE SET modo = excluded.modo, motivo = excluded.motivo,"
        " atualizado_em = datetime('now')",
        (loja, cliente, novo, motivo),
    )
    con.commit()


def historico(con: sqlite3.Connection, loja: str, cliente: str, limite: int = 200) -> list[sqlite3.Row]:
    rows = con.execute(
        "SELECT autor, texto, criado_em FROM mensagens WHERE loja = ? AND cliente = ? ORDER BY id DESC LIMIT ?",
        (loja, cliente, limite),
    ).fetchall()
    return rows[::-1]


def listar(con: sqlite3.Connection, loja: str) -> list[sqlite3.Row]:
    """Conversas aguardando atendente primeiro, depois as mais recentes."""
    return con.execute(
        "SELECT c.cliente, c.nome, c.modo, c.motivo, c.atualizado_em,"
        " (SELECT texto FROM mensagens m WHERE m.loja = c.loja AND m.cliente = c.cliente ORDER BY id DESC LIMIT 1) AS ultima,"
        " (SELECT MAX(criado_em) FROM mensagens m WHERE m.loja = c.loja AND m.cliente = c.cliente AND autor = 'cliente') AS ultima_do_cliente"
        " FROM conversas c WHERE c.loja = ? ORDER BY (c.modo = 'humano') DESC, c.atualizado_em DESC",
        (loja,),
    ).fetchall()


def mensagens_desde(con: sqlite3.Connection, loja: str, cliente: str, depois_id: int) -> list[sqlite3.Row]:
    return con.execute(
        "SELECT id, autor, texto FROM mensagens WHERE loja = ? AND cliente = ? AND id > ? ORDER BY id",
        (loja, cliente, depois_id),
    ).fetchall()
