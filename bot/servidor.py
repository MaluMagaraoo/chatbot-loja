"""Servidor: chat web (/chat), webhook do WhatsApp (/webhook) e painel do atendente (/painel).

Rodar localmente:  uv run uvicorn bot.servidor:app --port 8000
Na nuvem (Render): uvicorn bot.servidor:app --host 0.0.0.0 --port $PORT
"""
from dotenv import load_dotenv

load_dotenv()

from fastapi import FastAPI  # noqa: E402
from fastapi.responses import RedirectResponse  # noqa: E402

from bot import chat_web, painel, whatsapp  # noqa: E402

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.include_router(chat_web.router)
app.include_router(whatsapp.router)
app.include_router(painel.router)


@app.get("/")
def inicio():
    return RedirectResponse("/chat")
