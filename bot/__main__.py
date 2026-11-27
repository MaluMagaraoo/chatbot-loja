"""Conversa com o bot no terminal: uv run python -m bot  (use --debug para ver tokens)."""
import os
import sys

from dotenv import load_dotenv

from bot.atendente import criar_atendente
from bot.loja import carregar_loja


def main() -> None:
    load_dotenv()
    debug = "--debug" in sys.argv
    loja = carregar_loja(os.getenv("LOJA", "exemplo"))
    atendente = criar_atendente(loja)

    print(f"{loja['nome']} - chatbot no terminal ({atendente.modelo}). Digite 'sair' para encerrar.\n")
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
        except Exception as e:  # erro de rede, chave inválida, limite da cota etc.
            print(f"[erro ao chamar a IA: {e}]\n")
            continue
        print(f"\nBot: {resposta}\n")
        if debug and atendente.ultimo_uso:
            print(f"  [tokens: {atendente.ultimo_uso}]\n")


if __name__ == "__main__":
    main()
