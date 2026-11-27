"""Ações que a IA pode executar (tool use / function calling).

FERRAMENTAS descreve cada ação em JSON Schema (formato aceito pelo Gemini e pelo Claude).
Acoes.executar(nome, args) roda a ação e devolve um dict que vai de volta para a IA.
Toda conta e validação é feita aqui, no código, e não pela IA.
"""
import json
import sqlite3
import unicodedata
from datetime import date, datetime, timedelta, timezone

from bot import conversas
from bot.pagamento import gerar_link_pagamento

FUSO = timezone(timedelta(hours=-3))  # Brasília: UTC-3, sem horário de verão desde 2019
DIAS_CHAVE = ["segunda", "terca", "quarta", "quinta", "sexta", "sabado", "domingo"]

_ITENS = {
    "type": "array",
    "description": "Produtos do pedido.",
    "items": {
        "type": "object",
        "properties": {
            "codigo": {"type": "string", "description": "Código do produto, como aparece nas informações da loja."},
            "quantidade": {"type": "integer", "minimum": 1},
        },
        "required": ["codigo", "quantidade"],
    },
}
_TIPO_ENTREGA = {"type": "string", "enum": ["entrega", "retirada"]}
_REGIAO = {"type": "string", "description": "Região/bairro de entrega. Obrigatório quando tipo_entrega = entrega."}

FERRAMENTAS = [
    {
        "name": "calcular_pedido",
        "description": "Calcula subtotal, taxa de entrega e total de um pedido, verificando disponibilidade. "
                       "Use SEMPRE que precisar informar um total ou taxa de entrega; nunca faça contas por conta própria.",
        "parameters": {
            "type": "object",
            "properties": {"itens": _ITENS, "tipo_entrega": _TIPO_ENTREGA, "regiao": _REGIAO},
            "required": ["itens", "tipo_entrega"],
        },
    },
    {
        "name": "registrar_pedido",
        "description": "Registra o pedido e gera o link de pagamento. Só use depois que o cliente responder SIM "
                       "ao resumo final do pedido (itens, entrega, endereço, nome e total).",
        "parameters": {
            "type": "object",
            "properties": {
                "nome_cliente": {"type": "string"},
                "itens": _ITENS,
                "tipo_entrega": _TIPO_ENTREGA,
                "regiao": _REGIAO,
                "endereco": {"type": "string", "description": "Endereço completo. Obrigatório para entrega."},
            },
            "required": ["nome_cliente", "itens", "tipo_entrega"],
        },
    },
    {
        "name": "horarios_disponiveis",
        "description": "Lista os horários livres para serviços (banho, tosa etc.) em uma data.",
        "parameters": {
            "type": "object",
            "properties": {"data": {"type": "string", "description": "Data no formato AAAA-MM-DD."}},
            "required": ["data"],
        },
    },
    {
        "name": "agendar_servico",
        "description": "Agenda um serviço. Só use depois de conferir o horário com horarios_disponiveis "
                       "e de o cliente responder SIM ao resumo final (serviço, preço, data, hora, nome e pet).",
        "parameters": {
            "type": "object",
            "properties": {
                "nome_cliente": {"type": "string"},
                "nome_pet": {"type": "string"},
                "codigo_servico": {"type": "string"},
                "data": {"type": "string", "description": "AAAA-MM-DD"},
                "hora": {"type": "string", "description": "HH:MM"},
            },
            "required": ["nome_cliente", "nome_pet", "codigo_servico", "data", "hora"],
        },
    },
    {
        "name": "chamar_atendente",
        "description": "Transfere a conversa para um atendente humano; depois disso o bot para de responder este cliente. "
                       "Use quando o cliente pedir para falar com uma pessoa, ou quando você oferecer um atendente e o cliente aceitar.",
        "parameters": {
            "type": "object",
            "properties": {"motivo": {"type": "string", "description": "Resumo curto do que o cliente precisa."}},
            "required": ["motivo"],
        },
    },
]


