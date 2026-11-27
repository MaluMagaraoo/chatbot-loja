"""Link de pagamento. SIMULADO até a etapa 6, quando entra o provedor real."""


def gerar_link_pagamento(pedido_id: int, total: float) -> str:
    return f"https://pagamento.exemplo.invalid/pedido/{pedido_id}?valor={total:.2f}"
