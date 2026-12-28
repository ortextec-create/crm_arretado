# AVALIACOES.md — Resposta de Avaliações do iFood com IA

> Spec para implementação via Claude Code. Escrito em 07/dez/2026. Segue os padrões obrigatórios de
> `CLAUDE.md` (cron em vez de Celery, `.get()` em configurações, nada business-specific hardcoded,
> `.exists()` antes de criar, auditoria via `auditoria.utils.registrar()`).
> Mockup: **não feito**. A seção Frontend descreve o layout. Se o Fobs pedir mockup antes, parar
> na Fase 3 e aguardar.
> Requisito de revenda: **nenhum valor da Arretado hardcoded**. Nome da loja vem de `pedido.empresa.nome` /
> `Empresa`; tom, prazos e limites ficam em `ConfiguracaoAvaliacoes`.

---

## Visão Geral

Novo app Django `avaliacoes/`. Busca as avaliações dos pedidos iFood pela **API oficial de Reviews**
(Merchant API, mesmo OAuth do polling), gera a resposta com IA e publica, sozinha ou com aprovação
humana, conforme o modo configurado por empresa.

**Diferença em relação ao `atendimento/`:** aqui não há extensão nem `gestor-bot`. Tudo passa pela API
oficial do iFood, então o código roda só no servidor, via cron.

```
cron */30  sincronizar_avaliacoes ──GET reviews──▶ AvaliacaoIFood (upsert)
                                                        │
cron */5   responder_avaliacoes ──────────────────────▶ │ elegível? (comentário, NOT_REPLIED, no prazo)
                │                                       ▼
                │                        ia_client ──▶ RespostaAvaliacao (sugerida | revisar)
                │                                       │
                │        modo permite envio sozinho? ───┤── sim ──▶ servico.enviar_resposta() ──POST answers──▶ iFood
                │                                       └── não ──▶ fila de aprovação no CRM
                │                                                     │ aprovar/editar
                │                                                     ▼
                │                                          servico.enviar_resposta()
                └── alerta de prazo (WhatsApp equipe) · expiração
```

### Regras da API de Reviews (documentação oficial do iFood, conferida em 07/dez/2026)

| Regra | Valor |
|---|---|
| Endpoint de resposta | `POST /merchants/{merchantId}/reviews/{reviewId}/answers` com `{"text": "..."}` |
| Elegível para resposta | tem **comentário**, **não está descartada**, está **dentro do período de triagem (7 dias após a criação)** |
| Tamanho da resposta | **mínimo 10, máximo 300 caracteres** (fora disso → 400) |
| Quantas respostas | só responde status `NOT_REPLIED` (senão → 409). Depois de respondida, é possível editar por até 10 min (**fora do escopo**) |
| Sem comentário | **não aceita resposta** |
| Rate limit | 2000 req/min por endpoint de reviews (folgado para o nosso volume) |

Prazo adotado: **5 dias** (`prazo_resposta_dias`), com 2 dias de margem sobre os 7 do iFood.

### Decisões registradas

| Decisão | Valor |
|---|---|
| Onde mora o código | app novo `avaliacoes/` (não altera models de `ifood/` nem de `atendimento/`) |
| Modo inicial | `desligado` em todas as empresas. Ordem operacional: `sugestao` por 1 semana → `auto_positivas` |
| Modos | `desligado` / `sugestao` / `auto_positivas` / `automatico` |
| Auto em `auto_positivas` | nota ≥ `nota_minima_auto` (default 4) **e** IA disse `responder` |
| Nota baixa em `automatico` | nota ≤ 2 **nunca** sai sozinha, em nenhum modo (trava de código, não de prompt) |
| Avaliações sem comentário | são **gravadas** (`situacao='sem_comentario'`), nunca respondidas. Painel de satisfação fica fora do escopo |
| Cliente de IA | `avaliacoes/ia_client.py` próprio, `requests` puro, **mesmo padrão** de `estoque/claude_client.py`, sem importar nada dele (regra atual do `CLAUDE.md`). Unificação dos clientes de IA fica fora do escopo |
| Contexto da loja | lido de `atendimento.ConfiguracaoAtendimento.get(empresa).ia_contexto_loja` (uma fonte só, só leitura). Tom de voz é próprio (`instrucoes_tom`), porque resposta pública difere do chat |
| Caminho de envio | **único**: `avaliacoes/servico.py::enviar_resposta()`, chamado pelo cron e pela aprovação |
| Alerta de prazo | WhatsApp para `atendimento.TelefoneAlertaAtendimento` (equipe iFood), uma vez por avaliação |

---

## Fase 0 — Pré-requisitos e leitura real (sem código de produto)

### 0.1 Manual (Fobs)

1. No **Portal do Desenvolvedor iFood**, ativar o módulo **Avaliações/Review** no app usado pelo CRM.
   Confirmar se exige homologação própria. Sem o módulo, a API devolve 403.
