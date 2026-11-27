# Briefing do projeto: chatbot de atendimento para loja

> Este arquivo é o ponto de partida de um projeto pessoal novo. Leia tudo antes de propor qualquer coisa.
> Ele pode virar o `CLAUDE.md` do repositório depois que as decisões em aberto forem tomadas.

## 1. Quem é a usuária e como trabalhar com ela

- Desenvolvedora em formação (estagiária). **Explique do básico**: comece pelo problema de negócio com um exemplo concreto, defina os termos novos antes de usar e só depois entre no técnico.
- **Sempre responda em português brasileiro.** Código e termos técnicos consagrados em inglês podem ficar em inglês.
- **Nunca faça commit, push, PR ou tag sozinho.** Prepare o comando e deixe ela rodar.
- **Não coloque menção ao Claude** (Co-Authored-By, "gerado por IA" etc.) em commits, PRs ou documentação.
- **Faça só o que foi pedido.** Nada de refatoração, abstração ou feature "de brinde". Se aparecer algo fora do escopo, avise e espere a decisão.
- **Não invente.** Não suponha nome de API, biblioteca, preço ou regra de plataforma sem verificar. Na dúvida, pergunte.
- **YAGNI**: comece pelo mais simples que funciona. Nada de microsserviços, filas ou camadas "para o futuro".

## 2. A ideia

Um sistema para uma loja com duas partes:

1. **Chatbot de atendimento (prioridade).** Responde sozinho a maioria das dúvidas dos clientes: horário de funcionamento, endereço, formas de pagamento, prazo e valor de entrega, trocas e devoluções, disponibilidade e preço de produtos etc. Quando não souber responder ou o cliente pedir, **passa a conversa para um humano**.
2. **Disparador de mensagens (talvez, depois).** Envia mensagens em lote para clientes: promoções, avisos, lembretes. Fica para uma segunda fase; não construir antes do chatbot estar funcionando.

## 3. Decisões em aberto (pergunte à usuária ANTES de codar)

A usuária vai responder estas perguntas logo no início da conversa. Se alguma ficar sem resposta ou com "não sei ainda", siga em frente com as outras e volte a ela só quando for necessária.

As perguntas de 1 a 13 são as essenciais para fechar a fase 1. As outras podem esperar.

### A loja
1. Que tipo de loja é? (roupa, cosméticos, açaí, material de construção…)
2. Ela é física, online ou as duas? Em qual cidade ou região atende?
3. É de alguém que você conhece ou é uma loja fictícia para estudo/portfólio?
4. Mais ou menos quantas mensagens de clientes ela recebe por dia hoje?

### O atendimento hoje
5. Por onde os clientes falam com a loja hoje? (WhatsApp, Instagram, site, telefone)
6. Quais são as 5 a 10 perguntas que mais aparecem? (ex.: "tem tamanho M?", "entrega no meu bairro?", "aceita Pix?")
7. Já existe algo escrito que sirva de base? (lista de perguntas frequentes, catálogo, planilha de preços, site, perfil do Instagram)

### O chatbot
8. Em qual canal o bot deve funcionar primeiro? Se for WhatsApp, a loja já usa o **WhatsApp Business** (app) ou um número comum?
9. O bot precisa consultar informação que muda toda hora, como estoque, preço atualizado ou status de pedido? Se precisa, onde essa informação fica hoje? (planilha, sistema da loja, Nuvemshop, Shopify…)
10. O bot pode **fazer** coisas ou só responder? (ex.: anotar pedido, agendar horário, gerar link de pagamento)
11. Quando o bot não souber responder, quem assume a conversa e como? (a dona pelo próprio celular, um painel no computador)
12. Que jeito de falar a loja tem? (formal, descontraído, com emoji) Tem nome para o bot?
13. Precisa funcionar fora do horário comercial?

### O disparador (fase 2)
14. Que tipo de mensagem a loja quer disparar? (promoção, chegou produto novo, lembrete de pagamento, aniversário)
15. A loja já tem uma lista de contatos de clientes? Esses clientes aceitaram receber mensagens?
16. Com que frequência os disparos aconteceriam e para quantas pessoas, mais ou menos?

