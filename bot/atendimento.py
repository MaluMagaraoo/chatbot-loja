"""Atendimento de uma mensagem recebida, independente do canal (WhatsApp ou chat web).

Registra a mensagem, respeita o modo humano (bot em silêncio) e gera/registra a resposta do bot.
"""
import logging
import os
import threading
from typing import Callable

from dotenv import load_dotenv

from bot import conversas
from bot.atendente import MSG_FALHA, criar_atendente
from bot.db import conectar
from bot.loja import carregar_loja

load_dotenv()
log = logging.getLogger("uvicorn.error")

loja = carregar_loja(os.getenv("LOJA", "exemplo"))
LOJA_ID = loja["_id"]

MSG_SO_TEXTO = "Por enquanto só consigo ler mensagens de texto. Pode escrever sua dúvida?"

# Um atendente (com o histórico da conversa) por cliente, em memória. As mensagens também ficam
# salvas no banco; se o servidor reiniciar, o atendente é recriado a partir delas.
_atendentes: dict[str, object] = {}
_locks: dict[str, threading.Lock] = {}
_lock_global = threading.Lock()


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


def processar_mensagem(cliente: str, nome: str | None, texto: str | None,
                       enviar: Callable[[str, str], bool]) -> None:
    """texto=None indica mensagem que não é texto (áudio, imagem...). enviar(cliente, texto) entrega a resposta."""
    con = conectar()
    try:
        if texto is None:
            conversas.registrar(con, LOJA_ID, cliente, "cliente", "[mensagem que não é texto]", nome)
            if conversas.modo(con, LOJA_ID, cliente) == "bot":
                enviar(cliente, MSG_SO_TEXTO)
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
            enviar(cliente, resposta)
            conversas.registrar(con, LOJA_ID, cliente, "bot", resposta)
    finally:
        con.close()
