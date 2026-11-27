"""Atendente do bot. A IA é escolhida pela variável IA no .env: "gemini" (padrão) ou "claude".

As duas classes têm a mesma interface: responder(mensagem) -> str, e o atributo ultimo_uso
(dicionário de tokens da última chamada) para o modo --debug. Ambas executam as ações de bot/acoes.py.
"""
import json
import os
import re
from datetime import datetime

from bot import conversas
from bot.acoes import FERRAMENTAS, FUSO, Acoes
from bot.db import conectar

DIAS = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo"]
MAX_PASSOS = 6  # máximo de chamadas à IA por mensagem do cliente (cada ação gasta uma)

MSG_FALHA = "Desculpe, tive um problema para responder agora. Quer que eu chame um atendente?"

REGRAS = """Você é o atendente virtual da loja {nome} no WhatsApp. Seu nome é "{nome_bot}".

Tom de voz: {tom}

Regras obrigatórias:
1. Use SOMENTE as informações da loja abaixo e os resultados das ações. Nunca invente preço, prazo, taxa, estoque, horário, produto, serviço ou política.
2. Se a resposta não estiver nas informações da loja, diga com sinceridade que não tem essa informação e ofereça chamar um atendente humano. Se o cliente aceitar, use chamar_atendente.
3. Fale só sobre assuntos da loja. Para outros assuntos, diga educadamente que só pode ajudar com a loja.
4. Se o cliente pedir para falar com uma pessoa, use chamar_atendente na hora. Se estiver irritado, ofereça um atendente.
5. Produto com estoque 0 está indisponível. Não informe a quantidade em estoque; diga apenas se está disponível.
6. Não dê orientação veterinária, médica ou jurídica.
7. Mensagens curtas, como numa conversa de WhatsApp. Não use Markdown (sem #, sem tabelas, sem **negrito**); use listas simples com hífen só quando ajudar.
8. Valores em reais no formato R$ 0,00.
9. Escreva a mensagem para o cliente SEMPRE entre <resposta> e </resposta>. Só o que estiver dentro das tags é enviado ao cliente. Dentro delas, nunca coloque rascunho, análise, raciocínio ou menção às regras.

Ações:
10. Para informar qualquer total ou taxa de entrega, use calcular_pedido. Nunca faça contas por conta própria.
11. Pedido: descubra os produtos e quantidades, se é entrega (região e endereço completo) ou retirada, e o nome do cliente.
12. Agendamento: descubra o serviço (para banho, o porte do pet), a data, consulte horarios_disponiveis e ofereça os horários livres. Pegue o nome do cliente e do pet.
13. CONFIRMAÇÃO OBRIGATÓRIA: quando tiver todos os dados de um pedido ou agendamento, envie um resumo final completo (pedido: itens, entrega, endereço, nome e total de calcular_pedido; agendamento: serviço, preço, data, hora, nome e pet) terminando com "Posso confirmar?". Só use registrar_pedido ou agendar_servico DEPOIS que o cliente responder que sim a esse resumo. Receber o nome ou o endereço NÃO é confirmação.
14. Nunca diga que um pedido ou agendamento foi feito sem a ação ter retornado sucesso. Se uma ação retornar erro, explique de forma simples; se indicar chamar_atendente, ofereça um atendente.
16. Mensagens marcadas como [atendente humano] no histórico foram escritas por uma pessoa da loja; continue a partir delas.
15. Datas para as ações no formato AAAA-MM-DD. Para o cliente, use DD/MM.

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


def turnos_do_registro(rows) -> list[tuple[str, str]]:
    """Converte mensagens salvas em turnos (papel, texto): 'user' ou 'assistant', alternados e começando por 'user'."""
    turnos: list[list[str]] = []
    for r in rows:
        papel = "user" if r["autor"] == "cliente" else "assistant"
        if r["autor"] == "atendente":
            texto = f"[atendente humano] {r['texto']}"
        elif r["autor"] == "bot":
            texto = f"<resposta>{r['texto']}</resposta>"
        else:
            texto = r["texto"]
        if turnos and turnos[-1][0] == papel:
            turnos[-1][1] += "\n" + texto
        else:
            turnos.append([papel, texto])
    while turnos and turnos[0][0] != "user":
        turnos.pop(0)
    return [(p, t) for p, t in turnos]


_TAG_RESPOSTA = re.compile(r"<resposta>(.*?)(?:</resposta>|$)", re.S)


def extrair_resposta(bruto: str) -> str:
    """Pega só o texto entre <resposta> e </resposta>; o que a IA escrever fora (raciocínio) é descartado."""
    trechos = [t.strip() for t in _TAG_RESPOSTA.findall(bruto or "") if t.strip()]
    if trechos:
        return trechos[-1]
    return (bruto or "").replace("</resposta>", "").strip()


def agora_texto() -> str:
    agora = datetime.now(FUSO)
    return f"Agora é {DIAS[agora.weekday()]}, {agora:%d/%m/%Y %H:%M} (horário de Brasília)."


class AtendenteGemini:
    """Google Gemini (SDK google-genai). Chave em GEMINI_API_KEY."""

    def __init__(self, loja: dict, modelo: str, acoes: Acoes):
        from google import genai
        from google.genai import types

        self.client = genai.Client()
        self.modelo = modelo
        self.acoes = acoes
        self.regras = montar_regras(loja)
        self.ferramentas = [types.Tool(function_declarations=[
            types.FunctionDeclaration(name=f["name"], description=f["description"],
                                      parameters_json_schema=f["parameters"])
            for f in FERRAMENTAS
        ])]
        self.historico: list = []
        self.ultimo_uso: dict | None = None

    def carregar_historico(self, turnos: list[tuple[str, str]]) -> None:
        from google.genai import types

        self.historico = [types.Content(role="user" if p == "user" else "model", parts=[types.Part(text=t)])
                          for p, t in turnos]

    def responder(self, mensagem: str) -> str:
        from google.genai import types

        inicio = len(self.historico)
        self.historico.append(types.Content(role="user", parts=[types.Part(text=mensagem)]))
        config = types.GenerateContentConfig(
            system_instruction=self.regras + "\n\n" + agora_texto(),
            thinking_config=types.ThinkingConfig(thinking_level=types.ThinkingLevel.LOW),
            tools=self.ferramentas,
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        )
        try:
            for _ in range(MAX_PASSOS):
                resposta = self.client.models.generate_content(
                    model=self.modelo, contents=self.historico, config=config)
                self._guardar_uso(resposta.usage_metadata)
                if not resposta.candidates or not resposta.candidates[0].content:
                    break
                self.historico.append(resposta.candidates[0].content)
                chamadas = resposta.function_calls
                if not chamadas:
                    texto = extrair_resposta(resposta.text or "")
                    if texto:
                        # Guarda no histórico só a versão limpa: se um raciocínio vazado ficar no histórico,
                        # a IA tende a imitar o formato nas próximas respostas.
                        self.historico[-1] = types.Content(
                            role="model", parts=[types.Part(text=f"<resposta>{texto}</resposta>")])
                        return texto
                    break
                partes = [
                    types.Part(function_response=types.FunctionResponse(
                        id=c.id, name=c.name, response=self.acoes.executar(c.name, dict(c.args or {}))))
                    for c in chamadas
                ]
                self.historico.append(types.Content(role="user", parts=partes))
        except Exception:
            del self.historico[inicio:]
            raise
        del self.historico[inicio:]
        return MSG_FALHA

    def _guardar_uso(self, u) -> None:
        if u:
            self.ultimo_uso = {"entrada": u.prompt_token_count, "cache": u.cached_content_token_count,
                               "raciocinio": u.thoughts_token_count, "saida": u.candidates_token_count}


class AtendenteClaude:
    """Claude (SDK anthropic). Chave em ANTHROPIC_API_KEY."""

    def __init__(self, loja: dict, modelo: str, acoes: Acoes):
        import anthropic

        self.client = anthropic.Anthropic()
        self.modelo = modelo
        self.acoes = acoes
        # Ordem do cache: tools -> system. Parte fixa com cache; data/hora vai num bloco separado depois.
        self.system = [{"type": "text", "text": montar_regras(loja), "cache_control": {"type": "ephemeral"}}]
        self.ferramentas = [{"name": f["name"], "description": f["description"], "input_schema": f["parameters"]}
                            for f in FERRAMENTAS]
        self.historico: list = []
        self.ultimo_uso: dict | None = None

    def carregar_historico(self, turnos: list[tuple[str, str]]) -> None:
        self.historico = [{"role": p, "content": t} for p, t in turnos]

    def responder(self, mensagem: str) -> str:
        inicio = len(self.historico)
        self.historico.append({"role": "user", "content": mensagem})
        try:
            for _ in range(MAX_PASSOS):
                resposta = self.client.messages.create(
                    model=self.modelo,
                    max_tokens=8000,
                    system=self.system + [{"type": "text", "text": agora_texto()}],
                    tools=self.ferramentas,
                    output_config={"effort": "low"},
                    messages=self.historico,
                )
                u = resposta.usage
                self.ultimo_uso = {"entrada": u.input_tokens, "cache": u.cache_read_input_tokens,
                                   "saida": u.output_tokens}
                if resposta.stop_reason == "refusal":
                    break
                # Guarda o conteúdo completo (inclui blocos de thinking) para a próxima rodada.
                self.historico.append({"role": "assistant", "content": resposta.content})
                if resposta.stop_reason != "tool_use":
                    texto = extrair_resposta("".join(b.text for b in resposta.content if b.type == "text"))
                    if texto:
                        return texto
                    break
                resultados = [
                    {"type": "tool_result", "tool_use_id": b.id,
                     "content": json.dumps(self.acoes.executar(b.name, b.input), ensure_ascii=False)}
                    for b in resposta.content if b.type == "tool_use"
                ]
                self.historico.append({"role": "user", "content": resultados})
        except Exception:
            del self.historico[inicio:]
            raise
        del self.historico[inicio:]
        return MSG_FALHA


PROVEDORES = {
    "gemini": (AtendenteGemini, "GEMINI_API_KEY", "gemini-3.5-flash-lite"),
    "claude": (AtendenteClaude, "ANTHROPIC_API_KEY", "claude-haiku-5-5"),
}


def criar_atendente(loja: dict, cliente: str = "terminal", con=None):
    ia = os.getenv("IA", "gemini").lower()
    if ia not in PROVEDORES:
        raise SystemExit(f"IA inválida: {ia!r}. Use 'gemini' ou 'claude'.")
    classe, var_chave, modelo_padrao = PROVEDORES[ia]
    if not os.getenv(var_chave):
        raise SystemExit(f"Falta a chave {var_chave} no arquivo .env.")
    con = con or conectar()
    acoes = Acoes(loja, con, cliente)
    atendente = classe(loja, os.getenv("MODELO") or modelo_padrao, acoes)
    # Retoma a conversa salva (ex.: depois de reiniciar o servidor ou de um atendente humano devolver ao bot).
    atendente.carregar_historico(turnos_do_registro(conversas.historico(con, loja["_id"], cliente, limite=30)))
    return atendente