2. `ANTHROPIC_API_KEY` no `.env` da VPS (pendência antiga do `CLAUDE.md`).

### 0.2 Leitura real em produção (Claude Code, só leitura)

Script descartável (`manage.py shell`, **não** commitar) usando o `IFoodClient` existente para cada
`ConfiguracaoIFood`:

- `GET {IFOOD_BASE}/review/v2.0/merchants/{merchant_id}/reviews` com os parâmetros que a doc indicar
  (página, tamanho, intervalo de datas, ordenação);
- `GET .../reviews/{reviewId}` de 2 ou 3 avaliações, uma com comentário e outra sem.

Registrar **neste arquivo**, numa seção "Payload real (Fase 0)":

- nomes exatos dos campos (id, nota, comentário, data, status `NOT_REPLIED`/…, `discarded`,
  `published`, `moderated`, resposta, questionário);
- se o payload traz **o id do pedido** (`orderId` ou similar) e **o nome do cliente**;
- parâmetros de listagem aceitos e o formato da paginação;
- versão do path (`v1.0` × `v2.0`) para listagem, detalhe e resposta.

**A Fase 1 não começa sem essa seção.** Os campos de `AvaliacaoIFood` abaixo usam nomes do CRM, e o
mapeamento a partir do payload sai daqui.

### 0.3 Choices novas

- `auditoria.LogAuditoria.ACAO_CHOICES` (+ rótulos em `auditoriaResumo.js`):
  `config_avaliacoes_alterada`, `avaliacao_resposta_aprovada`, `avaliacao_resposta_manual`,
  `avaliacao_descartada`.
- `notificacoes.HistoricoMensagem.TIPO_CHOICES`: `('alerta_avaliacao', 'Alerta de Avaliação iFood (equipe)')`
  (16 caracteres, cabe em `max_length=20`).

---

## Payload real (Fase 0)

**Completo (09/dez/2026), lido da loja de teste. A Fase 1 está liberada.**

- Lojas reais (Arretado Doces, Mangaio): `403 Forbidden` em reviews (módulo não habilitado no app de produção).
  Pendente: habilitar no Portal do Desenvolvedor e repetir a leitura para confirmar que o payload é igual.
- Loja de teste (sandbox), credenciais `IFOOD_CLIENT_ID_TEST` / `IFOOD_CLIENT_SECRET_TEST` do `.env`.
  Merchant "Teste - ORTEX SOLUTIONS TECNOLOGIA LTDA" (`eacf8423-4b3e-4380-badc-11a681bbb7b0`). Não está no banco.
- Path: `GET /review/v2.0/merchants/{merchantId}/reviews` (a `v1.0` devolve `410 Gone`) e
  `GET /review/v2.0/merchants/{merchantId}/reviews/{reviewId}`.
- Listagem: `page`, `pageSize`, `addCount=true` (traz `total`/`pageCount`), `sort=DESC`, `sortBy=CREATED_AT`, `dateFrom`
  (máx. 90 dias atrás, senão `400`). Resposta: `{"page","size","reviews":[...],"total","pageCount"}`.
- **`replyStatus` NÃO filtra** (com `NOT_REPLIED` veio também uma `PUBLISHED`). Filtrar sempre no código, por `status`.
- `GET .../summary` devolve `404` quando a loja não tem avaliações.

### Campos de `reviews[]` (listagem)

`id`, `score` (float, ex.: `5.0`), `hasScoreChanged`, `status` (`NOT_REPLIED` | `PUBLISHED` | outros a descobrir),
`comment` (**só existe quando há comentário**), `replies` (lista; vazia sem resposta), `createdAt` (UTC, microssegundos),
`order.{id, shortId, createdAt}`, `merchant.{id, name}`, `surveyId`, `version` (`"v2"`), `visibility` (`"PUBLIC"`).

### Campos que só vêm no **detalhe**

- `customerName` (nome do cliente; usar só o primeiro nome).
- `questions[]`: `{id, type, title, answers:[{id, title}]}`. Tipos vistos: `TEXT` (o comentário), `CHOICE_MULTIPLE`
  (ex.: "Bem temperada", `title` vazio) e `RATING` ("O que você achou do pedido?").

### Consequências para o desenho

| Item da spec original | Realidade |
|---|---|
| `descartada` / `publicada` / `moderada` | **não existem.** Há `status` e `visibility`. `AvaliacaoIFood` guarda `status_ifood` e `visibilidade`; "descartada" passa a ser só do CRM (`situacao='ignorada'`) |
| `cliente_nome` na listagem | só no detalhe. A sincronização chama o detalhe de cada avaliação **nova** |
| `questionario` | só no detalhe, guardado como veio |
| `pedido` | `order.id` = `PedidoIFood.ifood_order_id`; `order.shortId` = `display_id` |
| `status` ≠ `NOT_REPLIED` | tratado como "já respondida/fechada" (`respondida_fora`), exceto sem comentário, que fica `sem_comentario` |
| Sem comentário | a listagem não traz `comment`; ela chega como `PUBLISHED` |

