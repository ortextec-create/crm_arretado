# Arretado Doces — CRM Proprietário

> Arquivo lido automaticamente pelo Claude Code em toda sessão.
> Última atualização: 01/nov/2026 (Fase 5A: leitura de mensagens do cliente, ext. 1.0.6) · 28/out/2026 — Atendimento iFood (chat via extensão de Chrome) com Fases 0-4 concluídas (Fase 2 aceita em 20/out, extensão 1.0.2), rodando no container `gestor-bot` com watchdog e alerta de extensão offline (28/out) (ver `ATENDIMENTO_IFOOD.md`); Cobrança ativa em prod (ver `COBRANCA.md`). O histórico de
> implementação de cada feature grande (fases, decisões, bugs encontrados, datas de deploy) vive nos specs
> dedicados (`MULTIEMPRESA.md`, `FINANCEIRO.md`, `BRINDES_PERMUTAS.md`, `Contrato.md`, `FRETE.md`,
> `backup.md`, `IFOOD_RECEITA_DASHBOARD.md`, `COBRANCA.md`, `ATENDIMENTO_IFOOD.md`) e na memória do Claude Code (`MEMORY.md` e
> arquivos `project_*.md`) — este arquivo documenta só o estado atual e as regras vigentes. Se precisar do
> "porquê" de uma decisão antiga, procure lá antes de perguntar ao usuário.

---

## Visão Geral

CRM proprietário para a **Arretado Doces** — confeitaria em Teresina/PI, Brasil.
Gerencia clientes, pedidos, múltiplos canais de venda, orçamentos/eventos, catálogo de produtos e precificação.

- **Backend:** Django 4.2 + DRF · Python
- **Frontend:** React + Vite · CSS Modules
- **Banco:** PostgreSQL (prod e dev local via Docker)
- **Deploy:** Gunicorn (`arretado.service`) + Nginx · Ubuntu 24 · VPS `root@2.25.142.171`
- **Código:** `git@github.com:ortextec-create/crm_arretado.git`
- **URL prod:** https://arretado.ortex.solutions
- **Caminho VPS:** `/var/www/crm_arretado/`

---

## Estrutura de Pastas

