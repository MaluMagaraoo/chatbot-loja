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
| IA | Escolhida por `IA` no `.env`. Testes: **Gemini** camada gratuita (SDK `google-genai`, `gemini-3.5-flash-lite`). Produção, se o cliente investir: **Claude** (SDK `anthropic`, `claude-haiku-5-5`). Código das duas em `bot/atendente.py` |
| Base da loja | `lojas/<LOJA>/loja.json`, inteira no prompt (com prompt caching no Claude) |
| Dados | SQLite (pedidos, agendamentos, conversas) |
| Canal | WhatsApp Cloud API da Meta, direto (sem BSP). Desenvolvimento com o número de teste |
| Pagamento | A decidir na etapa 6 (provável Mercado Pago) |
| Hospedagem | A decidir na etapa 4 |
| Loja de exemplo | Pet shop fictício em Brasília (`lojas/exemplo`) |
| Prazo | Até meados de dezembro de 2026 |

Atendimento humano: pelo painel web, porque usar o app WhatsApp Business e a Cloud API no mesmo número ("coexistence") exige ser Tech Provider/Solution Partner. Pendentes: se o bot precisa consultar estoque e preço ao vivo (por enquanto ficam fixos no JSON).

## Plano da fase 1

1. Base de conhecimento de exemplo ✅
2. Bot no terminal com regras de comportamento ✅
3. Ações: anotar pedido, agendar horário, link de pagamento (simulado) ✅ — `bot/acoes.py`; contas e validações no código, nunca na IA; bot pede "Posso confirmar?" antes de gravar
4. Webhook do WhatsApp (número de teste) — código pronto (`bot/whatsapp.py`); falta conectar ao app da Meta
5. Transferência para humano e registro das conversas ✅ — ação `chamar_atendente` + painel web com senha (`bot/painel.py`); bot fica em silêncio no modo humano e retoma com o histórico salvo
6. Link de pagamento real (provável Asaas sandbox para a demo)
7. Demo na nuvem ✅: chat web (`bot/chat_web.py`, `/chat`) no Render, https://chatbot-loja-pv8n.onrender.com (plano grátis, região Virginia; dorme após 15 min sem uso e apaga o SQLite). Deploy automático a cada push na `main`. Variáveis no Render: GEMINI_API_KEY, CHAT_CODIGO, PAINEL_SENHA

## Regras do bot (não negociáveis)

- Responde só sobre a loja.
- Nunca inventa preço, prazo, estoque ou política. Se não está no `loja.json`, diz que não sabe e oferece um atendente.
- Passa para humano quando o cliente pedir.
- Totais, frete, estoque e horários livres vêm sempre das ações (código), não da IA.

## Cuidados

- **WhatsApp:** só a API oficial. Bibliotecas que automatizam o WhatsApp Web (whatsapp-web.js, Baileys) violam os termos e podem fazer o número ser banido.
- **LGPD:** telefone, nome e conversas são dados pessoais; guardar só o necessário.
- **Segredos:** em `.env` (no `.gitignore`); `.env.example` vai para o git.
- **Gemini grátis:** pelos termos (mar/2026), o Google usa o conteúdo da camada gratuita para melhorar produtos, com possível revisão humana. Limite medido em 27/11/2026: 15 requisições/minuto no `gemini-3.5-flash-lite`. Serve para testes com a loja fictícia; com clientes reais, usar camada paga do Gemini ou o Claude.
- **WhatsApp bloqueado (27/11/2026):** conta comercial de teste travada (erro 131031; health_status: perfil incompleto, verificação de empresa, forma de pagamento). Desbloqueio só por "Solicitar análise" no Business Support Home. Verificação exige empresa real (a do cliente).
- **WhatsApp custos (doc Meta, out/2026):** mensagens do cliente não são cobradas; respostas dentro da janela de 24h são livres de template e cada número tem 1.000 mensagens de serviço grátis/mês. Fora da janela de 24h só com template aprovado.
- **Custos:** com o Claude, limite de gasto configurado no Console da Anthropic.

## Comandos

```bash
uv sync                 # instala dependências
uv run python -m bot    # conversa com o bot no terminal (--debug mostra tokens)
uv run uvicorn bot.servidor:app --port 8000   # chat web (/chat) + webhook (/webhook) + painel (/painel)
uv export --no-hashes --no-dev --no-emit-project -o requirements.txt   # atualizar após mudar dependências (usado no deploy)
"C:\Program Files (x86)\cloudflared\cloudflared.exe" tunnel --url http://localhost:8000   # túnel HTTPS temporário para a Meta
```