### Respostas do suporte e testes (09/dez/2026)

- **Habilitação:** o módulo precisa ser habilitado no app **pelo suporte do iFood** (não há opção no Portal).
- **Checklist de homologação** (informado pela IA do suporte, a confirmar com humano): listar avaliações, obter detalhes,
  responder uma avaliação nova e **incluir a documentação da Política de Avaliações**. Pode ser feita na loja de teste;
  recomendam testar também em loja real.
- **Status do ciclo de vida:** `CREATED` (em processamento) · `NOT_REPLIED` (aguardando resposta) · `REPLIED` (respondida) ·
  `PUBLISHED` · `INVALID` (violou diretrizes) · `DISCARDED` (removida). A sincronização: `CREATED` não grava ainda;
  `INVALID`/`DISCARDED` → `ignorada`; qualquer status ≠ `NOT_REPLIED` ou `replies` preenchido → `respondida_fora`.
- **`POST .../answers` validado:** `200 {"createdAt","reviewId","text"}`. Logo após responder, o `status` seguiu `NOT_REPLIED`
  com `replies` preenchido (`from: MERCHANT`); alguns minutos depois virou **`PUBLISHED`**. Ciclo observado:
  `NOT_REPLIED` → resposta → `PUBLISHED`. Avaliação sem comentário já nasce `PUBLISHED` e sem `replies`.
- **`replyStatus` não filtra** com nenhum valor (`NOT_REPLIED`, `REPLIED`, `PUBLISHED`…), nem `status`/`statuses`/`reviewStatus`.
  O suporte disse que deveria filtrar; na prática não. Filtrar sempre no código.
- **Pendente:** documento da **Política de Avaliações** (como a loja trata e responde avaliações: revisão humana, nunca
  prometer compensação, nunca pedir contato externo, escalonamento de casos graves). Precisa existir antes de pedir homologação.

**Chave de IA:** a variável no `.env` é `API_IA` (`settings.API_IA`), validada contra a API em 07/dez/2026.
Onde esta spec diz `ANTHROPIC_API_KEY`, ler `API_IA`. O modelo padrão passa a ser `claude-haiku-5-5`.

### Homologação e Fase 2 (10/dez/2026)

- **App homologado no módulo Review** (e-mail do iFood recebido em 10/dez). Próximo passo indicado por eles: pedir
  acesso ao parceiro. Até lá, Arretado Doces e Mangaio seguem `403` (conferido em 10/dez).
- Conferir no Portal qual app recebeu o Review: o de produção (`ConfiguracaoIFood.client_id`) é diferente do de teste.
- **Fase 2 implementada.** Diferenças em relação ao texto abaixo: `max_tokens` 2000 (o raciocínio do modelo conta no
  teto) com `output_config.format` (JSON estruturado); envio automático só do que foi gerado na própria execução
  (trocar de modo não publica a fila antiga); texto de IA que cita compensação ou contato externo vai para `revisar`;
  o alerta de prazo só é marcado como enviado se algum WhatsApp saiu. A sugestão é gravada sem a assinatura.
- **Fases 3 e 4 implementadas** (sem deploy). Diferenças: a fila e o "gerar outra" incluem `aguardando_ia` (com o modo
  desligado a equipe ainda responde e pede sugestão); o número do pedido não é link (`IFood.jsx` não consome
  `openPedidoId`); o Histórico segue em cards, com o detalhe num modal; não-admin só consulta as próprias empresas.
  Falta o teste manual com avaliação real.

### Automação em produção (28/dez/2026)

- Sincronização manual testada em prod (inclusive sugestões de IA). Crons instalados: `sincronizar_avaliacoes` */30
  e `responder_avaliacoes` */5, log em `/var/log/arretado/avaliacoes.log`. Arretado Doces com
  `sincronizacao_ativa=True` e `modo='sugestao'` (nada é enviado sem aprovação). Mudar para `auto` é decisão do usuário.

### Acesso à loja real (11/dez/2026)

- **Arretado Doces liberada** (leitura OK); Mangaio ainda `403`.
- Payload real igual ao da loja de teste. Em 90 dias: 1.343 avaliações, 224 com comentário, todas ligadas a um
  `PedidoIFood`. Status vistos: `PUBLISHED`, `NOT_REPLIED`, `REPLIED`, `DISCARDED`.
- Há comentários `PUBLISHED` sem resposta (60): não são respondíveis, ficam `respondida_fora` pela regra atual.

---

## Models (`avaliacoes/models.py`)

### ConfiguracaoAvaliacoes (1 por empresa)

Sempre `ConfiguracaoAvaliacoes.get(empresa)` (argumento obrigatório, cria com defaults; mesmo contrato
de `ConfiguracaoAtendimento.get(empresa)`).