### Técnico e orçamento
17. Quanto dá para gastar por mês, somando IA, servidor e WhatsApp oficial? (ex.: zero, até R$ 50, até R$ 200)
18. Você prefere alguma linguagem? (Python, JavaScript/TypeScript, Java) Ou quer a que for mais fácil para aprender?
19. Onde pensa em hospedar? (se não souber, sugira opções simples e baratas)
20. Já tem conta na Anthropic (API do Claude), na Meta for Developers ou em algum provedor de WhatsApp?

### Objetivo
21. Qual é o objetivo principal: colocar a loja para usar de verdade, aprender ou montar portfólio? (isso muda o nível de cuidado com custos, segurança e LGPD)
22. Tem prazo ou alguma data em mente?

## 4. Sugestão de caminho (ajustar depois das respostas)

Fases pequenas, cada uma testável sozinha:

1. **Base de conhecimento:** um arquivo simples (Markdown ou JSON) com as informações da loja e as perguntas frequentes.
2. **Chatbot no terminal:** um script que recebe a pergunta, manda para o modelo de IA junto com a base de conhecimento e devolve a resposta. Sem canal nenhum ainda; só para validar a qualidade das respostas.
3. **Regras de comportamento:** responder só sobre a loja, não inventar preço ou prazo que não está na base, admitir quando não sabe e oferecer atendimento humano.
4. **Conectar ao canal escolhido** (WhatsApp, site etc.) por webhook.
5. **Transferência para humano** e registro das conversas.
6. **(Fase 2) Disparador de mensagens**, só com clientes que autorizaram receber.

Sobre a IA: a sugestão é usar a **API do Claude (Anthropic)**. Para um bot de FAQ, um modelo mais barato e rápido (família Haiku) costuma bastar; dá para comparar com o Sonnet se a qualidade não ficar boa. Confira na documentação oficial os IDs de modelo e preços atuais em vez de confiar na memória. Enquanto a base de conhecimento for pequena, ela cabe inteira no prompt (com *prompt caching* para baratear). Só pense em busca vetorial/RAG se a base ficar grande demais.

## 5. Cuidados importantes (explicar para ela, não só aplicar)

- **WhatsApp:** o caminho oficial é a **WhatsApp Business Platform (Cloud API da Meta)**, direto ou por um provedor (BSP como Twilio, Zenvia, Gupshup, 360dialog etc.). Bibliotecas não oficiais que automatizam o WhatsApp Web (whatsapp-web.js, Baileys e similares) **violam os termos do WhatsApp e podem fazer o número ser banido**. Se ela quiser usar uma dessas para estudo, deixe esse risco claro.
- **Disparo em massa:** no WhatsApp oficial, mensagens que a loja inicia precisam de **template aprovado pela Meta**, têm custo por conversa e exigem que o cliente tenha aceitado receber (opt-in). Spam derruba o número.
- **LGPD:** telefone, nome e histórico de conversa são dados pessoais. Guardar só o necessário, ter base legal/consentimento para marketing, oferecer jeito de sair da lista (opt-out).
- **Segredos:** chaves de API e tokens ficam em `.env` (fora do git, com `.env.example` versionado). Nunca no código.
- **Custos:** colocar limite de uso/alerta na conta da API de IA desde o começo.
- **Alucinação do bot:** o bot nunca deve inventar preço, prazo, estoque ou política. Se não estiver na base, ele diz que não sabe e chama um humano.

## 6. Primeiro passo nesta sessão

1. Leia este arquivo.
2. Receba as respostas da usuária às perguntas da seção 3. Se ela ainda não tiver respondido, apresente a lista e peça as respostas. Se alguma resposta gerar dúvida nova, pergunte.
3. Com as respostas, proponha a stack e o plano da fase 1 de forma curta, explicando o porquê de cada escolha, e **espere a aprovação** antes de criar arquivos.
4. Depois de aprovado, transforme este briefing (já com as decisões) no `CLAUDE.md` do repositório.