def _normalizar(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return " ".join(sem_acento.lower().split())


class Acoes:
    def __init__(self, loja: dict, con: sqlite3.Connection, cliente: str):
        self.loja = loja
        self.loja_id = loja["_id"]
        self.con = con
        self.cliente = cliente

    def executar(self, nome: str, args: dict) -> dict:
        funcao = {
            "calcular_pedido": self.calcular_pedido,
            "registrar_pedido": self.registrar_pedido,
            "horarios_disponiveis": self.horarios_disponiveis,
            "agendar_servico": self.agendar_servico,
            "chamar_atendente": self.chamar_atendente,
        }.get(nome)
        if not funcao:
            return {"erro": f"ação desconhecida: {nome}"}
        try:
            return funcao(**args)
        except TypeError as e:  # argumento faltando ou inesperado
            return {"erro": f"argumentos inválidos: {e}"}

    # ---------- pedidos ----------

    def calcular_pedido(self, itens: list, tipo_entrega: str, regiao: str | None = None) -> dict:
        produtos = {p["codigo"]: p for p in self.loja["produtos"]}
        linhas, problemas = [], []
        for item in itens:
            codigo, qtd = item.get("codigo"), int(item.get("quantidade", 1))
            p = produtos.get(codigo)
            if not p:
                problemas.append(f"produto {codigo!r} não existe")
            elif p["estoque"] <= 0:
                problemas.append(f"{p['nome']} está indisponível")
            elif qtd > p["estoque"]:
                problemas.append(f"{p['nome']}: quantidade pedida maior que a disponível")
            else:
                linhas.append({"codigo": codigo, "nome": p["nome"], "quantidade": qtd,
                               "preco_unitario": p["preco"], "valor": round(p["preco"] * qtd, 2)})
        if problemas:
            return {"erro": "; ".join(problemas)}
        if not linhas:
            return {"erro": "pedido sem itens"}

        subtotal = round(sum(l["valor"] for l in linhas), 2)
        entrega = self.loja["entrega"]
        frete, regiao_oficial = 0.0, None
        if tipo_entrega == "entrega":
            if not regiao:
                return {"erro": "informe a região de entrega"}
            taxas = {_normalizar(r): (r, v) for r, v in entrega["taxas_por_regiao"].items()}
            achou = taxas.get(_normalizar(regiao))
            if not achou:
                return {"erro": f"região {regiao!r} fora da lista de entrega; um atendente precisa confirmar",
                        "chamar_atendente": True}
            regiao_oficial, frete = achou
            if subtotal >= entrega["frete_gratis_a_partir_de"]:
                frete = 0.0
        elif tipo_entrega != "retirada":
            return {"erro": "tipo_entrega deve ser 'entrega' ou 'retirada'"}

        return {"itens": linhas, "subtotal": subtotal, "tipo_entrega": tipo_entrega,
                "regiao": regiao_oficial, "frete": frete, "frete_gratis": tipo_entrega == "entrega" and frete == 0,
                "total": round(subtotal + frete, 2)}

    def registrar_pedido(self, nome_cliente: str, itens: list, tipo_entrega: str,
                         regiao: str | None = None, endereco: str | None = None) -> dict:
        calculo = self.calcular_pedido(itens, tipo_entrega, regiao)
        if "erro" in calculo:
            return calculo
        if tipo_entrega == "entrega" and not endereco:
            return {"erro": "informe o endereço completo para entrega"}
        cur = self.con.execute(
            "INSERT INTO pedidos (loja, cliente, nome, itens, tipo_entrega, regiao, endereco, subtotal, frete, total, status)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'aguardando_pagamento')",
            (self.loja_id, self.cliente, nome_cliente, json.dumps(calculo["itens"], ensure_ascii=False),
             tipo_entrega, calculo["regiao"], endereco, calculo["subtotal"], calculo["frete"], calculo["total"]),
        )
        pedido_id = cur.lastrowid
        link = gerar_link_pagamento(pedido_id, calculo["total"])
        self.con.execute("UPDATE pedidos SET link_pagamento = ? WHERE id = ?", (link, pedido_id))
        self.con.commit()
        return {"pedido": pedido_id, "total": calculo["total"], "link_pagamento": link,
                "status": "aguardando_pagamento"}

    # ---------- agendamentos ----------

    def _slots_do_dia(self, dia: date) -> list[str]:
        faixa = self.loja["horario_funcionamento"].get(DIAS_CHAVE[dia.weekday()])
        if not faixa:
            return []
        inicio, fim = (datetime.strptime(h, "%H:%M") for h in faixa.split("-"))
        duracao = timedelta(minutes=self.loja["servicos"]["duracao_minutos"])
        slots, t = [], inicio
        while t + duracao <= fim:
            slots.append(t.strftime("%H:%M"))
            t += duracao
        return slots

    def horarios_disponiveis(self, data: str) -> dict:
        try:
            dia = date.fromisoformat(data)
        except ValueError:
            return {"erro": "data inválida; use AAAA-MM-DD"}
        if dia < datetime.now(FUSO).date():
            return {"erro": "essa data já passou"}
        slots = self._slots_do_dia(dia)
        if not slots:
            return {"data": data, "horarios": [], "aviso": "a loja não abre nesse dia"}
        capacidade = self.loja["servicos"].get("atendimentos_simultaneos", 1)
        ocupados = {}
        for row in self.con.execute(
            "SELECT hora, COUNT(*) AS n FROM agendamentos WHERE loja = ? AND data = ? AND status = 'agendado' GROUP BY hora",
            (self.loja_id, data),
        ):
            ocupados[row["hora"]] = row["n"]
        livres = [h for h in slots if ocupados.get(h, 0) < capacidade]
        if dia == datetime.now(FUSO).date():
            agora = datetime.now(FUSO).strftime("%H:%M")
            livres = [h for h in livres if h > agora]
        return {"data": data, "horarios": livres,
                "aviso": "feriados: a loja fecha; confirme com o cliente se a data não é feriado"}

    def agendar_servico(self, nome_cliente: str, nome_pet: str, codigo_servico: str, data: str, hora: str) -> dict:
        servicos = {s["codigo"]: s for s in self.loja["servicos"]["lista"]}
        servico = servicos.get(codigo_servico)
        if not servico:
            return {"erro": f"serviço {codigo_servico!r} não existe"}
        disp = self.horarios_disponiveis(data)
        if "erro" in disp:
            return disp
        if hora not in disp["horarios"]:
            return {"erro": f"horário {hora} indisponível", "horarios_livres": disp["horarios"]}
        cur = self.con.execute(
            "INSERT INTO agendamentos (loja, cliente, nome, pet, servico, data, hora) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (self.loja_id, self.cliente, nome_cliente, nome_pet, codigo_servico, data, hora),
        )
        self.con.commit()
        return {"agendamento": cur.lastrowid, "servico": servico["nome"], "preco": servico["preco"],
                "data": data, "hora": hora}

    # ---------- atendimento humano ----------

    def chamar_atendente(self, motivo: str) -> dict:
        conversas.definir_modo(self.con, self.loja_id, self.cliente, "humano", motivo)
        return {"ok": True, "instrucao": "Avise o cliente que um atendente vai continuar a conversa por aqui. "
                                         "Se a loja estiver fechada agora, diga que a resposta vem no próximo horário de funcionamento."}