| Campo | Tipo | Default | Descrição |
|---|---|---|---|
| `empresa` | OneToOne `Empresa` (PROTECT) | — | |
| `sincronizacao_ativa` | Boolean | `False` | Liga a busca de avaliações. Independente da IA |
| `modo` | Char choices `desligado`/`sugestao`/`auto_positivas`/`automatico` | `desligado` | Ver Decisões |
| `nota_minima_auto` | Decimal(2,1) | `4.0` | Usado em `auto_positivas`. Validação: 3.0 a 5.0 |
| `prazo_resposta_dias` | PositiveSmallInteger | `5` | Validação: 1 a 6 (o iFood fecha em 7) |
| `alerta_horas_antes` | PositiveSmallInteger | `24` | Alerta da equipe quando falta isso para o prazo e a avaliação está na fila |
| `ia_modelo` | Char | `'claude-haiku-5-5'` | |
| `ia_timeout_segundos` | PositiveSmallInteger | `30` | |
| `instrucoes_tom` | Text | `''` | Tom de voz das respostas públicas |
| `assinatura` | Char(60) blank | `''` | Opcional, ex.: "Equipe {loja}". Entra no limite de 300 |
| `ultima_sincronizacao_em` | DateTime null | — | |
| `ultimo_erro_sincronizacao` | Text blank | `''` | Ex.: 403 "módulo não habilitado". Mostrado na tela |
| `atualizado_em` | DateTime auto_now | — | |

`PATCH` exige login e audita `config_avaliacoes_alterada` com o antes/depois.

### AvaliacaoIFood

Espelho da avaliação no iFood + estado do fluxo. Sem DELETE.

| Campo | Tipo | Descrição |
|---|---|---|
| `empresa` | FK `Empresa` (PROTECT) | |
| `configuracao_ifood` | FK `ifood.ConfiguracaoIFood` (PROTECT) | Merchant de onde veio |
| `review_id` | Char(100) **unique** | Id do iFood |
| `pedido` | FK `ifood.PedidoIFood` (SET_NULL) null | Pelo id do pedido do payload, se a Fase 0 confirmar que vem |
| `nota` | Decimal(2,1) | 1.0 a 5.0 |
| `comentario` | Text blank | |
| `cliente_nome` | Char(200) blank | Do payload ou de `pedido.cliente_nome` |
| `criada_em_ifood` | DateTime | |
| `status_ifood` | Char(40) | Valor bruto (ex.: `NOT_REPLIED`) |
| `visibilidade` | Char(20) blank | `visibility` do payload (descartada/publicada/moderada não existem, ver Payload real) |
| `resposta_ifood` | Text blank | Resposta que já consta no iFood (nossa ou feita pelo Portal) |
| `questionario` | JSON default list | Perguntas e respostas do questionário, como vieram |
| `payload` | JSON | Último payload bruto (diagnóstico) |
| `situacao` | Char (ver máquina abaixo), db_index | Estado do fluxo no CRM |
| `prazo_resposta_em` | DateTime | `criada_em_ifood + prazo_resposta_dias`, gravado na criação |
| `tentativas_ia` | PositiveSmallInteger | `0` |
| `alerta_prazo_enviado_em` | DateTime null | Dedup do alerta |
| `sincronizada_em` | DateTime | Última vez que veio na listagem |
| `criado_em` / `atualizado_em` | DateTime | |

Índices: `(empresa, situacao)`, `(situacao, prazo_resposta_em)`.

**Máquina de `situacao`:**

```
                    ┌─▶ sem_comentario            (terminal; nunca chama IA)
sync cria ──────────┼─▶ ignorada                  (descartada pelo iFood ao chegar; terminal)
                    └─▶ aguardando_ia ──ia ok──▶ sugerida ──aprovar──▶ respondida
                              │                    │  ▲ regerar
                              │ ia falhou 2×       │  │
                              │ ou IA "revisar"    ▼  │
                              └──────────────▶ revisar ──aprovar/manual──▶ respondida
                                                   │
       sugerida/revisar/aguardando_ia ─descartar─▶ ignorada
       qualquer não terminal com prazo vencido ──▶ expirada
       envio 409 / sync mostra resposta no iFood ─▶ respondida_fora   (alguém respondeu pelo Portal)
       envio 400/403/404/5xx ─────────────────────▶ falha  (volta para revisar na próxima ação humana)
```

Terminais: `sem_comentario`, `respondida`, `respondida_fora`, `ignorada`, `expirada`.

### RespostaAvaliacao

Cada texto gerado ou escrito. Log imutável, sem DELETE e sem PATCH. Editar é criar uma nova.

