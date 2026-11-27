"""Webhook do WhatsApp Cloud API (Meta).

O servidor completo (webhook + painel) é bot/servidor.py.
A Meta exige HTTPS público; para testar no PC use um túnel (ex.: cloudflared) apontando para a porta 8000.

Doc: developers.facebook.com/docs/whatsapp/cloud-api (webhooks e envio de mensagens).
"""
import hashlib
import hmac
import logging
import os
import threading
from collections import OrderedDict

import httpx
from dotenv import load_dotenv
from fastapi import APIRouter, BackgroundTasks, HTTPException, Request, Response

from bot import conversas
from bot.atendente import MSG_FALHA, criar_atendente
from bot.db import conectar
from bot.loja import carregar_loja

load_dotenv()
log = logging.getLogger("uvicorn.error")

TOKEN = os.getenv("WHATSAPP_TOKEN", "")
PHONE_NUMBER_ID = os.getenv("WHATSAPP_PHONE_NUMBER_ID", "")
VERIFY_TOKEN = os.getenv("WHATSAPP_VERIFY_TOKEN", "")
APP_SECRET = os.getenv("WHATSAPP_APP_SECRET", "")
API_VERSION = os.getenv("WHATSAPP_API_VERSION", "v27.0")

MSG_SO_TEXTO = "Por enquanto só consigo ler mensagens de texto. Pode escrever sua dúvida?"

router = APIRouter()
loja = carregar_loja(os.getenv("LOJA", "exemplo"))
LOJA_ID = loja["_id"]

# Um atendente (com o histórico da conversa) por cliente, em memória. As mensagens também ficam
# salvas no banco; se o servidor reiniciar, o atendente é recriado a partir delas.
_atendentes: dict[str, object] = {}
_locks: dict[str, threading.Lock] = {}
_lock_global = threading.Lock()
_ja_processadas: OrderedDict[str, None] = OrderedDict()  # a Meta pode reenviar o mesmo evento


def _atendente_e_lock(cliente: str):
    with _lock_global:
        if cliente not in _atendentes:
            _atendentes[cliente] = criar_atendente(loja, cliente=cliente)
            _locks[cliente] = threading.Lock()
        return _atendentes[cliente], _locks[cliente]


def esquecer_atendente(cliente: str) -> None:
    """Descarta o atendente em memória; o próximo será recriado com o histórico salvo (inclui o atendente humano)."""
    with _lock_global:
        _atendentes.pop(cliente, None)


def _primeira_vez(msg_id: str) -> bool:
    with _lock_global:
        if msg_id in _ja_processadas:
            return False
        _ja_processadas[msg_id] = None
        if len(_ja_processadas) > 5000:
            _ja_processadas.popitem(last=False)
        return True


def _com_nono_digito(numero: str) -> str | None:
    """Celular brasileiro que chega sem o 9 (55 + DDD + 8 dígitos) -> versão com o 9."""
    if len(numero) == 12 and numero.startswith("55") and numero[4] in "6789":
        return numero[:4] + "9" + numero[4:]
    return None


def _post_mensagem(para: str, texto: str) -> httpx.Response:
    return httpx.post(
        f"https://graph.facebook.com/{API_VERSION}/{PHONE_NUMBER_ID}/messages",
        headers={"Authorization": f"Bearer {TOKEN}"},
        json={"messaging_product": "whatsapp", "recipient_type": "individual",
              "to": para, "type": "text", "text": {"body": texto}},
        timeout=30,
    )


def enviar_texto(para: str, texto: str) -> bool:
    r = _post_mensagem(para, texto)
    # Número de teste da Meta: a lista de destinatários guarda o celular com o 9, mas o WhatsApp
    # às vezes manda o número do cliente sem ele. Erro 131030 = "fora da lista"; tenta com o 9.
    alternativo = _com_nono_digito(para)
    if r.status_code >= 400 and alternativo and r.json().get("error", {}).get("code") == 131030:
        r = _post_mensagem(alternativo, texto)
    if r.status_code >= 400:
        log.error("Falha ao enviar para %s: %s %s", para, r.status_code, r.text)
        return False
    return True


def processar_mensagem(cliente: str, nome: str | None, texto: str | None) -> None:
    con = conectar()
    try:
        if texto is None:
            conversas.registrar(con, LOJA_ID, cliente, "cliente", "[mensagem que não é texto]", nome)
            if conversas.modo(con, LOJA_ID, cliente) == "bot":
                enviar_texto(cliente, MSG_SO_TEXTO)
                conversas.registrar(con, LOJA_ID, cliente, "bot", MSG_SO_TEXTO)
            return
        if conversas.modo(con, LOJA_ID, cliente) == "humano":
            conversas.registrar(con, LOJA_ID, cliente, "cliente", texto, nome)
            return  # um atendente humano está cuidando; o bot fica em silêncio
        # Cria o atendente ANTES de registrar a mensagem, para ela não entrar duas vezes no histórico.
        atendente, lock = _atendente_e_lock(cliente)
        with lock:  # mensagens do mesmo cliente são respondidas em ordem, uma de cada vez
            conversas.registrar(con, LOJA_ID, cliente, "cliente", texto, nome)
            try:
                resposta = atendente.responder(texto)
            except Exception:
                log.exception("Erro ao gerar resposta para %s", cliente)
                resposta = MSG_FALHA
            enviar_texto(cliente, resposta)
            conversas.registrar(con, LOJA_ID, cliente, "bot", resposta)
    finally:
        con.close()


def _assinatura_valida(corpo: bytes, cabecalho: str | None) -> bool:
    if not APP_SECRET:
        return True  # sem app secret configurado, não valida (só para testes)
    if not cabecalho or not cabecalho.startswith("sha256="):
        return False
    esperado = hmac.new(APP_SECRET.encode(), corpo, hashlib.sha256).hexdigest()
    return hmac.compare_digest(esperado, cabecalho.removeprefix("sha256="))


@router.get("/webhook")
def verificar(request: Request):
    p = request.query_params
    if p.get("hub.mode") == "subscribe" and VERIFY_TOKEN and p.get("hub.verify_token") == VERIFY_TOKEN:
        return Response(content=p.get("hub.challenge", ""), media_type="text/plain")
    raise HTTPException(status_code=403)


@router.post("/webhook")
async def receber(request: Request, tarefas: BackgroundTasks):
    corpo = await request.body()
    if not _assinatura_valida(corpo, request.headers.get("X-Hub-Signature-256")):
        raise HTTPException(status_code=403)
    dados = await request.json()
    for entry in dados.get("entry", []):
        for change in entry.get("changes", []):
            valor = change.get("value", {})
            for st in valor.get("statuses", []):  # resultado da entrega das mensagens que o bot enviou
                if st.get("status") == "failed":
                    log.error("Entrega falhou para %s: %s", st.get("recipient_id"), st.get("errors"))
            nomes = {c.get("wa_id"): c.get("profile", {}).get("name") for c in valor.get("contacts", [])}
            for msg in valor.get("messages", []):  # eventos sem "messages" são status de entrega: ignorados
                cliente = msg.get("from")
                if not cliente or not _primeira_vez(msg.get("id", "")):
                    continue
                texto = msg["text"]["body"] if msg.get("type") == "text" else None
                # Responde 200 na hora e gera a resposta em segundo plano (a Meta reenvia se demorar).
                tarefas.add_task(processar_mensagem, cliente, nomes.get(cliente), texto)
    return {"ok": True}