```
arretado/                        ← raiz Django
├── config/
│   ├── settings.py              ← INSTALLED_APPS: clientes, ifood, pdv, pedidos, eventos, usuarios, notificacoes, fichas, estoque, relatorios, dashboard, financeiro, manutencao, empresas, cobranca, atendimento
│   ├── urls.py                  ← rotas: /api/v1/, /api/v1/versao/, /api/v1/ifood/, /api/v1/pdv/, /api/v1/eventos/, /api/v1/notificacoes/, /api/v1/fichas/, /api/v1/estoque/, /api/v1/relatorios/, /api/v1/dashboard/, /api/v1/financeiro/, /api/v1/manutencao/, /api/v1/cobranca/, /api/v1/atendimento/
│   ├── logging_config.py        ← `montar_logging(log_dir, nivel)` — dict de `settings.LOGGING` (ver LOGGING.md)
│   ├── versao.py                ← `obter_versao()` — versão via `git describe --tags --always --dirty`, cacheada por processo (`lru_cache`) — ver "Versão do Sistema"
│   ├── views.py                 ← `VersaoView` (APIView, AllowAny)
│   └── wsgi.py
├── empresas/                    ← Multi-Empresa (ver MULTIEMPRESA.md) — model Empresa (multi-tenant
│   │                               por linha), consumido por ifood/, usuarios/, financeiro/,
│   │                               dashboard/, relatorios/ — falta só cadastrar a MANGAIO de fato
│   ├── models.py                ← Empresa (cnpj único quando preenchido, `padrao` — exatamente uma
│   │                               True via UniqueConstraint condicional, `ativo`, 12 campos de cor
│   │                               hex `cor_*` opcionais — vazio herda o token CSS, 3 logos + 1
│   │                               timbre (preparatório, nenhum PDF lê ainda), `modulos_ocultos`
│   │                               JSONField — Sidebar.jsx esconde itens de menu listados aqui) ·
│   │                               `Empresa.get_padrao()` — nunca resolver por id fixo em código
│   └── views.py                 ← EmpresaViewSet (CRUD sem DELETE/PUT — inativar é `ativo=False`,
│                                    audita create/update) + action `branding-login` (AllowAny)
├── clientes/                    ← CRM de clientes
│   ├── models.py                ← Cliente (rg/rg_orgao_emissor/nacionalidade/profissao/estado_civil
│   │                               opcionais no cadastro, exigidos só na emissão de Contrato — ver
│   │                               Contrato.md), Endereço, TagCliente
│   └── views.py                 ← inclui action `historico` (GET /clientes/{id}/historico/ —
│                                    histórico de PEDIDOS, não confundir com auditoria)
├── ifood/                       ← integração iFood · multi-empresa desde a Fase 1 do
│   │                               MULTIEMPRESA.md (1 ConfiguracaoIFood por empresa/merchant, nunca
│   │                               foi singleton)
│   ├── models.py                ← ConfiguracaoIFood (+ FK `empresa` PROTECT), PedidoIFood (+ FK
│   │                               `empresa` PROTECT, denormalizada — snapshot no momento da
│   │                               criação), ItemPedidoIFood, EventoPollingIFood
│   ├── ifood_client.py          ← IFoodClient — sempre instanciado com a ConfiguracaoIFood da
│   │                               empresa do pedido em questão
│   ├── polling_worker.py        ← run_polling()/_processar_config()/_criar_pedido() (grava
│   │                               `empresa = config.empresa` no pedido criado)
│   └── management/commands/ifood_polling.py
├── pedidos/                     ← espelho unificado (só leitura)
│   ├── models.py                ← PedidoUnificado (+ FK `empresa` PROTECT, `null=True` — iFood
│   │                               propaga a empresa do PedidoIFood; PDV/Eventos são mono-empresa e
│   │                               sempre gravam `Empresa.get_padrao()`, nunca id fixo)
│   └── apps.py                  ← registra signals do iFood e PDV no ready()
├── pdv/                         ← PDV próprio
│   ├── models.py                ← CategoriaProduto, Produto (+ segmento/foto/tipo
│   │                               fabricado|revenda|kit com custo polimórfico, `preco_para()` por
│   │                               faixa, `modo_estoque`), ItemKit, FaixaPreco (quantidade_minima+
│   │                               canal), DadosFiscaisProduto (prepara NFC-e futura), PedidoPDV,
│   │                               ItemPedidoPDV (+ `natureza` venda/brinde/permuta — ver
│   │                               BRINDES_PERMUTAS.md), TaxaEntregaBairro, ConfiguracaoEntrega
│   │                               (singleton, frete padrão)
│   ├── urls.py                  ← inclui taxas-entrega/ e configuracao-entrega/
│   ├── management/commands/listar_candidatos_revenda.py ← só leitura, lista produtos "fabricado"
│   │                               sem FichaTecnica vinculada (candidatos a virar "revenda")
│   └── signals.py               ← espelha PedidoPDV → PedidoUnificado
├── eventos/                     ← gestão de eventos/encomendas + orçamentos + contratos
│   ├── models.py                ← Orcamento, ItemOrcamento (+ natureza), Evento, ItemEvento (+
│   │                               natureza), LocalEvento, Contrato (snapshot, CTR-0001... — ver
│   │                               Contrato.md), AditivoContrato (snapshot, ADT-0001..., emitido
│   │                               quando o Evento muda de valor depois do Contrato já emitido —
│   │                               ver Contrato.md § 9), ConfiguracaoContrato (singleton),
│   │                               ConfiguracaoAlertaEvento (singleton), TelefoneAlertaEvento,
│   │                               AlertaEventoEnviado, ImagemInspiracao (galeria — FK opcional a
│   │                               Orcamento OU a Evento, exatamente um dos dois via
│   │                               CheckConstraint), PagamentoEvento (Evento.sinal_pago sempre
│   │                               derivado via `recalcular_sinal_pago()`, nunca gravado direto).
│   │                               Orcamento/Evento têm tipo_entrega/local/endereco_avulso/
│   │                               bairro_entrega/taxa_entrega (ver FRETE.md).
│   │                               `Evento.observacoes_cozinha` — orientações internas de produção,
│   │                               só sai no resumo de cozinha, nunca client-facing.
│   │                               Criação/edição/status/item de Orçamento e Evento exigem login e
│   │                               são auditados (`AuditoriaCreateMixin`/`UpdateMixin`/`StatusMixin`)
│   │                               — exceção oportunista só em `converter_em_evento`/
│   │                               `enviar_whatsapp` (AllowAny, captura o ator quando o token vier)
│   ├── pdf_orcamento.py         ← ReportLab canvas cru, 1 página (tabela de itens via
│   │                               `platypus.Table.drawOn()`). "CONDIÇÕES COMERCIAIS" é lista fixa
│   │                               no código. Item com `natureza != 'venda'` ganha rótulo no nome e
│   │                               `preco_unit` riscado (`<strike>`)
│   ├── pdf_contrato.py          ← ReportLab Platypus multi-página — texto/cláusulas sempre de
│   │                               `ConfiguracaoContrato.get()` + snapshot do Contrato, nunca
│   │                               hardcoded. Mesmo tratamento de brinde/permuta na tabela "ANEXO 1"
│   ├── pdf_aditivo.py           ← PDF curto do Termo Aditivo (reaproveita paleta/helpers de
│   │                               pdf_contrato.py) — lê só do snapshot gravado em AditivoContrato
│   │                               (itens_snapshot + totais), nunca do Evento ao vivo
│   ├── pdf_resumo_cozinha.py    ← PDF operacional interno (Platypus, sem timbre) — itens agrupados
│   │                               por categoria via `itertools.groupby`, nunca reordenar em Python
│   │                               depois; item sem categoria cai em "Outros", sempre por último.
│   │                               Nunca expõe preço. Caixa "ORIENTAÇÕES PARA A COZINHA" quando
│   │                               `observacoes_cozinha` preenchido. `?imagens=1` inclui folha
│   │                               separada com imagens de inspiração (PageBreak). Todo texto livre
│   │                               passa por `xml.sax.saxutils.escape()` antes de virar `Paragraph`
│   ├── management/commands/alertar_eventos.py ← cron diário: alerta a equipe (WhatsApp) sobre
│   │                               Evento com saldo pendente perto da data e sobre entrega próxima
│   └── views.py                 ← OrcamentoViewSet (converter-em-evento, gerar-contrato, imagens/,
│                                    itens/{id}/editar/, historico/) + EventoViewSet (pagamentos/,
│                                    gerar-contrato — reemite com dados atuais do evento, diferente do
│                                    de Orçamento —, gerar-aditivo, historico/) + ContratoViewSet +
│                                    AditivoContratoViewSet (só leitura + pdf/enviar-whatsapp, mesmo
│                                    padrão de ContratoViewSet — ver Contrato.md § 9) +
│                                    ConfiguracaoContratoViewSet + ConfiguracaoAlertaEventoViewSet +
│                                    TelefoneAlertaEventoViewSet
├── cobranca/                     ← Régua de Cobrança de Eventos — WhatsApp ao cliente + ligações da
│   │                               equipe (spec completa em `COBRANCA.md`, 7 fases, 0-6 implementadas).
│   │                               Fala com o CLIENTE; não confundir com `eventos/management/
│   │                               commands/alertar_eventos.py` (fala com a EQUIPE, independente)
│   ├── models.py                 ← ConfiguracaoCobranca (singleton, nasce `ativo=False`,
│   │                                `ativo_desde` read-only — gravado pela view no PATCH que vira
│   │                                True), EtapaRegua (`dias` relativo a `data_evento`, `tipo`
│   │                                sempre derivado de `limite_lembrete`, nunca gravado; sem DELETE),
│   │                                PausaCobranca (`pausado_ate` sempre no futuro, `vigente` é
│   │                                property derivada, sem PATCH/DELETE — encerrar só via
│   │                                `encerrar/`), LigacaoCobranca (imutável, sem PATCH/PUT/DELETE),
│   │                                EnvioCobranca (log imutável — `tipo`/`dias_etapa`/`rotulo_etapa`
│   │                                são snapshot; `UniqueConstraint` condicional por
│   │                                evento+etapa+data_evento_referencia garante no máximo 1 envio/
│   │                                pulo por etapa por data do evento; `falha` nunca ocupa a vaga)
│   ├── mensagens.py               ← `render()` via `re.sub()` — nunca `str.format()`/`format_map()` ·
│   │                                `montar_contexto()`/`contexto_ficticio()` · `validar_texto()`
│   │                                (levanta 400) · `variaveis_invalidas()` (sem efeito colateral,
│   │                                usada pela prévia AllowAny)
│   ├── regua.py                   ← motor da régua, funções puras recebendo `hoje` por parâmetro
│   │                                (nunca `timezone.localdate()` interno — testável) ·
│   │                                `STATUS_ELEGIVEIS = ('confirmado','em_producao','pronto',
│   │                                'entregue')` · `decidir_do_dia()` devolve no máximo 1 envio +
│   │                                lista de pulos, nunca envia/grava nada sozinho ·
│   │                                `eventos_elegiveis()` usa `annotate(F())`, nunca a property
│   │                                Python de saldo
│   ├── management/commands/enviar_cobrancas.py ← cron diário (09:30) · `--dry-run`/`--evento`/
│   │                                `--data` (`--data` só com `--dry-run`) · no máximo 1 WhatsApp
│   │                                por evento por dia · `time.sleep(intervalo_envio_segundos)`
│   │                                entre envios reais
│   └── views.py                   ← ConfiguracaoCobrancaViewSet (singleton) + EtapaReguaViewSet
│                                     (sem PUT/DELETE, action `preview/` AllowAny sem efeito
│                                     colateral) + FilaCobrancaView/LinhaDoTempoView (APIView,
│                                     presentation-only — reusam `regua.py` pra fase/próxima ação,
│                                     nunca reimplementam a decisão) + EnvioCobrancaViewSet (só
│                                     leitura) + LigacaoCobrancaViewSet (sem update/destroy — cria
│                                     pausa automaticamente quando `atendeu+prazo_pagamento+pausar`,
│                                     dispara `ligacao_nao_atendida` quando `atendeu=False`) +
│                                     PausaCobrancaViewSet (sem update/destroy, action `encerrar/`
│                                     — criar pausa nova sempre encerra a vigente anterior na mesma
│                                     `transaction.atomic()`)
├── atendimento/                  ← Atendimento iFood — mensagens automáticas/manuais no chat do pedido, via
│   │                               extensão de Chrome que opera o Gestor de Pedidos web (spec em
│   │                               `ATENDIMENTO_IFOOD.md`; fases 0-4 concluídas, 2 aceita em 20/out, 5-6 pendentes).
│   │                               Fala com o CLIENTE do pedido iFood (substitui o
│   │                               WhatsApp de pedido iFood, removido de `ifood/views.py`)
│   ├── models.py                 ← ConfiguracaoAtendimento (1 por empresa, `get(empresa)`, `chat_ativo`
│   │                                nasce False), ConfiguracaoExtensao (singleton — seletores/tempos
│   │                                remotos da extensão), ModeloMensagemChat (1 por empresa+gatilho,
│   │                                padrões em `modelos_padrao.py`, sem DELETE), ConversaChat (Fase 5A — modo bot/humano + `aguardando_humano` por pedido, sem DELETE), MensagemChat (fila de
│   │                                saída + registro de entrada, sem DELETE; `UniqueConstraint` condicional
│   │                                → 1 automática por gatilho por pedido), TokenExtensao (só SHA-256)
│   ├── conversa.py               ← Fase 5A: `registrar_baloes()` grava as mensagens lidas pela extensão (dedup por
│   │                                `hash_entrada`, eco das nossas saídas ignorado, equipe digitando → `ConversaChat`
│   │                                `modo='humano'`). Só grava, nunca chama IA
│   ├── servico.py                ← `enfileirar()` — ÚNICO ponto de criação de MensagemChat de saída
│   ├── signals.py                ← post_save de PedidoIFood → só grava MensagemChat (nunca HTTP)
│   ├── render.py                 ← `renderizar()` função pura, `str.replace`, snapshot na criação
│   ├── authentication.py         ← TokenExtensaoAuthentication (header `X-Extensao-Token`), só em /extensao/
│   ├── management/commands/      ← verificar_atrasos_ifood (cron a cada minuto) · verificar_extensao (cron */5, alerta WhatsApp
│   │                                da equipe se a extensão ficar offline com trabalho pendente) · gerar_token_extensao
│   └── views.py                  ← endpoints /extensao/ (config, heartbeat, fila/reservar, fila/{id}/resultado)
│                                    + CRM (configuracao, modelos, mensagens, status-extensao, tokens)
├── extensao-ifood-chat/          ← extensão Chrome MV3 (v1.0.9, fora do Django, carregada sem compactação). `leitura.js`
│                                    = funções puras da leitura de mensagens (Fase 5A), testes em `tests/` (`node --test`).
│                                    background.js (toda a rede + aba designada + badge), content.js
│                                    (relógio, fluxos de abrir conversa, trava de conversa errada),
│                                    selectors.js (fallback), popup.* — ver README da pasta
├── infra/gestor-bot/             ← container Docker `gestor-bot` (Chromium + Xvfb + noVNC, 127.0.0.1:6080) que roda a
│                                    extensão na VPS, sem PC na loja. supervisord (autorestart) + `watchdog-chromium.sh`
│                                    (mata Chromium sem resposta na porta 9222) + HEALTHCHECK — ver README da pasta
├── arretado-ifood-chat-poc/      ← POC v0.2 da extensão, só referência histórica (calibração da Fase 0)
├── avaliacoes/                   ← Avaliações iFood — sincroniza reviews pela API oficial, sugere resposta com IA
│   │                               (`API_IA` no `.env`), fila de aprovação na tela Avaliações (spec em `AVALIACOES.md`).
│   │                               `ConfiguracaoAvaliacoes` por empresa: `sincronizacao_ativa` e `modo` (desligado/
│   │                               sugestao/auto) nunca ligados por migration/seed. Envio só por `servico.py::enviar_resposta()`
│   ├── sincronizacao.py          ← `sincronizar()` — upsert por `review_id`, últimos 8 dias · botão "Sincronizar agora" (admin)
│   └── management/commands/      ← sincronizar_avaliacoes (cron */30) · responder_avaliacoes (cron */5, gera sugestão/envia
│                                    conforme `modo`) · crons ativos em prod desde 28/dez/2026, modo `sugestao`
├── usuarios/                    ← gestão de usuários + RBAC + autenticação real por token +
│   │                               vínculo multi-empresa (ver MULTIEMPRESA.md)
│   ├── models.py                ← Usuario (auth_token, gerar_token(), `empresas` M2M →
│   │                               empresas.Empresa, `empresa_ativa` FK SET_NULL,
│   │                               `preferencia_tema` choices empresa/neutro_claro/neutro_escuro)
│   ├── authentication.py        ← TokenAuthentication (lê "Authorization: Token <valor>")
│   ├── permissions.py           ← IsAdminRole (reusado por auditoria/)
│   └── views.py                 ← login/logout (devolve empresas/empresa_ativa/preferencia_tema
│                                    "efetivos", com fallback pra empresa padrão),
│                                    definir-empresa-ativa/ + preferencia-tema/, CRUD auditado
├── auditoria/                   ← log de auditoria + presença
│   ├── models.py                ← LogAuditoria (usuario FK SET_NULL + snapshot do nome, acao,
│   │                               detalhes JSON) · PresencaEdicao (heartbeat de "quem está
│   │                               vendo/editando agora")
│   ├── utils.py                 ← `registrar()` — único ponto de escrita, nunca lança exceção ·
│   │                               `ator_ou_none()` — pra actions oportunistas
│   ├── mixins.py                ← AuditoriaDestroyMixin (traduz ProtectedError em 400 amigável) ·
│   │                               CreateMixin/UpdateMixin (só campos alterados) ·
│   │                               StatusMixin (chamado manualmente em cada action de status)
│   └── views.py                 ← LogAuditoriaViewSet (só leitura, IsAdminRole) ·
│                                    PresencaHeartbeatView (POST presenca/, janela de 40s)
├── notificacoes/                ← WhatsApp via Z-API
│   ├── models.py                ← HistoricoMensagem · ConfiguracaoWhatsApp (singleton, inclui
│   │                               `validade_orcamento_dias`)
│   ├── zapi_client.py           ← enviar_texto()/enviar_documento()/status_conexao() · resolve
│   │                               número canônico via phone-exists · lança ZAPIError
│   ├── servico.py               ← `notificar()`/`notificar_documento()` — nunca chamar zapi_client
│   │                               direto fora daqui
│   ├── views.py                 ← MensagemViewSet
│   └── management/commands/lembrar_aniversarios.py
├── fichas/                      ← Catálogo, Fichas Técnicas e Precificação
│   ├── models.py                ← MateriaPrima, FichaTecnica, ItemFichaTecnica, ParametrosNegocio
│   │                               (singleton), SnapshotPrecos
│   ├── views.py                 ← MateriaPrimaViewSet, FichaTecnicaViewSet,
│   │                               ParametrosNegocioViewSet, SnapshotPrecosViewSet,
│   │                               AjusteLinearView (ajuste em lote filtra por
│   │                               `pdv.CategoriaProduto` de verdade, nunca mais
│   │                               `Produto.segmento` — parâmetro `categoria`, `'todos'` é a única
│   │                               opção especial; `arredondar_preco_mercado()` arredonda o preço
│   │                               final pro múltiplo de R$0,10 mais próximo, `ROUND_HALF_EVEN` nos
│   │                               empates exatos; preview com `?formato=excel|pdf` antes de
│   │                               confirmar, nunca aplica nada; aplicação — snapshot + update em
│   │                               massa + auditoria — sempre dentro de `transaction.atomic()`),
│   │                               DesfazerAjusteView
│   ├── urls.py                  ← router + ajuste-linear/ + desfazer-ajuste/<id>/
│   └── management/commands/importar_planilha.py  ← popula BD a partir do .xlsx
├── estoque/                     ← controle de estoque de insumos e produtos + produção + alertas +
│   │                               importação de nota fiscal
│   ├── models.py                ← MovimentoEstoque (ledger, fonte única da verdade),
│   │                               Producao (executar() debita insumo/credita produto),
│   │                               ConfiguracaoEstoque (singleton), TelefoneAlertaEstoque,
│   │                               AlertaEstoqueEnviado, ConfiguracaoIA (singleton),
│   │                               ImportacaoNotaFiscal, ItemNotaImportada (staging)
│   ├── signals.py               ← débito automático de estoque na venda (PedidoPDV confirmado,
│   │                               PedidoIFood CONFIRMED, Evento entregue) — idempotente via
│   │                               existence check em `origem_tipo`/`origem_id`
│   ├── extracao_nota.py         ← cascata: extrair_xml() (determinístico) → extrair_texto_pdf()
│   │                               (heurística best-effort) → extrair_ia() (fallback multimodal,
│   │                               nunca lança exceção) → resolver_materia_prima() (fuzzy match)
│   ├── claude_client.py         ← chamada HTTP pura (requests, sem SDK) à API Claude
│   └── views.py                 ← MovimentoEstoqueViewSet, RegistrarCompraView,
│                                    AjusteInventarioView, ProducaoViewSet, ConfiguracaoEstoqueViewSet,
│                                    TelefoneAlertaEstoqueViewSet, ConfiguracaoIAViewSet,
│                                    ImportacaoNotaFiscalViewSet (create() roda a cascata,
│                                    editar-item/, confirmar/, descartar/)
├── relatorios/                  ← relatórios consolidados por canal — multi-empresa desde a Fase 5
│   │                               do MULTIEMPRESA.md
│   ├── views.py                 ← RelatorioIFoodView (resumo + agrupado por dia/mês, export
│   │                               Excel/PDF — só canal iFood) + ProdutosMaisVendidosView (ranking
│   │                               cross-canal iFood+PDV+Eventos, export Excel/PDF) + RelatorioEventosView
│   │                               (lista de Eventos no período + resumo + agrupado por dia/mês,
│   │                               export Excel/PDF — mono-empresa, só retorna dado quando a
│   │                               empresa resolvida é a matriz ou 'todas', mesmo gate de
│   │                               `mono_empresa_habilitado` de `ProdutosMaisVendidosView`) +
│   │                               RelatorioCatalogoView (lista `pdv.Produto` com preço e
│   │                               `quantidade_estoque` atual — lido direto do campo denormalizado,
│   │                               nunca somado do ledger; mesmos filtros de tela — busca,
│   │                               categoria, tipo, ativo/inativo —, export Excel/PDF, vive no menu
│   │                               Catálogo, não em Relatorios.jsx) · as 4 de export aceitam
│   │                               `?empresa=<id>`/`?empresa=todas`, exceto Catálogo (sem FK
│   │                               empresa, é catálogo único)
│   └── urls.py                  ← ifood/, produtos-mais-vendidos/, eventos/, catalogo/
├── dashboard/                    ← dashboard multi-canal (só leitura, sem models próprios) —
│   │                               multi-empresa desde a Fase 5 do MULTIEMPRESA.md
│   ├── views.py                 ← DashboardResumoView (agrega PedidoUnificado + PagamentoEvento/
│   │                               Evento num único JSON) · aceita `?empresa=<id>`/`?empresa=todas`
│   ├── tests.py
│   └── urls.py                  ← resumo/
├── financeiro/                  ← Contas a Pagar/Receber + ledger de caixa (spec completa em
│   │                               FINANCEIRO.md) + Fase 4 do multi-empresa (ver MULTIEMPRESA.md)
│   ├── models.py                ← CategoriaFinanceira (compartilhada, sem seed), ContaBancaria (+
│   │                               FK `empresa` PROTECT), Fornecedor (compartilhado),
│   │                               ConfiguracaoFinanceira (1 linha por empresa,
│   │                               `get(empresa)`), TelefoneAlertaFinanceiro (compartilhado),
│   │                               MovimentoFinanceiro (ledger, `empresa` é property que delega
│   │                               pra `conta.empresa`), ContaPagar (valor_pago/status derivados,
│   │                               FK `recorrente` opcional), ContaReceber (idem, só existe pra
│   │                               iFood modo 'repasse' ou lançamento manual), DespesaRecorrente
│   │                               (dias_vencimento JSONField), AlertaFinanceiroEnviado,
│   │                               SaldoConferido (snapshot de saldo, sem edição)
│   ├── signals.py               ← bate no ledger no fluxo normal de venda (PDV confirmado, iFood
│   │                               CONCLUDED, PagamentoEvento pago) + estorno automático em
│   │                               cancelamento/remoção — nunca cria ContaBancaria sozinho
│   ├── management/commands/gerar_contas_recorrentes.py ← cron diário, idempotente pela
│   │                               UniqueConstraint(recorrente, data_vencimento)
│   ├── management/commands/alertar_vencimentos.py ← cron diário
│   └── views.py                 ← CategoriaFinanceiraViewSet/ContaBancariaViewSet/
│                                    FornecedorViewSet, MovimentoFinanceiroViewSet (só leitura +
│                                    manual/), ConfiguracaoFinanceiraViewSet,
│                                    TelefoneAlertaFinanceiroViewSet, ContaPagarViewSet
│                                    (baixa/cancelar/resumo), ContaReceberViewSet (baixa/resumo),
│                                    DespesaRecorrenteViewSet (sem DELETE), SaldoConferidoViewSet
│                                    (só GET/POST), FluxoCaixaView. Todos aceitam
│                                    `?empresa=<id>`/`?empresa=todas`
├── manutencao/                  ← Backup do banco (pg_dump) + mídia (tarfile), envio pro Backblaze
│   │                               B2 via rclone + alerta de falha via WhatsApp (spec completa em
│   │                               backup.md)
│   ├── models.py                ← ConfiguracaoBackup (singleton), TelefoneAlertaBackup
│   ├── views.py                 ← ConfiguracaoBackupViewSet + TelefoneAlertaBackupViewSet
│   └── management/commands/
│       ├── fazer_backup.py      ← pg_dump -Fc + tarfile de media/ + rotação local + rclone pro B2
│       │                           + rotação remota — nunca notifica (sucesso ou falha)
│       └── verificar_backup.py  ← checa idade/tamanho do backup mais recente, alerta WhatsApp se
│                                   desatualizado/ausente/corrompido — sem dedup, decisão consciente
└── manage.py

arretado-crm/                    ← raiz React
└── src/
    ├── api/
    │   ├── client.js            ← axios base
    │   └── services.js          ← clientesApi, tagsApi, ifoodApi, pdvApi, pedidosApi, eventosApi,
    │                               locaisEventoApi, orcamentosApi, contratosApi, aditivosApi,
    │                               configContratoApi,
    │                               alertasEventoApi, notificacoesApi, usuariosApi (inclui
    │                               definirEmpresaAtiva/preferenciaTema), authApi (login/logout/me
    │                               + atualizarCache), fichasApi, taxasEntregaApi, configEntregaApi,
    │                               relatoriosApi, dashboardApi, auditoriaApi, presencaApi,
    │                               estoqueApi, financeiroApi, empresasApi, cobrancaApi, atendimentoApi, sistemaApi (versao)
    ├── utils/
    │   ├── auditoriaResumo.js   ← ACAO_LABEL/ACAO_COR/dataFmt/resumo — reusado pela aba
    │   │                           "Histórico" no modal de Orçamento/Evento
    │   └── tema.js              ← `aplicarCoresEmpresa(empresa)` (mapeia os 12 campos de cor pros
    │                               tokens CSS de index.css, sempre via setProperty/removeProperty),
    │                               `aplicarModoNeutro(modo)`, `aplicarTema()` — ver MULTIEMPRESA.md
    ├── hooks/
    │   └── useAuth.jsx          ← AuthProvider/useAuth — user (cache em localStorage, única
    │                               exceção do projeto) + login/logout + `empresas`/`empresaAtiva` +
    │                               `trocarEmpresa(id)`/`definirPreferenciaTema(tema)` + useEffect
    │                               que aplica tema/título/favicon sempre que `user` muda
    ├── pages/
    │   ├── Login.jsx            ← busca `empresasApi.brandingLogin()` no mount, aplica via
    │   │                           `aplicarCoresEmpresa()` — sem seletor, sempre tema da empresa
    │   │                           `padrao=True`
    │   ├── EscolherEmpresa.jsx  ← rota própria pós-login com 2+ empresas vinculadas, fora do
    │   │                           AppLayout (sem sidebar)
    │   ├── Dashboard.jsx        ← agrega dashboardApi.resumo() + clientesApi (recentes) · consome
    │   │                           `useAuth().empresaAtiva`/`empresas`, chip "Todas as empresas" ·
    │   │                           `matrizView` decide o layout (visão não-matriz esconde
    │   │                           PDV/Eventos e troca "A receber" por "Repasse iFood a receber")
    │   ├── Clientes.jsx / ClienteDetail.jsx / Tags.jsx
    │   ├── Usuarios.jsx         ← CRUD + permissões + checkbox de vínculo de empresa
    │   ├── IFood.jsx / PDV.jsx
    │   ├── CatalogoPDV.jsx      ← catálogo do PDV (gestão de produtos para venda)
    │   ├── Catalogo.jsx         ← catálogo geral (grid de cards, foto, segmento, canais) · botões de
    │   │                           export Excel/PDF no header (`relatoriosApi.catalogo()`), mesmos
    │   │                           filtros da tela
    │   ├── FichasTecnicas.jsx   ← composição de ingredientes por produto
    │   ├── CentralPrecos.jsx    ← precificação (matérias, ajuste linear, semáforo, parâmetros) ·
    │   │                           ajuste em lote filtra por `CategoriaProduto` real (não mais
    │   │                           `segmento`), preview exportável em Excel/PDF antes de confirmar
    │   ├── Estoque.jsx          ← 4 abas: Insumos, Produtos, Produção, Movimentações + modais
    │   │                           Registrar Compra, Ajuste de Inventário, Configurações
    │   ├── Relatorios.jsx       ← 2 abas: "Por Canal (iFood)" (export Excel/PDF) e "Produtos Mais
    │   │                           Vendidos" (ranking cross-canal, só tela) · filtro "Empresa"
    │   ├── Financeiro.jsx       ← 5 abas: Contas a Pagar (+ Recorrentes), Contas a Receber, Fluxo
    │   │                           de Caixa, Categorias, Configurações · consome
    │   │                           `useAuth().empresaAtiva`/`empresas` (mesmo contexto global da
    │   │                           Sidebar — diferente do seletor local de IFood.jsx, anterior à
    │   │                           Fase 2 do multi-empresa)
    │   ├── Eventos.jsx / Orcamentos.jsx (botão "Emitir Contrato"; Eventos.jsx também tem "Emitir
    │   │                               Aditivo", só visível quando `evento.aditivo_disponivel`) ·
    │   │                               Eventos.jsx mostra `CobrancaBadge` no financeiro do modal
    │   │                               quando há saldo em aberto
    │   ├── Cobranca.jsx         ← régua de cobrança de Eventos (ver COBRANCA.md), 2 abas: Fila de
    │   │                           cobrança (resumo + filtros + tabela + modais Ligação/Pausa/
    │   │                           Retomar + gaveta de linha do tempo) e Régua e mensagens (eixo
    │   │                           visual, editor de etapa com prévia via `etapas/preview/`,
    │   │                           mensagens especiais, config geral) · aceita deep-link
    │   │                           `location.state.openEventoId` (mesmo padrão do `openPedidoId`
    │   │                           do iFood em ClienteDetail.jsx) pra abrir a gaveta direto
    │   ├── Atendimento.jsx      ← rota /atendimento, 5 abas: Fila (cancelar/reenviar), Conversas (Fase 5A — histórico por pedido, "devolver para o bot"), Mensagens (modelos
    │   │                           com preview), Configuração (`chat_ativo`, `leitura_chat_ativa`), Extensão (status, tokens, config
    │   │                           JSON só admin) · IFood.jsx ganha badge "Atrasado X min", seção Chat no
    │   │                           detalhe e `StatusExtensao` no topo
    │   ├── Locais.jsx           ← cadastro de LocalEvento
    │   ├── TaxasEntrega.jsx     ← taxas por bairro + frete padrão (ver FRETE.md)
    │   ├── Notificacoes.jsx / Configuracoes.jsx / Vinculacoes.jsx
    │   └── Empresas.jsx         ← lista + modal criar/editar (12 swatches de cor, upload de logos
    │                               + timbre), rota /empresas (Administração, role=admin) · seção
    │                               "Módulos visíveis no menu" (checkboxes de MODULOS_OCULTAVEIS)
    ├── components/
    │   ├── layout/
    │   │   ├── AppLayout.jsx
    │   │   ├── Sidebar.jsx      ← filtra `NAV` por `empresaAtiva.modulos_ocultos` — puramente
    │   │   │                      cosmético, `App.jsx` continua registrando todas as rotas
    │   │   ├── Topbar.jsx       ← topbar por página — projeto não tem chrome compartilhado além
    │   │   │                      da Sidebar
    │   │   ├── EmpresaSwitcher.jsx  ← pill no rodapé da Sidebar, só com 2+ empresas no contexto
    │   │   └── SeletorTema.jsx      ← segmented control de 3 ícones (empresa/claro/escuro), rodapé
    │   │                              da Sidebar, sempre visível
    │   ├── ui/                  ← Btn, Modal, Spinner, Avatar etc. · PresencaAtiva.jsx (badge
    │   │                           "Fulano também está vendo isso agora", heartbeat a cada 15s)
    │   ├── atendimento/
    │   │   └── StatusExtensao.jsx ← indicador online/aba oculta/offline da extensão (`status-extensao/`)
    │   └── cobranca/
    │       └── CobrancaBadge.jsx ← status leve da régua pra 1 Evento (lê `fila/?evento=<id>`,
    │                               sem lógica de régua no componente), usado em Eventos.jsx e
    │                               ClienteDetail.jsx (histórico, canal 'eventos')
    ├── index.css                ← tokens do design system (`:root`) — ver Padrões Obrigatórios
    ├── temas.css                ← blocos `:root[data-theme="neutro-claro"]`/`"neutro-escuro"` —
    │                               identidade do produto Ortex, não de cliente
    └── App.jsx                  ← rotas do frontend — inclui /escolher-empresa (fora do AppLayout)
```