| Campo | Tipo | Descrição |
|---|---|---|
| `avaliacao` | FK `AvaliacaoIFood` (PROTECT), `related_name='respostas'` | |
| `origem` | Char `ia`/`humano` | |
| `texto` | Text | Já validado (10–300) quando `status` ≠ `descartada` |
| `acao_ia` | Char `responder`/`revisar` blank | Só em `ia` |
| `motivo_ia` | Text blank | |
| `modelo` | Char blank | Snapshot do modelo usado |
| `status` | Char `sugerida`/`enviada`/`falha`/`descartada` | |
| `autor` | FK `Usuario` SET_NULL null | Quem aprovou ou escreveu |
| `autor_nome` | Char blank | Snapshot (padrão da auditoria) |
| `envio_automatico` | Boolean | `True` se saiu sem humano |
| `erro` | Text blank | HTTP do iFood em `falha` |
| `enviado_em` | DateTime null | |
| `criado_em` | DateTime auto_now_add | |

`UniqueConstraint(avaliacao)` condicional a `status='enviada'`: **uma resposta enviada por avaliação**.
Sempre conferir `.exists()` antes de enviar, sem depender só da constraint.

---

## Integração iFood (`ifood/ifood_client.py`)

Acrescentar ao `IFoodClient` existente (mesmo `_request()`, mesmo retry de 401). Paths conforme a Fase 0:

```python
def listar_avaliacoes(self, **params) -> dict          # GET  .../review/v2.0/merchants/{merchant_id}/reviews
def obter_avaliacao(self, review_id: str) -> dict       # GET  .../reviews/{review_id}
def responder_avaliacao(self, review_id: str, texto: str) -> dict   # POST .../reviews/{review_id}/answers {"text": texto}
```

`merchant_id` vem de `self.config.merchant_id`. Erros sobem como `IFoodAPIError` com `status_code`,
que o chamador trata (ver `servico.py`). **Nenhuma mudança em polling, pedidos ou models de `ifood/`.**

---

## Sincronização (`avaliacoes/sincronizacao.py` + command)

### `sincronizar_avaliacoes` (cron a cada 30 min)

```
*/30 * * * * cd /var/www/crm_arretado && venv/bin/python manage.py sincronizar_avaliacoes >> /var/log/arretado/avaliacoes.log 2>&1
```

Para cada `ConfiguracaoIFood` cuja empresa tem `sincronizacao_ativa=True`:

1. Lista as avaliações criadas nos **últimos 8 dias** (`dateFrom`), `addCount=true`, paginando até `pageCount`.
   Não usar `replyStatus` (não filtra); decidir sempre pelo `status` do payload.
2. Para cada uma, faz upsert por `review_id`, dentro de `transaction.atomic()`:
   - **nova:** chama o **detalhe** (traz `customerName` e `questions`) e cria com `situacao` inicial:
     sem `comment` → `sem_comentario`; `status` ≠ `NOT_REPLIED` ou `replies` não vazio → `respondida_fora`;
     caso contrário → `aguardando_ia`. Falha no detalhe grava com o que a listagem trouxe (nome/questionário vazios).
     `prazo_resposta_em = criada_em_ifood + prazo_resposta_dias`. Liga o `pedido` por `order.id` = `ifood_order_id`.
   - **existente:** atualiza os campos espelho (`status_ifood`, `visibilidade`, `resposta_ifood`, `payload`,
     `sincronizada_em`), sem chamar o detalhe. Se está em situação **não terminal** e o iFood agora mostra
     resposta ou `status` ≠ `NOT_REPLIED`, vira `respondida_fora`.
3. Grava `ultima_sincronizacao_em` ou `ultimo_erro_sincronizacao` (limpa no sucesso).

Erro numa empresa ou merchant **não interrompe** os outros. Saída: contagem por situação, para o log.
Opções: `--empresa <id>`, `--dias <n>`, `--dry-run` (só imprime).

---

## IA (`avaliacoes/ia_client.py` + `avaliacoes/prompt.py`)

`ia_client.py`: HTTP puro via `requests` à API de Messages da Anthropic, **cópia do padrão** de
`estoque/claude_client.py` (`ANTHROPIC_API_KEY` só de `settings`, erro próprio `IAAvaliacaoError`,
timeout de `cfg.ia_timeout_segundos`, `max_tokens` 400). Não importa `estoque`.

`prompt.py::montar_prompt(avaliacao, cfg)`: função pura e testável. O contexto vai inteiro no prompt,
sem tool use:

- nome da loja (`avaliacao.empresa.nome`);
- **primeiro nome** do cliente (nunca o nome completo);
- nota, comentário e questionário (pergunta → resposta);
- se houver `pedido`: tipo (entrega/retirada), itens (`2x Bolo de pote…`), data, e se houve mensagem de
  atraso enviada no chat (`atendimento.MensagemChat` com gatilho `atraso_*` desse pedido; só leitura);
- `ConfiguracaoAtendimento.get(empresa).ia_contexto_loja` e `cfg.instrucoes_tom`;
- `cfg.assinatura` renderizada (`{loja}`), com o espaço que ela ocupa descontado do limite.

**Resposta exigida em JSON puro:** `{"acao": "responder" | "revisar", "texto": "...", "motivo": "..."}`.

