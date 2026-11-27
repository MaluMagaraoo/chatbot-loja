import json
from pathlib import Path

PASTA_LOJAS = Path(__file__).resolve().parent.parent / "lojas"


def carregar_loja(nome: str) -> dict:
    caminho = PASTA_LOJAS / nome / "loja.json"
    with open(caminho, encoding="utf-8") as f:
        loja = json.load(f)
    loja["_id"] = nome
    return loja