---

## Padrões Obrigatórios

### Backend
- **`CsrfExemptMixin`** em todos os ViewSets (padrão estabelecido no projeto)
- **Canais de venda = apps Django separados** (`ifood/`, `pdv/`, futuramente `anotaai/`)
- **`PedidoUnificado` é espelho** — nunca escrito diretamente por views. Alimentado exclusivamente por signals (`post_save`) dos apps de canal
- **Signals dentro de try/except** — nunca falham o fluxo principal
- **Cron + management commands** em vez de Celery
- Número do pedido PDV: `PedidoPDV.proximo_numero()` — sequencial com zero-fill
- Itens do PDV: snapshot de nome e preço no momento da venda
- **Z-API WhatsApp:** configurado via `.env` (`ZAPI_INSTANCE_ID`, `ZAPI_TOKEN`, `ZAPI_CLIENT_TOKEN`) com fallback pro banco (`ConfiguracaoWhatsApp`). `notificacoes/zapi_client.py` resolve o número canônico via `phone-exists`, lança `ZAPIError`. Sempre usar `notificacoes/servico.py` (`notificar()`/`notificar_documento()`) — nunca chamar `zapi_client` direto em views ou signals
- **`ConfiguracaoWhatsApp` é singleton** — sempre via `.get()`. `GET/PATCH /notificacoes/configuracao/` exigem login (GET expõe credenciais Z-API em texto puro); PATCH audita `config_whatsapp_alterada` (credenciais mascaradas como `"***"` no log)
- **`fichas.ParametrosNegocio` é singleton** — sempre via `.get()`. `PATCH /fichas/parametros/1/` exige login e audita
- **`FichaTecnica` → `pdv.Produto`** é FK fraca via `produto_pdv_id` (IntegerField, não ForeignKey)
- **`SnapshotPrecos`** é gravado automaticamente antes de qualquer `AjusteLinear` com `confirmar=True`. Aplicar/desfazer exigem login e auditam; preview (`confirmar=false`) continua `AllowAny`
- **`pdv.ConfiguracaoEntrega` é singleton** — sempre via `.get()`. `PATCH /pdv/configuracao-entrega/1/` exige login e audita
- **`pdv.TaxaEntregaBairro`** é a tabela configurável de bairro→taxa usada por PDV e Orçamentos/Eventos. Nunca hardcodar frete — ver `FRETE.md`
- **`pdv.Produto.tipo`** (`fabricado`/`revenda`/`kit`) define de onde vem o custo (propriedade polimórfica): `fabricado` ← `FichaTecnica.custo_total_unitario`; `revenda` ← `materia_prima_origem.custo_unitario` (só preenchível se `tipo == 'revenda'`); `kit` soma `custo * quantidade` de cada `ItemKit`. `margem_desejada_pct` só sugere preço, nunca substitui `preco`
- **`pdv.ItemKit`** não pode conter kit-de-kit (`componente.tipo == 'kit'` rejeitado no model e no serializer)
- **`pdv.FaixaPreco`** guarda preço por quantidade mínima e canal opcional. `Produto.preco_para(quantidade, canal)` resolve: faixa do canal > faixa geral > `preco` base. Nunca hardcodar desconto no frontend. **Preço dinâmico no carrinho** (PDV, Eventos — novo/detalhe —, Orçamentos — novo item e edição, ver `PDV.jsx`/`Eventos.jsx`/`Orcamentos.jsx`) — item recém-adicionado ou com quantidade alterada busca `preco_para()` de novo em vez de manter o preço de tabela fixo, refletindo a faixa em tempo real
- **`pdv.DadosFiscaisProduto`** é opcional, aninhado e gravável via `ProdutoSerializer.dados_fiscais` — prepara NFC-e futura, ainda não consumido por integração fiscal real
- **Estoque** controla saldo físico de 3 naturezas: `MateriaPrima`, `Produto` fabricado (`modo_estoque`: `'estoque'` mantém saldo via `Producao`, `'sob_encomenda'` debita insumo direto na venda) e `Produto` revenda (sempre `'estoque'`). Kit nunca tem saldo próprio — sempre virtual, decrementa `ItemKit` recursivamente. **Política de saldo negativo: sempre permitido** — nenhuma venda/produção/ajuste é bloqueada por saldo insuficiente, o sistema só alerta
- **`estoque.MovimentoEstoque` é o ledger — fonte única da verdade.** Todo movimento passa por `MovimentoEstoque.registrar()` (nunca `.objects.create()` direto), que valida exatamente 1 de `materia_prima`/`produto`, calcula `saldo_posterior` dentro de `transaction.atomic()` com `select_for_update()`. `tipo_movimento='ajuste_inventario'` é o único caso onde `quantidade` é o saldo absoluto, não delta. `registrar()` quantiza `quantidade` (3 casas) e `custo_unitario_snapshot` (4 casas) antes de gravar — sem isso, `full_clean()` derruba o movimento com `ValidationError` quando o consumo calculado sai com mais casas decimais do que o `DecimalField` aceita
- **`estoque.Producao.executar()`** só é permitida quando a `FichaTecnica` tem `produto_pdv_id` vinculado a um Produto com `modo_estoque == 'estoque'` — debita insumo proporcionalmente e credita o produto, tudo via `MovimentoEstoque.registrar()` na mesma transação
- **Débito Automático de Estoque** (`estoque/signals.py`, `EstoqueConfig.ready()`) — 3 signals `post_save` (sender como string): `PedidoPDV` em `'confirmado'`; `PedidoIFood` em `'CONFIRMED'` (match por nome via fuzzy `iexact`→`icontains`, sem correspondência só loga warning); `Evento` em `'entregue'`. Todos checam `MovimentoEstoque.objects.filter(origem_tipo=..., origem_id=...).exists()` antes de debitar — idempotência obrigatória (`post_save` dispara em todo `.save()`). Estorno automático em cancelamento pós-débito é fora de escopo (ajuste manual de inventário cobre o caso)
- **Alertas de Estoque Baixo** (`ConfiguracaoEstoque.get()`, `TelefoneAlertaEstoque`, `AlertaEstoqueEnviado`) — cron diário `alertar_estoque_baixo` notifica só telefones internos sobre item com `quantidade_estoque < estoque_minimo`
- **Importação de Nota Fiscal** — `POST /api/v1/estoque/notas/` (é o `create()` padrão, **não** `/notas/importar/`) roda a cascata `extrair_xml()` → `extrair_texto_pdf()` → `extrair_ia()` (`estoque/claude_client.py`, precisa de `ANTHROPIC_API_KEY`). Cada camada devolve `None` em vez de lançar exceção; se as 3 falharem, `metodo_extracao='falhou'` e a revisão é manual. Cada camada também captura `fornecedor_cnpj`/`fornecedor_nome` do emitente. Fuzzy match de `resolver_materia_prima()` **nunca cria `MateriaPrima` automaticamente** — sempre marca `status_match='revisar'`. `ImportacaoNotaFiscal`/`ItemNotaImportada` são staging — nenhum `MovimentoEstoque` é gravado até `POST /notas/{id}/confirmar/`, que rejeita (400) item pendente de revisão
- **Nota Fiscal → ContaPagar** (`ImportacaoNotaFiscalViewSet._gerar_conta_pagar_da_nota()`, chamado depois de `confirmar()` já gravar os movimentos) — se `ConfiguracaoFinanceira.get().nota_gera_conta_pagar`, cria `ContaPagar` (`origem='nota_fiscal'`, `OneToOneField` pra `ImportacaoNotaFiscal`) com `categoria=None` sempre (extração não determina categoria contábil — usuário categoriza depois via PATCH). Fornecedor resolvido por CNPJ exato → nome `iexact` → nome `icontains` (só resultado único) → cria novo; sem nome/CNPJ, `fornecedor=None`
- **`estoque.ConfiguracaoIA`** é singleton — `extracao_ia_ativa`/`modelo`/`timeout_segundos`. `ANTHROPIC_API_KEY` nunca fica no model/banco, só em variável de ambiente (key da Ortex)
- **`eventos.ConfiguracaoContrato` é singleton** — sempre via `.get()`. Nunca hardcodar cláusula numérica no gerador de PDF — ver `Contrato.md`. `PATCH` exige login e audita
- **`eventos.Contrato`** é snapshot gravado na emissão — valores nunca recalculados ao reabrir
- **Versão do modelo e dados da empresa por contrato** — `Contrato.modelo_versao` e `Contrato.dados_emissao` (cópia da `ConfiguracaoContrato`, gravada no `save()` da criação). PDF, aditivo e prazos/multas de um contrato existente usam `contrato.config_emissao()`, **nunca** `ConfiguracaoContrato.get()`. Texto de modelo novo ganha gerador/versão própria; o gerador de um modelo já assinado não muda. Os itens do Anexo 1 ainda são lidos ao vivo do Evento/Orçamento
- **Alertas de Evento** (`ConfiguracaoAlertaEvento.get()`, `TelefoneAlertaEvento`, `AlertaEventoEnviado`) — cron diário `alertar_eventos`: (1) pagamento pendente a partir de `dias_antes_pagamento` dias antes (usa `F()` em queryset, não a property Python `saldo_restante`); (2) aviso de entrega a partir de `dias_antes_entrega`, só `tipo_entrega='entrega_local'`. Repetem por `repetir_*_dias`, controlado por `AlertaEventoEnviado`. Texto fixo no código, só dias/intervalo/telefones configuráveis. Nunca notificar o cliente, só a equipe
- **Emissão de contrato** (`POST /eventos/orcamentos/{id}/gerar-contrato/`) só com `Orcamento.status == 'aprovado'` e exige CPF/RG/nacionalidade/profissão/estado civil do cliente — ver `Contrato.md`. Exige login e audita `contrato_emitido`. `POST /eventos/{id}/gerar-contrato/` (`EventoViewSet`) reemite um Contrato NOVO com os dados ATUAIS do evento (nunca substitui o existente) — útil quando o evento já divergiu do orçamento que o gerou
- **`eventos.AditivoContrato`** (spec completa em `Contrato.md` § 9) — snapshot imutável emitido quando um Evento com Contrato já emitido tem valor/itens alterados a pedido do cliente antes do evento acontecer (`POST /eventos/{id}/gerar-aditivo/`, exige login, audita `aditivo_emitido`). Rejeita (400) evento sem contrato, evento `cancelado`/`entregue`, ou quando `Evento.valor_total` não mudou desde o contrato/último aditivo (`_valor_referencia_contrato()` — nunca comparar direto contra `Contrato.valor_total`, tem que considerar o último aditivo já emitido). Nunca reler itens/totais ao vivo do Evento pra reimprimir um aditivo já emitido — sempre do `itens_snapshot`/campos `*_novo` gravados nele. `AditivoContratoViewSet` só leitura + `pdf/`/`enviar-whatsapp/` (audita `aditivo_enviado`), mesmo padrão de `ContratoViewSet`
- **`eventos.ImagemInspiracao`** — galeria interna (nunca no PDF/WhatsApp), FK opcional a `Orcamento` OU `Evento` (`CheckConstraint` garante exatamente um). Quando o Evento tem `orcamento_origem`, imagem nova vai pro **Orçamento** de origem, nunca duplica a galeria — `EventoViewSet.adicionar_imagens`/`EventoDetailSerializer.get_imagens_inspiracao` resolvem a mesma regra
- **`MEDIA_URL`/`MEDIA_ROOT`** configurados em `config/settings.py` (`/media/`). Nginx tem `location /media/` próprio — qualquer novo `ImageField`/`FileField` já reaproveita essa infra
- **Cuidado com `prefetch_related` + criação de objeto relacionado na mesma request**: se uma view faz `get_object()` sobre queryset com `prefetch_related('algo')` e cria/deleta relacionado via `Model.objects.create(fk=obj, ...)` (sem passar pelo manager `obj.algo`), o cache do prefetch fica stale e `recalcular_totais()`/serializer leem o valor velho — **persistindo** total errado no banco, não só exibindo errado. Sempre chamar `obj.refresh_from_db()` antes de serializar (já corrigido em várias actions de item/imagem/pagamento — bug real recorrente, checar sempre que criar endpoint novo que recalcula total a partir de coleção prefetched)
- **`FichaTecnica.custo_ingredientes`** usa `sum(..., Decimal('0'))` com `start` explícito — nunca tirar. `sum()` de iterável vazio devolve `int 0`, e `0 / rendimento` em Python 3 é *true division* (vira `float`), que explode `TypeError` ao somar com `Decimal` (bug real já corrigido)
- **`auditoria.mixins.AuditoriaDestroyMixin`** — usar em qualquer novo `ModelViewSet` com DELETE auditado (traduz `ProtectedError` em 400 amigável). Combinar com `TokenAuthentication` + `IsAuthenticated` na action `destroy`
- **`AuditoriaCreateMixin`/`UpdateMixin`/`StatusMixin`** — hoje só em `OrcamentoViewSet`/`EventoViewSet`. Para usar `UpdateMixin` num `update()` já customizado, a view precisa chamar `self.perform_update(serializer)` em vez de `serializer.save()` direto. `StatusMixin.log_mudanca_status()` não é automático — chamar manualmente após cada `.save()` de mudança de status
- **`auditoria.PresencaEdicao`** é polling REST (não WebSocket — projeto roda só Gunicorn/WSGI síncrono, sem Channels/Redis/ASGI). Só informativo, não é trava/lock de edição
- **`ifood.ConfiguracaoIFood` não é singleton de verdade** (`.objects.first()`) — `destroy()` sempre bloqueado (405), pra nunca perder credencial de produção
- **`eventos.PagamentoEvento`** — `comprovante` é `FileField` opcional (multipart). `Evento.sinal_pago` **nunca** é gravado direto — sempre via `recalcular_sinal_pago()`. O sinal informado na criação/conversão vira um `PagamentoEvento` inicial, não seta o campo diretamente
- **Edição de Orçamento**: `update()` só permite PATCH/PUT quando `status` é `rascunho`/`enviado` — depois é imutável (mesma filosofia de `Contrato`)
- **Brindes e Permutas** (spec completa em `BRINDES_PERMUTAS.md`, feature completa) — campo `natureza` (`venda`/`brinde`/`permuta`, default `venda`) em `ItemOrcamento`/`ItemEvento`/`ItemPedidoPDV`, granularidade por item. `save()` zera `preco_total` quando `natureza != 'venda'`, `preco_unit` continua o preço de tabela (referência riscada no PDF). `recalcular_totais()` dos 3 já soma sem filtro — efeito cascateia sozinho. `converter_em_evento` propaga `natureza` — sem isso, brinde vira venda cobrada no evento. `financeiro/signals.py` tem guard de valor `<= 0`. `ProdutosMaisVendidosView` filtra `natureza='venda'` em PDV/Eventos (iFood não tem o campo). PDFs mostram o item com rótulo + preço riscado, nunca omitem a linha. Ao somar `preco_total` em `create()` de serializer com itens aninhados, sempre usar `item.preco_total` (valor persistido pelo `save()`), nunca uma variável local `preco_unit * quantidade` (bug real já corrigido em `eventos/serializers.py`)
- **Resumo de Cozinha** (`GET /eventos/{id}/resumo-cozinha/`) — ver `eventos/pdf_resumo_cozinha.py` acima. `EventoListSerializer.n_imagens_inspiracao` existe só pra o frontend decidir se pergunta "incluir imagens?" antes de imprimir
- **Criação/edição/status/item de Orçamento e Evento exigem login** — único motivo é garantir que sempre exista um ator no log de auditoria; `converter_em_evento`/`enviar_whatsapp` continuam `AllowAny` (oportunistas)
- **`dashboard/` é um app só-leitura, sem models** — `DashboardResumoView` só agrega dados que já existem em `pedidos.PedidoUnificado` e `eventos.Evento`/`PagamentoEvento`. A receita de **Eventos** no dia vem exclusivamente de `PagamentoEvento` pago com `data_pagamento` de hoje — nunca de `Evento.valor_total` nem status de entrega. Já `ticket_medio.eventos` é a exceção (usa `valor_total` dos entregues nos últimos 30 dias)
- **`relatorios.ProdutosMaisVendidosView`** — ranking cross-canal (iFood+PDV+Eventos), só venda de fato concretizada (exclui Orçamentos, que são cotação). Agrupa por nome normalizado (`unicodedata`), nunca por `pdv.Produto` (iFood não tem FK pra Produto). Export Excel/PDF respeita o mesmo `limit`/`ordenar` da tela; PDF usa página paisagem quando mais de 1 canal selecionado
- **`relatorios.RelatorioEventosView`** — lista de `Evento` no período (todos os status, sem excluir `cancelado` — o usuário decide o que fazer com eles na tela/export) + resumo + agrupado por dia/mês, mesmo padrão de export Excel/PDF do `RelatorioIFoodView`. Filtra por `Evento.data_evento` (não `criado_em`). "Valor recebido" é sempre `Evento.sinal_pago` (campo já derivado via `recalcular_sinal_pago()`) — nunca soma ao vivo de `PagamentoEvento` nem `Evento.valor_total`. Eventos é mono-empresa (sem FK própria) — usa o mesmo gate `mono_empresa_habilitado = empresa is None or empresa.padrao` de `ProdutosMaisVendidosView`, devolvendo queryset vazia quando a empresa resolvida não é a matriz
- **Módulo Financeiro** (spec completa em `FINANCEIRO.md`) — `ContaPagar`/`ContaReceber` são obrigação projetada; `MovimentoFinanceiro` é o ledger, fonte única da verdade. **Nenhum valor hardcoded** — `CategoriaFinanceira` nasce vazia
- **Financeiro por empresa** (ver `MULTIEMPRESA.md`) — `ContaBancaria`/`ContaPagar`/`ContaReceber`/`DespesaRecorrente` têm FK `empresa` (PROTECT). `ConfiguracaoFinanceira.get(empresa)` — argumento obrigatório, não é mais singleton global. `MovimentoFinanceiro.empresa` é property (`self.conta.empresa`), nunca denormalizar. `CategoriaFinanceira`/`Fornecedor`/`TelefoneAlertaFinanceiro` continuam compartilhados. Sinais de venda resolvem a config da empresa certa (PDV/PagamentoEvento sempre `Empresa.get_padrao()`; iFood usa `pedido.empresa`). Todos os ViewSets aceitam `?empresa=<id>`/`?empresa=todas` via `_resolver_empresa()` (duplicado por app, nunca importado entre apps)
- **`financeiro.MovimentoFinanceiro` é o ledger — fonte única da verdade.** Sempre via `MovimentoFinanceiro.registrar()`, mesmo contrato de `MovimentoEstoque.registrar()`. `UniqueConstraint(origem_tipo, origem_id)` condicional (só `pdv`/`ifood`/`evento_pagamento`) garante idempotência dos signals de venda; baixas de conta e `manual` ficam fora. **Nunca implementar DELETE** — ledger imutável, corrige com movimento manual inverso
- **`financeiro.ContaPagar`** — `valor_pago`/`status` só via `recalcular_valor_pago()`. `cancelar/` só com `valor_pago == 0`. PATCH só com `status == 'pendente'`. `recorrente` é `read_only` — só o cron grava. **Cuidado com ordem de operações na migration**: quando o autodetector gera `AddConstraint` referenciando campo que só existe depois de um `AddField` posterior na mesma migration, ele pode ordenar errado (`FieldDoesNotExist` ao migrar) — sempre conferir a ordem das `operations` quando `makemigrations` cria constraint condicional sobre campo novo
- **`financeiro.ContaReceber`** — só existe pra iFood modo `repasse` ou lançamento manual. `canal` é read-only na API. **Eventos e PDV nunca materializam `ContaReceber`** — saldo de Eventos é sempre dinâmico (`valor_total - sinal_pago`)
- **`financeiro.DespesaRecorrente`** — molde de despesa mensal, `dias_vencimento` JSONField, dia inexistente no mês cai no último dia (nunca rola pro mês seguinte). Sem DELETE — pausar via `ativo=False`
- **`financeiro.ConfiguracaoFinanceira` é singleton por empresa** — sempre via `.get(empresa)`. `conta_padrao_vendas` é o destino dos movimentos automáticos — sem configurar, o signal loga warning e não grava (nunca cria `ContaBancaria` sozinho)
- **Baixa de `ContaPagar`/`ContaReceber`** exige login, cria `MovimentoFinanceiro` + recalcula. Rejeita valor maior que o saldo restante e conta já quitada/cancelada
- **`POST /financeiro/movimentos/manual/`** — único jeito de criar movimento fora dos signals/baixas. Sempre `origem_tipo='manual'`, chama `registrar()` normalmente
- **`GET /financeiro/fluxo-caixa/?dias=N`** (N 1-90) — agregador: realizado do ledger + projetado de `ContaPagar`/`ContaReceber` pendente/parcial + saldos por conta. **Não inclui saldo dinâmico de Evento** (diferente de `contas-receber/resumo/`)
- **Módulo de Backup** (spec completa em `backup.md`) — cron `fazer_backup` (pg_dump + tarfile + rclone pro B2), cron `verificar_backup` alerta sem dedup (decisão consciente — backup quebrado é o único problema invisível até precisar dele). `fazer_backup` nunca notifica. **Restauração é sempre manual**, nunca management command — ver `backup.md` para os comandos de `pg_restore`/`tar`
- **Multi-Empresa** (spec completa em `MULTIEMPRESA.md`, 6 fases — 0-5 implementadas e deployadas, falta só cadastrar a MANGAIO) — `empresas.Empresa` é multi-tenant por linha (FK `empresa`, mesmo banco), nunca schema separado. Exatamente uma `Empresa` tem `padrao=True`, sempre via `Empresa.get_padrao()`. `EmpresaViewSet` sem DELETE/PUT. Credencial de ação de pedido iFood sempre resolvida por `ConfiguracaoIFood.objects.filter(empresa=pedido.empresa)`, nunca `.first()`. `Empresa.modulos_ocultos` é puramente cosmético (Sidebar), nunca controle de acesso. Login nunca bloqueia por falta de vínculo de empresa — cai na empresa padrão via `_empresas_efetivas()`
- **Logging** (spec em `LOGGING.md`) — `config/logging_config.py::montar_logging()`. Console (stderr, vai pro `journalctl`) sempre; arquivos `arretado.log` (≥ `LOG_LEVEL`) e `arretado-erros.log` (só ERROR+) em `LOG_DIR` do `.env` (prod: `/var/log/arretado`). Sem `LOG_DIR`, ou sem permissão de escrita, cai pro console sem quebrar o boot. `WatchedFileHandler` + `logrotate` (`/etc/logrotate.d/arretado`) porque Gunicorn (www-data), polling (www-data) e crons (root) escrevem nos mesmos arquivos. Erro inesperado capturado em `except` é `logger.exception()`; aviso esperado é `logger.warning()`
- **Sentry (opcional)** — `settings.py` só inicializa `sentry_sdk` se `SENTRY_DSN` estiver no `.env` (e nunca durante `manage.py test`); `send_default_pii=False`, `traces_sample_rate=0`, `release` vem de `obter_versao()`. `logger.exception()`/`logger.error()` viram evento automaticamente. Sem DSN = nada muda. DSN deve ser por cliente/instalação (LGPD, produto revendido)
- **Versão do Sistema** (`config/versao.py`) — sempre derivada do Git (`git describe --tags --always --dirty`), nunca mantida à mão. Cada release: tag anotada `vX.Y.Z` + entrada no `CHANGELOG.md`, sempre juntos. Requer `git config --system --add safe.directory /var/www/crm_arretado` (já aplicado em prod) — sem isso, `obter_versao()` cai silenciosamente no fallback `'desconhecida'`
- **Remarcação e Adiamento de Eventos** (spec completa em `ADIAMENTO.md`, fases 0-5, v1.7.0) — mudança de data só via `EventoViewSet.remarcar/` (log imutável `RemarcacaoEvento`) ou `retomar/`; PATCH com `data_evento`/`hora_evento` diferente → 400, e o frontend nem envia esses campos. Status `adiado` mantém a última data; `AdiamentoEvento` (um por adiamento) congela limite e faixa de multa no dia. Retomar sempre volta a `confirmado` e rejeita data após o limite (`fora_do_prazo` → prorrogar, até `prorrogacoes_adiamento_max`). Limite vencido não faz nada sozinho — só alerta (`alertar_adiamentos`, cron 08:45). Encerrar (`adiamento/encerrar/`) cancela o evento e, havendo devolução, cria `ContaPagar` `origem='devolucao_evento'`; multa+retido+devolução têm que somar o pago. **Cálculo do acerto sempre no backend** (`adiamento/simular-encerramento/`, `eventos/adiamento.py`), nunca no frontend. `adiado` fica fora da régua de cobrança, da agenda, do resumo de cozinha e de `alertar_eventos`. Prazos/faixas só em `ConfiguracaoContrato`/`ConfiguracaoAlertaEvento`, nunca hardcoded
- **Régua de Cobrança de Eventos** (spec completa em `COBRANCA.md`) — app `cobranca/`, fala com o
  **cliente** (WhatsApp), nunca com a equipe (isso é `eventos/management/commands/alertar_eventos.py`,
  independente). `ConfiguracaoCobranca` é singleton, sempre via `.get()`, nasce `ativo=False` — deploy
  nunca dispara mensagem sozinho. `ativo_desde` é read-only na API, gravado pela view no PATCH que muda
  `ativo` de False→True (`timezone.localdate()`) — toda nova ativação (inclusive religar depois de
  desligar) atualiza `ativo_desde`, pra nunca despejar etapas atrasadas acumuladas durante o período
  desligado. `EtapaRegua.tipo` é sempre derivado de `ConfiguracaoCobranca.limite_lembrete`
  (`dias <= limite` → lembrete, senão cobrança) — nunca gravado no model; em listas, resolver o limite
  uma vez e passar adiante (`cobranca.regua.tipo_da_etapa()`/`rotulos()`), nunca 1 query por etapa.
  `EnvioCobranca` é o log imutável — `tipo`/`dias_etapa`/`rotulo_etapa` são sempre snapshot do momento
  do envio, nunca recalculados ao reler. `cobranca.regua.decidir_do_dia()` é função pura (recebe `hoje`
  por parâmetro, nunca chama `timezone.localdate()` internamente) e só decide — quem envia/grava é o
  management command `enviar_cobrancas` (cron 09:30) ou as actions síncronas de ligação/pausa. No
  máximo 1 WhatsApp por evento por dia; atraso acumulado despacha só a etapa mais recente, as demais
  viram `EnvioCobranca(status='pulada')` — `falha` nunca ocupa a vaga da `UniqueConstraint`, pra ser
  reenviada no próximo dia. `cobranca.mensagens.render()` usa `re.sub(r'\{(\w+)\}', ...)` — **nunca**
  `str.format()`/`format_map()` (texto com `{}` literal ou chave com `.`/`[` derruba o envio).
  `PausaCobranca` sempre com prazo (`pausado_ate`), nunca indefinida; `vigente` é property derivada
  (`encerrada_em IS NULL AND pausado_ate >= hoje`), nunca uma flag gravada; criar pausa nova sempre
  encerra a vigente anterior do mesmo evento na mesma `transaction.atomic()` (motivo
  `'Substituída por nova pausa'`). `LigacaoCobranca` é imutável — sem PATCH/PUT/DELETE, correção é
  registro novo. Ligação com `atendeu=True` + `prazo_pagamento` + `pausar=true` (default) cria a pausa
  automaticamente; ligação com `atendeu=False` dispara `msg_ligacao_nao_atendida` na hora só se
  `ConfiguracaoCobranca.ativo` + `msg_ligacao_nao_atendida_ativo` + saldo > 0 — falha no WhatsApp nunca
  falha o registro da ligação (`whatsapp_enviado: false` na resposta). `FilaCobrancaView`/
  `LinhaDoTempoView` são apresentação pura sobre o que `regua.py` já decide — nunca reimplementam a
  decisão (fase/próxima ação sempre derivados de `pausa_vigente()`/`tipo_da_etapa()`/`data_da_etapa()`).
  `cobranca.regua.STATUS_ELEGIVEIS = ('confirmado', 'em_producao', 'pronto', 'entregue')` é constante
  própria do módulo, nunca reaproveitada de outro — orçamento e cancelado ficam fora da régua, entregue
  com saldo continua recebendo cobrança