**Regras fixas no prompt** (são regras de segurança, não valores de negócio, então ficam no código):

- resposta pública, curta, em português, **entre 10 e (300 − tamanho da assinatura) caracteres**;
- agradecer sempre; em crítica, reconhecer sem discutir, sem ironia e sem expor o cliente;
- **nunca** prometer reembolso, cupom, desconto, brinde ou compensação;
- **nunca** culpar entregador, iFood ou o cliente publicamente;
- **nunca** pedir contato fora da plataforma (telefone, WhatsApp, Instagram, e-mail, link);
- **nunca** afirmar fato que não esteja no contexto (ingredientes, horários, políticas);
- `revisar` obrigatório quando: problema de saúde/intoxicação, corpo estranho, alergia, ameaça
  jurídica/Procon, acusação grave (furto, má-fé), ofensa ao cliente ou à equipe, comentário que
  não dá para entender, ou qualquer dúvida.

### Validação pós-IA (`avaliacoes/validacao.py`, função pura)

Aplicada a **todo** texto antes de gravar como `sugerida` e antes de qualquer envio, venha da IA ou de humano:

- `strip()` + espaços colapsados; tamanho final (com assinatura) entre 10 e 300;
- rejeita URL, e-mail, telefone (regex de 8+ dígitos) e `{`/`}` sobrando;
- falhou na IA → nova chamada (máx. 2 por avaliação, `tentativas_ia`); falhou de novo → `revisar`
  sem texto sugerido. Falhou no humano → 400 com a mensagem do motivo.

---

## Motor (`avaliacoes/servico.py` + command)

### `responder_avaliacoes` (cron a cada 5 min)

```
*/5 * * * * cd /var/www/crm_arretado && venv/bin/python manage.py responder_avaliacoes >> /var/log/arretado/avaliacoes.log 2>&1
```

Em ordem, para empresas com `modo != 'desligado'`:

1. **Expira:** não terminais com `prazo_resposta_em < agora` → `expirada`.
2. **Gera:** `aguardando_ia` (mais antigas primeiro, no máx. 30 por execução) → chama a IA → cria
   `RespostaAvaliacao(origem='ia', status='sugerida')` e põe a avaliação em `sugerida` ou `revisar`.
   Sem chave, timeout ou JSON inválido: `tentativas_ia += 1`; na 2ª falha → `revisar`.
3. **Envia sozinho** quando `pode_enviar_sozinho()` é verdadeiro:
   ```python
   def pode_enviar_sozinho(avaliacao, resposta, cfg) -> bool:
       if resposta.acao_ia != 'responder' or avaliacao.nota <= 2:
           return False
       if cfg.modo == 'automatico':
           return True
       return cfg.modo == 'auto_positivas' and avaliacao.nota >= cfg.nota_minima_auto
   ```
4. **Alerta de prazo:** `sugerida`/`revisar`/`falha` com `prazo_resposta_em - agora <= alerta_horas_antes`
   e `alerta_prazo_enviado_em` nulo → **um** WhatsApp agrupado por empresa
   (`notificacoes.servico.notificar(..., tipo='alerta_avaliacao')`) para cada `TelefoneAlertaAtendimento`
   ativo: "N avaliação(ões) do iFood vencem em até X h sem resposta". Grava `alerta_prazo_enviado_em`.

Opções: `--empresa`, `--dry-run` (gera e imprime, **não** envia nem grava). Nunca lança exceção por
avaliação individual.

### `enviar_resposta(avaliacao, texto, *, origem, autor=None, resposta_ia=None) -> RespostaAvaliacao`

Ponto **único** de envio, usado pelo cron e pelos endpoints:

1. `transaction.atomic()` + `select_for_update()` na avaliação. Situação terminal, prazo vencido ou já
   existe `RespostaAvaliacao(status='enviada')` → não envia (erro próprio `EnvioNaoPermitido`).
2. Valida o texto (`validacao.py`), já com a assinatura.
3. Cria a `RespostaAvaliacao` (ou reaproveita a `sugerida` da IA, se o texto não mudou) e chama
   `IFoodClient.responder_avaliacao()`.
4. Sucesso → resposta `enviada`, avaliação `respondida`, `resposta_ifood = texto`.
   409 → avaliação `respondida_fora` (alguém respondeu pelo Portal). 400/403/404/5xx/rede → resposta
   `falha` com `erro`, avaliação `falha`. **Nunca reenvia sozinho**: o próximo envio é ação humana
   (aprovar de novo).

O HTTP ao iFood acontece **depois** de gravar o estado `enviando` e antes do commit final. Se o processo
morrer no meio, a próxima sincronização corrige o estado pelo que o iFood mostrar (`respondida_fora`
se a resposta estiver lá).

---

## Endpoints (`/api/v1/avaliacoes/`)

`TokenAuthentication` + `IsAuthenticated`, `?empresa=<id>` via `_resolver_empresa()` local do app,
`CsrfExemptMixin` como no resto do projeto.

