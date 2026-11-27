"""Chat web de demonstração: o mesmo bot do WhatsApp, numa página do navegador.

Página em /chat. Se CHAT_CODIGO estiver definido no .env, a página pede esse código de acesso
(evita que qualquer pessoa com o link gaste a cota da IA).
"""
import os
import re
import secrets
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from bot import conversas
from bot.atendimento import LOJA_ID, loja, processar_mensagem
from bot.db import conectar

router = APIRouter()
_PAGINA = (Path(__file__).parent / "static" / "chat.html").read_text(encoding="utf-8")
_SESSAO_VALIDA = re.compile(r"^[a-zA-Z0-9-]{8,64}$")


def _checar(codigo: str, sessao: str) -> str:
    esperado = os.getenv("CHAT_CODIGO", "")
    if esperado and not secrets.compare_digest(codigo.encode(), esperado.encode()):
        raise HTTPException(status_code=401, detail="Código de acesso incorreto.")
    if not _SESSAO_VALIDA.match(sessao):
        raise HTTPException(status_code=400, detail="Sessão inválida.")
    return f"web-{sessao}"


class Envio(BaseModel):
    sessao: str
    codigo: str = ""
    texto: str = Field(min_length=1, max_length=1000)


@router.get("/chat", response_class=HTMLResponse)
def pagina():
    return _PAGINA.replace("{{NOME_LOJA}}", loja["nome"]).replace(
        "{{PEDE_CODIGO}}", "true" if os.getenv("CHAT_CODIGO") else "false")


@router.post("/api/chat")
def enviar(envio: Envio):
    cliente = _checar(envio.codigo, envio.sessao)
    # A resposta do bot (ou do atendente, depois) é gravada no banco; a página busca em /api/chat/mensagens.
    processar_mensagem(cliente, None, envio.texto.strip(), enviar=lambda _c, _t: True)
    return {"ok": True}


@router.get("/api/chat/mensagens")
def mensagens(sessao: str, codigo: str = "", depois: int = 0):
    cliente = _checar(codigo, sessao)
    con = conectar()
    try:
        linhas = conversas.mensagens_desde(con, LOJA_ID, cliente, depois)
        modo = conversas.modo(con, LOJA_ID, cliente)
    finally:
        con.close()
    return {"modo": modo, "mensagens": [dict(l) for l in linhas]}