- **Atendimento iFood** (spec completa em `ATENDIMENTO_IFOOD.md`; operação autônoma do `gestor-bot` e alerta de offline na seção própria do spec) — app `atendimento/`, fala com o
  **cliente do pedido iFood** pelo chat do Gestor de Pedidos web, via extensão de Chrome (o iFood não tem
  API de chat). **Pedido iFood não envia mais WhatsApp** (o `cliente_telefone` é 0800/`localizer`): as
  chamadas `_notificar_ifood` saíram de `ifood/views.py`; PDV e Eventos continuam com Z-API. O CRM decide,
  a extensão executa. `ConfiguracaoAtendimento.get(empresa)` — `chat_ativo` nasce `False`, então deployar
  nunca manda mensagem sozinho. `servico.enfileirar()` é o ponto único de criação de `MensagemChat` de
  saída (nunca `.objects.create()` direto); o signal de `PedidoIFood` só grava no banco, nunca faz HTTP,
  e é idempotente (`.exists()` + `UniqueConstraint` condicional: 1 automática por gatilho por pedido).
  Texto é snapshot renderizado na criação (`render.renderizar()`, `str.replace`). **Entrega no máximo
  uma vez:** `reservar/` usa `select_for_update(skip_locked=True)`, uma mensagem por chamada (só `pendente` com
  `proxima_tentativa_em` nulo ou vencido); `enviando` além do lease vira `incerta`; `incerta` NUNCA volta a
  `pendente` sozinha — reenvio é ação humana (`reenviar/`) e cria mensagem NOVA (`origem='manual'`). `falha`
  **antes de enviar** (`ERROS_REPETIVEIS`: rota/painel/conversa não abriu ou errada, interrompido, sem botão)
  volta a `pendente` com espera de 30 s/90 s até `ConfiguracaoExtensao.max_tentativas` (3) e se não expirou;
  `excecao`/`modo_seguro`/erro fora da lista nunca voltam; `passos` acumulam entre tentativas. Na extensão,
  `waitUntil` (`espera.js`) sempre confere depois do último sleep (aba coberta estica timers) `TokenExtensao` guarda só SHA-256
  (token em texto puro aparece uma vez na criação), revogar é `ativo=False`, sem DELETE; a extensão
  autentica com `X-Extensao-Token` só em `/extensao/`, e o token só vê empresas de `token.empresas`.
  Nunca liberar CORS pro iFood: a rede da extensão passa pelo background. **Trava de conversa errada:** a
  extensão lê o `#NNNN` do cabeçalho da conversa aberta e só escreve se bater com `display_id`
  (`conversa_errada`/`conversa_nao_identificada` → falha sem escrever). `entregador_chegou_em`/`coletado_em`
  só chegam em ~6% dos pedidos — nunca deduzir nada da ausência. Atraso é cron próprio
  (`verificar_atrasos_ifood`), nunca dentro do `ifood_polling`; `TAKEOUT` não recebe aviso de atraso

