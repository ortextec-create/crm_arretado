# Changelog

Formato baseado em [Keep a Changelog](https://keepachangelog.com/pt-BR/1.0.0/).
Versionamento derivado de tags anotadas do Git (`git describe --tags`) — nunca mantido
à mão em arquivo/settings, ver `CLAUDE.md` → "Versão do Sistema". Cada entrada aqui
corresponde a uma tag `vX.Y.Z` criada no checklist de deploy.

## [Não lançado]

### Alterado
- **Avaliações do iFood automáticas**: crons `sincronizar_avaliacoes` (*/30) e `responder_avaliacoes` (*/5)
  ativos em produção (28/dez/2026). Modo `sugestao`: a IA só sugere, a equipe aprova.

## [v1.8.0] - 2026-12-11

### Adicionado
- **Atendimento iFood pelo chat** (`ATENDIMENTO_IFOOD.md`): novo app `atendimento/` e extensão de Chrome
  que envia mensagens por status e por atraso no chat do pedido (cron `verificar_atrasos_ifood`), tela
  Atendimento, chat no detalhe do pedido e badge de atraso. Nova tentativa automática para falhas antes do
  envio. Pedido iFood deixa de enviar WhatsApp.
- **Leitura das mensagens do cliente** (Fase 5A, sem IA): aba Conversas, desligada por padrão.
- **Avaliações do iFood** (`AVALIACOES.md`): novo app `avaliacoes/` com sincronização pela API de Reviews,
  sugestão de resposta com IA, fila de aprovação e tela própria. Nasce desligado.
- **Alerta de extensão do chat iFood offline** (`verificar_extensao`, cron */5): avisa a equipe por WhatsApp
  (`TelefoneAlertaAtendimento`) quando a extensão fica > 10 min sem heartbeat com trabalho pendente; avisa
  também quando volta. Migrations `atendimento/0004`, `notificacoes/0013`.
- **Alerta de fila do chat parada** (no `verificar_extensao`): pendente mais antiga > 10 min ou falhas sem nenhum envio, mesmo com a extensão online. Migration `atendimento/0005`.
- **`infra/gestor-bot/`** versionado, com watchdog do Chromium (porta de depuração em loopback) e `HEALTHCHECK`.
- **Extensão e `gestor-bot` autônomos**: reinício do Chromium quando a fila para ou a extensão fica offline,
  recarga periódica da aba e fechamento de modais informativos do Gestor.

### Corrigido
- Modal de detalhe do Evento quebrava ao abrir (variável usada antes de declarada).
- `gestor-bot` sendo encerrado por falta de memória.
- Extensão ajustada à tela nova do Gestor de Pedidos (1.0.9).

## [v1.7.0] - 2026-10-14

### Adicionado
- **Remarcação e adiamento de eventos** (`ADIAMENTO.md`): `remarcar/` com histórico imutável, status `adiado` com prazo máximo/prorrogação, `retomar/`, encerramento com acerto financeiro (multa, retido, devolução via `ContaPagar`), aditivo de data, cron `alertar_adiamentos` e telas correspondentes (modais, aba Datas, aba Adiados, configurações).

### Adicionado
- **Sentry opcional**: `sentry-sdk` inicializado em `settings.py` apenas quando `SENTRY_DSN`
  existe no `.env` (sem PII, sem tracing, `release` = versão do Git). Inativo até configurar.

## [v1.6.1] - 2026-10-13

### Adicionado
- **Logging estruturado em arquivo**: `config/logging_config.py` + `LOGGING` em `settings.py`.
  Logs em `/var/log/arretado/arretado.log` (INFO+) e `arretado-erros.log` (só ERROR+), com
  data/fuso, nível, PID e módulo; rotação diária via `logrotate`. Console/`journalctl`
  continua funcionando. Spec em `LOGGING.md`.

### Corrigido
- Falhas capturadas nos signals (sincronização de `PedidoUnificado`, débito de estoque,
  ledger financeiro) e em alguns pontos de views/notificações agora são registradas com
  traceback completo (`logger.exception`) em vez de só a mensagem em nível WARNING.

## [v1.6.0] - 2026-10-07

### Adicionado
- **Cobrança de Eventos — régua automática de WhatsApp + ligações da equipe**: novo app
  `cobranca/` (spec completa em `COBRANCA.md`). Eventos com saldo em aberto recebem lembretes
  e cobranças automáticas por WhatsApp a partir de uma régua configurável (etapas por dia
  relativo à data do evento, tipo lembrete/cobrança derivado de uma data limite). A equipe
  pode registrar ligações de cobrança (imutáveis) e pausar a régua com um prazo combinado —
  pausa gera mensagens próprias no dia do prazo e no dia seguinte se não houver pagamento.
  Cron diário `enviar_cobrancas` (09:30, com `--dry-run`/`--evento`/`--data`), tela
  `Cobranca.jsx` (fila de trabalho da equipe + editor da régua com prévia ao vivo) e badge de
  status nos modais de Evento e no histórico do cliente. Nasce desligado — nenhuma mensagem
  sai até alguém ligar o envio automático na tela.

## [v1.5.6] - 2026-09-20

### Adicionado
- **PDV, Eventos e Orçamentos — preço dinâmico por faixa de quantidade**: ao adicionar um
  item ao carrinho ou alterar a quantidade, o preço unitário passa a ser recalculado na
  hora via `Produto.preco_para()`, refletindo `FaixaPreco` configurada por quantidade
  mínima/canal — antes ficava travado no preço de tabela do produto.
- **Central de Preços — Ajuste em Lote por categoria real**: o filtro do ajuste em lote
  passa a usar `pdv.CategoriaProduto` de verdade em vez do campo `Produto.segmento`
  (removido desse fluxo). Preview do ajuste pode ser exportado em Excel/PDF antes de
  confirmar. Preço final passa por arredondamento de mercado — múltiplo de R$0,10 mais
  próximo (`ROUND_HALF_EVEN` nos empates exatos) — em vez de arredondamento matemático puro.
- **Catálogo — export em Excel/PDF**: novo `GET /api/v1/relatorios/catalogo/`
  (`RelatorioCatalogoView`) lista produtos com preço e saldo de estoque atual, com os
  mesmos filtros da tela (busca, categoria, tipo, ativo/inativo).

### Corrigido
- **UI**: `Btn variant="secondary"` estava sem classe CSS correspondente em
  `ui.module.css` — botão renderizava sem estilo em toda a aplicação.
- **Central de Preços**: campo de valor do ajuste em lote rejeitava vírgula (padrão do
  teclado pt-BR) e zerava silenciosamente por causa do `type="number"`.

## [v1.5.5] - 2026-09-15

### Adicionado
- **Eventos — Aditivo de Contrato**: Evento com Contrato já emitido pode ser alterado pelo
  cliente (itens/valores) antes do evento acontecer — a própria Cláusula 19ª do contrato já
  previa "aditivo contratual por escrito" nesse caso. Novo model `AditivoContrato` (snapshot
  imutável, `ADT-0001...`) documenta cada alteração de valor com os itens/totais atualizados,
  encadeado ao contrato ou ao aditivo anterior. Botão "Emitir Aditivo" em `Eventos.jsx`
  (listagem + detalhe) só aparece quando o valor do evento divergiu do que já foi documentado.
  PDF dedicado (`pdf_aditivo.py`) reaproveita a identidade visual do contrato; envio por
  WhatsApp segue o mesmo padrão do Contrato. Ver `Contrato.md` § 9.

## [v1.5.4] - 2026-09-10

### Adicionado
- **Eventos — aba "Cozinha" no modal de detalhe**: as orientações para a cozinha
  (`Evento.observacoes_cozinha`) agora têm aba própria no modal de detalhe do Evento,
  ao lado de "Histórico" — dá pra editar e salvar direto ali, em qualquer status, sem
  abrir o modal de edição completo. O card de orientações na lateral do detalhe passa
  a abrir essa aba ao clicar. Só frontend — o backend já aceitava a edição.

## [v1.5.3] - 2026-09-10

### Adicionado
- **Eventos — Orientações para a cozinha**: novo campo `Evento.observacoes_cozinha`
  (texto livre) com instruções internas da equipe de produção (alergias, montagem no
  local, cor de cobertura…). Aparece só no PDF de resumo de cozinha, numa caixa
  destacada "ORIENTAÇÕES PARA A COZINHA" logo abaixo do bloco cliente/local — nunca
  em documento client-facing (orçamento/contrato). Editável no wizard de criação e no
  modal de edição do Evento, em qualquer status; auditado no PATCH.

### Corrigido
- **Auditoria**: migration faltante do choice `acao='empresa_alternada'` (adicionado
  ao model na Fase 2 do Multi-Empresa sem gerar a migration). Alteração choices-only,
  SQL no-op no Postgres — sincroniza o histórico de migrations com o model.

## [v1.5.2] - 2026-09-05

### Adicionado
- **Eventos — Resumo de Cozinha com imagens de inspiração**: o PDF de resumo de cozinha
  pode agora incluir as imagens de inspiração do evento numa folha separada no final
  (`?imagens=1`), sem distorcer a imagem original. Antes de imprimir, se o evento tiver
  imagem(ns) anexada(s), o sistema pergunta se deve incluir essa folha.

## [v1.5.1] - 2026-09-05

### Adicionado
- **Brindes e Permutas** (spec completa em `BRINDES_PERMUTAS.md`, 5 fases): campo `natureza`
  (venda/brinde/permuta, granularidade por item) em `ItemOrcamento`/`ItemEvento`/
  `ItemPedidoPDV` — item não-venda zera `preco_total` mas preserva `preco_unit` como
  referência de preço de tabela. Guard no ledger financeiro evita entrada fantasma de
  R$0,00 para pedido/evento 100% brinde; ranking de produtos mais vendidos passa a
  ignorar item de brinde/permuta. PDF de orçamento/contrato mostra o item com rótulo
  (" — Brinde"/" — Permuta") e o preço de tabela riscado. Seletor de natureza no
  frontend (Orçamentos/Eventos/PDV), com preço travado quando não é venda. PDV Avulso
  (venda 100% brinde/permuta sem Orçamento/Evento) confirmado funcionando sem código
  novo.
- **Eventos — Imagens de Inspiração a qualquer momento**: a galeria de imagens de
  referência, antes exclusiva do Orçamento, agora também pode ser editada direto no
  Evento, em qualquer status — com ou sem orçamento de origem. Quando o Evento veio de
  um Orçamento, a imagem nova continua indo pra galeria do Orçamento (sem duplicar);
  sem orçamento de origem, fica anexada direto ao Evento.
- **Financeiro — KPIs de Contas a Pagar viram filtros clicáveis**: os 4 cards do topo
  (Em atraso / Vence hoje / Próx. 7 dias / Pago no mês) agora filtram a lista ao clicar.

### Corrigido
- **Financeiro**: lista de Contas a Pagar podia colapsar visualmente (~0px de altura)
  quando a seção de Despesas Recorrentes crescia muito, por causa de `flex: 1` +
  `overflow-x: auto` na mesma coluna flex.
- **UI**: modais (`Modal.jsx`, PDV, Catálogo PDV) não fecham mais ao clicar fora —
  evita perda de dados digitados em formulários como Novo Orçamento.

## [v1.5.0] - 2026-08-24

### Adicionado
- **Multi-Empresa — Fase 4** (Financeiro por empresa, spec completa em `MULTIEMPRESA.md`):
  `financeiro.ContaBancaria`/`ContaPagar`/`ContaReceber`/`DespesaRecorrente` ganham FK
  `empresa` (`PROTECT`); `ConfiguracaoFinanceira` deixa de ser singleton global e vira 1 linha
  por empresa (`get(empresa)`); `MovimentoFinanceiro` continua sem FK própria — a empresa é
  sempre a da `ContaBancaria` (property). Signals de venda resolvem a config pela empresa
  certa: iFood pela empresa do próprio pedido (permite a MANGAIO em modo `repasse` e a matriz
  em `no_ato` simultaneamente), PDV/Eventos sempre a matriz (mono-empresa por escopo). Todos
  os endpoints do módulo aceitam `?empresa=<id>`/`?empresa=todas` (consolidado).
  `Financeiro.jsx` passa a consumir o contexto global de empresa ativa (`useAuth()`), com
  badge e chip "Todas as empresas" nas abas de resumo.
- **Multi-Empresa — Fase 5** (Dashboard e Relatórios por empresa): `GET /dashboard/resumo/`,
  `GET /relatorios/ifood/` e `GET /relatorios/produtos-mais-vendidos/` aceitam
  `?empresa=<id>`/`?empresa=todas` (default: empresa ativa do usuário, senão a matriz). PDV,
  Eventos e Estoque — mono-empresa, sem FK própria — são zerados na visão de uma empresa
  não-matriz, que ganha em troca o card "Repasse iFood a receber" (soma de `ContaReceber`
  pendente/parcial da empresa). Campo novo `Empresa.modulos_ocultos` permite esconder, por
  empresa, os itens de menu que ela não usa (a Sidebar filtra por isso — é só UI, nenhuma
  rota deixa de existir); editável na tela `/empresas`. `Dashboard.jsx` e `Relatorios.jsx`
  ganham o mesmo padrão de seletor de empresa já usado no Financeiro.

Com esta entrega, as 6 fases do sistema multi-empresa (`MULTIEMPRESA.md`) estão completas.
Falta apenas cadastrar a MANGAIO de fato pela tela `/empresas`.

## [v1.4.0] - 2026-08-20

### Adicionado
- **Multi-Empresa — Fase 3** (Sistema de Temas, spec completa em `MULTIEMPRESA.md`): fecha o
  ciclo visual do multi-empresa — 100% frontend, sem nenhuma migration. As 12 cores + 3 logos
  cadastrados em `Empresa` (desde a Fase 0) agora são de fato aplicados na interface
  (`src/utils/tema.js::aplicarCoresEmpresa()`), com reset correto ao trocar de empresa/tema/
  logout (campo vazio sempre limpa o override, nunca só pula). Dois temas neutros novos do
  produto — Claro e Escuro (`src/temas.css`, tipografia Inter) — selecionáveis por um controle
  novo no rodapé da Sidebar (`SeletorTema.jsx`), persistidos em `Usuario.preferencia_tema`
  (já existente desde a Fase 2). `Login.jsx` passou a consumir `GET /empresas/branding-login/`
  (endpoint órfão desde a Fase 0) — a tela de login agora reflete nome/logo/cores da empresa
  matriz. `Sidebar.jsx` mostra logo e subtítulo dinâmicos quando a empresa ativa tiver. Como
  pré-requisito do spec, ~150 ocorrências de cor hardcoded em 20 CSS Modules foram convertidas
  para tokens de design system (mesmos valores — mudança invisível para quem nunca trocar de
  tema), incluindo um trio de tokens de status compartilhado (ok/alerta/crítico) que elimina
  duplicação entre Estoque/Financeiro/Central de Preços/Fichas Técnicas/Configurações. Validado
  visualmente nos 3 modos em Login, Dashboard, Financeiro e Estoque — a aparência da Arretado
  (tema "Empresa" sem nenhuma cor cadastrada) permanece pixel-a-pixel idêntica à anterior a esta
  entrega. Faltam as 2 últimas fases do multi-empresa: Financeiro e Dashboard/Relatórios por
  empresa.

## [v1.3.0] - 2026-08-18

### Adicionado
- **Multi-Empresa — Fase 2** (Usuários × Empresas + empresa ativa, spec completa em
  `MULTIEMPRESA.md`): `usuarios.Usuario` ganha `empresas` (M2M → `empresas.Empresa`),
  `empresa_ativa` (FK `SET_NULL`) e `preferencia_tema` (choices — aplicação visual do tema
  fica pra Fase 3). Login nunca é bloqueado por falta de vínculo: sem nenhuma empresa
  vinculada, o usuário cai na empresa padrão em runtime; `role=admin` sempre enxerga/pode
  ativar qualquer empresa ativa, não só as vinculadas. Novos endpoints
  `POST /usuarios/definir-empresa-ativa/` (audita `empresa_alternada`) e
  `POST /usuarios/preferencia-tema/` (cosmético, não audita). Frontend: `EscolherEmpresa.jsx`
  (tela pós-login quando o usuário tem 2+ empresas), `EmpresaSwitcher.jsx` (pill de troca na
  Sidebar — o projeto não tem header global, só sidebar), checkbox de vínculo de empresa em
  `Usuarios.jsx` (criação e edição). Todos os 6 usuários existentes vinculados à empresa
  matriz via data migration — comportamento pós-deploy idêntico ao anterior à fase. Próximas
  3 fases (Temas de fato, Financeiro, Dashboard/Relatórios) ainda não iniciadas.

## [v1.2.0] - 2026-08-12

### Adicionado
- **Multi-Empresa — Fase 1** (iFood, spec completa em `MULTIEMPRESA.md`): FK `empresa` (`PROTECT`)
  em `ifood.ConfiguracaoIFood` e `ifood.PedidoIFood` (denormalizada — snapshot da empresa da
  config no momento da criação do pedido), e FK `empresa` (`PROTECT`, `null=True`) em
  `pedidos.PedidoUnificado`. Credencial de ação de pedido (confirmar/cancelar/despachar/
  pronto-retirada/negociação) agora sempre resolvida pela empresa do pedido — nunca mais por
  `ConfiguracaoIFood.objects.first()` —, permitindo dois merchants iFood simultâneos no mesmo
  worker de polling. `GET /ifood/config/status/`, `GET /ifood/pedidos/estatisticas/` e
  `GET /ifood/pedidos/` aceitam `?empresa=<id>`. PDV e Eventos continuam mono-empresa, sempre
  gravando `Empresa.get_padrao()` no `PedidoUnificado`. `IFood.jsx` ganha seletor de empresa no
  topo da tela (só visível com 2+ empresas ativas — hoje ainda invisível, MANGAIO não cadastrada).
  2255 pedidos históricos e a configuração existente migrados para a empresa matriz sem perda de
  dados. Próximas 4 fases (Usuários/empresa ativa, Temas, Financeiro, Dashboard/Relatórios)
  ainda não iniciadas.

## [v1.1.0] - 2026-08-11

### Adicionado
- **Multi-Empresa — Fase 0** (app `empresas/`, spec completa em `MULTIEMPRESA.md`): model `Empresa`
  (multi-tenant por linha, branding em 12 cores hex opcionais + 3 logos + timbre preparatório,
  `padrao=True` único e protegido por constraint condicional), `EmpresaViewSet` (CRUD sem
  DELETE/PUT, auditado) + `branding-login/`, tela `Empresas.jsx` (`/empresas`, menu Administração,
  admin-only). Empresa matriz criada via data migration, sem cores/logos — UI da Arretado
  permanece idêntica. Próximas 5 fases (iFood, Usuários/empresa ativa, temas, Financeiro,
  Dashboard) ainda não iniciadas.
- **Versão do Sistema**: `GET /api/v1/versao/` e rodapé da Sidebar agora derivam a versão de
  `git describe --tags` (nunca mantida à mão). `CHANGELOG.md` (este arquivo) passa a documentar
  cada release a partir daqui.

## [v1.0.0] - 2026-08-10

Baseline — estado do sistema em produção antes da introdução do versionamento por Git.
Cobre todas as fases já concluídas até essa data (ver "Status das Fases" no `CLAUDE.md`
para o detalhamento completo): CRM de Clientes, iFood, PDV Próprio, Orçamentos/Eventos,
Contratos, Dashboard, WhatsApp, Usuários/RBAC, Catálogo & Precificação, Frete por Bairro,
Relatórios iFood, Imagens de Inspiração, Pagamentos Parciais de Evento, Auditoria completa
(criação/edição/status/presença/histórico), Alertas de Evento, Estoque (fases 1-8, incluindo
importação de nota fiscal), Resumo de Cozinha, Módulo Financeiro (fases 0-7) e Sistema de
Backup (Banco + Mídia via Backblaze B2).
