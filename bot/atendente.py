import json
from datetime import datetime, timedelta, timezone

import anthropic

FUSO = timezone(timedelta(hours=-3))  # Brasília: UTC-3, sem horário de verão desde 2019
DIAS = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo"]

MSG_FALHA = "Desculpe, tive um problema para responder agora. Quer que eu chame um atendente?"

REGRAS = """Você é o atendente virtual da loja {nome} no WhatsApp. Seu nome é "{nome_bot}".

Tom de voz: {tom}

Regras obrigatórias:
1. Use SOMENTE as informações da loja abaixo. Nunca invente preço, prazo, taxa, estoque, horário, produto, serviço ou política.
2. Se a resposta não estiver nas informações da loja, diga com sinceridade que não tem essa informação e ofereça chamar um atendente humano.
3. Fale só sobre assuntos da loja. Para outros assuntos, diga educadamente que só pode ajudar com a loja.
4. Se o cliente pedir para falar com uma pessoa, ou estiver irritado, ofereça chamar um atendente.
5. Produto com estoque 0 está indisponível. Não informe a quantidade em estoque; diga apenas se está disponível.
6. Não dê orientação veterinária, médica ou jurídica.
7. Mensagens curtas, como numa conversa de WhatsApp. Não use Markdown (sem #, sem tabelas, sem **negrito**); use listas simples com hífen só quando ajudar.
8. Valores em reais no formato R$ 0,00.

Informações da loja (fonte única da verdade):
{dados}"""


def montar_system(loja: dict) -> list[dict]:
    dados = {k: v for k, v in loja.items() if not k.startswith("_")}
    texto = REGRAS.format(
        nome_bot=loja["nome_bot"],
        nome=loja["nome"],
        tom=loja["tom"],
        dados=json.dumps(dados, ensure_ascii=False, indent=1),
    )
    # Parte fixa com cache; data/hora vai num bloco separado depois, para não invalidar o cache.
    return [{"type": "text", "text": texto, "cache_control": {"type": "ephemeral"}}]


def agora_texto() -> str:
    agora = datetime.now(FUSO)
    return f"Agora é {DIAS[agora.weekday()]}, {agora:%d/%m/%Y %H:%M} (horário de Brasília)."


class Atendente:
    def __init__(self, loja: dict, modelo: str, client: anthropic.Anthropic | None = None):
        self.client = client or anthropic.Anthropic()
        self.modelo = modelo
        self.system = montar_system(loja)
        self.historico: list = []
        self.ultimo_uso = None

    def responder(self, mensagem: str) -> str:
        self.historico.append({"role": "user", "content": mensagem})
        try:
            resposta = self.client.messages.create(
                model=self.modelo,
                max_tokens=8000,
                system=self.system + [{"type": "text", "text": agora_texto()}],
                output_config={"effort": "low"},
                messages=self.historico,
            )
        except anthropic.APIError:
            self.historico.pop()
            raise

        self.ultimo_uso = resposta.usage
        if resposta.stop_reason == "refusal":
            self.historico.pop()
            return MSG_FALHA

        # Guarda o conteúdo completo (inclui blocos de thinking) para a próxima rodada.
        self.historico.append({"role": "assistant", "content": resposta.content})
        texto = "".join(b.text for b in resposta.content if b.type == "text").strip()
        return texto or MSG_FALHA
