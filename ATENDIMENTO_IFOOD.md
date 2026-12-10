# Atendimento iFood via Chat do Gestor de Pedidos

> Spec para implementação pelo Claude Code. Escrito em 07/out/2026, revisado em 16/out/2026
> (aba designada, aba visível e throttling de timers do Chrome, painel validado após abrir) e em
> 20/out/2026 (Fase 0 concluída: seletores validados, abertura pelo ID do pedido, trava de
> conversa, estrutura das mensagens, duas janelas).
> Para padrões técnicos gerais, ver `CLAUDE.md` — tudo aqui segue as regras de lá
> (cron em vez de Celery, `.get()` em configurações, `_resolver_empresa()` local por app,
> nada business-specific hardcoded, signals dentro de try/except).

---

## Estado da implementação (validado contra o código em 20/out/2026)

| Fase | Status | Observações |
|---|---|---|
| 0 | ✅ Concluída (20/out) | Itens 1-6 feitos; resultados em [Seletores validados](#seletores-validados). Item 6 rodado em prod (ver abaixo) |
| 1 | ✅ Implementada (commit `5f2c2a5`) | App `atendimento/`, modelos, signal, `servico.enfileirar()`, endpoints, campos novos em `PedidoIFood` (migration `ifood/0010`), `entregador_chegou` no polling, WhatsApp de pedido iFood removido |
| 2 | ✅ Aceita (20/out, declarado pelo usuário; extensão 1.0.2) | `extensao-ifood-chat/` criada (manifest MV3, background, content, popup, README). `reservar/` passou a devolver `ifood_order_id`. Critérios de aceite dados como cumpridos no Gestor real |
| 3 | ✅ Implementada (commit `5771faa`) | `verificar_atrasos_ifood` e cron `* * * * *` no crontab real |
| 4 | ✅ Implementada (commit `f5086a2`) | `Atendimento.jsx`, rota, Sidebar, `MODULOS_OCULTAVEIS`, badge de atraso e chat em `IFood.jsx`, `StatusExtensao` |
| 5 | 🔄 Em andamento | **5A** (leitura, sem IA): passo 1 (extensão 1.0.5, diagnóstico) feito em 01/nov; **passo 2 implementado em 01/nov (extensão 1.0.6, `mensagens-recebidas/`, `ConversaChat`, aba Conversas, `leitura_chat_ativa`)**, ainda **não deployado nem validado no Gestor real** (ver [5A](#5a--leitura-sem-ia-implementada-em-01nov2026)). **5B** (IA) depois |
| 6 | 🔲 Pendente | |

### Operação autônoma: `gestor-bot` + alerta de extensão offline (28/out/2026)

A extensão roda num Chromium dentro do container Docker `gestor-bot` na VPS (`infra/gestor-bot/`:
Xvfb + x11vnc + noVNC em `127.0.0.1:6080`, perfil no volume `gestor-bot-perfil`, extensão em bind
mount read-only). Incidente que motivou: em 28/out o sistema ficou parado por várias horas sem
ninguém ser avisado.

- **Chromium morre:** o supervisord (`autorestart=true`) sobe de novo; `start-chromium.sh` apaga os
  `Singleton*` do perfil. Pode ser preciso redesignar a aba da extensão pelo noVNC.
- **Chromium trava com o processo vivo:** `watchdog-chromium.sh` (programa `watchdog` do supervisord)
  consulta `127.0.0.1:9222/json/version` (`--remote-debugging-port`, só dentro do container, não
  publicada) a cada 30 s; 3 falhas seguidas → `pkill -9` no Chromium e o supervisord reinicia.
  `HEALTHCHECK` do Dockerfile usa o mesmo teste (`docker ps` → healthy/unhealthy).
- **Não cobre:** extensão parada ou iFood deslogado com o Chromium respondendo; renderer congelado
  com o processo principal vivo. Nesses casos só o alerta avisa, e a correção é manual (noVNC).
- **Alerta (CRM):** `manage.py verificar_extensao`, cron `*/5 * * * *`. Para cada `TokenExtensao`
  ativo com heartbeat: se `ultimo_heartbeat` tem mais de 10 min **e** alguma empresa do token tem
  `chat_ativo` **e** há `MensagemChat` de saída `pendente`/`enviando` ou `PedidoIFood` em andamento
  (`CONFIRMED`/`PREPARATION_STARTED`/`READY_TO_PICKUP`/`DISPATCHED`) criado nas últimas 6 h, avisa por
  WhatsApp (`notificar(..., tipo='alerta_extensao')`) os `TelefoneAlertaAtendimento` ativos. Um aviso
  por queda (`TokenExtensao.alertado_offline_em`), repete a cada 2 h enquanto continuar fora e avisa
  quando volta. Fala com a **equipe**, nunca com o cliente. Sem telefone ativo, só `logger.warning`.
- **Alerta de fila parada (segundo sinal, independente do heartbeat):** cobre a extensão online que
  não entrega (iFood deslogado, aba errada, seletores quebrados). Por empresa com `chat_ativo`, avisa
  quando a `MensagemChat` de saída `pendente` **mais antiga** (criada nas últimas 3 h, sem
  `proxima_tentativa_em` futura) tem mais de 10 min — idade, não contagem, porque rajada de pedidos é
  normal — ou quando há ≥ 3 `falha`/`incerta` nos últimos 30 min **sem nenhuma `enviada`** na janela.
  `modo_seguro` não conta (proposital). Empresa cuja extensão já está offline não recebe este aviso
  (o alerta de offline já explica). Estado em `ConfiguracaoAtendimento.alertado_fila_parada_em`: um aviso
  por episódio, repete a cada 2 h, avisa "voltou a andar". Limites são constantes de
  `verificar_extensao.py` (`LIMITE_FILA_MIN`, `JANELA_FILA_HORAS`, `MIN_FALHAS`, `JANELA_FALHAS_MIN`).
  **Autocorreção (30/out/2026):** se a fila está parada **e** a extensão está online mas reporta
  `aba_ok=False` (página do Gestor travada/em loop de navegação), o próprio `verificar_extensao` roda
  `docker exec gestor-bot supervisorctl restart chromium` e o aviso diz que houve reinício. No máximo um
  por 2 h por empresa (`ConfiguracaoAtendimento.ultimo_reinicio_chromium_em`, migration `0006`); depois
  disso só alerta (provável iFood deslogado — reiniciar não resolve). Mensagem em `enviando` no reinício
  vira `incerta` (regra normal). Exige o cron rodar como root (acesso ao Docker).
  **Autocorreção também no offline (28/nov/2026):** extensão sem heartbeat > 10 min **com trabalho pendente** agora
  também reinicia o Chromium (mesmo cooldown de 2 h por empresa) — caso do OOM da aba, que o supervisord não vê
  (o Chromium principal continua vivo). Helpers de Docker em `atendimento/gestor_bot.py`.
  **Reciclagem preventiva:** cron `*/15 * * * *` `reciclar_chromium` — reinicia o Chromium se a memória do container
  passou de 2400 MiB, sem envio `enviando` e com Chromium no ar há ≥ 60 min (`--dry-run` disponível). O limite do
  container subiu de 1,8 para 3 GB (28/nov): o renderer do Gestor já usa ~1,1 GB (picos ~1,3 GB) logo após subir, e
  houve OOM-kill da aba em 27/11 12:41 e 28/11 15:27 (extensão offline ~20 min, mensagens expiradas).
  Pendente velha de queda antiga é ignorada porque a varredura de expiração só roda quando a extensão
  chama `reservar/`. Migration `atendimento/0005`.
- **Telefones:** `atendimento.TelefoneAlertaAtendimento` (admin), API
  `/api/v1/atendimento/telefones-alerta/` (CRUD, DELETE auditado). **Sem tela no frontend ainda** —
  cadastro por API/shell.
- Migrations: `atendimento/0004`, `notificacoes/0013` (choice `alerta_extensao`). Commit `923fb7c`.

**Aceite da extensão 1.0.4 (declarado pelo usuário):** envio funcionando com a janela do Gestor
coberta por outra janela — o incidente `painel_nao_abriu` de 22/out (ver Riscos conhecidos) não se
repete. A causa continua não confirmada, só inferida; o aceite é por resultado.

**Bug da extensão 1.0.0, corrigido na 1.0.2 (20/out):** em `background.js`, `api()` declarava
`const dados = await r.json()` dentro do `try`, sombreando o parâmetro `dados` usado em
`JSON.stringify(dados)` no mesmo bloco → `ReferenceError` (temporal dead zone) em todo POST
(heartbeat, `reservar/`, `resultado/`). O GET de `config/` passava, então o "Salvar e testar" não
pegou. Correção: variável renomeada para `corpo`. Também: o erro de chamada deixou de ser engolido
(`console.error` + `erroApiDetalhe` no `chrome.storage.session`, exibido no popup) e o
`TESTAR_CONEXAO` agora testa GET `config/` **e** POST `heartbeat/`.

**Fase 0, item 6 (consulta em prod, 20/out):** `ARRIVED_AT_ORIGIN` (439) e `COLLECTED` (432)
**chegam**, mas só em ~6% dos pedidos (a maioria é `DISPATCHED`, ~6.966, sem eles). Portanto
`entregador_chegou_em` fica nulo na maior parte dos pedidos: o gatilho `entregador_chegou`
(desligado por padrão) e a atribuição logística×cozinha só valem para a minoria. `DISPATCHED`
chega para todos os `DELIVERY`. Tipos de pedido na base: 7.035 `DELIVERY`, 43 `TAKEOUT`.

### Divergências do código atual em relação a esta versão do spec (corrigidas em 20/out)

Itens 1 a 4 corrigidos no mesmo commit, junto com a remoção da dedução "aguardando entregador"
(Fase 3 e 4). A migration `atendimento/0002_alter_mensagemchat_origem` (só `choices`) precisa do
deploy com `systemctl restart arretado arretado-polling`. Além do pedido, `status-extensao/` passou
a devolver `falhas_rota_recentes` (falhas `rota_nao_abriu` na última hora; o frontend alerta com 2+).

1. ✅ **`aba_visivel` no heartbeat:** gravado em `ultimo_diagnostico` (default `True` se a extensão não mandar).
2. ✅ **`status-extensao/`:** devolve `aba_visivel`; limiar de `online` em 90 s (`ONLINE_SEGUNDOS`).
3. ✅ **`MensagemChat.origem`:** valor `sistema` adicionado (migration `0002`).
4. ✅ **Frontend (aba Extensão e `StatusExtensao`):** estado "aba do Gestor oculta, envios atrasados" e
   alerta de `rota_nao_abriu` (via `falhas_rota_recentes`, 2+ falhas na última hora).
5. Os erros da extensão (`painel_nao_abriu`, `rota_nao_abriu`, `conversa_errada`,
   `conversa_nao_identificada`, `interrompido_por_usuario`, `modo_seguro`) e os seletores são só
   da extensão; o backend guarda `erro` como texto livre. Nada a fazer no Django.

Conferido e **sem divergência**: campos de `ConfiguracaoAtendimento`/`ConfiguracaoExtensao`,
gatilhos e textos padrão, máquina de status, `UniqueConstraint` condicional, `enfileirar()`,
signal (idempotente, só grava), regra de 24 h em `mensagens/manual/`, `cancelar` com update
condicional, `reenviar` criando mensagem nova, hash SHA-256 do token, atraso sem `TAKEOUT`.

---

## O que é

Mensagens automáticas e personalizadas no **chat do pedido iFood** (o chat nativo entre loja e
consumidor dentro do app do iFood), disparadas a cada movimentação do pedido e em caso de
atraso, e numa fase posterior, respostas assistidas por IA às mensagens do cliente.

### Por que uma extensão de Chrome

O iFood **não oferece API de chat** para integradoras. O chat só existe na interface do
**Gestor de Pedidos web** (`gestordepedidos.ifood.com.br`) e no Widget embutível, nenhum dos
dois programável. A solução de mercado (Avalyo e outras) é uma extensão de Chrome que opera a
interface do Gestor web. Esta feature segue o mesmo caminho:

- **O CRM decide** o que mandar e quando (já conhece cada transição pelo polling).
- **A extensão executa**: busca a fila no CRM, abre o chat do pedido no Gestor e envia.

Existe uma prova de conceito pronta (`arretado-ifood-chat-poc/`, fora do repo) com o
diagnóstico de DOM e o fluxo de abrir conversa/escrever. **A extensão de produção nasce dela.**

### Fluxo

```
PedidoIFood.save()  ──post_save──▶  atendimento/signals.py
  (polling ou view)                   │ status → gatilho
                                      │ modelo ativo? chat ativo? janela ok? já existe?
                                      ▼
                              MensagemChat (status=pendente)        ◀── cron verificar_atrasos_ifood
                                      │                                   (gatilhos de atraso)
                                      │                             ◀── envio manual pelo CRM
                                      ▼
  Extensão (content script, a cada N s) ──▶ background ──POST /extensao/fila/reservar/──▶ Django
                                      │        (status=enviando, reservado_em)
                                      ▼
            abre chat do #pedido no Gestor → escreve → envia
                                      │
                                      ▼
              POST /extensao/fila/{id}/resultado/  ──▶  enviada | falha
```

---

## Fases

| Fase | Entrega | Depende de |
|---|---|---|
| 0 | Calibração com a POC no Gestor real (manual, sem código no CRM) | — |
| 1 | Backend base: app `atendimento/`, fila, gatilhos por status, endpoints da extensão | — (pode correr em paralelo à Fase 0) |
| 2 | Extensão de produção (`extensao-ifood-chat/`) | 0 e 1 |
| 3 | Detecção de atraso (cron) | 1 |
| 4 | Frontend CRM: tela Atendimento + integração em `IFood.jsx` | 1 |
| 5 | Leitura das mensagens do cliente + IA (sugestão → automático) | 0 (diag da conversa aberta), 2, 4 |
| 6 | Testes finais, documentação, deploy | todas |

Cada fase termina com seus testes passando e é deployável sozinha. **A chave geral
`chat_ativo` nasce desligada**, então deployar o backend não manda nada para cliente nenhum
até alguém ligar.

---

## Fase 0 — Calibração (manual)

Feita pelo Fobs na loja, com a POC carregada no Chrome. Não tem código no CRM.

1. **Diagnóstico com o painel fechado** → salvar `diag-1-inicial.json`.
2. **Diagnóstico com uma conversa aberta** → salvar `diag-2-conversa-aberta.json`. É o que
   define os seletores de **leitura** de mensagens da Fase 5.
3. **Modo seguro** em dois pedidos em andamento: um com conversa já existente (fluxo 1, pela
   lista) e um sem (fluxo 2, pelo card). Guardar os `passos` de cada um. *(Feito em duas
   rodadas; a v0.2 da POC acrescentou a abertura pelo ID do pedido.)*
4. **Envio real** para um pedido da equipe.
5. **Duas janelas do Gestor** abertas ao mesmo tempo (uma para a extensão, outra para a
   equipe): o iFood permite? Uma derruba a outra? Decide se a extensão pode ter uma janela
   dedicada enquanto a equipe opera em outra (ver [Operação](#operação)).
6. **Eventos de logística que chegam de fato**, em produção (só leitura):
   ```python
   from django.db.models import Count
   from ifood.models import EventoPollingIFood
   EventoPollingIFood.objects.values('full_code').annotate(n=Count('id')).order_by('-n')
   ```
   Confirma se `ARRIVED_AT_ORIGIN`, `COLLECTED` e afins aparecem, e se `DISPATCHED` chega
   também para pedidos `IFOOD_DELIVERY`.

**Saída da fase:** `selectors.js` ajustado, e a seção [Seletores validados](#seletores-validados)
deste spec preenchida. **A Fase 2 não começa sem isso.**

**Status em 20/out/2026:** itens 1 a 6 feitos. **A Fase 2 está liberada.**

---

## Fase 1 — Backend base

### Novo app `atendimento/`

Registrado em `INSTALLED_APPS` e roteado em `/api/v1/atendimento/`. Os signals são conectados em
`AtendimentoConfig.ready()`, com sender como string (`'ifood.PedidoIFood'`), mesmo padrão de
`estoque/signals.py`.

### `atendimento.ConfiguracaoAtendimento` (1 linha por empresa)

Sempre via `ConfiguracaoAtendimento.get(empresa)` (argumento obrigatório, cria com defaults se
não existir; mesmo contrato de `ConfiguracaoFinanceira.get(empresa)`).

| Campo | Tipo | Default | Descrição |
|---|---|---|---|
| `empresa` | OneToOne `empresas.Empresa` (PROTECT) | — | |
| `chat_ativo` | BooleanField | `False` | Chave geral. Desligada, nenhum gatilho automático entra na fila |
| `janela_maxima_horas` | PositiveIntegerField | `6` | Pedido com `ifood_criado_em` mais antigo que isso não gera mensagem automática (protege contra reprocessamento de eventos antigos após queda) |
| `expiracao_minutos` | PositiveIntegerField | `20` | Mensagem automática não enviada nesse prazo vira `expirada` |
| `atraso_tolerancia_min` | PositiveIntegerField | `10` | Minutos além da previsão antes de disparar atraso (Fase 3) |
| `leitura_chat_ativa` | BooleanField | `False` | Fase 5A. Chave da leitura das mensagens do cliente; nunca ligada por migration/seed (ler uma conversa a marca como lida no Gestor) |
| `modo_ia` | CharField choices `desligado`/`sugestao`/`automatico` | `desligado` | Fase 5 |
| `ia_modelo` | CharField | `'claude-haiku-4-5'` | Fase 5 |
| `ia_timeout_segundos` | PositiveIntegerField | `30` | Fase 5 |
| `ia_instrucoes_tom` | TextField | `''` | Tom de voz da marca, editável (Fase 5) |
| `ia_contexto_loja` | TextField | `''` | Endereço, horários, políticas: o que a IA pode afirmar (Fase 5) |

`PATCH` exige login e audita `config_atendimento_alterada` via `auditoria.utils.registrar()`.

### `atendimento.ConfiguracaoExtensao` (singleton global)

Configuração técnica da extensão, igual para todas as empresas. Sempre via `.get()`.

| Campo | Tipo | Default | Descrição |
|---|---|---|---|
| `seletores` | JSONField | `{}` | Sobrescreve os seletores embutidos na extensão, chave a chave. Vazio usa os embutidos |
| `tempos_ms` | JSONField | `{}` | Sobrescreve os sleeps da extensão, chave a chave |
| `intervalo_segundos` | PositiveIntegerField | `5` | Intervalo de busca da fila |
| `pausa_interacao_segundos` | PositiveIntegerField | `15` | Extensão não age se houve clique/tecla humana na aba nesse intervalo |
| `lease_segundos` | PositiveIntegerField | `120` | Mensagem em `enviando` há mais que isso vira `incerta` |
| `max_tentativas` | PositiveSmallIntegerField | `3` | Tentativas totais (inclui a 1ª) para falhas **antes de enviar** — ver máquina de status |

Motivo de existir: **quando o iFood mudar o HTML, o conserto é um PATCH aqui, não reinstalar a
extensão em cada loja cliente.** `PATCH` exige `IsAdminRole` e audita.

### `atendimento.ModeloMensagemChat`

| Campo | Tipo | Descrição |
|---|---|---|
| `empresa` | FK `Empresa` (PROTECT) | |
| `gatilho` | CharField choices (ver tabela abaixo) | |
| `texto` | TextField | Aceita as variáveis abaixo |
| `ativo` | BooleanField | |
| `atualizado_em` | DateTimeField auto_now | |

`UniqueConstraint(empresa, gatilho)`. Os padrões são criados de forma preguiçosa por
`ModeloMensagemChat.garantir_padroes(empresa)` (chamado pelo `.get()` da configuração), a partir
de um dicionário `MODELOS_PADRAO` em `atendimento/modelos_padrao.py`. Os textos padrão são
genéricos e usam `{loja}`, **nunca o nome de uma empresa**. Sem DELETE: desativar via `ativo=False`.

**Gatilhos:**

| Gatilho | Origem | Ativo por padrão |
|---|---|---|
| `confirmado` | status `CONFIRMED` | sim |
| `em_preparo` | status `PREPARATION_STARTED` | sim |
| `pronto_retirada` | status `READY_TO_PICKUP` e `order_type == 'TAKEOUT'` | sim |
| `pronto_entrega` | status `READY_TO_PICKUP` e `order_type != 'TAKEOUT'` | sim |
| `saiu_entrega` | status `DISPATCHED` | sim |
| `concluido` | status `CONCLUDED` (pede avaliação) | sim |
| `cancelado` | status `CANCELLED` | **não** |
| `entregador_chegou` | evento `ARRIVED_AT_ORIGIN` (se a Fase 0 confirmar que chega) | **não** |
| `atraso_antes_despacho` | cron (Fase 3) | sim |
| `atraso_apos_despacho` | cron (Fase 3) | sim |
| `manual` | envio pelo CRM | — (não tem modelo) |
| `ia` | resposta da IA (Fase 5) | — (não tem modelo) |

**Variáveis** (substituição por `str.replace` de cada chave conhecida; chave desconhecida fica
como está, nunca levanta exceção):

| Variável | Valor |
|---|---|
| `{loja}` | `pedido.empresa.nome` |
| `{nome}` | `pedido.cliente_nome` |
| `{primeiro_nome}` | primeira palavra de `cliente_nome`, capitalizada |
| `{pedido}` | `pedido.display_id` |
| `{itens_resumo}` | até 2 itens (`"2x Bolo de pote, 1x Brigadeiro"`) + `" e mais N"` se houver |
| `{previsao}` | `previsao_entrega` em `HH:MM` local; `"em breve"` se nula |
| `{minutos_atraso}` | inteiro, só nos gatilhos de atraso; `""` nos demais |

Renderização em `atendimento/render.py::renderizar(texto, pedido, extra=None)`, função pura e
testável. O texto é renderizado **na criação** da `MensagemChat` e gravado já pronto (snapshot).
Editar o modelo depois não altera mensagens já enfileiradas.

**Textos padrão** (`MODELOS_PADRAO`):

| Gatilho | Texto |
|---|---|
| `confirmado` | `Oi, {primeiro_nome}! Aqui é da {loja} 😊 Seu pedido #{pedido} foi confirmado e já vai pra produção.` |
| `em_preparo` | `{primeiro_nome}, seu pedido #{pedido} já está sendo preparado! 👩‍🍳` |
| `pronto_retirada` | `Seu pedido #{pedido} está pronto para retirada. Te esperamos! 🎉` |
| `pronto_entrega` | `Seu pedido #{pedido} está pronto e aguardando o entregador. 🛵` |
| `saiu_entrega` | `Seu pedido #{pedido} saiu para entrega! Previsão: {previsao}.` |
| `concluido` | `Pedido entregue! Esperamos que goste, {primeiro_nome}. Se puder, avalie a gente no iFood, ajuda demais! 💛` |
| `cancelado` | `Seu pedido #{pedido} foi cancelado. Sentimos muito pelo transtorno.` |
| `entregador_chegou` | `O entregador já chegou na loja para buscar seu pedido #{pedido}!` |
| `atraso_antes_despacho` | `{primeiro_nome}, seu pedido #{pedido} está levando um pouco mais que o previsto (uns {minutos_atraso} min). Já estamos finalizando, obrigado pela paciência!` |
| `atraso_apos_despacho` | `Seu pedido #{pedido} já está a caminho, mas atrasou cerca de {minutos_atraso} min. Desculpe! Estamos acompanhando.` |

### `atendimento.MensagemChat`

Fila de saída **e** registro de entrada. Sem DELETE (histórico de atendimento).

| Campo | Tipo | Descrição |
|---|---|---|
| `empresa` | FK `Empresa` (PROTECT) | Denormalizada de `pedido.empresa` na criação |
| `pedido` | FK `ifood.PedidoIFood` (PROTECT), `related_name='mensagens_chat'` | |
| `direcao` | CharField `saida`/`entrada` | |
| `origem` | CharField `automatico`/`manual`/`ia`/`cliente`/`loja_gestor`/`sistema` | `loja_gestor` = alguém da equipe digitou direto no Gestor; `sistema` = aviso do próprio iFood visível só para a loja (Fase 5) |
| `gatilho` | CharField (choices de `ModeloMensagemChat` + `manual`/`ia`), blank em entrada | |
| `texto` | TextField | Já renderizado |
| `status` | CharField (ver máquina abaixo) | |
| `tentativas` | PositiveSmallIntegerField | `0` |
| `reservado_em` | DateTimeField null | Quando a extensão pegou |
| `enviado_em` | DateTimeField null | |
| `expira_em` | DateTimeField null | `criado_em + expiracao_minutos` nas automáticas; `null` em manual/ia |
| `erro` | TextField blank | |
| `passos` | JSONField default list | Log de passos devolvido pela extensão |
| `autor` | FK `usuarios.Usuario` (SET_NULL) null | Em `manual` e em `ia` aprovada |
| `hash_entrada` | CharField(64) null, unique | Dedup de mensagens recebidas (Fase 5) |
| `criado_em` | DateTimeField auto_now_add | |

`UniqueConstraint(pedido, gatilho)` condicional a `direcao='saida'` e `gatilho` fora de
(`manual`, `ia`): **uma mensagem automática por gatilho por pedido.** Sempre checar `.exists()`
antes de criar (regra do `CLAUDE.md`), sem depender só da constraint.

Índices: `(status, criado_em)` e `(pedido, criado_em)`.

**Máquina de status (saída):**

```
sugerida ──aprovar──▶ pendente ──reservar──▶ enviando ──resultado ok──▶ enviada
   │                    │  │                    │
   └─cancelar─▶ cancelada  │  ▲                 ├──erro pré-envio, tentativas < max,
                cancelar◀──┘  └──(proxima_tentativa_em)◀─┘   não expirou ──▶ pendente
                                                  ├──outro erro / esgotou / expirou ──▶ falha
                                                  └──lease vencido───▶ incerta
              pendente com expira_em < agora ──▶ expirada
```

- **Entrega no máximo uma vez.** `incerta` **nunca** volta sozinha: a extensão pode ter enviado e
  morrido antes de reportar, e reenviar arrisca mensagem duplicada. Reenvio é ação humana
  (`reenviar/`), que cria uma `MensagemChat` **nova** (`origem='manual'`).
- **`falha` antes de enviar volta até `max_tentativas`** (incidente de 22/out, ver Riscos). Só os
  erros em que nada chegou ao cliente (`atendimento.models.ERROS_REPETIVEIS`: `rota_nao_abriu`,
  `painel_nao_abriu`, `conversa_nao_encontrada`, `conversa_nao_identificada`, `conversa_errada`,
  `interrompido_por_usuario`, `sem_botao_enviar`). Em `fila/{id}/resultado/`: `ok=false` + erro
  na lista + `tentativas < max_tentativas` + não expirou (`expira_em` nulo ou futuro) → volta a
  `pendente` com `proxima_tentativa_em = agora + 30 s` (1ª falha) / `90 s` (as seguintes);
  `reservar/` só pega `pendente` com `proxima_tentativa_em` nulo ou `<= agora`. Senão → `falha`.
  **Nunca** volta: `incerta`, `excecao`, `modo_seguro` ou qualquer erro fora da lista.
- Os `passos` de cada tentativa são **concatenados** (separador `── tentativa N ──`), nunca
  sobrescritos.
- Entrada: status único `recebida`.

### Gatilho por status: `atendimento/signals.py`

`post_save` em `'ifood.PedidoIFood'`, todo o corpo em try/except com `logger.warning`:

1. Mapeia `instance.status` (+ `order_type` no caso de `READY_TO_PICKUP`) para um gatilho. Sem
   mapeamento, retorna.
2. `cfg = ConfiguracaoAtendimento.get(instance.empresa)`. Se `not cfg.chat_ativo`, retorna.
3. Se `instance.ifood_criado_em` for mais antigo que `janela_maxima_horas`, retorna.
4. Modelo do gatilho inexistente ou `ativo=False`, retorna.
5. Já existe `MensagemChat(pedido, gatilho, direcao='saida')`? Retorna (idempotência; o
   `post_save` dispara em todo `.save()`, inclusive `update_fields=['atualizado_em']`).
6. Cria `MensagemChat(status='pendente', origem='automatico', texto=renderizar(...), expira_em=...)`.
7. Se `status == 'CANCELLED'`: marca todas as `pendente` daquele pedido (exceto a de
   `cancelado`) como `cancelada`.

O signal **só grava no banco**, nunca faz HTTP. Roda dentro do `transaction.atomic()` do polling
sem atrasá-lo, e some junto num rollback.

Observação: o caminho de negociação do `polling_worker.py` usa `.update()` (não dispara signal).
Hoje ele só grava `CANCELLATION_REQUESTED`, que não tem gatilho, então **não precisa mudar**.

### Mudanças em `ifood/`

**Novos campos em `PedidoIFood`, todos `null=True` (ver incidente dos 245 pedidos no `CLAUDE.md`):**

| Campo | Fonte no payload de detalhe | Uso |
|---|---|---|
| `previsao_preparo_inicio` | `preparationStartDateTime` | Atraso antes do despacho |
| `previsao_entrega` | `delivery.deliveryDateTime`, senão `takeout.takeoutDateTime`, senão `schedule.scheduledDateTimeEnd` | `{previsao}` e atraso |
| `entregador_chegou_em` | `createdAt` do evento `ARRIVED_AT_ORIGIN` | Só registro e gatilho `entregador_chegou`. **Não se infere nada da ausência** (evento chega em ~6% dos pedidos) |
| `coletado_em` | `createdAt` do evento `COLLECTED` | Idem |

- `_criar_pedido()` preenche `previsao_*` com o mesmo `_parse_dt()` já existente. Campo
  ausente no payload grava `None`, nunca quebra a criação.
- `_processar_evento_pedido()`: para `ARRIVED_AT_ORIGIN`/`COLLECTED` (e aliases que a Fase 0
  revelar), grava o timestamp no pedido existente com `save(update_fields=[...])`, **sem mexer
  em `status`**. Quando `entregador_chegou_em` passa de `None` para preenchido, chama
  explicitamente `atendimento.servico.enfileirar(pedido, 'entregador_chegou')` logo depois do
  `save()` (import local dentro da função, em try/except).
- Expor os 4 campos novos em `PedidoIFoodDetailSerializer` (read-only).

**Remover as notificações WhatsApp de pedidos iFood:** as chamadas `_notificar_ifood(...)` em
`confirmar`, `cancelar`, `despachar` e `pronto_retirada` de `ifood/views.py`, e o helper. Motivo:
o iFood não expõe o telefone do consumidor (`cliente_telefone` guarda um 0800 mascarado ou o
`localizer`). A mensagem cai em número inválido ou, pior, no telefone de um `Cliente` CRM
vinculado errado. O chat substitui. **PDV e Eventos continuam com WhatsApp, sem mudança.**

### `atendimento/servico.py`

Ponto único de criação de mensagem de saída. Signal, cron e views chamam só isto:

```python
enfileirar(pedido, gatilho, *, extra=None, origem='automatico', texto=None, autor=None,
           status='pendente') -> MensagemChat | None
```

Aplica as checagens dos passos 2 a 6 do signal para `origem='automatico'`. Para
`manual`/`ia`, pula modelo, janela e unicidade, e usa `texto` como veio. Nunca lança exceção:
loga e devolve `None`.

### Autenticação da extensão: `atendimento.TokenExtensao`

| Campo | Tipo | Descrição |
|---|---|---|
| `nome` | CharField | Ex.: "Computador do caixa" |
| `token_hash` | CharField(64) unique | SHA-256 do token. **Token em texto puro nunca é gravado** |
| `prefixo` | CharField(8) | Primeiros 8 caracteres, para identificar na tela |
| `empresas` | M2M `Empresa` | Um Gestor pode operar mais de uma loja |
| `ativo` | BooleanField | Revogar = `False`, nunca DELETE |
| `criado_por` | FK `Usuario` SET_NULL | |
| `criado_em` | DateTimeField | |
| `ultimo_heartbeat` | DateTimeField null | |
| `versao_extensao` | CharField blank | Do heartbeat |
| `ultimo_diagnostico` | JSONField default dict | Do heartbeat: `{aba_ok, aba_visivel, seletores_ok: {chave: bool}, url}` |

- Token gerado com `secrets.token_urlsafe(32)` e devolvido **uma única vez** na resposta da
  criação.
- `atendimento/authentication.py::TokenExtensaoAuthentication` lê o header
  `X-Extensao-Token`, faz o hash, busca `TokenExtensao(ativo=True)` e coloca o token em
  `request.auth`. Usada **só** nos endpoints `/extensao/`.
- Management command `gerar_token_extensao --empresa <id> [--empresa <id>] --nome "..."`
  imprime o token, para testar a Fase 2 antes da Fase 4 existir.

### Endpoints

**Extensão** (`TokenExtensaoAuthentication`, sem login de usuário). As mensagens retornadas são
sempre filtradas por `request.auth.empresas`:

```
GET  /api/v1/atendimento/extensao/config/
     → {intervalo_segundos, pausa_interacao_segundos, seletores, tempos_ms}

POST /api/v1/atendimento/extensao/heartbeat/
     body {versao, aba_ok, aba_visivel, seletores_ok, url} → grava em TokenExtensao · 204

POST /api/v1/atendimento/extensao/fila/reservar/
     → 200 {id, display_id, ifood_order_id, texto, empresa_nome} | 204 (fila vazia)

POST /api/v1/atendimento/extensao/fila/{id}/resultado/
     body {ok: bool, passos: [...], erro: ""} → enviada | falha · 204
     (rejeita 409 se a mensagem não estiver em 'enviando')
```

`reservar/`, tudo dentro de `transaction.atomic()`:

1. **Varredura:** `enviando` com `reservado_em < agora - lease_segundos` vira `incerta`;
   `pendente` com `expira_em < agora` vira `expirada`.
2. Seleciona a `pendente` mais antiga das empresas do token, com
   `select_for_update(skip_locked=True)`. Duas extensões nunca pegam a mesma.
   Só entra `pendente` com `proxima_tentativa_em` nulo ou `<= agora`.
3. Grava `status='enviando'`, `reservado_em=agora`, `tentativas += 1`.

**Uma mensagem por chamada:** a extensão processa em série.

**CRM** (`TokenAuthentication` + `IsAuthenticated`; aceitam `?empresa=<id>` via
`_resolver_empresa()` local deste app):

```
GET/PATCH  /api/v1/atendimento/configuracao/                 ← audita PATCH
GET        /api/v1/atendimento/modelos/                      ← garante padrões antes de listar
PATCH      /api/v1/atendimento/modelos/{id}/                 ← texto, ativo · audita
POST       /api/v1/atendimento/modelos/preview/              ← {texto, pedido_id?} → {renderizado}
                                                               (sem pedido_id usa dados fictícios)
GET        /api/v1/atendimento/mensagens/                    ← filtros: pedido, status, direcao, data_inicio, data_fim
POST       /api/v1/atendimento/mensagens/manual/             ← {pedido, texto} → pendente, origem=manual, autor
POST       /api/v1/atendimento/mensagens/{id}/cancelar/      ← só pendente/sugerida
POST       /api/v1/atendimento/mensagens/{id}/reenviar/      ← só falha/incerta/expirada → cria nova manual
GET        /api/v1/atendimento/status-extensao/              ← {online, aba_visivel, ultimo_heartbeat, versao, seletores_ok}
                                                               online = heartbeat de algum token da empresa < 90 s
                                                               (folga para o heartbeat atrasado de aba oculta)
GET/PATCH  /api/v1/atendimento/configuracao-extensao/        ← IsAdminRole · audita PATCH
GET/POST   /api/v1/atendimento/tokens/                       ← IsAdminRole · POST devolve o token uma vez · audita
POST       /api/v1/atendimento/tokens/{id}/revogar/          ← IsAdminRole · audita
```

`mensagens/manual/` rejeita (400) pedido com `status` em `CONCLUDED`/`CANCELLED` há mais de 24 h:
o iFood fecha o chat depois de um tempo.

### Critérios de aceite da Fase 1

- [x] Migrations aplicam limpo; campos novos de `PedidoIFood` são todos nullable.
- [x] Testes (`python manage.py test atendimento --settings=config.settings_test`):
  - signal cria exatamente uma mensagem por gatilho, mesmo com N `save()` seguidos;
  - nada é criado com `chat_ativo=False`, com modelo inativo ou com pedido fora da janela;
  - `CANCELLED` cancela as pendentes do pedido;
  - `renderizar()` cobre todas as variáveis e não quebra com variável desconhecida, `cliente_nome` vazio ou `previsao_entrega` nula;
  - `reservar/` com duas chamadas concorrentes nunca devolve a mesma mensagem;
  - lease vencido vira `incerta` e **não** volta para a fila;
  - token inválido ou revogado → 401; token de uma empresa nunca vê fila de outra;
  - `_criar_pedido()` com payload sem os campos de previsão grava `None` sem erro.
- [x] `ifood/views.py` sem nenhuma chamada a `notificar` para pedidos iFood.
- [x] Deploy com `systemctl restart arretado arretado-polling` (migration em `ifood`).
- [x] `aba_visivel` no heartbeat e em `status-extensao/`, limiar `online` de 90 s
      (`ONLINE_SEGUNDOS`; corrigido em 20/out, commit `18010bb`).

---

## Fase 2 — Extensão de produção

Pasta nova na raiz do repo: `extensao-ifood-chat/` (irmã de `arretado-crm/`). Parte da POC.

```
extensao-ifood-chat/
├── manifest.json        ← MV3
├── selectors.js         ← seletores embutidos (fallback), lista de candidatos por chave
├── content.js           ← loop, fluxos de abrir conversa/escrever, pausa por interação, diagnóstico
├── background.js        ← service worker: única peça que fala com o backend
├── popup.html / popup.js← config (URL, token), status, modo seguro, diagnóstico
├── icons/
└── README.md            ← instalação e operação
```

### `manifest.json`

- `permissions`: `storage`, `scripting`, `tabs`.
- `host_permissions`: `https://gestordepedidos.ifood.com.br/*` **e a URL do backend**. A URL
  é por instalação (revenda), então usar `optional_host_permissions: ["https://*/*"]` e
  pedir permissão para a origem informada no popup com `chrome.permissions.request()`
  ao salvar.
- `content_scripts` só em `gestordepedidos.ifood.com.br`.

### Quem faz o quê

- **O content script dirige o relógio.** `setInterval` com `intervalo_segundos` enquanto a aba
  do Gestor estiver aberta. Motivo: o service worker MV3 dorme, e `chrome.alarms` tem período
  mínimo de 30 s.
- **Limitação que molda a operação: o Chrome desacelera timers de abas ocultas.** Com a aba
  oculta há mais de ~5 min (outra aba em primeiro plano, janela minimizada e, no Windows,
  janela totalmente coberta por outra), o Chrome junta os timers da página em execuções
  de uma vez por minuto ("intensive throttling"). O ciclo de 5 s vira ~60 s. Por isso:
  - a extensão **exige a aba do Gestor visível** (ver [Operação](#operação));
  - o content script escuta `visibilitychange` e, ao ficar `hidden`, manda heartbeat
    **na hora** com `aba_visivel: false`, para o CRM avisar "envios atrasados";
  - com a aba oculta o ciclo **continua rodando** no ritmo que o Chrome permitir (atrasar é
    melhor que parar), só sinalizado.
- **O background faz toda a rede.** O content script manda mensagens (`chrome.runtime.sendMessage`)
  e o background chama o backend com o header `X-Extensao-Token`. Fetch direto do content script
  esbarra em CORS; **nunca liberar CORS no Django para a origem do iFood**.
- **Configuração** em `chrome.storage.local`: `backendUrl`, `token`, `modoSeguro`, `ativo`.

### Aba designada

Só **uma** aba do Gestor processa a fila, e ela é escolhida explicitamente, não por foco:

- O background guarda `abaDesignadaId` em `chrome.storage.session`.
- Uma aba do Gestor aberta e nenhuma designada: designa sozinha.
- Mais de uma: o popup lista as abas do Gestor (título + URL) para escolher, e mostra qual
  está designada hoje.
- Aba designada fechada (`chrome.tabs.onRemoved`) ou que saiu do domínio do Gestor
  (`chrome.tabs.onUpdated`): limpa a designação e redesigna sozinha se sobrar exatamente uma.
- O content script pergunta ao background, a cada ciclo, se é a aba designada (o background
  compara com `sender.tab.id`). Se não for, não reserva nada e não manda heartbeat.

Listeners do Chrome no background (`onRemoved`, `onUpdated`, `onMessage`, `onStartup`,
`onInstalled`) registrados **no topo do arquivo, de forma síncrona** (exigência do MV3; dentro
de callback ou função async eles se perdem quando o service worker acorda).

### Ciclo (content script)

1. Se `ativo == false`, ou esta não é a aba designada, ou houve interação humana há menos de
   `pausa_interacao_segundos`, pula o ciclo.
2. A cada 30 s (e na hora, quando a visibilidade mudar): `heartbeat/` com `aba_visivel`
   (`document.visibilityState === 'visible'`) e `seletores_ok` (diagnóstico leve: cada chave
   testada sem clicar em nada).
3. A cada 5 min, ou ao iniciar: `config/`. Mescla `seletores`/`tempos_ms` remotos **por cima**
   dos embutidos, chave a chave.
4. `fila/reservar/`. Com 204, fim do ciclo.
5. Abre o chat do pedido tentando, nesta ordem (resultado da calibração de 20/out):
   1. **Pela rota de detalhe com o ID iFood (principal, validado):**
      `location.hash = '#/home/order-display/expedition/' + ifood_order_id`, espera
      `orderDetailsChatButton`, clica, espera `messageInput`. Não depende de achar card nem
      número na tela, e cria a conversa se ela ainda não existir.
   2. **Pela lista do painel "Conversas" (reserva, validado):** abre o painel, espera o título
      "Conversas", procura o `h2` com texto exato `#NNNN` rolando a lista virtual, clica no
      ancestral com `position: absolute`. Só acha pedido que já tem conversa.
   3. **Pelo card na tela de expedição:** desligado até confirmar como o número aparece no
      card. Se for implementado, sempre por número **exato**, nunca `includes` sobre os
      dígitos do card inteiro (casa `0567` com `R$ 105,67`).
6. **Trava antes de escrever:** lê o número da conversa aberta (cabeçalho `[aria-label^="#"]`,
   subindo a partir de `messageInput`) e compara com `display_id`. Diferente ou ilegível →
   **não escreve**, reporta `erro: 'conversa_errada'` ou `'conversa_nao_identificada'`.
7. Escreve, envia e reporta em `fila/{id}/resultado/` com `passos`.
8. Nunca processa duas mensagens em paralelo (flag `processando`). Espera 2,5 s entre mensagens.

### Robustez do fluxo (mudanças em relação à POC)

- **Validar cada transição de tela antes de seguir.** Depois de clicar em `chatToggleButton`,
  esperar o título "Conversas" ficar visível (o `painelConversasAberto()` da POC, chamado com
  espera). Se não aparecer, abortar com `erro: 'painel_nao_abriu'` em vez de procurar a
  conversa numa tela errada. O mesmo vale para "conversa aberta" (esperar `messageInput`
  visível) e "detalhes do pedido abertos" (esperar `orderDetailsChatButton`).
- **Esperar por elemento, não por tempo fixo.** Trocar os `sleep()` da POC por
  `waitFor(chave, timeout)` sempre que houver um elemento que prove que a tela carregou. Os
  valores de `tempos_ms` viram **timeouts máximos**, não pausas obrigatórias. Sleep fixo só
  onde não há o que esperar (entre passos da rolagem da lista virtual, depois de enviar).
- **Rota que não abre o pedido:** se, depois de navegar pelo ID, `orderDetailsChatButton` não
  aparecer no tempo máximo, reportar `erro: 'rota_nao_abriu'` antes de tentar a lista. Uma
  sequência desses erros é o sinal de que o iFood mudou a rota, e o CRM mostra isso na aba
  Extensão.
- **Limpar o estado antes de cada mensagem e depois de qualquer falha** (`fecharPainel()` da
  POC), para a próxima mensagem não começar com uma conversa errada aberta.

### Pausa por interação humana

- O content script escuta `mousedown`, `keydown` e `wheel` com `isTrusted === true` (cliques
  da própria extensão são `isTrusted === false`) e guarda `ultimoHumanoEm`.
- Se acontecer evento humano **no meio** de um fluxo, aborta antes do clique de enviar e
  reporta `ok: false, erro: 'interrompido_por_usuario'`. A mensagem vira `falha` e o atendente
  decide se reenvia.

### Modo seguro

Mantido da POC como opção no popup: preenche e **não envia**, e reporta
`ok: false, erro: 'modo_seguro'`. Serve para validar o pipeline ponta a ponta em produção sem
falar com cliente.

### Badge do ícone

Verde: conectado, aba designada visível, seletores ok. Amarelo: pausada por interação
humana, aba oculta (envios atrasados) ou nenhuma aba designada. Vermelho: sem backend, token
inválido ou seletor crítico (`messageInput`, `sendButton`, `chatToggleButton`) quebrado.

### Critérios de aceite da Fase 2

- [ ] Com token gerado pelo management command, a extensão envia em modo seguro uma mensagem
      enfileirada pelo signal, e a `MensagemChat` termina em `falha` com `erro='modo_seguro'`
      e `passos` preenchidos.
- [ ] Envio real para pedido da equipe pela rota com ID, **partindo de outra tela** (outro
      pedido aberto ou a tela de expedição sem detalhes), e pela lista do painel.
- [ ] Mensagem com `display_id` que não bate com a conversa aberta termina em `falha` com
      `erro='conversa_errada'`, sem nada escrito no campo.
- [ ] Clicar na página durante um fluxo aborta sem enviar.
- [ ] Fechar e reabrir a aba retoma sozinha; matar a extensão no meio de um envio deixa a
      mensagem em `incerta` após o lease, e ela não é reenviada.
- [ ] Mudar um seletor via `configuracao-extensao/` tem efeito em até 5 min sem reinstalar.
- [ ] Com duas abas do Gestor abertas, só a designada reserva mensagens; fechar a designada
      redesigna a outra sozinha.
- [ ] Pôr outra aba em primeiro plano na janela do Gestor faz o CRM mostrar "aba oculta" em
      até 1 min; voltar a aba limpa o aviso.
- [ ] Com `chatToggleButton` apontado via `configuracao-extensao/` para um elemento que não abre
      o painel, a mensagem termina em `falha` com `erro='painel_nao_abriu'`, sem clicar em mais
      nada.

---

## Fase 3 — Detecção de atraso

Management command `atendimento/management/commands/verificar_atrasos_ifood.py`, cron **a cada
minuto**. Fora do `ifood_polling` de propósito: o worker de polling é crítico e não ganha
responsabilidade nova.

```
* * * * * cd /var/www/crm_arretado && venv/bin/python manage.py verificar_atrasos_ifood
```

Para cada empresa com `chat_ativo=True`, sobre os `PedidoIFood` dentro da janela, com
`previsao_entrega` não nula e `agora > previsao_entrega + atraso_tolerancia_min`:

| Gatilho | Condição de status |
|---|---|
| `atraso_antes_despacho` | `CONFIRMED`, `PREPARATION_STARTED` ou `READY_TO_PICKUP`, e `order_type != 'TAKEOUT'` |
| `atraso_apos_despacho` | `DISPATCHED` |

- `extra={'minutos_atraso': int((agora - previsao_entrega).total_seconds() // 60)}`.
- Enfileira via `servico.enfileirar()`, que já garante uma mensagem por gatilho por pedido.
- Pedido `TAKEOUT` não recebe aviso de atraso nesta versão (o cliente vem buscar; não há
  previsão confiável de quando).
- **Sem atribuição cozinha × logística (decisão de 20/out):** `ARRIVED_AT_ORIGIN`/`COLLECTED`
  só chegam em ~6% dos pedidos (439 e 432 eventos contra ~6.966 `DISPATCHED`), então
  `entregador_chegou_em` nulo não prova que o entregador não chegou. Os campos continuam sendo
  gravados quando o evento vem, mas nada é deduzido da ausência deles, nem no backend nem na tela.
  O texto padrão de atraso serve a qualquer causa.
- Saída do command: contagem por gatilho, para o log do cron. Nunca lança exceção por pedido
  individual.

### Critérios de aceite da Fase 3

- [x] Testes com `timezone.now()` mockado: dispara uma vez, não dispara dentro da tolerância,
      não dispara sem previsão, não dispara para `TAKEOUT`, não dispara com chat desligado.
- [x] Rodar o command duas vezes seguidas não duplica.

---

## Fase 4 — Frontend CRM

### Nova página `Atendimento.jsx` (rota `/atendimento`)

Item de menu no grupo do iFood na `Sidebar.jsx`, com rota correspondente em `App.jsx`. Nova chave
`atendimento` em `MODULOS_OCULTAVEIS` (empresas sem iFood escondem). Consome
`useAuth().empresaAtiva`. Quatro abas:

1. **Fila:** tabela das últimas mensagens (pedido, gatilho, texto, status com badge, horário,
   erro). Filtros por status/direção. Ações `cancelar` (pendente/sugerida) e `reenviar`
   (falha/incerta/expirada, com `window.confirm`). Atualiza a cada 10 s enquanto a aba estiver
   aberta.
2. **Mensagens:** um card por gatilho com toggle `ativo`, textarea do texto, chips clicáveis
   que inserem as variáveis e preview ao vivo (`modelos/preview/`, debounce 400 ms).
3. **Configuração:** chave geral `chat_ativo` em destaque (com aviso de que liga envio real
   para clientes), janela, expiração, tolerância de atraso. Seção IA (Fase 5) desabilitada
   até lá.
4. **Extensão:** status online/offline (`status-extensao/`, a cada 15 s), aviso "aba do Gestor
   oculta, envios atrasados" quando `aba_visivel=false`, versão, seletores com ✓/✗. Quando as
   falhas recentes forem `rota_nao_abriu`, alerta "o iFood pode ter mudado a página; avisar o
   suporte"; tokens (listar, criar mostrando o token **uma vez** num modal com botão copiar,
   revogar). Só `role=admin`: editor JSON de `configuracao-extensao/`. Link para o README de
   instalação.

### Mudanças em `IFood.jsx`

- **Card do pedido:** badge "Atrasado X min" quando `previsao_entrega + tolerância` passou e o
  pedido não está concluído/cancelado. Calcular no frontend com os campos do serializer, sem
  endpoint novo. Sem tooltip nem texto de "aguardando entregador": a ausência de
  `entregador_chegou_em` não é sinal confiável (evento só chega em ~6% dos pedidos).
- **Detalhe do pedido:** seção "Chat" com as `MensagemChat` do pedido em ordem cronológica
  (balões saída/entrada, status miúdo) e campo de envio manual (`mensagens/manual/`, com
  `window.confirm`).
- **Topo da página:** indicador discreto da extensão (online / aba oculta / offline), para a
  equipe perceber quando o Chrome do caixa fechou ou a janela do Gestor foi escondida.

`services.js`: novo objeto `atendimentoApi`, seguindo o padrão dos demais.

### Critérios de aceite da Fase 4

- [x] Todos os fluxos acima funcionando com `empresaAtiva` trocada (Arretado ↔ outra empresa).
- [x] Teste manual com prefixo `"TESTE "` e limpeza depois (o banco é o de produção).
- [x] Build só com aviso prévio ao Fobs (regra do `CLAUDE.md`).
- [x] Estado "aba oculta" e alerta `rota_nao_abriu` na aba Extensão e no `StatusExtensao`
      (corrigido em 20/out, commit `18010bb`).

---

## Fase 5 — Mensagens do cliente + IA

A estrutura das mensagens já foi levantada na Fase 0 (ver
[Seletores validados](#seletores-validados)). Falta só o marcador de não lida **por conversa**
na lista, a coletar com um diagnóstico rápido no início desta fase.

### Leitura (extensão)

- A cada ciclo sem mensagem para enviar, o content script lê o `aria-label` do
  `chatToggleButton`. Casando `/(\d+) mensage(m|ns) não lida/` com N > 0, há conversa
  pendente; isso não exige abrir nada.
- Havendo pendente: abre o painel, acha as conversas não lidas (marcador por item a coletar),
  abre cada uma e lê os últimos 10 balões do `conversationPane`:
  - texto e horário (`HH:MM`) de cada grupo;
  - `autor` pela geometria: direita = `loja`, esquerda = `cliente`; grupo com rótulo `iFood`
    ou com o aviso "Apenas você pode ver essa mensagem" = `sistema`;
  - **inverter a ordem** (o DOM vem da mais nova para a mais antiga).
- Envia para `POST /api/v1/atendimento/extensao/mensagens-recebidas/` com
  `{display_id, mensagens: [...]}`, sendo `display_id` lido do cabeçalho da conversa (o mesmo
  da trava). Depois fecha a conversa.
- Mensagens `sistema` vão no payload (ficam no histórico do CRM), mas o backend nunca as passa
  para a IA nem as usa para detectar a equipe digitando.
- **Efeito colateral importante:** abrir a conversa a marca como lida no Gestor, então a equipe
  perde o badge de não lida do iFood. Por isso a tela de Atendimento passa a ser o lugar onde a
  equipe vê conversas aguardando humano.

### Backend

- `mensagens-recebidas/` resolve o pedido por `display_id` entre as empresas do token, o mais
  recente com `ifood_criado_em` nas últimas 24 h. Grava cada balão como `MensagemChat(direcao=
  'entrada')` com `hash_entrada = sha256(pedido_id|autor|texto|horario_exibido)`, ignorando hash
  repetido. Limitação aceita: o horário só tem minuto, então duas mensagens idênticas do
  cliente no mesmo minuto viram uma. `origem` ganha o valor `sistema` para as mensagens do iFood.
- Balão `autor='loja'` que não corresponde a nenhuma `MensagemChat` enviada é alguém da equipe
  digitando no Gestor: grava como `saida`, `origem='loja_gestor'`, `status='enviada'`, e põe a
  conversa em modo humano.
- Novo model `atendimento.ConversaChat`: `pedido` OneToOne, `modo` (`bot`/`humano`),
  `aguardando_humano` (bool), `ultima_entrada_em`. Modo humano dura até o atendente devolver
  pela tela ou até o pedido concluir.

### 5A — Leitura sem IA (implementada em 01/nov/2026)

Passo 2 da Fase 5A: leitura + gravação + aba Conversas, **sem nenhuma chamada de IA**. Falta deploy
e validação no Gestor real (a extração dos balões foi escrita a partir das observações da Fase 0
e de fixtures; o "Diagnóstico" do popup mostra em `leitura.baloesConversaAberta` o que seria enviado).

- **`ConfiguracaoAtendimento.leitura_chat_ativa`** (default `False`, por empresa). `extensao/config/`
  devolve `leitura_ativa = true` se alguma empresa do token tiver a chave ligada; com tudo desligado a
  extensão não abre conversa nenhuma para ler. O backend também ignora (204) mensagens de empresa com a
  chave desligada. Toggle na aba Configuração, com o aviso de que ler apaga o "não lida" do Gestor.
- **Extensão 1.0.6** (`leitura.js` puro + fluxo em `content.js`):
  - envio tem prioridade: só lê quando `reservar/` devolveu 204 (erro de rede não conta), e no máximo
    **uma conversa por ciclo**;
  - gatilho: N do `aria-label` do `chatToggleButton` > 0. Abre o painel, rola a lista virtual até somar N
    nos contadores (ou o fim), abre o primeiro item com contador, confere o cabeçalho (mesma trava do
    envio), lê os 10 balões mais novos (autor pela geometria; sistema pelo rótulo `iFood` /
    "Apenas você pode ver essa mensagem"; DOM invertido), fecha e envia a `mensagens-recebidas/`;
  - interação humana no meio aborta e fecha o painel; falha de leitura **não** vira falha de fila: vai no
    heartbeat (`ultimo_diagnostico.leitura = {ok, erro, em}`), com espera de 60 s antes de tentar de novo;
  - testes: `node --test extensao-ifood-chat/tests/` (contador, autor, ordem, sistema, em árvore falsa).
- **`POST /extensao/mensagens-recebidas/`** `{display_id, mensagens: [{autor, texto, horario}]}` → só grava,
  204. Pedido = o mais recente com esse `display_id` nas empresas do token com `ifood_criado_em` nas últimas
  24 h; fora disso, 204 sem gravar. Dedup por `hash_entrada = sha256(pedido_id|autor|texto|horario)`
  (`atendimento/conversa.py`). `cliente` → entrada/`cliente` e `aguardando_humano=True`; `sistema` →
  entrada/`sistema`, não mexe no estado; `loja` cujo texto (espaços normalizados) bate com uma saída nossa
  `enviada`/`enviando`/`incerta` é eco e é ignorado, senão alguém da equipe digitou no Gestor: saída/
  `loja_gestor`/`enviada`, conversa em `modo='humano'` e `aguardando_humano=False`. Mensagem manual pelo CRM
  também limpa `aguardando_humano`.
- **`atendimento.ConversaChat`** (pedido OneToOne, `empresa`, `modo` bot/humano, `aguardando_humano`,
  `ultima_entrada_em`). Sem DELETE. `GET /conversas/` (aguardando primeiro; `?aguardando_humano=1`, `?modo=`) e
  `POST /conversas/{id}/devolver/` (modo bot, audita `conversa_devolvida_bot`). O fim do modo humano "ao
  concluir o pedido" fica para a 5B (só importa quando a IA existir).
- **Aba Conversas** em `Atendimento.jsx`: lista com "Aguardando humano" primeiro, histórico do pedido
  (cliente / equipe / aviso do iFood) e botão "Devolver para o bot".
- Limitações aceitas: o horário só tem minuto (duas mensagens idênticas no mesmo minuto viram uma); se o
  texto que o iFood exibe diferir do que enviamos (ex.: emoji normalizado), o eco é tomado por equipe
  digitando e a conversa vai para modo humano (falha segura); a conversa já está marcada como lida no
  Gestor quando o POST falha (a extensão tenta 2×).

### IA: `atendimento/ia_client.py`

HTTP puro via `requests` à API de Messages da Anthropic, **mesmo padrão de
`estoque/claude_client.py`** (sem SDK; `ANTHROPIC_API_KEY` só no ambiente; lança erro próprio
`IAAtendimentoError`, que o chamador captura). Não importa nada de `estoque/`: a configuração
vem de `ConfiguracaoAtendimento`.

- **Nunca chamar a IA dentro do request da extensão.** `mensagens-recebidas/` só grava e
  responde 204. O management command `responder_chat_ia` (cron a cada minuto) processa as
  entradas sem resposta.
- **Sem tool use nesta versão.** O contexto é montado inteiro no prompt:
  - pedido: status legível, itens, `observacao_pedido`, previsão, minutos de atraso, e
    que o entregador chegou, **só quando `entregador_chegou_em` estiver preenchido** (nunca
    afirmar que ele não chegou: o evento só vem em ~6% dos pedidos);
  - `ia_contexto_loja` e `ia_instrucoes_tom`;
  - as últimas 10 `MensagemChat` do pedido.
- **Resposta exigida em JSON puro:**
  `{"acao": "responder" | "transferir", "texto": "...", "motivo": "..."}`.
- **Regras fixas no prompt** (são regras de segurança, não valores de negócio, então podem
  ficar no código):
  - nunca prometer reembolso, desconto, brinde nem prazo que não esteja no contexto;
  - nunca dizer que cancelou ou alterou o pedido: cancelamento é pelo app do iFood;
  - alergênicos só se constarem do contexto, sempre com ressalva;
  - reclamação de produto (errado, faltando, estragado), cliente irritado ou qualquer dúvida
    fora do contexto → `transferir`;
  - nunca afirmar que o entregador não chegou nem deduzir isso de `entregador_chegou_em` nulo
    (o evento só vem em ~6% dos pedidos); sem a informação, dizer que a loja vai verificar ou
    `transferir`;
  - respostas curtas, em português, no tom de `ia_instrucoes_tom`.
- **Destino da resposta, conforme `modo_ia`:**
  - `desligado`: nada; só marca `aguardando_humano=True`.
  - `sugestao` (**primeiro modo a ligar**): cria `MensagemChat(origem='ia', status='sugerida')`.
    O atendente aprova (pode editar o texto) em `POST /mensagens/{id}/aprovar/` → `pendente`,
    `autor`.
  - `automatico`: `responder` vai direto para `pendente`; `transferir` nunca envia e marca
    `aguardando_humano=True`.
  - Conversa em `modo='humano'`: a IA não é chamada.
- Falha da IA (sem chave, timeout, JSON inválido) → `aguardando_humano=True`, log, segue.

### Frontend

- Aba **Conversas** em `Atendimento.jsx`: conversas com `aguardando_humano` primeiro,
  sugestões da IA com botões aprovar/editar/descartar, e botão "devolver para o bot".
- Seção IA da aba Configuração habilitada: `modo_ia`, modelo, tom, contexto da loja.

### Critérios de aceite da Fase 5

- [ ] Mesma mensagem lida duas vezes não duplica.
- [ ] Equipe digitando direto no Gestor põe a conversa em modo humano e a IA para.
- [ ] Testes do `ia_client` com `requests` mockado: JSON válido, inválido, timeout, sem chave.
- [ ] Uma semana em modo `sugestao` antes de qualquer empresa ir para `automatico` (decisão
      operacional, não técnica; registrar no `CHANGELOG.md` quando acontecer).
- [ ] `ANTHROPIC_API_KEY` configurada em produção (pendência atual do `CLAUDE.md`).

---

## Fase 6 — Fechamento

- [ ] `python manage.py test --settings=config.settings_test` inteiro passando.
- [ ] `CLAUDE.md` atualizado: app `atendimento/` na árvore, padrões novos, endpoints, crons
      (`verificar_atrasos_ifood`, `responder_chat_ia`), linhas novas em "O Que NÃO Fazer",
      linha na tabela de status, remoção do WhatsApp de pedidos iFood.
- [ ] Este arquivo com a seção de seletores validados preenchida e "Implementado em ...".
- [ ] Tag anotada + `CHANGELOG.md` (perguntar a versão ao Fobs).

---

## Seletores validados

> Fase 0 feita em 20/out/2026 em duas rodadas (POC v0.1 e v0.2): Gestor real da Arretado,
> Chrome 154, Windows, pedidos #4595, #0567 e #3814. Envio real funcionou; abertura pelo ID
> do pedido funcionou; a trava de conversa errada abortou corretamente.

| Chave | Seletor | Status |
|---|---|---|
| Rota de detalhe | `#/home/order-display/expedition/<ifood_order_id>` | ✅ 20/out (v0.2). Ressalva: a aba já estava nesse pedido; o critério de aceite da Fase 2 confirma a navegação partindo de outra tela |
| `chatToggleButton` | `[data-test-id="CONSUMER_CHAT_REBORN_HEADER_ENTRY_POINT"] button` (10/dez) | ✅ 20/out. O `aria-label` dele **muda**: "Conversas com clientes" sem pendências, "Você tem N mensagens não lidas" com pendências; não usar o aria-label como seletor |
| `closeChatButton` | `span.ifdl-icon-close` | ✅ 20/out (3 ocorrências com detalhes abertos: usar a visível mais próxima do painel) |
| `closeConversationButton` | `[data-testid="close-icon"]` | ✅ 20/out |
| `orderDetailsChatButton` | `[data-test-id="ORDER_DISPLAY_CONSUMER_CHAT_ENTRY_POINT"] button` | ✅ 10/dez (tela nova do pedido). O de 20/out (`CONSUMER_CHAT_REBORN_MESSAGING_ORDER_DETAILS_ENTRY_POINT`) fica como fallback |
| `conversationPane` | `[data-testid="customer-conversation-pane"]` | ✅ 20/out |
| `messageInput` | `textarea[aria-label="Campo de mensagem"]` | ✅ 20/out |
| `sendButton` | `button[aria-label="Enviar mensagem"]:not([data-test-id="ORDER_DISPLAY_CONSUMER_CHAT_ENTRY_POINT"] button)` | ✅ 10/dez. O `:not()` é obrigatório: o botão que abre o chat nos detalhes tem o mesmo `aria-label` |
| Cabeçalho da conversa | `[aria-label^="#"]` subindo a partir de `messageInput` (ex.: `"#3814 Orlando Saboia"`) | ✅ 20/out. Base da trava de conversa errada |
| Título do painel | texto `Conversas` num `h1` dentro de `.sendbird-channel-list` | ✅ 20/out |
| `conversationListScroll` | `[style*="overflow: auto"]` | ✅ 20/out, **só com o painel aberto** |
| `conversationOrderNumber` (lista) | `h2` com texto `#NNNN`; item clicável = ancestral com `position: absolute` (lista virtual) | ✅ 20/out |
| `orderCard` | `[data-testid="card"]` | ✅ existe; ⏳ **formato do número no card não confirmado** (o card não mostra `#NNNN` como texto-folha) |
| Não lidas (total) | `aria-label` do `chatToggleButton` casando `/(\d+) mensage(m|ns) não lida/` | ✅ 20/out (Fase 5) |
| Não lida por conversa | Estrutura + texto (ver abaixo), **nunca classe** | ✅ 01/nov (diagnóstico 1.0.5, Gestor real, #6733, antes/depois de abrir) |

**Tela nova do pedido (10/dez/2026, Web 9.356.1 / Expedição 5.0.8):** o iFood trocou o botão de chat dos
detalhes e todo envio passou a falhar com `rota_nao_abriu`. Consertado só pela configuração remota
(`ConfiguracaoExtensao.seletores`). Extensão 1.0.9: seletores novos embutidos no `selectors.js`; o
`data-test-id` do botão "Conversas" passou para um invólucro (o alvo é o `button` dentro dele); na lista, o
clique é no `h2` "#NNNN" (o invólucro `position:absolute` não abre mais a conversa); a configuração remota é
relida a cada 60 s, inclusive com fila acumulada.

**Marcador de não lida por conversa (diagnóstico 1.0.5, 01/nov/2026, Gestor real, #6733):**
- O item da lista (ancestral `position:absolute` do `h2` "#NNNN") tem 3 colunas: avatar (`img`), centro
  (`h2` número + `h3` nome + linha de preview) e direita (horário "HH:MM").
- **NÃO LIDA** = a coluna da direita tem, além do horário, um `div` cujo texto casa `/^\d+\+?$/`
  (ex.: "3"). O número é a contagem de não lidas da conversa. Lida = só o horário. Detectar por
  estrutura+texto: a coluna é o pai do nó-folha que casa `/^\d{1,2}:\d{2}$/`; **nunca por classe**
  (`sc-xyYTU`, `bHOmIZ` etc. mudam a cada deploy).
- Avisos automáticos do iFood também contam como não lidas (preview "iFood (Mensagem automática)",
  contador 3 na #6733).
- A lista é ordenada pelo horário da última mensagem, não por não lida: a não lida pode estar abaixo da dobra.
- Preview com ícone `ifdl-icon-double-check` = última mensagem é da loja (informativo).
- Com não lidas aparecem os testIds `action-button-badge` e `pending-tag` (**não usar como gatilho**; só anotados).

**Leitura de mensagens (Fase 5), observado no #3814:**
- Cada mensagem é um `span` de texto com um `span` de horário (`HH:MM`) no mesmo grupo.
- **Autor pelo lado da tela:** centro do balão à **direita** do centro do `conversationPane` =
  loja; à **esquerda** = cliente. As classes CSS (geradas, tipo `sc-ePqJEo`) também diferem,
  mas mudam a cada deploy do iFood; usar só a geometria.
- **A ordem no DOM é da mais nova para a mais antiga.** Inverter antes de gravar.
- **Mensagens do sistema do iFood aparecem à esquerda, como se fossem do cliente.** O grupo
  traz um rótulo `iFood` e o aviso `Apenas você pode ver essa mensagem`. Exemplo real:
  "Sua loja demora um pouco pra responder... Taxa de resposta dos chats: 76%, Tempo médio de
  resposta: 1 min". Classificar como `autor='sistema'`: nunca vai para a IA e nunca entra
  no dedup como cliente.
- O chat é construído sobre Sendbird (classe `sendbird-channel-list`).

**Outros fatos:**
- **Duas janelas do Gestor ao mesmo tempo funcionam:** abrir a segunda não derruba a
  primeira. Janela dedicada à extensão é viável (ver Operação).
- A tela de expedição tem as colunas `lane--preparation` e `lane--ready-enRoute-finish`:
  pedidos concluídos continuam visíveis enquanto ficam no Gestor.
- O iFood mede a **taxa de resposta dos chats** da loja (76% e 1 min de tempo médio na
  Arretado em 20/out) e cobra isso por mensagem de sistema. Responder mais rápido, inclusive
  com a IA da Fase 5, melhora esse indicador.

---

## Operação

- A extensão só funciona com **Chrome aberto no Gestor web, logado**. Gestor desktop ou Android
  não servem.
- **A aba designada precisa ficar visível na tela:** janela própria do Chrome, aba em primeiro
  plano nela, janela não minimizada e, no Windows, não totalmente coberta por outra janela
  (o Chrome trata janela coberta como oculta). Escondida, a extensão continua funcionando, mas
  o Chrome reduz o ciclo para ~1 por minuto e o CRM mostra o aviso. Num monitor só, deixar a
  janela do Gestor num canto, parcialmente visível, já basta.
- Desativar a suspensão automática e o bloqueio de tela do computador que roda a extensão
  nos horários de operação.
- A aba designada pode ficar em qualquer tela do Gestor: a extensão navega pelo ID do pedido.
- **Recomendado (confirmado na Fase 0: o Gestor aceita duas janelas):** uma janela do Chrome
  dedicada à extensão, que ninguém usa, e outra para a equipe operar. A pausa por interação
  humana continua valendo como proteção caso alguém mexa na janela da extensão.
- Instalação nesta versão: "Carregar sem compactação" em `chrome://extensions`. Publicação na
  Chrome Web Store (não listada) fica para depois.

## Riscos conhecidos

- **O iFood muda o HTML sem aviso.** Mitigação: seletores remotos, diagnóstico no heartbeat e
  status visível no CRM.
- **Termos de uso do Portal do Parceiro não verificados** quanto a automação da interface.
  Outras empresas operam assim abertamente, mas isso não é garantia. Ler antes de vender como
  recurso para outros clientes Ortex.
- **Entrega no máximo uma vez:** em falha no meio do envio, a mensagem fica `incerta` em vez de
  arriscar duplicar. Alguma mensagem pode não chegar; nenhuma chega em dobro.
- **Ler conversas tira o badge de não lida do Gestor** (Fase 5). Ver acima.
- **Aba escondida atrasa os envios** (throttling de timers do Chrome). É um risco operacional,
  não técnico: mitigado pela regra de janela visível e pelo aviso no CRM.
- **Incidente de 22/out/2026 — `painel_nao_abriu` em massa.** 238 falhas em 48 h (desde 20/out
  16:35, mais fortes em horário comercial), com Gestor coberto por outra janela. Os passos mostram a
  rota navegando e o botão de chat **clicado**, mas `campo de mensagem não apareceu` (5 s) e
  `título "Conversas" não apareceu` (4 s); mensagens iguais saíam normalmente com o Gestor visível.
  Causa provável: `waitUntil` conferia, dormia 150 ms e desistia pelo relógio sem conferir de
  novo — com a aba coberta/oculta o Chrome estica os `setTimeout` (~1 s; ~60 s no *intensive
  throttling*) e a espera estourava com o elemento já na tela. **Não confirmada** (só inferida dos
  passos). Correções (extensão 1.0.4): `espera.js` confere sempre depois do último sleep e só
  desiste após ≥ 3 conferências; erro da rota prevalece sobre o da lista; e o backend repete
  falhas pré-envio até `max_tentativas`. Aba oculta deve ficar lenta, não falhar.

## Fora do escopo

- WhatsApp para pedidos iFood (removido nesta feature; PDV e Eventos seguem com Z-API).
- Responder avaliações do iFood via Review API (feature separada, futura).
- Disputas/negociação com análise de imagem (feature separada, futura).
- Aviso interno de atraso por WhatsApp para a equipe (só badge no CRM nesta versão).
- Atraso de pedidos `TAKEOUT`.
- **Correção do vínculo de cliente por telefone no polling.** `_criar_pedido()` usa o
  `localizer`/0800 como se fosse telefone e casa `Cliente` por sufixo de 8 dígitos, o que pode
  vincular o pedido ao cliente errado. Não afeta esta feature (as mensagens usam
  `cliente_nome` do próprio pedido, não o CRM), mas merece correção própria.

---

## O Que NÃO Fazer

- Não fazer HTTP dentro do signal de `PedidoIFood`: o signal só grava `MensagemChat`.
- Não criar `MensagemChat` de saída fora de `atendimento/servico.py::enfileirar()`.
- Não devolver `incerta` para `pendente` automaticamente; reenvio é sempre uma mensagem nova
  criada por humano. `falha` só volta sozinha quando o erro está em `ERROS_REPETIVEIS` (nada foi
  entregue), `tentativas < max_tentativas` e a mensagem não expirou — nunca `excecao`/`modo_seguro`.
- Não reescrever `waitUntil` da extensão como "confere, dorme, desiste pelo relógio": sempre conferir
  depois do último sleep e exigir um mínimo de conferências (`espera.js`).
- Não deixar a extensão processar mensagens em paralelo nem reservar mais de uma por vez.
- Não reservar sem `select_for_update(skip_locked=True)`.
- Não liberar CORS no Django para `gestordepedidos.ifood.com.br`; a rede da extensão passa pelo
  background.
- Não gravar o token da extensão em texto puro; só o SHA-256.
- Não usar `TokenExtensaoAuthentication` fora de `/extensao/`, nem `TokenAuthentication` de
  usuário dentro.
- Não deixar um token ver fila ou pedidos de empresa fora de `token.empresas`.
- Não hardcodar nome de loja nos textos padrão; sempre `{loja}`.
- Não re-renderizar texto de mensagem já enfileirada; o texto é snapshot na criação.
- Não colocar responsabilidade nova no `ifood_polling` (atraso e IA são crons próprios).
- Não criar campo não-nulo em `PedidoIFood`, e não deployar migration de `ifood` sem reiniciar
  `arretado-polling`.
- Não usar `chrome.alarms` para o loop de 5 s (mínimo de 30 s no MV3); o relógio é do content
  script.
- Não tratar aba oculta como erro nem parar o ciclo por isso; sinalizar via heartbeat e seguir
  no ritmo que o Chrome permitir.
- Não escolher a aba que processa pela aba em foco; só a aba designada reserva mensagens.
- Não registrar listeners do Chrome dentro de callbacks ou funções async no background.
- Não seguir para o passo seguinte do fluxo sem confirmar que a tela anterior abriu
  (`painel_nao_abriu` em vez de procurar conversa na tela errada).
- Não escrever no campo de mensagem sem antes conferir que o número no cabeçalho da conversa
  aberta é o `display_id` da mensagem. Na dúvida, aborta.
- Não localizar card de pedido por `includes` sobre os dígitos do texto do card; sempre pelo
  rótulo exato `#NNNN`.
- Não usar o `aria-label` do `chatToggleButton` como seletor (ele muda com as não lidas); só
  como fonte da contagem de não lidas.
- Não tratar mensagem do sistema do iFood (rótulo `iFood` / "Apenas você pode ver essa
  mensagem") como mensagem do cliente nem como equipe digitando.
- Não confiar na ordem do DOM para a cronologia das mensagens; ela vem invertida.
- Não clicar em nada na página no diagnóstico do heartbeat; ele só testa seletores.
- Não ligar `leitura_chat_ativa` em migration/seed, e não abrir conversa para ler com a chave desligada.
- Não ler conversa antes de esvaziar a fila de envio (`reservar/` 204), nem mais de uma por ciclo.
- Não detectar "não lida" por classe CSS nem por `action-button-badge`/`pending-tag`: só estrutura + texto
  (contador na coluna do horário).
- Não reportar falha de leitura como falha de `MensagemChat`: vai no heartbeat (`leitura`).
- Não chamar IA dentro de `mensagens-recebidas/`; ele só grava.
- Não permitir que a IA cancele, altere pedido ou prometa compensação; regras fixas no prompt.
- Não usar o SDK `anthropic`; `requests` puro, como em `estoque/claude_client.py`.
- Não importar `estoque.claude_client` nem `estoque.ConfiguracaoIA` no atendimento.
- Não ligar `modo_ia='automatico'` como padrão em nenhuma empresa.
- Não ligar `chat_ativo` em migration, seed ou default; é decisão do usuário na tela.
- Não implementar DELETE em `MensagemChat`, `ModeloMensagemChat` ou `TokenExtensao`.