### Frontend
- **Sem `localStorage`** — estado React + context de autenticação *(exceção: `authApi` usa localStorage para sessão)*
- **CSS Modules** — cada página tem seu `.module.css`
- **Variáveis CSS do design system** (`src/index.css`):
  - `--caramelo`/`--caramelo-light`/`--caramelo-pale` (+ `--caramelo-rgb`, `--caramelo-texto`) → cor primária
  - `--bg`/`--bg-alt` → background · `--surface`/`--surface-raised`/`--surface-hover` → cards/tabelas
  - `--border`/`--border-strong`/`--border-accent` → bordas
  - `--texto`/`--texto-sec`/`--texto-muted`/`--texto-faint` → hierarquia de texto
  - `--verde` → positivo · `--danger`/`--warning` → estado (+ `-rgb`)
  - Tema de empresa (ver `MULTIEMPRESA.md`): `--status-{ok,alerta,critico}-{bg,fg}`, badges de canal
    `--canal-{ifood,pdv,eventos}-{bg,fg}`, badges de marca `--badge-{ifood,anotaai}-{bg,fg}` e
    `--whatsapp*` (**nunca** seguem tema de empresa/neutro — identidade de terceiro fixa), tokens de
    sidebar `--sidebar-{bg,border,texto,texto-mut,ativo,ativo-bg}`, `--font-display`/`--font-body`
  - **Nunca perseguir 100% dos hex hardcoded restantes** nos CSS Modules — decisão consciente, só
    converter duplicatas exatas de token já existente; revisitar só se algo ficar ilegível no escuro
