"""Painel do atendente humano: ver conversas, assumir, responder e devolver ao bot.

Acesso em /painel com a senha PAINEL_SENHA do .env (qualquer usuário).
"""
import os
import secrets
from datetime import datetime, timedelta, timezone
from html import escape

from fastapi import APIRouter, Depends, Form, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials

from bot import conversas
from bot.db import conectar
from bot.atendimento import LOJA_ID, esquecer_atendente, loja
from bot.whatsapp import enviar_texto

router = APIRouter(prefix="/painel")
_basic = HTTPBasic()


def autenticar(cred: HTTPBasicCredentials = Depends(_basic)) -> None:
    senha = os.getenv("PAINEL_SENHA", "")
    if not senha or not secrets.compare_digest(cred.password.encode(), senha.encode()):
        raise HTTPException(status_code=401, headers={"WWW-Authenticate": "Basic"},
                            detail="Senha incorreta (ou PAINEL_SENHA não definida no .env)")


def _hora_local(utc: str | None) -> str:
    if not utc:
        return ""
    return (datetime.fromisoformat(utc) - timedelta(hours=3)).strftime("%d/%m %H:%M")


def _janela_aberta(ultima_do_cliente_utc: str | None) -> bool:
    """Regra da Meta: mensagem livre só até 24h depois da última mensagem do cliente."""
    if not ultima_do_cliente_utc:
        return False
    return datetime.now(timezone.utc).replace(tzinfo=None) - datetime.fromisoformat(ultima_do_cliente_utc) < timedelta(hours=24)


def _pagina(titulo: str, corpo: str, recarregar: int | None = None) -> HTMLResponse:
    meta = f'<meta http-equiv="refresh" content="{recarregar}">' if recarregar else ""
    return HTMLResponse(f"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">{meta}<title>{escape(titulo)}</title>
<style>
body{{font-family:system-ui,sans-serif;max-width:760px;margin:0 auto;padding:12px;background:#f4f5f7;color:#1c1e21}}
a{{color:#0b5cad;text-decoration:none}} h1{{font-size:1.25rem}} .card{{background:#fff;border-radius:10px;padding:12px;margin:8px 0;display:block;color:inherit}}
.humano{{border-left:5px solid #d93025}} .tag{{font-size:.75rem;padding:2px 8px;border-radius:99px;background:#e8eaed}}
.tag.humano{{background:#fce8e6;color:#a50e0e;border:0}} .peq{{font-size:.8rem;color:#5f6368}}
.msg{{padding:8px 10px;border-radius:10px;margin:6px 0;max-width:85%;white-space:pre-wrap}}
.cliente{{background:#fff}} .bot{{background:#e7f0fe;margin-left:auto}} .atendente{{background:#dcf8c6;margin-left:auto}}
textarea{{width:100%;box-sizing:border-box;min-height:70px;font:inherit;padding:8px}} button{{font:inherit;padding:8px 14px;margin:4px 4px 0 0;cursor:pointer}}
.aviso{{background:#fef7e0;padding:8px;border-radius:8px}}
</style></head><body>{corpo}</body></html>""")


@router.get("", dependencies=[Depends(autenticar)])
def lista():
    con = conectar()
    try:
        linhas = conversas.listar(con, LOJA_ID)
    finally:
        con.close()
    itens = []
    for c in linhas:
        humano = c["modo"] == "humano"
        tag = '<span class="tag humano">aguardando atendente</span>' if humano else '<span class="tag">bot</span>'
        motivo = f'<div class="peq">Motivo: {escape(c["motivo"] or "")}</div>' if humano and c["motivo"] else ""
        itens.append(
            f'<a class="card {"humano" if humano else ""}" href="/painel/{escape(c["cliente"])}">'
            f'<b>{escape(c["nome"] or c["cliente"])}</b> {tag} <span class="peq">{_hora_local(c["atualizado_em"])}</span>'
            f'<div class="peq">{escape(c["cliente"])}</div>{motivo}'
            f'<div>{escape((c["ultima"] or "")[:120])}</div></a>'
        )
    corpo = f"<h1>{escape(loja['nome'])} - conversas</h1>" + ("".join(itens) or "<p>Nenhuma conversa ainda.</p>")
    return _pagina("Conversas", corpo, recarregar=15)


@router.get("/{cliente}", dependencies=[Depends(autenticar)])
def conversa(cliente: str):
    con = conectar()
    try:
        modo = conversas.modo(con, LOJA_ID, cliente)
        msgs = conversas.historico(con, LOJA_ID, cliente)
        info = next((c for c in conversas.listar(con, LOJA_ID) if c["cliente"] == cliente), None)
    finally:
        con.close()
    if info is None:
        raise HTTPException(status_code=404)
    bolhas = "".join(
        f'<div class="msg {m["autor"]}"><div class="peq">{m["autor"]} · {_hora_local(m["criado_em"])}</div>{escape(m["texto"])}</div>'
        for m in msgs
    )
    if modo == "humano":
        aviso = "" if _janela_aberta(info["ultima_do_cliente"]) else (
            '<p class="aviso">Passaram mais de 24h desde a última mensagem do cliente: pela regra do WhatsApp, '
            'a mensagem livre não será entregue.</p>')
        acoes = f"""{aviso}<form method="post" action="/painel/{escape(cliente)}/responder">
<textarea name="texto" required placeholder="Escreva a resposta para o cliente"></textarea><button>Enviar</button></form>
<form method="post" action="/painel/{escape(cliente)}/devolver"><button>Devolver ao bot</button></form>"""
    else:
        acoes = f"""<p class="peq">O bot está atendendo esta conversa.</p>
<form method="post" action="/painel/{escape(cliente)}/assumir"><button>Assumir conversa</button></form>"""
    corpo = (f'<p><a href="/painel">&larr; conversas</a></p><h1>{escape(info["nome"] or cliente)}</h1>'
             f'<div class="peq">{escape(cliente)}</div>{bolhas}{acoes}')
    return _pagina("Conversa", corpo, recarregar=20 if modo == "humano" else None)


@router.post("/{cliente}/responder", dependencies=[Depends(autenticar)])
def responder(cliente: str, texto: str = Form(...)):
    texto = texto.strip()
    if texto:
        con = conectar()
        try:
            if conversas.modo(con, LOJA_ID, cliente) != "humano":
                raise HTTPException(status_code=409, detail="Assuma a conversa antes de responder.")
            # Chat web: a página busca as mensagens novas sozinha; WhatsApp: envia pela API da Meta.
            enviado = True if cliente.startswith("web-") else enviar_texto(cliente, texto)
            conversas.registrar(con, LOJA_ID, cliente, "atendente", texto if enviado else f"[NÃO ENVIADO] {texto}")
        finally:
            con.close()
    return RedirectResponse(f"/painel/{cliente}", status_code=303)


@router.post("/{cliente}/assumir", dependencies=[Depends(autenticar)])
def assumir(cliente: str):
    con = conectar()
    try:
        conversas.definir_modo(con, LOJA_ID, cliente, "humano", "assumida pelo atendente")
    finally:
        con.close()
    return RedirectResponse(f"/painel/{cliente}", status_code=303)


@router.post("/{cliente}/devolver", dependencies=[Depends(autenticar)])
def devolver(cliente: str):
    con = conectar()
    try:
        conversas.definir_modo(con, LOJA_ID, cliente, "bot")
    finally:
        con.close()
    esquecer_atendente(cliente)  # o bot volta lendo o histórico salvo, inclusive o que o atendente escreveu
    return RedirectResponse(f"/painel/{cliente}", status_code=303)