```
GET/PATCH  configuracao/                     ← PATCH audita config_avaliacoes_alterada
GET        avaliacoes/                       ← filtros: situacao (múltipla), nota_min, nota_max, data_inicio, data_fim, com_comentario
                                                ordem padrão: fila (sugerida/revisar/falha) por prazo_resposta_em ASC, depois o resto por criada_em_ifood DESC
GET        avaliacoes/{id}/                  ← inclui respostas[] e o pedido resumido
POST       avaliacoes/{id}/aprovar/          ← {texto?} · sem texto usa a sugestão da IA · enviar_resposta() · audita avaliacao_resposta_aprovada
POST       avaliacoes/{id}/responder/        ← {texto} resposta 100% humana · enviar_resposta() · audita avaliacao_resposta_manual
POST       avaliacoes/{id}/regerar/          ← nova sugestão da IA (síncrona, máx. 3 por avaliação) · só sugerida/revisar/falha
POST       avaliacoes/{id}/descartar/        ← {motivo} → ignorada · audita avaliacao_descartada
POST       validar-texto/                    ← {texto, avaliacao_id} → {ok, tamanho, limite, erros[]} (contador da tela)
GET        resumo/                           ← {na_fila, vencendo_24h, respondidas_7d, auto_7d, nota_media_30d, ultima_sincronizacao_em, ultimo_erro_sincronizacao}
POST       sincronizar/                      ← IsAdminRole · roda a sincronização da empresa agora (síncrono, só a empresa)
```

Sem DELETE em nada. Erros de envio devolvem 409 (`EnvioNaoPermitido`), 400 (validação) ou 502
(iFood recusou), sempre com `detail` legível.

---

## Frontend

Nova página `Avaliacoes.jsx` (rota `/avaliacoes`), no grupo iFood da `Sidebar.jsx`, com rota em
`App.jsx` e slug `avaliacoes` em `MODULOS_OCULTAVEIS` (`Empresas.jsx`). Consome
`useAuth().empresaAtiva`. `services.js`: novo `avaliacoesApi`. Tabler Icons, tokens CSS do projeto,
modais com `open` e `--surface`.

**Topo:** cards de `resumo/` (na fila, vencendo em 24 h, respondidas em 7 dias, nota média em 30 dias)
e aviso vermelho quando houver `ultimo_erro_sincronizacao` (ex.: módulo de Avaliações não habilitado).

**Aba Fila** (padrão):
- um card por avaliação: estrelas, comentário, questionário recolhido, primeiro nome, `#pedido` com link
  para o detalhe em `IFood.jsx`, prazo ("vence em 2 d 4 h", em vermelho a menos de 24 h);
- etiqueta da IA: "Sugerida" ou "Revisar: <motivo>";
- textarea com a sugestão, **contador de caracteres ao vivo** (10–300, já contando a assinatura,
  validado por `validar-texto/` com debounce de 400 ms);
- botões **Aprovar e publicar** (confirmação na própria página, sem `window.confirm`), **Gerar outra**
  e **Não responder**.

**Aba Histórico:** tabela com filtros (situação, nota, período). Linha expande e mostra todas as
`RespostaAvaliacao` (IA/humano, quem aprovou, se foi automática, erro).

**Aba Configuração:** `sincronizacao_ativa`; `modo` com explicação de cada um e aviso forte ao escolher
`auto_positivas`/`automatico` ("respostas serão publicadas no iFood sem revisão"); `nota_minima_auto`,
`prazo_resposta_dias`, `alerta_horas_antes`, `instrucoes_tom`, `assinatura`, modelo. Link para o
contexto da loja na tela de Atendimento (fonte única).

---

## Fases de Implementação

| Fase | Conteúdo | Critério de pronto |
|---|---|---|
| 0 | Módulo habilitado no portal + chave na VPS (Fobs); leitura real do payload registrada neste arquivo; choices de auditoria e notificação | seção "Payload real (Fase 0)" preenchida; migrations de choices aplicam limpo |
| 1 | App `avaliacoes/`: models, migrations, admin, métodos novos no `IFoodClient`, `sincronizacao.py` + `sincronizar_avaliacoes` | testes com `requests` mockado: cria cada situação inicial certa; 2 sincronizações seguidas não duplicam; resposta feita pelo Portal → `respondida_fora`; descartada depois → `ignorada`; paginação até o fim; erro numa empresa não para as outras; 403 grava `ultimo_erro_sincronizacao` |
| 2 | `validacao.py`, `prompt.py`, `ia_client.py`, `servico.py` + `responder_avaliacoes` | testes: validação (9 e 301 caracteres, URL, telefone, e-mail, chaves, assinatura somada); prompt com e sem pedido, só primeiro nome; IA com JSON válido/inválido/timeout/sem chave (2 falhas → `revisar`); `pode_enviar_sozinho` em todos os modos, incluindo nota 2 em `automatico` → falso; envio 200/409/400; nunca 2 `enviada` na mesma avaliação (inclusive com 2 chamadas concorrentes); expiração; alerta de prazo sai uma vez e agrupado; `--dry-run` não envia nem grava |
| 3 | Endpoints + auditoria | testes: aprovar com e sem texto; texto inválido → 400; aprovar terminal → 409; regerar limitado a 3; descartar audita; empresa de outro usuário nunca aparece; sem DELETE (405) |
| 4 | Frontend completo | fluxos com `empresaAtiva` trocada; teste manual com avaliação real em modo `sugestao`; build só com aviso prévio ao Fobs |
| 5 | Fechamento: suíte inteira verde, `CLAUDE.md` (árvore, endpoints, crons, padrões, "O Que NÃO Fazer", tabela de status), `CHANGELOG.md` + tag (perguntar a versão) | |

