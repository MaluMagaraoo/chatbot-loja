"""Servidor: webhook do WhatsApp (/webhook) + painel do atendente (/painel).

Rodar:  uv run uvicorn bot.servidor:app --port 8000
"""
from fastapi import FastAPI
from fastapi.responses import RedirectResponse

from bot import painel, whatsapp

app = FastAPI()
app.include_router(whatsapp.router)
app.include_router(painel.router)


@app.get("/")
def inicio():
    return RedirectResponse("/painel")
