"""Atendente do bot. A IA é escolhida pela variável IA no .env: "gemini" (padrão) ou "claude".

As duas classes têm a mesma interface: responder(mensagem) -> str, e o atributo ultimo_uso
(dicionário de tokens) para o modo --debug.
"""
import json
import os
from datetime import datetime, timedelta, timezone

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
9. Escreva apenas a mensagem final para o cliente. Nunca mostre rascunhos, cálculos passo a passo, análise ou raciocínio.

Informações da loja (fonte única da verdade):
{dados}"""


def montar_regras(loja: dict) -> str:
    dados = {k: v for k, v in loja.items() if not k.startswith("_")}
    return REGRAS.format(
        nome_bot=loja["nome_bot"],
        nome=loja["nome"],
        tom=loja["tom"],
        dados=json.dumps(dados, ensure_ascii=False, indent=1),
    )


def agora_texto() -> str:
    agora = datetime.now(FUSO)
    return f"Agora é {DIAS[agora.weekday()]}, {agora:%d/%m/%Y %H:%M} (horário de Brasília)."


class AtendenteGemini:
    """Google Gemini (SDK google-genai). Chave em GEMINI_API_KEY."""

    def __init__(self, loja: dict, modelo: str):
        from google import genai

        self.client = genai.Client()
        self.modelo = modelo
        self.regras = montar_regras(loja)
        self.historico: list = []
        self.ultimo_uso: dict | None = None

    def responder(self, mensagem: str) -> str:
        from google.genai import types

        self.historico.append(types.Content(role="user", parts=[types.Part(text=mensagem)]))
        try:
            resposta = self.client.models.generate_content(
                model=self.modelo,
                contents=self.historico,
                config=types.GenerateContentConfig(
                    system_instruction=self.regras + "\n\n" + agora_texto(),
                    thinking_config=types.ThinkingConfig(thinking_level=types.ThinkingLevel.LOW),
                ),
            )
        except Exception:
            self.historico.pop()
            raise

        u = resposta.usage_metadata
        if u:
            self.ultimo_uso = {
                "entrada": u.prompt_token_count,
                "cache": u.cached_content_token_count,
                "raciocinio": u.thoughts_token_count,
                "saida": u.candidates_token_count,
            }
        texto = (resposta.text or "").strip()
        if not texto or not resposta.candidates:
            self.historico.pop()
            return MSG_FALHA
        self.historico.append(resposta.candidates[0].content)
        return texto


class AtendenteClaude:
    """Claude (SDK anthropic). Chave em ANTHROPIC_API_KEY."""

    def __init__(self, loja: dict, modelo: str):
        import anthropic

        self.client = anthropic.Anthropic()
        self.modelo = modelo
        # Parte fixa com cache; data/hora vai num bloco separado depois, para não invalidar o cache.
        self.system = [{"type": "text", "text": montar_regras(loja), "cache_control": {"type": "ephemeral"}}]
        self.historico: list = []
        self.ultimo_uso: dict | None = None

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
        except Exception:
            self.historico.pop()
            raise

        u = resposta.usage
        self.ultimo_uso = {
            "entrada": u.input_tokens,
            "cache": u.cache_read_input_tokens,
            "saida": u.output_tokens,
        }
        if resposta.stop_reason == "refusal":
            self.historico.pop()
            return MSG_FALHA

        # Guarda o conteúdo completo (inclui blocos de thinking) para a próxima rodada.
        self.historico.append({"role": "assistant", "content": resposta.content})
        texto = "".join(b.text for b in resposta.content if b.type == "text").strip()
        return texto or MSG_FALHA


PROVEDORES = {
    "gemini": (AtendenteGemini, "GEMINI_API_KEY", "gemini-3.5-flash-lite"),
    "claude": (AtendenteClaude, "ANTHROPIC_API_KEY", "claude-haiku-5-5"),
}


def criar_atendente(loja: dict):
    ia = os.getenv("IA", "gemini").lower()
    if ia not in PROVEDORES:
        raise SystemExit(f"IA inválida: {ia!r}. Use 'gemini' ou 'claude'.")
    classe, var_chave, modelo_padrao = PROVEDORES[ia]
    if not os.getenv(var_chave):
        raise SystemExit(f"Falta a chave {var_chave} no arquivo .env.")
    return classe(loja, os.getenv("MODELO") or modelo_padrao)