Cada fase é deployável sozinha. Com `sincronizacao_ativa=False` e `modo='desligado'` (defaults), o deploy
não chama o iFood nem a IA.

---

## O Que NÃO Fazer

- **Não** publicar resposta fora de `servico.enviar_resposta()`.
- **Não** enviar texto sem passar por `validacao.py`, nem texto da IA sem conferir a `acao`.
- **Não** deixar nota ≤ 2 sair sozinha, em nenhum modo.
- **Não** reenviar automaticamente após `falha`. Reenvio é sempre aprovação humana.
- **Não** responder avaliação sem comentário, descartada, com status ≠ `NOT_REPLIED` ou com o prazo vencido.
- **Não** usar `prazo_resposta_dias` acima de 6.
- **Não** chamar a IA para `sem_comentario`, `ignorada` nem situações terminais.
- **Não** mandar o nome completo do cliente para a IA, só o primeiro nome.
- **Não** permitir que a IA prometa compensação, culpe terceiros ou peça contato fora do iFood
  (regras fixas no prompt **e** regex na validação).
- **Não** usar o SDK `anthropic` nem importar `estoque.claude_client`/`estoque.ConfiguracaoIA`.
- **Não** guardar `ANTHROPIC_API_KEY` em model/banco.
- **Não** colocar a sincronização ou a IA dentro do `ifood_polling` (worker crítico). Crons próprios.
- **Não** alterar models de `ifood/` nem de `atendimento/`. Só leitura de `ConfiguracaoAtendimento`
  e `MensagemChat`, e métodos novos no `IFoodClient`.
- **Não** ligar `sincronizacao_ativa` ou `modo` em migration, seed ou default.
- **Não** implementar DELETE em `AvaliacaoIFood`/`RespostaAvaliacao`, nem PATCH em `RespostaAvaliacao`.
- **Não** confiar só na `UniqueConstraint`; `.exists()` + `select_for_update()` antes de enviar.
- **Não** hardcodar nome de loja, assinatura ou tom; tudo em `ConfiguracaoAvaliacoes`/`Empresa`.
- **Não** usar Celery.
- **Não** usar `window.confirm()` para publicar nem para ligar os modos automáticos.

---

## Fora de Escopo (desta spec)

- Editar resposta já publicada (janela de 10 min do iFood).
- Painel de satisfação/NPS com as avaliações sem comentário e o questionário (os dados ficam gravados).
- Pedir moderação ou contestação de avaliação ao iFood.
- Avaliações de outros canais (Google, Anota AI).
- Unificar os clientes de IA (`estoque`, `atendimento`, `avaliacoes`) num módulo comum.
- Aprendizado com as edições humanas (few-shot a partir das respostas aprovadas).
- Fazer `TelefoneAlertaAtendimento` ser por empresa (hoje é global; o alerta diz a empresa no texto).

---

## Setup Manual (pós-implementação — checklist do Fobs)

1. Módulo de Avaliações habilitado no Portal do Desenvolvedor iFood (Fase 0).
2. `ANTHROPIC_API_KEY` no `.env` da VPS → `systemctl restart arretado arretado-polling` (deploy com
   `migrate` reinicia **os dois**).
3. Em **Atendimento → Configuração**, preencher o **contexto da loja** (o que a IA pode afirmar).
4. Em **Avaliações → Configuração**: tom de voz, assinatura (opcional), prazos.
5. Ligar `sincronizacao_ativa` e rodar `python manage.py sincronizar_avaliacoes --dry-run`, depois sem
   `--dry-run`. Conferir a lista na tela.
6. `python manage.py responder_avaliacoes --dry-run` e ler as sugestões antes de ligar qualquer modo.
7. Crontab (dois crons acima) e telefones em **Atendimento → Extensão → Telefones de alerta**.
8. `modo = sugestao` por **1 semana**. Medir quantas sugestões foram aprovadas sem edição.
9. Só então `auto_positivas` (nota ≥ 4). Registrar a troca no `CHANGELOG.md`.