- **Sistema de Temas** (ver `MULTIEMPRESA.md`) — três modos, persistidos em `Usuario.preferencia_tema`
  (nunca `localStorage`): **Empresa** (default, `aplicarCoresEmpresa()` — campo vazio sempre
  `removeProperty`, nunca só "pula"), **Claro**/**Escuro** (`data-theme`, paletas estáticas Ortex em
  `temas.css`). Setar cor/tema só via `utils/tema.js`, nunca `document.documentElement.style` direto
  em componente novo
- **Tipografia:** tema de empresa → `'Playfair Display'` em títulos, `'DM Sans'` no corpo · temas neutros → `'Inter'` nos dois
- **Ícones:** Tabler Icons (`ti ti-*`)
- **`services.js`:** um objeto de API por canal — novo canal = novo objeto seguindo o mesmo padrão
- **Busca de cliente CRM**: input com debounce 350ms → `clientesApi.list({ search })` → dropdown → chip com X pra limpar. Nunca `<select>` com todos os clientes pré-carregados
- **Upload de arquivo/imagem via axios**: `api/client.js` fixa `Content-Type: application/json`, não sobrescrito automaticamente com `FormData` — sempre passar `{ headers: { 'Content-Type': undefined } }` na chamada, senão o backend recebe `request.FILES` vazio
- **Lightbox de imagem ampliada**: overlay `position: fixed` (z-index 400, acima do Modal 200), `object-fit: contain`, fecha no clique fora/X — reaproveitar pra qualquer nova galeria
- **Confirmação antes de enviar WhatsApp**: todo `handleEnviar*` abre `window.confirm()` com nome/telefone antes de chamar a API
- **Modal de emitir contrato não fecha sozinho após gerar** — `onGerado` só recarrega, nunca fecha o modal (o usuário fecha explicitamente depois de ver o PDF)
- **Gráfico divergente** (entrada acima/saída abaixo de uma linha base, `Financeiro.jsx` aba Fluxo de Caixa) — reaproveita a estrutura de barra empilhada do gráfico 7 dias do Dashboard, realizado (cor sólida) × projetado (mesma cor, opacity reduzida) — identidade por cor, realizado×projetado por opacidade, nunca o contrário. Reusar em vez de introduzir lib de gráficos nova
- **Teste manual de UI grava no banco de produção** — este projeto não tem banco de dev/staging separado (Vite fala com o Django/Postgres real). Usar prefixo `"TESTE "` e **sempre limpar depois** (via Django shell quando o endpoint não tem DELETE). Confirmar com o usuário antes de `migrate` + `systemctl restart arretado` num app recém-deployado

---

## Status das Fases

| Fase | Descrição | Status |
|---|---|---|
| Fase 1 | CRM de Clientes (cadastro, endereços, tags) | ✅ Concluída |
| Fase 2 | Integração iFood (polling, pedidos, ações) | ✅ Concluída |
| Fase 3 | Histórico unificado de pedidos | ✅ Concluída |
| Fase 3-ext-A | PDV Próprio (backend + frontend) | ✅ Concluída |
| Fase 3-ext-B | Anota AI | 🔲 Pendente |
| Fase 4 | Vinculação manual de pedidos a clientes | ✅ Concluída (`Vinculacoes.jsx`) |
| Orçamentos | Orçamentos pré-evento (ORC-0001) + conversão em Evento + WhatsApp | ✅ Concluída |
| Fase 5 | Dashboard e relatórios | ✅ Concluída (`Dashboard.jsx`) |
| WhatsApp | Notificações via Z-API | ✅ Concluída |
| Usuários | Gestão de usuários + RBAC | ✅ Concluída |
| Catálogo & Precificação | App `fichas/` + 3 telas | ✅ Concluída · dados importados em prod |
| Catálogo — Revenda/Kit/Faixas de Preço | `Produto.tipo`, `ItemKit`, `FaixaPreco`, `DadosFiscaisProduto` | ✅ Concluída |
| Preço Dinâmico no Carrinho | PDV/Eventos/Orçamentos recalculam via `preco_para()` ao montar item | ✅ Concluída (v1.5.6) |
| Central de Preços — Ajuste em Lote por Categoria | Filtro por `CategoriaProduto` real, arredondamento de mercado, export do preview | ✅ Concluída (v1.5.6) |
| Catálogo — Export Excel/PDF | `RelatorioCatalogoView` | ✅ Concluída (v1.5.6) |
| Frete por Bairro | Taxa por bairro no PDV/Orçamentos/Eventos + Locais de Evento | ✅ Concluída (ver `FRETE.md`) |
| Relatórios | Relatório consolidado iFood (resumo, agrupamento, export) | ✅ Concluída (só iFood por enquanto) |
| Produtos Mais Vendidos | Ranking cross-canal por quantidade/valor | ✅ Concluída (export Excel/PDF desde 27/set/2026) |
| Contrato | Emissão a partir de Orçamento aprovado + reenvio WhatsApp | ✅ Concluída (ver `Contrato.md`) |
| Aditivo de Contrato | Documenta alteração de valor/itens de Evento com Contrato já emitido, antes do evento acontecer | ✅ Concluída (14/set/2026, ver `Contrato.md` § 9) |
| Imagens de Inspiração | Galeria anexada ao Orçamento OU Evento | ✅ Concluída |
| Pagamentos Parciais de Evento | `PagamentoEvento`, `sinal_pago` derivado | ✅ Concluída |
| Dashboard Multi-Canal | App `dashboard/` (só leitura) | ✅ Concluída |
| Autenticação Real + Auditoria | Token real + app `auditoria/` cobrindo os itens críticos | ✅ Concluída |
| Auditoria de Criação/Edição/Status + Presença + Histórico no Modal | Extensão da auditoria + heartbeat de presença + aba Histórico | ✅ Concluída |
| Alertas de Evento | Pagamento pendente / entrega próxima via WhatsApp | ✅ Concluída |
| Estoque — Fases 1-5 | Modelos base, entrada/ajuste, produção, débito automático, alertas | ✅ Concluída |
| Estoque — Fases 6-8 | Importação de nota fiscal (XML/PDF/IA) | ✅ Concluída |
| Resumo de Cozinha | PDF operacional A4, `observacoes_cozinha`, folha de imagens opcional | ✅ Concluída |
| Módulo Financeiro | Fases 0-7 de 8 (ver `FINANCEIRO.md`) | 🔄 Falta só a Fase 8 (testes finais) |
| Sistema de Backup | App `manutencao/` (ver `backup.md`) | ✅ Concluída (fases 1-5) |
| Multi-Empresa + Temas | Fases 0-5 de 6 (ver `MULTIEMPRESA.md`) | 🔄 Deployado 24/ago/2026 (v1.5.0) — falta só cadastrar a MANGAIO |
| Brindes e Permutas | Campo `natureza` por item, 5 de 5 fases (ver `BRINDES_PERMUTAS.md`) | ✅ Concluída (v1.5.1) |
| Remarcação e Adiamento de Eventos | Remarcar, adiar sem data, retomar, encerrar com acerto, aditivo de data, alertas (ver `ADIAMENTO.md`) | ✅ Deployado 14/out/2026 (v1.7.0) — falta só revisão jurídica da cláusula de adiamento |
| Atendimento iFood (chat) | Mensagens por status/atraso no chat do pedido via extensão de Chrome, 6 fases (ver `ATENDIMENTO_IFOOD.md`) | 🔄 Fase 5A (leitura das mensagens do cliente, sem IA) implementada em 01/nov (ext. 1.0.6, `ConversaChat`, aba Conversas; `leitura_chat_ativa` nasce desligada; **não deployada**). Fases 0-4 concluídas (cron `verificar_atrasos_ifood` ativo no crontab); Fase 2 (`extensao-ifood-chat/`, v1.0.2) aceita em 20/out; 5 (IA) e 6 pendentes. `chat_ativo` nasce desligado (estado em prod não conferido). Extensão roda no container `gestor-bot` (`infra/gestor-bot/`) com watchdog + alerta `verificar_extensao` (28/out) |
| Avaliações iFood | Sincronização + resposta sugerida por IA + fila de aprovação (ver `AVALIACOES.md`) | ✅ Em prod: sincronização testada manualmente e crons automáticos ativos desde 28/dez/2026 (Arretado Doces, `modo=sugestao` — nada é enviado sem aprovação humana). Mangaio ainda `403` na API |
| Cobrança de Eventos | Régua automática de WhatsApp + ligações da equipe, 7 de 7 fases (ver `COBRANCA.md`) | ✅ Deployada e ativa em prod (`ativo_desde` 09/out/2026, crontab `30 9 * * *`, 3 envios reais até 17/out) |

---

## Pendências Ativas

1. **Anota AI (Fase 3-ext-B)** — criar app `anotaai/` seguindo o padrão de `pdv/`
2. **Fichas técnicas incompletas** — alguns ingredientes com custo zero/sem quantidade na planilha original
3. **PDV Hardware (roadmap):** impressora térmica ESC/POS + caixa registradora (curto prazo) · NFC-e SEFAZ-PI (médio prazo) · TEF integrado (longo prazo)
4. **Relatório de canal (`RelatorioIFoodView`) cobre só iFood** — expandir pra PDV. Eventos já ganhou relatório próprio (`RelatorioEventosView`, 17/set/2026). `ProdutosMaisVendidosView` já cobre os 3 canais e ganhou export Excel/PDF em 27/set/2026 — pendência dele encerrada
5. ~~Logging/observabilidade~~ — resolvido (v1.6.1, ver `LOGGING.md`). Sentry implementado mas inativo — falta criar o projeto e pôr `SENTRY_DSN` no `.env` (decisão do usuário)
6. **Divergência de receita "hoje" entre o card iFood do Dashboard e o menu iFood** — causa raiz identificada, correção pendente de decisão do usuário. Ver `IFOOD_RECEITA_DASHBOARD.md`
7. **Variáveis de ambiente em prod para WhatsApp (Z-API)** — `ZAPI_INSTANCE_ID`/`ZAPI_TOKEN`/`ZAPI_CLIENT_TOKEN` já configuradas
8. **`ANTHROPIC_API_KEY` não configurada em produção** — fallback de IA da importação de nota fiscal cai sempre em `metodo_extracao='falhou'` sem ela (key da Ortex, decisão de negócio)
9. **Cascata "texto de PDF" é heurística best-effort** — sem notas reais de fornecedores pra calibrar o regex, pode não reconhecer DANFEs complexos (cai pra IA automaticamente, nunca trava o fluxo)
10. ~~Cobrança de Eventos — deploy~~ — resolvido: migrado, serviços reiniciados, crontab cadastrado e envio automático ligado desde 09/out/2026 (`enviar_cobrancas --dry-run` validado em 17/out/2026)

---

## Endpoints Principais

```
# Versão do Sistema
GET /api/v1/versao/    ← AllowAny · {versao, commit, commit_data, branch}, derivado de `git describe`

# Clientes
GET/POST             /api/v1/clientes/
GET/PUT/PATCH/DELETE /api/v1/clientes/{id}/        ← DELETE exige login · audita registro_excluido
GET                  /api/v1/clientes/{id}/historico/
GET/POST             /api/v1/tags/                 ← DELETE (/{id}/) exige login · audita registro_excluido

# iFood (multi-empresa — ver MULTIEMPRESA.md)
GET  /api/v1/ifood/pedidos/                       ← aceita ?empresa=<id> (sem parâmetro: todas as empresas)
GET  /api/v1/ifood/pedidos/estatisticas/          ← aceita ?empresa=<id> (default: Empresa.get_padrao())
POST /api/v1/ifood/pedidos/{id}/confirmar/
POST /api/v1/ifood/pedidos/{id}/vincular-cliente/
GET  /api/v1/ifood/config/status/                 ← aceita ?empresa=<id>
DELETE /api/v1/ifood/config/{id}/   ← sempre bloqueado (405) — não é singleton de verdade

# PDV
GET/POST /api/v1/pdv/pedidos/                       ← DELETE (/{id}/) exige login · itens aceitam "natureza" (venda/brinde/permuta, default venda)
GET/POST /api/v1/pdv/produtos/                       ← DELETE (/{id}/) exige login
GET/POST /api/v1/pdv/categorias/                     ← DELETE (/{id}/) exige login
POST     /api/v1/pdv/pedidos/{id}/confirmar/
POST     /api/v1/pdv/pedidos/{id}/concluir/
POST     /api/v1/pdv/pedidos/{id}/itens/
DELETE   /api/v1/pdv/pedidos/{id}/itens/{item_id}/remover/            ← exige login

# Catálogo — tipo de produto, faixas de preço e dados fiscais
GET    /api/v1/pdv/produtos/{id}/preco/?quantidade=&canal=        ← Produto.preco_para()
POST   /api/v1/pdv/produtos/{id}/faixas-preco/
PATCH  /api/v1/pdv/produtos/{id}/faixas-preco/{faixa_id}/
DELETE /api/v1/pdv/produtos/{id}/faixas-preco/{faixa_id}/remover/ ← exige login
POST   /api/v1/pdv/produtos/{id}/itens-kit/                       ← só quando produto.tipo == 'kit'
DELETE /api/v1/pdv/produtos/{id}/itens-kit/{item_id}/             ← exige login
                                                                    ← dados_fiscais aninhado, gravável no PATCH de /pdv/produtos/{id}/

# Frete (ver FRETE.md)
GET/POST/PATCH/DELETE /api/v1/pdv/taxas-entrega/[{id}/]     ← DELETE exige login
GET/PATCH             /api/v1/pdv/configuracao-entrega/1/   ← singleton, PATCH exige login

# Orçamentos
GET/POST      /api/v1/eventos/orcamentos/                               ← POST exige login
GET/PATCH/DELETE /api/v1/eventos/orcamentos/{id}/                       ← PATCH só rascunho/enviado · DELETE exige login (400 se tiver Contrato — PROTECT)
POST          /api/v1/eventos/orcamentos/{id}/enviar/
POST          /api/v1/eventos/orcamentos/{id}/aprovar/
POST          /api/v1/eventos/orcamentos/{id}/recusar/
POST          /api/v1/eventos/orcamentos/{id}/restaurar/
POST          /api/v1/eventos/orcamentos/{id}/converter-em-evento/      ← body opcional "sinal_pago" · AllowAny (oportunista)
POST          /api/v1/eventos/orcamentos/{id}/itens/                    ← aceita "natureza"
PATCH         /api/v1/eventos/orcamentos/{id}/itens/{item_id}/editar/   ← só rascunho/enviado
DELETE        /api/v1/eventos/orcamentos/{id}/itens/{item_id}/remover/
POST          /api/v1/eventos/orcamentos/{id}/imagens/                  ← multipart, campo "imagens"
DELETE        /api/v1/eventos/orcamentos/{id}/imagens/{imagem_id}/remover/
GET           /api/v1/eventos/orcamentos/{id}/pdf/
GET           /api/v1/eventos/orcamentos/{id}/historico/                ← trilha de auditoria (não confundir com clientes/{id}/historico/)
POST          /api/v1/eventos/orcamentos/{id}/enviar-whatsapp/   ← AllowAny (oportunista)
POST          /api/v1/eventos/orcamentos/{id}/gerar-contrato/    ← só status='aprovado' · body: cpf/rg/rg_orgao_emissor/nacionalidade/profissao/estado_civil/endereco_avulso

# Contratos (ver Contrato.md)
GET           /api/v1/eventos/contratos/
GET           /api/v1/eventos/contratos/{id}/
GET           /api/v1/eventos/contratos/{id}/pdf/
POST          /api/v1/eventos/contratos/{id}/enviar-whatsapp/    ← não trava por status (envio inicial e reenvio)
POST          /api/v1/eventos/{id}/gerar-contrato/               ← EventoViewSet — reemite com dados atuais do evento
GET/PATCH     /api/v1/eventos/configuracao-contrato/1/           ← singleton

# Aditivo de Contrato (ver Contrato.md § 9)
POST          /api/v1/eventos/{id}/gerar-aditivo/                ← exige login · 400 sem_contrato/evento_cancelado/evento_entregue/sem_alteracao
GET           /api/v1/eventos/aditivos/
GET           /api/v1/eventos/aditivos/{id}/
GET           /api/v1/eventos/aditivos/{id}/pdf/
POST          /api/v1/eventos/aditivos/{id}/enviar-whatsapp/     ← exige login

# Alertas de Evento
GET/PATCH             /api/v1/eventos/configuracao-alertas/1/       ← singleton
GET/POST              /api/v1/eventos/telefones-alerta/             ← telefones internos, não é o cliente
GET/PATCH/DELETE      /api/v1/eventos/telefones-alerta/{id}/        ← DELETE exige login

# Eventos
GET/POST              /api/v1/eventos/                                  ← aceita "sinal_pago" opcional
GET/PUT/PATCH/DELETE  /api/v1/eventos/{id}/
GET/POST              /api/v1/eventos/locais/
GET/PATCH/DELETE      /api/v1/eventos/locais/{id}/
DELETE                /api/v1/eventos/{id}/itens/{item_id}/remover/
POST                  /api/v1/eventos/{id}/itens/                       ← aceita "natureza"
POST                  /api/v1/eventos/{id}/confirmar/
POST                  /api/v1/eventos/{id}/iniciar-producao/
POST                  /api/v1/eventos/{id}/marcar-pronto/
POST                  /api/v1/eventos/{id}/entregar/
POST                  /api/v1/eventos/{id}/cancelar/
POST                  /api/v1/eventos/{id}/pagamentos/                  ← multipart opcional, campo "comprovante"
DELETE                /api/v1/eventos/{id}/pagamentos/{pagamento_id}/remover/
POST                  /api/v1/eventos/{id}/imagens/                       ← multipart, AllowAny, qualquer status
DELETE                /api/v1/eventos/{id}/imagens/{imagem_id}/remover/
GET                   /api/v1/eventos/{id}/historico/                    ← trilha de auditoria
GET                   /api/v1/eventos/{id}/resumo-cozinha/               ← AllowAny · ?imagens=1 inclui folha separada
GET                   /api/v1/eventos/agenda/

# Notificações WhatsApp
GET  /api/v1/notificacoes/mensagens/
POST /api/v1/notificacoes/mensagens/enviar/
GET  /api/v1/notificacoes/mensagens/status-conexao/
GET/PATCH /api/v1/notificacoes/configuracao/          ← singleton · GET e PATCH exigem login (só aqui GET também restrito)
POST      /api/v1/notificacoes/configuracao/testar/

# Usuários (ver MULTIEMPRESA.md)
GET/POST              /api/v1/usuarios/                  ← aceita "empresas_ids" no POST/PATCH
GET/PUT/PATCH/DELETE  /api/v1/usuarios/{id}/
POST                  /api/v1/usuarios/login/           ← AllowAny — devolve token + empresas/empresa_ativa/preferencia_tema "efetivos"
POST                  /api/v1/usuarios/logout/
POST                  /api/v1/usuarios/{id}/redefinir-senha/
POST                  /api/v1/usuarios/definir-empresa-ativa/  ← body {"empresa": id} · admin ativa qualquer empresa
POST                  /api/v1/usuarios/preferencia-tema/       ← body {"tema": ...} · não audita

# Auditoria (restrito a role=admin)
GET /api/v1/auditoria/logs/   ← query params: usuario, acao, model, data_inicio, data_fim

# Presença (heartbeat — qualquer usuário logado)
POST /api/v1/auditoria/presenca/   ← body {"model", "objeto_id"} · janela de 40s

# Catálogo / Fichas / Precificação
GET/POST         /api/v1/fichas/materias-primas/
PATCH/DELETE     /api/v1/fichas/materias-primas/{id}/
POST             /api/v1/fichas/materias-primas/{id}/atualizar-preco/
GET/POST         /api/v1/fichas/fichas/
GET/PATCH/DELETE /api/v1/fichas/fichas/{id}/
GET              /api/v1/fichas/fichas/{id}/resumo/
POST             /api/v1/fichas/fichas/{id}/adicionar-item/
DELETE           /api/v1/fichas/fichas/{id}/remover-item/{item_id}/
GET/PATCH        /api/v1/fichas/parametros/1/
POST             /api/v1/fichas/ajuste-linear/                         ← body "categoria" (id de CategoriaProduto ou "todos"), "formato" (json|excel|pdf, só no preview) · exige login só quando "confirmar":true
POST             /api/v1/fichas/desfazer-ajuste/{snapshot_id}/
GET              /api/v1/fichas/snapshots/

# Estoque
GET              /api/v1/estoque/movimentos/                    ← só leitura · filtros: materia_prima, produto, tipo_movimento, origem_tipo, data_inicio, data_fim
POST             /api/v1/estoque/compras/registrar/
POST             /api/v1/estoque/ajuste-inventario/              ← saldo_contado é absoluto, não delta
GET/POST         /api/v1/estoque/producoes/
GET              /api/v1/estoque/producoes/preview/
GET/PATCH        /api/v1/estoque/configuracao/1/
GET/POST         /api/v1/estoque/telefones-alerta/
GET/PATCH/DELETE /api/v1/estoque/telefones-alerta/{id}/
GET/PATCH        /api/v1/estoque/configuracao-ia/1/

# Importação de Nota Fiscal
GET/POST      /api/v1/estoque/notas/                            ← POST (multipart, "arquivo") roda a cascata + fuzzy match
GET           /api/v1/estoque/notas/{id}/
PATCH         /api/v1/estoque/notas/{id}/itens/{item_id}/       ← {materia_prima}|{produto}|{criar_nova_materia_prima:true}|{quantidade,valor_unitario,descartado}
POST          /api/v1/estoque/notas/{id}/confirmar/              ← rejeita (400) item pendente de revisão
POST          /api/v1/estoque/notas/{id}/descartar/

# Relatórios (ver MULTIEMPRESA.md — aceitam ?empresa=<id>/?empresa=todas)
GET /api/v1/relatorios/ifood/                    ← data_inicio, data_fim, agrupamento (dia|mes), formato (json|excel|pdf), empresa
GET /api/v1/relatorios/produtos-mais-vendidos/   ← canal (repetível), data_inicio, data_fim, ordenar (quantidade|valor), limit (1-200), formato (json|excel|pdf), empresa
GET /api/v1/relatorios/eventos/                  ← data_inicio, data_fim (filtram Evento.data_evento), agrupamento (dia|mes), formato (json|excel|pdf), empresa
GET /api/v1/relatorios/catalogo/                 ← search, categoria, tipo, ativo, formato (json|excel|pdf) — sem filtro de empresa

# Dashboard
GET /api/v1/dashboard/resumo/                    ← aceita ?empresa=<id>/?empresa=todas

# Financeiro (ver FINANCEIRO.md e MULTIEMPRESA.md — todos aceitam ?empresa=<id>/?empresa=todas, exceto categorias/fornecedores/telefones)
GET/POST         /api/v1/financeiro/categorias/
GET/PATCH/DELETE /api/v1/financeiro/categorias/{id}/
GET/POST         /api/v1/financeiro/contas-bancarias/             ← sem DELETE
GET/PATCH        /api/v1/financeiro/contas-bancarias/{id}/
GET/POST         /api/v1/financeiro/fornecedores/                 ← ?search= (nome/cnpj)
GET/PATCH/DELETE /api/v1/financeiro/fornecedores/{id}/
GET/POST         /api/v1/financeiro/contas-pagar/                 ← filtros: status, categoria, fornecedor, mes (YYYY-MM), search
GET/PATCH        /api/v1/financeiro/contas-pagar/{id}/            ← só status='pendente'
POST             /api/v1/financeiro/contas-pagar/{id}/baixa/      ← multipart opcional (comprovante)
POST             /api/v1/financeiro/contas-pagar/{id}/cancelar/   ← só se valor_pago == 0
GET              /api/v1/financeiro/contas-pagar/resumo/
GET              /api/v1/financeiro/movimentos/                  ← só leitura, filtros: conta, tipo, categoria, data_inicio, data_fim
POST             /api/v1/financeiro/movimentos/manual/
GET/PATCH        /api/v1/financeiro/configuracao/1/               ← 1 linha por empresa, pk ignorado, resolve por ?empresa=
GET/POST         /api/v1/financeiro/telefones-alerta/
GET/PATCH/DELETE /api/v1/financeiro/telefones-alerta/{id}/
GET/POST         /api/v1/financeiro/recorrentes/
GET/PATCH        /api/v1/financeiro/recorrentes/{id}/             ← sem DELETE
GET/POST         /api/v1/financeiro/contas-receber/                ← POST sempre cria canal='manual'
GET/PATCH        /api/v1/financeiro/contas-receber/{id}/
POST             /api/v1/financeiro/contas-receber/{id}/baixa/
GET              /api/v1/financeiro/contas-receber/resumo/         ← inclui saldo de Evento só quando empresa=matriz/todas
GET/POST         /api/v1/financeiro/conferencias/                  ← saldo_calculado é sempre snapshot, sem PATCH/DELETE
GET              /api/v1/financeiro/fluxo-caixa/?dias=N            ← N 1-90 (default 14)

# Backup (ver backup.md)
GET/PATCH             /api/v1/manutencao/configuracao-backup/1/      ← singleton
GET/POST              /api/v1/manutencao/telefones-alerta/
GET/PATCH/DELETE      /api/v1/manutencao/telefones-alerta/{id}/

# Multi-Empresa (ver MULTIEMPRESA.md)
GET/POST/PATCH        /api/v1/empresas/[{id}/]           ← sem DELETE/PUT
GET                   /api/v1/empresas/branding-login/   ← AllowAny

# Atendimento iFood (ver ATENDIMENTO_IFOOD.md)
# Extensão — TokenExtensaoAuthentication (header X-Extensao-Token), sem login de usuário
GET  /api/v1/atendimento/extensao/config/                 ← {intervalo_segundos, pausa_interacao_segundos, seletores, tempos_ms}
POST /api/v1/atendimento/extensao/heartbeat/              ← {versao, aba_ok, aba_visivel, seletores_ok, url} · 204
POST /api/v1/atendimento/extensao/mensagens-recebidas/    ← {display_id, mensagens:[{autor cliente|loja|sistema, texto, horario}]} · só grava, 204 · ignora empresa com `leitura_chat_ativa` desligada
POST /api/v1/atendimento/extensao/fila/reservar/          ← 200 {id, display_id, ifood_order_id, texto, empresa_nome} | 204 · uma por chamada
POST /api/v1/atendimento/extensao/fila/{id}/resultado/    ← {ok, passos, erro} · 409 se não estiver 'enviando'
# CRM — TokenAuthentication + IsAuthenticated, aceitam ?empresa=<id>
GET/PATCH        /api/v1/atendimento/configuracao/               ← PATCH audita config_atendimento_alterada
GET              /api/v1/atendimento/modelos/
PATCH            /api/v1/atendimento/modelos/{id}/               ← texto, ativo · audita · sem DELETE
POST             /api/v1/atendimento/modelos/preview/            ← {texto, pedido_id?} → {renderizado}
GET              /api/v1/atendimento/mensagens/                  ← filtros: pedido, status, direcao, data_inicio, data_fim
POST             /api/v1/atendimento/mensagens/manual/           ← {pedido, texto} · 400 se pedido encerrado há +24h
POST             /api/v1/atendimento/mensagens/{id}/cancelar/    ← só pendente/sugerida
POST             /api/v1/atendimento/mensagens/{id}/reenviar/    ← só falha/incerta/expirada → cria NOVA manual
GET              /api/v1/atendimento/conversas/                  ← aguardando_humano primeiro · ?aguardando_humano=1, ?modo=
POST             /api/v1/atendimento/conversas/{id}/devolver/    ← volta pro bot · audita conversa_devolvida_bot · sem PATCH/DELETE
GET              /api/v1/atendimento/status-extensao/            ← online = heartbeat < 90 s · aba_visivel · falhas_rota_recentes
GET/PATCH        /api/v1/atendimento/configuracao-extensao/      ← IsAdminRole · audita
GET/POST         /api/v1/atendimento/tokens/                     ← IsAdminRole · POST devolve o token UMA vez
GET/POST/PATCH/DELETE /api/v1/atendimento/telefones-alerta/[{id}/] ← IsAdminRole · telefones da equipe p/ alerta de extensão offline · DELETE auditado
POST             /api/v1/atendimento/tokens/{id}/revogar/        ← IsAdminRole

# Cobrança (ver COBRANCA.md)
GET/PATCH        /api/v1/cobranca/configuracao/1/              ← singleton, pk ignorado · PATCH exige login,
                                                                   audita cobranca_config_alterada · ativo
                                                                   False→True grava ativo_desde
GET              /api/v1/cobranca/etapas/                      ← inclui tipo/rotulo derivados por etapa +
                                                                   limite_lembrete no payload
POST             /api/v1/cobranca/etapas/                      ← exige login, audita cobranca_etapa_criada
PATCH            /api/v1/cobranca/etapas/{id}/                 ← exige login, audita cobranca_etapa_alterada
                                                                   · sem PUT/DELETE
POST             /api/v1/cobranca/etapas/preview/               ← AllowAny, sem efeito colateral · body
                                                                   {mensagem, evento_id?, tipo_especial?}
                                                                   → {texto, variaveis_invalidas, contexto_ficticio}
GET              /api/v1/cobranca/fila/                         ← filtros: fase (lembrete|cobranca|pausado|
                                                                   prazo_hoje|pos_evento|sem_ligacao), search,
                                                                   evento (1 só, usado pelo CobrancaBadge)
GET              /api/v1/cobranca/eventos/{evento_id}/linha-do-tempo/
GET              /api/v1/cobranca/envios/                       ← só leitura · filtros: evento, tipo, status,
                                                                   data_inicio, data_fim
GET/POST         /api/v1/cobranca/ligacoes/                     ← POST exige login · audita
                                                                   cobranca_ligacao_registrada (+
                                                                   cobranca_pausada se criou pausa) · sem
                                                                   PATCH/PUT/DELETE (imutável) · body {evento,
                                                                   data_hora?, atendente?, telefone_discado,
                                                                   atendeu, prazo_pagamento?, pausar?=true,
                                                                   observacao?}
GET/POST         /api/v1/cobranca/pausas/                       ← POST exige login, audita cobranca_pausada ·
                                                                   sem PATCH/DELETE · body {evento, pausado_ate,
                                                                   motivo}
POST             /api/v1/cobranca/pausas/{id}/encerrar/         ← exige login, audita cobranca_retomada · body
                                                                   {motivo} · 400 se já encerrada/vencida
```

---

## Como Rodar

```bash
# Backend (ativar venv primeiro)
source venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver

# Worker iFood (processo separado)
python manage.py ifood_polling

# Crons diários (horários sugeridos)
python manage.py lembrar_aniversarios          # 09:00 — dias sem compra vem só de ConfiguracaoWhatsApp
python manage.py avisar_sem_compras            # 10:00
python manage.py alertar_eventos               # 08:00 — janelas de ConfiguracaoAlertaEvento
python manage.py alertar_estoque_baixo         # 08:30 — limites de ConfiguracaoEstoque
python manage.py gerar_contas_recorrentes      # 07:00 — idempotente
python manage.py alertar_vencimentos           # 08:30 — janelas de ConfiguracaoFinanceira
python manage.py fazer_backup                  # 03:00
python manage.py verificar_backup              # 08:00
python manage.py alertar_adiamentos            # 08:45 — equipe: follow-up e limite de eventos adiados
python manage.py enviar_cobrancas              # 09:30 — régua de cobrança de Eventos (ver COBRANCA.md)
                                                #   --dry-run / --evento EV-123 / --data AAAA-MM-DD (só com --dry-run)
# * * * * *  python manage.py verificar_atrasos_ifood  — a cada minuto, atraso de pedido iFood → chat (ver ATENDIMENTO_IFOOD.md)
# */5 * * * * python manage.py verificar_extensao  — alerta WhatsApp (equipe) se a extensão do chat ficar offline com trabalho pendente
# */30 * * * * python manage.py sincronizar_avaliacoes  — reviews do iFood (log em /var/log/arretado/avaliacoes.log)
# */5 * * * *  python manage.py responder_avaliacoes    — sugestão de IA / envio automático conforme `modo` (ver AVALIACOES.md)
python manage.py gerar_token_extensao --empresa <id> --nome "..."   # token da extensão de Chrome (imprime uma vez)

