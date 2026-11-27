"""Conversa com o bot no terminal: uv run python -m bot  (use --debug para ver tokens)."""
import os
import sys

import anthropic
from dotenv import load_dotenv

from bot.atendente import Atendente
from bot.loja import carregar_loja


def main() -> None:
    load_dotenv()
    debug = "--debug" in sys.argv
    loja = carregar_loja(os.getenv("LOJA", "exemplo"))
    atendente = Atendente(loja, os.getenv("MODELO", "claude-haiku-5-5"))

    print(f"{loja['nome']} - chatbot no terminal. Digite 'sair' para encerrar.\n")
    while True:
        try:
            mensagem = input("Você: ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not mensagem:
            continue
        if mensagem.lower() in {"sair", "exit", "quit"}:
            break
        try:
            resposta = atendente.responder(mensagem)
        except anthropic.AuthenticationError:
            sys.exit("Chave da API inválida ou ausente. Confira ANTHROPIC_API_KEY no .env.")
        except anthropic.APIError as e:
            print(f"[erro da API: {e}]\n")
            continue
        print(f"\nBot: {resposta}\n")
        if debug and atendente.ultimo_uso:
            u = atendente.ultimo_uso
            print(f"  [tokens: entrada={u.input_tokens} cache_lido={u.cache_read_input_tokens} "
                  f"cache_criado={u.cache_creation_input_tokens} saída={u.output_tokens}]\n")


if __name__ == "__main__":
    main()
