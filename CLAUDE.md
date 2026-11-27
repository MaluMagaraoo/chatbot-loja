# Chatbot de atendimento para lojas

Chatbot de WhatsApp que responde dúvidas de clientes, anota pedidos, gera link de pagamento e agenda horários. Quando não sabe responder, passa a conversa para um atendente humano. O objetivo é oferecer o bot para várias lojas, então **nada no código pode depender de uma loja ou nicho específico**: tudo que é da loja fica em `lojas/<nome>/loja.json`.

O disparador de mensagens é **outro projeto**, não entra aqui.

## Como trabalhar

- Responder sempre em português brasileiro. Ritmo direto, sem explicar o básico.
- Pode fazer commits ao fim de cada etapa. **Push, PR e tag só com autorização.**
- Sem `Co-Authored-By` ou menção a IA em commits, PRs e documentação.
- Fazer só o que foi pedido; fora do escopo, avisar e esperar.
- Não inventar nome de API, biblioteca, preço ou regra de plataforma: verificar ou perguntar.
- YAGNI: o mais simples que funciona.

## Decisões

| Item | Decisão |
|---|---|
| Linguagem | Python 3.12, gerenciado com `uv` |
| IA | API do Claude, SDK `anthropic`. Modelo em `MODELO` no `.env` (padrão `claude-haiku-5-5`; comparar com `claude-sonnet-5-5`) |
| Base da loja | `lojas/<LOJA>/loja.json`, inteira no prompt com prompt caching |
| Dados | SQLite (pedidos, agendamentos, conversas) |
| Canal | WhatsApp Cloud API da Meta, direto (sem BSP). Desenvolvimento com o número de teste |
| Pagamento | A decidir na etapa 6 (provável Mercado Pago) |
| Hospedagem | A decidir na etapa 4 |
| Loja de exemplo | Pet shop fictício em Brasília (`lojas/exemplo`) |
| Prazo | Até meados de dezembro de 2026 |

Pendentes: como o humano assume a conversa (etapa 5; verificar se o app WhatsApp Business e a Cloud API podem usar o mesmo número); se o bot precisa consultar estoque e preço ao vivo (por enquanto ficam fixos no JSON).

## Plano da fase 1

1. Base de conhecimento de exemplo ✅
2. Bot no terminal com regras de comportamento
3. Ações: anotar pedido, agendar horário, link de pagamento (simulado)
4. Webhook do WhatsApp (número de teste)
5. Transferência para humano e registro das conversas
6. Link de pagamento real

## Regras do bot (não negociáveis)

- Responde só sobre a loja.
- Nunca inventa preço, prazo, estoque ou política. Se não está no `loja.json`, diz que não sabe e oferece um atendente.
- Passa para humano quando o cliente pedir.

## Cuidados

- **WhatsApp:** só a API oficial. Bibliotecas que automatizam o WhatsApp Web (whatsapp-web.js, Baileys) violam os termos e podem fazer o número ser banido.
- **LGPD:** telefone, nome e conversas são dados pessoais; guardar só o necessário.
- **Segredos:** em `.env` (no `.gitignore`); `.env.example` vai para o git.
- **Custos:** limite de gasto configurado no Console da Anthropic.

## Comandos

```bash
uv sync                 # instala dependências
uv run python -m bot    # conversa com o bot no terminal (etapa 2)
```