# Consultar logs (prod)
tail -f /var/log/arretado/arretado-erros.log   # só ERROR+ — olhar primeiro
tail -f /var/log/arretado/arretado.log         # INFO+ (polling iFood, signals...)
journalctl -u arretado -u arretado-polling -f  # console continua valendo

# Importar planilha de precificação
python manage.py importar_planilha --arquivo PLANILHA_DE_PRECIFICACAO_ARRETADO.xlsx
# flags: --dry-run | --apenas-materias | --sobrescrever

# Restauração (SEMPRE manual — ver backup.md)
PGPASSWORD='<senha>' pg_restore -h localhost -p 5432 -U arretado_user -d arretado_db --clean --if-exists --no-owner /var/backups/arretado/db/crm_db_TIMESTAMP.dump
tar xzf /var/backups/arretado/media/media_TIMESTAMP.tar.gz -C /var/www/crm_arretado/ --overwrite
# Se o backup local sumiu, baixar do B2 primeiro:
rclone copy backup-remoto:arretado-backups/db/ /var/backups/arretado/db/
rclone copy backup-remoto:arretado-backups/media/ /var/backups/arretado/media/
# Parar arretado.service antes de restaurar o banco e religar depois

# Testes automatizados
python manage.py test --settings=config.settings_test
# settings_test.py roda contra SQLite em memória (Postgres de prod não tem CREATE DATABASE) e isola
# MEDIA_ROOT num tempfile.mkdtemp() — sem isso, FileField/ImageField gravam de verdade no media/ real

# Frontend
cd arretado-crm/
npm install
npm run dev
```

---

## Deploy VPS (checklist)

```bash
# No WSL — upload de arquivos se necessário
scp arquivo root@2.25.142.171:/var/www/crm_arretado/

# Na VPS
cd /var/www/crm_arretado
git pull origin main
source venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py collectstatic --noinput
cd arretado-crm && npm ci && npm run build && cd ..
systemctl restart arretado
systemctl restart arretado-polling   # ver "Atenção" abaixo — nunca esquecer este (vale p/ ifood, clientes, pedidos, empresas e atendimento)

