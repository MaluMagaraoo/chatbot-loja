"""Webhook do WhatsApp Cloud API (Meta).

Rodar:  uv run uvicorn bot.whatsapp:app --port 8000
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
from fastapi import BackgroundTasks, FastAPI, HTTPException, Request, Response

from bot.atendente import MSG_FALHA, criar_atendente
from bot.loja import carregar_loja

load_dotenv()
log = logging.getLogger("uvicorn.error")

TOKEN = os.getenv("WHATSAPP_TOKEN", "")
PHONE_NUMBER_ID = os.getenv("WHATSAPP_PHONE_NUMBER_ID", "")
VERIFY_TOKEN = os.getenv("WHATSAPP_VERIFY_TOKEN", "")
APP_SECRET = os.getenv("WHATSAPP_APP_SECRET", "")
API_VERSION = os.getenv("WHATSAPP_API_VERSION", "v27.0")

MSG_SO_TEXTO = "Por enquanto só consigo ler mensagens de texto. Pode escrever sua dúvida?"

app = FastAPI()
loja = carregar_loja(os.getenv("LOJA", "exemplo"))

# Um atendente (com o histórico da conversa) por cliente, em memória.
# Reiniciar o servidor apaga os históricos; a etapa 5 passa a registrar as conversas.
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


def _primeira_vez(msg_id: str) -> bool:
    with _lock_global:
        if msg_id in _ja_processadas:
            return False
        _ja_processadas[msg_id] = None
        if len(_ja_processadas) > 5000:
            _ja_processadas.popitem(last=False)
        return True


def enviar_texto(para: str, texto: str) -> None:
    r = httpx.post(
        f"https://graph.facebook.com/{API_VERSION}/{PHONE_NUMBER_ID}/messages",
        headers={"Authorization": f"Bearer {TOKEN}"},
        json={"messaging_product": "whatsapp", "recipient_type": "individual",
              "to": para, "type": "text", "text": {"body": texto}},
        timeout=30,
    )
    if r.status_code >= 400:
        log.error("Falha ao enviar para %s: %s %s", para, r.status_code, r.text)


def processar_mensagem(cliente: str, texto: str | None) -> None:
    if texto is None:
        enviar_texto(cliente, MSG_SO_TEXTO)
        return
    atendente, lock = _atendente_e_lock(cliente)
    with lock:  # mensagens do mesmo cliente são respondidas em ordem, uma de cada vez
        try:
            resposta = atendente.responder(texto)
        except Exception:
            log.exception("Erro ao gerar resposta para %s", cliente)
            resposta = MSG_FALHA
    enviar_texto(cliente, resposta)


def _assinatura_valida(corpo: bytes, cabecalho: str | None) -> bool:
    if not APP_SECRET:
        return True  # sem app secret configurado, não valida (só para testes)
    if not cabecalho or not cabecalho.startswith("sha256="):
        return False
    esperado = hmac.new(APP_SECRET.encode(), corpo, hashlib.sha256).hexdigest()
    return hmac.compare_digest(esperado, cabecalho.removeprefix("sha256="))


@app.get("/webhook")
def verificar(request: Request):
    p = request.query_params
    if p.get("hub.mode") == "subscribe" and VERIFY_TOKEN and p.get("hub.verify_token") == VERIFY_TOKEN:
        return Response(content=p.get("hub.challenge", ""), media_type="text/plain")
    raise HTTPException(status_code=403)


@app.post("/webhook")
async def receber(request: Request, tarefas: BackgroundTasks):
    corpo = await request.body()
    if not _assinatura_valida(corpo, request.headers.get("X-Hub-Signature-256")):
        raise HTTPException(status_code=403)
    dados = await request.json()
    for entry in dados.get("entry", []):
        for change in entry.get("changes", []):
            valor = change.get("value", {})
            for msg in valor.get("messages", []):  # eventos sem "messages" são status de entrega: ignorados
                cliente = msg.get("from")
                if not cliente or not _primeira_vez(msg.get("id", "")):
                    continue
                texto = msg["text"]["body"] if msg.get("type") == "text" else None
                # Responde 200 na hora e gera a resposta em segundo plano (a Meta reenvia se demorar).
                tarefas.add_task(processar_mensagem, cliente, texto)
    return {"ok": True}