# Se o deploy marca uma nova versão:
git tag -a vX.Y.Z -m "Descrição curta da release"
git push origin vX.Y.Z
# + entrada correspondente no CHANGELOG.md
```

**Atenção:** `npm run build` grava direto em `arretado-crm/dist/`, servido pelo Nginx — não existe ambiente de teste isolado. Sempre confirmar com o usuário antes de rodar build na VPS.

**Atenção — `arretado-polling` também precisa reiniciar, sempre que o deploy mexe em models.** `systemctl restart arretado` sozinho não recarrega o worker de longa duração. Incidente real: um deploy que adicionou campo obrigatório em `ifood.PedidoIFood` sem reiniciar o polling perdeu 245 pedidos reais por 5 dias (`NotNullViolation` silencioso). Regra: qualquer deploy que rode `migrate` reinicia os dois serviços juntos (`systemctl restart arretado arretado-polling`). **`atendimento` entra nessa regra:** o signal `post_save` de `PedidoIFood` do app roda dentro do polling (`AtendimentoConfig.ready()`), então o worker precisa recarregar quando `atendimento/` muda (a migration `atendimento/0002` já cai aqui).

Infra já configurada em produção (não precisa recriar):
- Logs: `/var/log/arretado` (2770 `root:www-data`) + `/etc/logrotate.d/arretado` + `LOG_DIR`/`LOG_LEVEL` no `.env` (o `.env` não entra no backup — são 2 linhas a lembrar)
- Nginx: `location /media/` (serve uploads) e `proxy_set_header X-Forwarded-Proto $scheme;` no bloco `/api/`
- Nginx: `client_max_body_size 10m;` (upload de foto de nota fiscal por celular)
- Django: `MEDIA_URL`/`MEDIA_ROOT` e `SECURE_PROXY_SSL_HEADER` em `config/settings.py`
- Fuso do servidor: `America/Fortaleza` (`timedatectl set-timezone`, aplicado 17/out/2026) — os horários do crontab são horário de Fortaleza; antes disso a VPS rodava em UTC (crons disparavam 3h adiantados)
- Git: `safe.directory = /var/www/crm_arretado` em `/etc/gitconfig` (`--system`) — necessário pro Gunicorn (`www-data`) rodar `git describe` com o repo dono por `root`

---

## O Que NÃO Fazer

- Não escrever diretamente no `PedidoUnificado` em views — ele é alimentado só por signals
- Não criar endpoints fora do padrão `ModelViewSet + CsrfExemptMixin`
- Não usar `localStorage` no frontend (exceto `authApi`, já existente — não expandir)
- Não alterar o `Sidebar.jsx` sem atualizar as rotas em `App.jsx`
- Não implementar nada sem antes verificar se já existe no código (`grep`/leitura direta)
- Não usar Celery — o projeto usa cron + management commands
- Não chamar `zapi_client` diretamente em signals, models ou views — sempre `notificacoes/servico.py`
- Não instanciar `ParametrosNegocio()`/`ConfiguracaoWhatsApp()`/`ConfiguracaoEntrega()`/`ConfiguracaoContrato()`/`ConfiguracaoAlertaEvento()`/`ConfiguracaoBackup()` diretamente — sempre `.get()`
- A validade padrão dos orçamentos vem de `ConfiguracaoWhatsApp.get().validade_orcamento_dias` — não usar settings
- Não fazer FK direta de `fichas` pra `pdv` — ligação via `produto_pdv_id` (IntegerField fraco)
- Não hardcodar taxa de entrega — sempre `TaxaEntregaBairro`/`ConfiguracaoEntrega.frete_padrao`
- Não preencher `materia_prima_origem`/`margem_desejada_pct` fora de `tipo == 'revenda'`
- Não permitir kit-de-kit em `ItemKit.componente`
- Não hardcodar desconto por quantidade/canal no frontend — sempre `Produto.preco_para()`
- Não filtrar o ajuste em lote de preços por `Produto.segmento` — sempre `pdv.CategoriaProduto` real
- Não aplicar o preço final do ajuste em lote sem passar por `arredondar_preco_mercado()`
- Não aplicar (`confirmar: true`) o ajuste em lote fora de `transaction.atomic()` — snapshot + update em massa + auditoria são tudo ou nada
- Bairro do **Local de Evento** tem prioridade sobre bairro do cliente pra sugerir taxa de entrega — nunca inverter (ver `FRETE.md`)
- Não criar `ItemContrato` — o PDF lê os itens direto de `contrato.orcamento.itens`
- Não permitir `gerar-contrato/` sem `status == 'aprovado'` e CPF/RG/nacionalidade/profissão/estado civil preenchidos
- Não emitir `AditivoContrato` sem checar `_valor_referencia_contrato()` (último aditivo do contrato, senão `Contrato.valor_total`) — comparar direto contra `Contrato.valor_total` ignora aditivos anteriores e permite gerar um aditivo "sem alteração real" depois do primeiro
- Não reler itens/totais ao vivo do Evento pra reimprimir um `AditivoContrato` já emitido — sempre do snapshot gravado nele (`itens_snapshot`, `*_novo`), senão o documento muda de conteúdo se o evento for editado de novo depois
- Não pedir CPF/RG/endereço do CONTRATANTE de novo no fluxo de aditivo — já estão no `Contrato` original, aditivo só documenta a mudança de valor/itens
- Ao mesclar o PDF do contrato com o timbre, reler o `PdfReader` do timbre a cada página — reutilizar o objeto duplica a 1ª página em PDFs multi-página
- Ao ajustar a lista `condicoes` em `pdf_orcamento.py`, ajustar o piso `cond_y` na mesma proporção (±11pt por linha) — senão a última linha sobrepõe a área de assinatura em orçamento longo
- Não criar `ImagemInspiracao` por item de Orçamento — a galeria pertence ao registro inteiro
- Não esquecer de propagar `natureza=item.natureza` em `converter_em_evento` — sem isso, brinde/permuta vira venda cobrada
- Não montar `preco_total` de item manualmente sem passar pelo `save()` do model
- Não deixar signal de venda gravar `MovimentoFinanceiro` com valor `<= 0` — replicar o guard já existente
- Não contar item `brinde`/`permuta` em `ProdutosMaisVendidosView` — filtro `natureza='venda'` só em PDV/Eventos, nunca em `_qs_ifood()` (campo não existe lá)
- Não esconder item de brinde/permuta do PDF — sempre mostrar com rótulo + preço riscado
- Não deixar o usuário editar `preco_unit` no frontend quando `natureza != 'venda'` — input sempre `disabled`
- Ao somar `preco_total` num `create()` de serializer com itens aninhados, sempre `item.preco_total`, nunca `preco_unit * quantidade` calculado antes
- Não incluir imagens de `ImagemInspiracao` no PDF do orçamento nem no WhatsApp — uso interno
- Não duplicar `ImagemInspiracao` pro Evento na conversão — Evento só lê via `orcamento_origem`
- Não incluir `observacoes_cozinha` em documento client-facing — só no resumo de cozinha
- Não gravar `Evento.sinal_pago` diretamente — sempre via `recalcular_sinal_pago()`
- Não permitir PATCH/PUT em Orçamento fora de `rascunho`/`enviado`
- Não somar `Evento.valor_total` nem status de entrega pra receita de Eventos do dia no Dashboard — só `PagamentoEvento` pago
- Não criar model no app `dashboard/` — é agregador só-leitura
- **Nunca rodar `npm run build`/`vite build` na VPS sem avisar antes** — não existe build isolado, tratar todo build como deploy real
- Não expor `Usuario.auth_token` fora do payload de login
- Não criar `LogAuditoria` fora de `auditoria/utils.py::registrar()`
- Não checar `usuario.role == 'admin'` cru em views novas — usar `IsAdminRole`
- Não estender `authentication_classes`/`permission_classes` globalmente em settings — cada app opta localmente por `get_permissions()`
- `TokenAuthentication` numa viewset não implica login obrigatório — quem bloqueia é `permission_classes`
- Não confundir os dois endpoints `historico/`: `clientes/{id}/historico/` é histórico de pedidos; `orcamentos/{id}/historico/`/`eventos/{id}/historico/` é trilha de auditoria
- `PresencaEdicao`/`PresencaAtiva.jsx` é só informativo — não implementar trava/lock de edição em cima disso
- Não trocar o heartbeat de presença por WebSocket/Channels sem confirmar antes — decisão deliberada (Gunicorn/WSGI síncrono)
- Ao criar DELETE auditado num ViewSet novo, usar `AuditoriaDestroyMixin` em vez de `registrar()` manual — já trata `ProtectedError` como 400
- Nunca remover o bloqueio de DELETE em `ifood.ConfiguracaoIFoodViewSet` — não é singleton de verdade
- Não escrever `quantidade_estoque` fora de `MovimentoEstoque.registrar()`
- Não bloquear venda/produção/ajuste por saldo insuficiente — política é sempre permitir e alertar
- Não chamar `Producao.executar()` pra produto `modo_estoque == 'sob_encomenda'`
- Ao gravar `quantidade`/`custo_unitario_snapshot` em `MovimentoEstoque`, sempre deixar `registrar()` quantizar
- Não implementar estoque de kit físico pré-montado — kit é sempre virtual
- Não implementar reversão automática de estoque em cancelamento pós-débito — fora de escopo
- Não criar `MateriaPrima` automaticamente no fuzzy match da importação de nota fiscal — sempre `status_match='revisar'`
- Não gravar `MovimentoEstoque` direto a partir da extração — sempre via tela de revisão + `confirmar/`
- Não guardar `ANTHROPIC_API_KEY` em model/banco — só variável de ambiente
- Não usar SDK `anthropic` — `claude_client.py` usa `requests` puro
- Endpoint de nota fiscal é `POST /api/v1/estoque/notas/`, não `/notas/importar/`
- Não gravar `saldo_atual`/`valor_pago`/`valor_recebido`/`status` derivado diretamente — sempre via `registrar()`/`recalcular_*()`
- Não implementar DELETE de `MovimentoFinanceiro` — ledger imutável, corrige com lançamento inverso
- Não semear `CategoriaFinanceira` com valores hardcoded
- Não permitir PATCH em `ContaPagar` fora de `status='pendente'`
- Não instanciar `ConfiguracaoFinanceira()` direto — sempre `.get(empresa)` (argumento obrigatório desde a Fase 4)
- Não gravar `ContaPagar.recorrente` fora do cron `gerar_contas_recorrentes`
- Não checar `UniqueConstraint` sem checar `.exists()` explícito antes — nunca confiar só na constraint pra evitar duplicata silenciosa
- Não implementar DELETE em `DespesaRecorrente` — pausar via `ativo=False`
- Não materializar `ContaReceber` para Eventos nem PDV — dupla contagem
- Não gravar `ContaReceber.canal`/`origem_canal`/`origem_id` a partir da API — read-only
- Não gravar movimento de `PedidoIFood` em cada evento de polling — só na transição pra `CONCLUDED`
- Não criar `ContaBancaria` automaticamente dentro de um signal — configurar `conta_padrao_vendas` é passo manual
- Não mexer na geração de `MovimentoEstoque` dentro do `confirmar()` da nota — `ContaPagar` é acrescentada depois, em método próprio
- Não criar `Fornecedor` sem nenhum dado extraído (nome ou CNPJ)
- Não gravar `ContaPagar.categoria` automaticamente na geração por nota fiscal — nasce `None`
- Não fazer DELETE do `MovimentoFinanceiro` original ao estornar — sempre um movimento manual inverso novo
- Não permitir PATCH/DELETE em `SaldoConferido` — conferência nova é sempre registro novo
- Não aceitar `saldo_calculado` vindo do payload — sempre snapshot no momento do POST
- Não somar saldo dinâmico de Evento em `fluxo-caixa/` — fora do escopo desse agregador
- Não colocar senha do banco na linha de comando do `pg_dump`/`pg_restore` — usar `PGPASSWORD` via env
- Não usar `subprocess`/`tar` do sistema pra compactar mídia no backup — usar `tarfile` (stdlib)
- Não fazer `fazer_backup` chamar `notificar()` — responsabilidade exclusiva do `verificar_backup`
- Não criar management command `restaurar_backup` — restauração é sempre manual
- Não incluir o `.env` no backup — guardar chaves é procedimento manual separado
- Não adicionar dedup de alerta ao `verificar_backup` — repetição diária é decisão consciente
- Não usar `RotatingFileHandler`/`TimedRotatingFileHandler` — vários processos escrevem no mesmo arquivo; rotação é do `logrotate`
- Não deixar falha de configuração de log derrubar o boot — `montar_logging()` sempre cai pro console
- Não logar exceção capturada com `logger.warning('...%s', e)` — sempre `logger.exception()` (senão perde o traceback)
- Não logar credencial, token ou payload inteiro de pedido/cliente
- Não usar `LogAuditoria` pra log técnico nem `logging` pra trilha de auditoria
- Não deixar o `settings_test.py` herdar `LOG_DIR` de produção
- Não resolver a empresa padrão por id fixo (`Empresa.objects.get(pk=1)`) — sempre `Empresa.get_padrao()`
- Não permitir duas empresas com `padrao=True`, nem desmarcar a única sem promover outra na mesma requisição
- Não implementar DELETE/PUT em `empresas.Empresa` — inativar via `ativo=False`
- Não hardcodar nome/cor/CNPJ de nenhuma empresa em código, CSS ou serializer — requisito de revenda
- Não resolver `empresa` em `dashboard/`/`relatorios/` por caminho diferente de `_resolver_empresa()` local a cada app
- Não somar Evento/PagamentoEvento/estoque sem o gate `eventos_habilitado`/`matrizView` em `dashboard/views.py` — são mono-empresa sem FK própria
- Não materializar `modulos_ocultos` como controle de acesso — é só filtro de UI
- Não gravar `empresa` de `ContaBancaria`/`ContaPagar`/`ContaReceber`/`DespesaRecorrente` fora do que `_resolver_empresa()` resolve — campos são `read_only` de propósito
- Não denormalizar `empresa` em `MovimentoFinanceiro` — sempre a property que delega pra `conta.empresa`
- Não permitir `conta_padrao_vendas` de empresa diferente da configuração
- Não resolver config financeira de pedido iFood via `Empresa.get_padrao()` — sempre `pedido.empresa`
- Não bloquear login por falta de vínculo de empresa — cai na empresa padrão
- Não permitir `definir-empresa-ativa/` fora do vínculo do usuário — exceto `role=admin`
- Não auditar `preferencia-tema/` (cosmético) — auditar sempre `definir-empresa-ativa/`
- Não deixar `empresa_ativa`/`preferencia_tema` editáveis por `PATCH /usuarios/{id}/` direto
- Não usar `localStorage` como fonte da verdade de empresa ativa/tema — backend primeiro, depois espelha via `atualizarCache()`
- Não confundir os 12 campos de cor de `Empresa` com nomes conceituais do spec — o mapeamento real vive em `utils/tema.js::aplicarCoresEmpresa()`
- Não setar cor/tema direto via `document.documentElement` em componente novo — sempre pelas funções de `utils/tema.js`
- Ao adicionar token de cor novo, usar o hex **atual** como default em `:root` (nunca um "mais bonito"), sempre em par `--x-bg`/`--x-fg`
- Não redefinir `--badge-{ifood,anotaai}-*`/`--whatsapp*` em `temas.css` — identidade de terceiro, sempre fixos
- Não perseguir 100% dos hex hardcoded restantes nos CSS Modules como objetivo de fase — decisão consciente
- Não resolver credencial de ação de pedido iFood via `.objects.first()` — sempre `ConfiguracaoIFood.objects.filter(empresa=pedido.empresa)`
- Não materializar `PedidoPDV`/`Evento` com empresa diferente da padrão — PDV e Eventos são mono-empresa por escopo
- Não hardcodar a versão do sistema em nenhum arquivo — sempre `git describe` + tag + `CHANGELOG.md`
- Não esquecer da tag ao fazer um deploy que o usuário considera "versão nova" — perguntar antes de criar
- Não reiniciar só `arretado.service` num deploy que muda `models.py` de app usado pelo `arretado-polling` (`ifood`, `clientes`, `pedidos`, `empresas`, `atendimento`) — sempre reiniciar os dois juntos
- Não rodar `manage.py test` esperando filesystem isolado igual ao banco — só o banco vira SQLite em memória, `MEDIA_ROOT` precisa isolamento próprio em `settings_test.py`
- Não gravar `tipo` (lembrete/cobrança) em `EtapaRegua` — é sempre derivado de `ConfiguracaoCobranca.limite_lembrete`; em `EnvioCobranca` ele é snapshot, de propósito
- Não usar `str.format()`/`format_map()` pra renderizar mensagem de cobrança — sempre `cobranca.mensagens.render()` (regex)
- Não chamar `timezone.localdate()` dentro de `cobranca.regua.decidir_do_dia()`/funções do motor — `hoje` é sempre parâmetro, pra manter testável
- Não enviar mais de 1 WhatsApp de cobrança por evento por dia, nem despejar etapas atrasadas acumuladas — só a mais recente sai, as demais viram `pulada`
- Não enviar etapa de cobrança com data anterior a `ConfiguracaoCobranca.ativo_desde`
- Não implementar DELETE em `EtapaRegua`/PATCH-PUT-DELETE em `PausaCobranca`/`LigacaoCobranca`/`EnvioCobranca` — imutáveis de propósito (correção = registro novo)
- Não criar `PausaCobranca` sem prazo (`pausado_ate` obrigatório) nem com prazo no passado
- Não mudar `Evento.data_evento`/`hora_evento` por PATCH — sempre `remarcar/` ou `retomar/`
- Não calcular multa/devolução do adiamento no frontend — sempre `adiamento/simular-encerramento/`
- Não incluir `adiado` em `cobranca.regua.STATUS_ELEGIVEIS`, agenda ou alertas de evento
- Não encerrar adiamento com `multa + retido + devolução != valor pago`, nem sem observação
- Não reaproveitar `AlertaEventoEnviado`/`alertar_eventos` pra cobrança de cliente — aquele é da equipe, `cobranca/` é o cliente, nunca confundir os dois
- Não hardcodar nome da empresa, Pix ou telefone em texto padrão de cobrança — sempre variável (`{empresa}`/`{chave_pix}`/`{telefone_empresa}`)
- Não reimplementar fase/próxima ação da régua no frontend (`Cobranca.jsx`/`CobrancaBadge.jsx`) — sempre ler de `fila/`/`linha-do-tempo/`, nunca lógica paralela de decisão em JS
- Não fazer HTTP dentro do signal de `PedidoIFood` do atendimento — só grava `MensagemChat`
- Não criar `MensagemChat` de saída fora de `atendimento/servico.py::enfileirar()`
- Não devolver `incerta` pra `pendente` automaticamente — reenvio é sempre mensagem nova criada por humano; `falha` só volta sozinha em `ERROS_REPETIVEIS` (pré-envio), até `max_tentativas`, nunca `excecao`/`modo_seguro`
- Não reservar mensagem sem `select_for_update(skip_locked=True)`, nem mais de uma por chamada; a extensão nunca processa em paralelo
- Não re-renderizar texto de `MensagemChat` já enfileirada — é snapshot da criação
- Não hardcodar nome de loja em texto padrão de atendimento — sempre `{loja}`
- Não gravar token de extensão em texto puro (só SHA-256), nem usar `TokenExtensaoAuthentication` fora de `/extensao/` (nem `TokenAuthentication` de usuário dentro)
- Não deixar um `TokenExtensao` ver fila/pedido de empresa fora de `token.empresas`
- Não liberar CORS no Django pro Gestor do iFood — a rede da extensão passa pelo background
- Não pôr responsabilidade nova no `ifood_polling` — atraso (`verificar_atrasos_ifood`) e IA são crons próprios
- Não deduzir atraso de cozinha/logística da ausência de `entregador_chegou_em` (evento só chega em ~6% dos pedidos), nem a IA afirmar que o entregador não chegou
- Não voltar a enviar WhatsApp de pedido iFood — o telefone do consumidor não é exposto pelo iFood; o canal é o chat
- Não criar campo não-nulo em `PedidoIFood` (migration de `ifood`/`atendimento` sem reiniciar `arretado-polling` repete o incidente dos 245 pedidos)
- Não usar `chrome.alarms` pro loop de 5 s da extensão (mínimo 30 s no MV3) — o relógio é do content script, e a extensão exige a aba designada visível
- Não usar `verificar_extensao` pra falar com cliente — é alerta da **equipe** (`TelefoneAlertaAtendimento`), independente de `alertar_eventos`/cobrança; alerta só com `chat_ativo` + trabalho pendente + offline > 10 min, uma vez por queda (`alertado_offline_em`)
- `verificar_extensao` tem dois sinais: heartbeat (offline) e fila parada (pendente mais antiga > 10 min / falhas sem envio, `modo_seguro` ignorado) — nunca alertar por contagem de pendentes, só por idade; empresa offline não recebe o aviso de fila (sem duplicar)
- `verificar_extensao` reinicia o Chromium do `gestor-bot` sozinho só com fila parada + `aba_ok=False`, no máximo 1×/2 h por empresa (`ultimo_reinicio_chromium_em`) — nunca reiniciar em loop nem sem a aba quebrada (iFood deslogado não se resolve reiniciando)
- Não expor a porta de depuração do Chromium (9222) nem o noVNC (6080) fora do loopback; `.env` do `infra/gestor-bot/` (senha do VNC) nunca vai pro git
- Não depender só do supervisord pro `gestor-bot`: ele não enxerga Chromium travado com o processo vivo (daí o watchdog); extensão parada/iFood deslogado só o alerta cobre
- **Leitura de mensagens do cliente (Fase 5A)** — `leitura_chat_ativa` nasce `False` e nunca é ligada por migration/seed (ler a conversa apaga o "não lida" do Gestor). A extensão só lê com a fila de envio vazia (`reservar/` 204) e UMA conversa por ciclo; "não lida" = contador na coluna do horário do item da lista (estrutura + texto, nunca classe, nunca `action-button-badge`/`pending-tag`); falha de leitura vai no heartbeat (`ultimo_diagnostico.leitura`), nunca como falha de `MensagemChat`. `mensagens-recebidas/` só grava (204) e nunca chama IA; balão `loja` que não é eco de uma saída nossa = equipe digitando → `ConversaChat.modo='humano'`
- **Modais do Gestor (ext. 1.0.7, `modais.js`)** — a extensão fecha sozinha só modal informativo (botão "Ok, entendi"/"Entendi"/"Ok", lista fechada) no início do ciclo. Modal que confirma ação da loja ("Sim, estou pronto", abrir/fechar loja) NUNCA é clicado: vai no heartbeat (`ultimo_diagnostico.modal_bloqueando`) pra equipe decidir. Sintoma de modal bloqueando: fila com `rota_nao_abriu` em sequência. Desde a 1.0.8, diálogos `status-closed` (restos de animação do Gestor) e vazios não contam como bloqueio, e a aba é recarregada sozinha após 4 h (`tempos_ms.recarregarAposMs`, 0 desliga) — só com fila vazia e sem humano mexendo
- Não ligar `chat_ativo` nem desligar o modo seguro da extensão sem confirmar o estado atual (aceite da Fase 2 já dado em 20/out; ligar continua sendo decisão do usuário)
