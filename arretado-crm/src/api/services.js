import api from './client'

// ─── CLIENTES ───────────────────────────────────────────────────────────────

export const clientesApi = {
  list:           (params = {}) => api.get('/clientes/', { params }),
  get:            (id)          => api.get(`/clientes/${id}/`),
  create:         (data)        => api.post('/clientes/', data),
  update:         (id, data)    => api.patch(`/clientes/${id}/`, data),
  delete:         (id)          => api.delete(`/clientes/${id}/`),
  ativar:         (id)          => api.post(`/clientes/${id}/ativar/`),
  bloquear:       (id)          => api.post(`/clientes/${id}/bloquear/`),
  addEndereco:    (id, data)    => api.post(`/clientes/${id}/enderecos/`, data),
  updateEndereco: (id, eid, d)  => api.patch(`/clientes/${id}/enderecos/${eid}/`, d),
  removeEndereco: (id, eid)     => api.delete(`/clientes/${id}/enderecos/${eid}/remover/`),
  estatisticas:   ()            => api.get('/clientes/estatisticas/'),
  historico: (id, params = {}) => api.get(`/clientes/${id}/historico/`, { params }),
}

// ─── TAGS ───────────────────────────────────────────────────────────────────

export const tagsApi = {
  list:   ()         => api.get('/tags/'),
  create: (data)     => api.post('/tags/', data),
  update: (id, data) => api.patch(`/tags/${id}/`, data),
  delete: (id)       => api.delete(`/tags/${id}/`),
}

// ─── IFOOD ──────────────────────────────────────────────────────────────────

export const ifoodApi = {
  // Configuração — uma linha por empresa (ver MULTIEMPRESA.md Fase 1)
  getConfig:      ()          => api.get('/ifood/config/'),
  createConfig:   (data)      => api.post('/ifood/config/', data),
  updateConfig:   (id, data)  => api.patch(`/ifood/config/${id}/`, data),
  statusGeral:    (empresaId) => api.get('/ifood/config/status/', { params: empresaId ? { empresa: empresaId } : {} }),
  testarConexao:  (id)        => api.post(`/ifood/config/${id}/testar/`),
  pollingManual:  (id)        => api.post(`/ifood/config/${id}/polling-manual/`),
  ativarPolling:  (id)        => api.post(`/ifood/config/${id}/ativar-polling/`),
  pausarPolling:  (id)        => api.post(`/ifood/config/${id}/pausar-polling/`),
  // Pedidos
  listPedidos:    (params={}) => api.get('/ifood/pedidos/', { params }),
  getPedido:      (id)        => api.get(`/ifood/pedidos/${id}/`),
  estatisticas:   (empresaId) => api.get('/ifood/pedidos/estatisticas/', { params: empresaId ? { empresa: empresaId } : {} }),
  confirmar:      (id)        => api.post(`/ifood/pedidos/${id}/confirmar/`),
  despachar:      (id)        => api.post(`/ifood/pedidos/${id}/despachar/`),
  prontoRetirada: (id)        => api.post(`/ifood/pedidos/${id}/pronto-retirada/`),
  concluir:       (id)        => api.post(`/ifood/pedidos/${id}/concluir/`),
  cancelar:       (id, data)  => api.post(`/ifood/pedidos/${id}/cancelar/`, data),
  motivosCancelamento: (id)   => api.get(`/ifood/pedidos/${id}/motivos-cancelamento/`),
  vincularCliente:(id, clienteId) => api.post(`/ifood/pedidos/${id}/vincular-cliente/`, { cliente_id: clienteId }),
  criarCliente:   (id)        => api.post(`/ifood/pedidos/${id}/criar-cliente/`),
  aceitarNegociacao: (id)     => api.post(`/ifood/pedidos/${id}/aceitar-negociacao/`),
  recusarNegociacao: (id)     => api.post(`/ifood/pedidos/${id}/recusar-negociacao/`),
}

// ─── PDV ────────────────────────────────────────────────────────────────────

export const pdvApi = {
  listCategorias:  (params={}) => api.get('/pdv/categorias/', { params }),
  criarCategoria:  (data)      => api.post('/pdv/categorias/', data),
  updateCategoria: (id, data)  => api.patch(`/pdv/categorias/${id}/`, data),
  deleteCategoria: (id)        => api.delete(`/pdv/categorias/${id}/`),
  listProdutos:    (params={}) => api.get('/pdv/produtos/', { params }),
  getProduto:      (id)        => api.get(`/pdv/produtos/${id}/`),
  criarProduto:    (data)      => api.post('/pdv/produtos/', data),
  updateProduto:   (id, data)  => api.patch(`/pdv/produtos/${id}/`, data),
  deleteProduto:   (id)        => api.delete(`/pdv/produtos/${id}/`),
  updateFoto:      (id, formData) => api.patch(`/pdv/produtos/${id}/`, formData, { headers: { 'Content-Type': undefined } }),
  removerFoto:     (id)        => api.patch(`/pdv/produtos/${id}/`, { foto: null }),
  listPedidos:     (params={}) => api.get('/pdv/pedidos/', { params }),
  getPedido:       (id)        => api.get(`/pdv/pedidos/${id}/`),
  criarPedido:     (data)      => api.post('/pdv/pedidos/', data),
  updatePedido:    (id, data)  => api.patch(`/pdv/pedidos/${id}/`, data),
  cancelarPedido:  (id)        => api.post(`/pdv/pedidos/${id}/cancelar/`),
  concluirPedido:  (id)        => api.post(`/pdv/pedidos/${id}/concluir/`),
  addItem:         (pedidoId, data)   => api.post(`/pdv/pedidos/${pedidoId}/itens/`, data),
  removeItem:      (pedidoId, itemId) => api.delete(`/pdv/pedidos/${pedidoId}/itens/${itemId}/remover/`),
  estatisticas:    ()                 => api.get('/pdv/pedidos/estatisticas/'),

  faixasPreco: {
    criar:     (produtoId, data)          => api.post(`/pdv/produtos/${produtoId}/faixas-preco/`, data),
    atualizar: (produtoId, faixaId, data) => api.patch(`/pdv/produtos/${produtoId}/faixas-preco/${faixaId}/`, data),
    remover:   (produtoId, faixaId)       => api.delete(`/pdv/produtos/${produtoId}/faixas-preco/${faixaId}/remover/`),
  },
  itensKit: {
    adicionar: (produtoId, data)    => api.post(`/pdv/produtos/${produtoId}/itens-kit/`, data),
    remover:   (produtoId, itemId)  => api.delete(`/pdv/produtos/${produtoId}/itens-kit/${itemId}/`),
  },
  precoPara: (produtoId, { quantidade, canal } = {}) =>
    api.get(`/pdv/produtos/${produtoId}/preco/`, { params: { quantidade, canal } }),
}

export const taxasEntregaApi = {
  list:   (params={}) => api.get('/pdv/taxas-entrega/', { params }),
  create: (data)      => api.post('/pdv/taxas-entrega/', data),
  update: (id, data)  => api.patch(`/pdv/taxas-entrega/${id}/`, data),
  remove: (id)        => api.delete(`/pdv/taxas-entrega/${id}/`),
}

export const configEntregaApi = {
  get:    ()     => api.get('/pdv/configuracao-entrega/1/'),
  update: (data) => api.patch('/pdv/configuracao-entrega/1/', data),
}

// ─── PEDIDOS UNIFICADOS ──────────────────────────────────────────────────────

export const pedidosApi = {
  listar:          (params = {}) => api.get('/pedidos/', { params }),
  detalhe:         (id)          => api.get(`/pedidos/${id}/`),
  semCliente:      ()            => api.get('/pedidos/sem-cliente/'),
  vincularCliente: (pedidoId, clienteId) =>
    api.post(`/pedidos/${pedidoId}/vincular-cliente/`, { cliente_id: clienteId }),
}

// ─── USUÁRIOS ────────────────────────────────────────────────────────────────

export const usuariosApi = {
  listar:              (params = {}) => api.get('/usuarios/', { params }),
  criar:               (data)        => api.post('/usuarios/', data),
  atualizar:           (id, data)    => api.patch(`/usuarios/${id}/`, data),
  atualizarPermissoes: (id, perms)   => api.patch(`/usuarios/${id}/`, { perms }),
  remover:             (id)          => api.delete(`/usuarios/${id}/`),
  redefinirSenha:      (id, password) => api.post(`/usuarios/${id}/redefinir-senha/`, { password }),
  // Multi-Empresa — Fase 2 (ver MULTIEMPRESA.md)
  definirEmpresaAtiva: (empresaId)   => api.post('/usuarios/definir-empresa-ativa/', { empresa: empresaId }),
  preferenciaTema:     (tema)        => api.post('/usuarios/preferencia-tema/', { tema }),
}

// ─── AUTH ─────────────────────────────────────────────────────────────────────
// Conectado ao endpoint real: POST /api/v1/usuarios/login/
// O backend valida email + senha (hash bcrypt) e retorna um token real
// (Usuario.auth_token, validado por usuarios.authentication.TokenAuthentication),
// não mais um valor derivado do id.

export const authApi = {
  login: async (email, password) => {
    // Chama o endpoint real de autenticação
    const res = await api.post('/usuarios/login/', { email, password })
    const { token, ...user } = res.data

    // Persiste sessão no localStorage (mesmo padrão anterior)
    localStorage.setItem('auth_user', JSON.stringify(user))
    localStorage.setItem('auth_token', token)

    return user
  },

  logout: async () => {
    try {
      await api.post('/usuarios/logout/')
    } catch {
      // mesmo se o backend falhar, a sessão local é limpa de qualquer forma
    } finally {
      localStorage.removeItem('auth_token')
      localStorage.removeItem('auth_user')
    }
  },

  me: () => {
    const raw = localStorage.getItem('auth_user')
    return raw ? JSON.parse(raw) : null
  },

  // Atualiza o cache local do usuário logado (mesmo objeto já persistido no
  // login) sem novo login — usado depois de trocar empresa ativa/tema, pra
  // sobreviver a um F5. A fonte da verdade continua o backend (Usuario.empresa_ativa/
  // preferencia_tema); isto só mantém o espelho do localStorage coerente,
  // dentro da mesma exceção já documentada em CLAUDE.md (authApi usa localStorage).
  atualizarCache: (patch) => {
    const atual = authApi.me()
    if (!atual) return null
    const atualizado = { ...atual, ...patch }
    localStorage.setItem('auth_user', JSON.stringify(atualizado))
    return atualizado
  },
}

// ─── AUDITORIA (restrito a role=admin) ───────────────────────────────────────

export const auditoriaApi = {
  listar: (params = {}) => api.get('/auditoria/logs/', { params }),
}

// Presença via heartbeat (não é WebSocket — polling REST, ver CLAUDE.md)
export const presencaApi = {
  heartbeat: ({ model, objeto_id }) => api.post('/auditoria/presenca/', { model, objeto_id }),
}

// ─── NOTIFICAÇÕES WHATSAPP ────────────────────────────────────────────────────

export const notificacoesApi = {
  listar:         (params = {}) => api.get('/notificacoes/mensagens/', { params }),
  enviar:         (data)        => api.post('/notificacoes/mensagens/enviar/', data),
  statusConexao:  ()            => api.get('/notificacoes/mensagens/status-conexao/'),
}

export const configWhatsappApi = {
  get:    ()     => api.get('/notificacoes/configuracao/'),
  update: (data) => api.patch('/notificacoes/configuracao/', data),
  testar: ()     => api.post('/notificacoes/configuracao/testar/'),
}

// ─── EVENTOS ─────────────────────────────────────────────────────────────────

export const locaisEventoApi = {
  list:   (params) => api.get('/eventos/locais/', { params }),
  create: (data)   => api.post('/eventos/locais/', data),
  update: (id, d)  => api.patch(`/eventos/locais/${id}/`, d),
  remove: (id)     => api.delete(`/eventos/locais/${id}/`),
}

export const eventosApi = {
  list:            (params) => api.get('/eventos/', { params }),
  detail:          (id)     => api.get(`/eventos/${id}/`),
  create:          (data)   => api.post('/eventos/', data),
  update:          (id, d)  => api.patch(`/eventos/${id}/`, d),
  confirmar:       (id)     => api.post(`/eventos/${id}/confirmar/`),
  iniciarProducao: (id, data) => api.post(`/eventos/${id}/iniciar-producao/`, data),
  marcarPronto:    (id)     => api.post(`/eventos/${id}/marcar-pronto/`),
  entregar:        (id)     => api.post(`/eventos/${id}/entregar/`),
  cancelar:        (id)     => api.post(`/eventos/${id}/cancelar/`),
  adicionarItem:   (id, data)   => api.post(`/eventos/${id}/itens/`, data),
  removerItem:     (id, itemId) => api.delete(`/eventos/${id}/itens/${itemId}/remover/`),
  adicionarPagamento: (id, data, config={}) => api.post(`/eventos/${id}/pagamentos/`, data, config),
  removerPagamento:   (id, pagamentoId) => api.delete(`/eventos/${id}/pagamentos/${pagamentoId}/remover/`),
  adicionarImagens: (id, formData) => api.post(`/eventos/${id}/imagens/`, formData, {
    headers: { 'Content-Type': undefined },
  }),
  removerImagem:   (id, imagemId) => api.delete(`/eventos/${id}/imagens/${imagemId}/remover/`),
  agenda:          (mes)   => api.get('/eventos/agenda/', { params: { mes } }),
  estatisticas:    ()      => api.get('/eventos/estatisticas/'),
  historico:       (id)    => api.get(`/eventos/${id}/historico/`),
  gerarContrato:   (id, data) => api.post(`/eventos/${id}/gerar-contrato/`, data),
  gerarAditivo:    (id)     => api.post(`/eventos/${id}/gerar-aditivo/`),
  // Remarcação e adiamento (ver ADIAMENTO.md) — o acerto do encerramento é sempre calculado pelo backend
  remarcar:        (id, data) => api.post(`/eventos/${id}/remarcar/`, data),
  adiar:           (id, data) => api.post(`/eventos/${id}/adiar/`, data),
  retomar:         (id, data) => api.post(`/eventos/${id}/retomar/`, data),
  prorrogarAdiamento: (id, data) => api.post(`/eventos/${id}/adiamento/prorrogar/`, data),
  contatoAdiamento:   (id, data) => api.post(`/eventos/${id}/adiamento/contato/`, data),
  simularEncerramento: (id, params) => api.get(`/eventos/${id}/adiamento/simular-encerramento/`, { params }),
  encerrarAdiamento:   (id, data) => api.post(`/eventos/${id}/adiamento/encerrar/`, data),
  // Contrato 2027.1
  simularRescisao: (id, params) => api.get(`/eventos/${id}/rescisao/simular/`, { params }),
  rescindir:       (id, data) => api.post(`/eventos/${id}/rescindir/`, data),
  resumoCozinha:   (id, incluirImagens=false) => api.get(`/eventos/${id}/resumo-cozinha/`, {
    params: incluirImagens ? { imagens: 1 } : {}, responseType: 'blob',
  }),
}

// ─── ORÇAMENTOS ──────────────────────────────────────────────────────────────

export const orcamentosApi = {
  list:            (params) => api.get('/eventos/orcamentos/', { params }),
  detail:          (id)     => api.get(`/eventos/orcamentos/${id}/`),
  create:          (data)   => api.post('/eventos/orcamentos/', data),
  update:          (id, d)  => api.patch(`/eventos/orcamentos/${id}/`, d),
  delete:          (id)     => api.delete(`/eventos/orcamentos/${id}/`),
  enviar:          (id)     => api.post(`/eventos/orcamentos/${id}/enviar/`),
  aprovar:         (id)     => api.post(`/eventos/orcamentos/${id}/aprovar/`),
  recusar:         (id)     => api.post(`/eventos/orcamentos/${id}/recusar/`),
  restaurar:       (id)     => api.post(`/eventos/orcamentos/${id}/restaurar/`),
  pdf:             (id)     => api.get(`/eventos/orcamentos/${id}/pdf/`, { responseType: 'blob' }),
  converterEmEvento: (id, data) => api.post(`/eventos/orcamentos/${id}/converter-em-evento/`, data),
  adicionarItem:   (id, data)   => api.post(`/eventos/orcamentos/${id}/itens/`, data),
  editarItem:      (id, itemId, data) => api.patch(`/eventos/orcamentos/${id}/itens/${itemId}/editar/`, data),
  removerItem:     (id, itemId) => api.delete(`/eventos/orcamentos/${id}/itens/${itemId}/remover/`),
  adicionarImagens: (id, formData) => api.post(`/eventos/orcamentos/${id}/imagens/`, formData, {
    headers: { 'Content-Type': undefined },
  }),
  removerImagem:    (id, imgId)    => api.delete(`/eventos/orcamentos/${id}/imagens/${imgId}/remover/`),
  enviarWhatsApp:  (id, data)   => api.post(`/eventos/orcamentos/${id}/enviar-whatsapp/`, data),
  gerarContrato:   (id, data)   => api.post(`/eventos/orcamentos/${id}/gerar-contrato/`, data),
  historico:       (id)     => api.get(`/eventos/orcamentos/${id}/historico/`),
}

// ─── CONTRATOS ───────────────────────────────────────────────────────────────

export const contratosApi = {
  list:           (params) => api.get('/eventos/contratos/', { params }),
  detail:         (id)     => api.get(`/eventos/contratos/${id}/`),
  pdf:            (id)     => api.get(`/eventos/contratos/${id}/pdf/`, { responseType: 'blob' }),
  enviarWhatsApp: (id, data) => api.post(`/eventos/contratos/${id}/enviar-whatsapp/`, data),
}

// ─── ADITIVOS DE CONTRATO ────────────────────────────────────────────────────

export const aditivosApi = {
  list:           (params) => api.get('/eventos/aditivos/', { params }),
  detail:         (id)     => api.get(`/eventos/aditivos/${id}/`),
  pdf:            (id)     => api.get(`/eventos/aditivos/${id}/pdf/`, { responseType: 'blob' }),
  enviarWhatsApp: (id, data) => api.post(`/eventos/aditivos/${id}/enviar-whatsapp/`, data),
}

export const configContratoApi = {
  get:    ()     => api.get('/eventos/configuracao-contrato/1/'),
  update: (data) => api.patch('/eventos/configuracao-contrato/1/', data),
}

// ─── ALERTAS DE EVENTO ────────────────────────────────────────────────────────

export const alertasEventoApi = {
  configGet:    ()     => api.get('/eventos/configuracao-alertas/1/'),
  configUpdate: (data) => api.patch('/eventos/configuracao-alertas/1/', data),
  telefones: {
    list:   ()     => api.get('/eventos/telefones-alerta/'),
    create: (data) => api.post('/eventos/telefones-alerta/', data),
    remove: (id)   => api.delete(`/eventos/telefones-alerta/${id}/`),
  },
}

// ─── FICHAS / PRECIFICAÇÃO ────────────────────────────────────────────────────

export const fichasApi = {
  // Matérias-primas
  listarMaterias:        (params) => api.get('/fichas/materias-primas/', { params }),
  getMateriaDetalhe:     (id)     => api.get(`/fichas/materias-primas/${id}/`),
  criarMateria:          (data)   => api.post('/fichas/materias-primas/', data),
  atualizarMateria:      (id, d)  => api.patch(`/fichas/materias-primas/${id}/`, d),
  atualizarPrecoMateria: (id, d)  => api.post(`/fichas/materias-primas/${id}/atualizar-preco/`, d),

  // Fichas técnicas
  listarFichas:   (params) => api.get('/fichas/fichas/', { params }),
  detalharFicha:  (id)     => api.get(`/fichas/fichas/${id}/`),
  criarFicha:     (data)   => api.post('/fichas/fichas/', data),
  atualizarFicha: (id, d)  => api.patch(`/fichas/fichas/${id}/`, d),
  resumoFicha:    (id)     => api.get(`/fichas/fichas/${id}/resumo/`),
  adicionarItemFicha: (id, d)   => api.post(`/fichas/fichas/${id}/adicionar-item/`, d),
  removerItemFicha:   (id, iid) => api.delete(`/fichas/fichas/${id}/remover-item/${iid}/`),

  // Parâmetros do negócio
  getParametros:    ()     => api.get('/fichas/parametros/1/'),
  salvarParametros: (data) => api.patch('/fichas/parametros/1/', data),

  // Ajuste linear
  previewAjuste:  (data) => api.post('/fichas/ajuste-linear/', { ...data, confirmar: false }),
  aplicarAjuste:  (data) => api.post('/fichas/ajuste-linear/', { ...data, confirmar: true }),
  desfazerAjuste: (id)   => api.post(`/fichas/desfazer-ajuste/${id}/`),
  exportarPreviewAjuste: (data, formato) => api.post(
    '/fichas/ajuste-linear/', { ...data, confirmar: false, formato }, { responseType: 'blob' },
  ),

  // Snapshots
  listarSnapshots: (params) => api.get('/fichas/snapshots/', { params }),

  // Produtos (para semáforo — reutiliza pdvApi mas com segmento)
  listarProdutos:  (params) => api.get('/pdv/produtos/', { params }),
  atualizarProduto:(id, d)  => api.patch(`/pdv/produtos/${id}/`, d),
}

// ─── ESTOQUE ──────────────────────────────────────────────────────────────────

export const estoqueApi = {
  movimentos: {
    list: (params = {}) => api.get('/estoque/movimentos/', { params }),
  },
  registrarCompra:   (data) => api.post('/estoque/compras/registrar/', data),
  ajusteInventario:  (data) => api.post('/estoque/ajuste-inventario/', data),
  producoes: {
    list:    (params = {}) => api.get('/estoque/producoes/', { params }),
    create:  (data)        => api.post('/estoque/producoes/', data),
    preview: (params)      => api.get('/estoque/producoes/preview/', { params }),
  },
  configuracao: {
    get:    ()     => api.get('/estoque/configuracao/1/'),
    update: (data) => api.patch('/estoque/configuracao/1/', data),
  },
  telefonesAlerta: {
    list:   ()     => api.get('/estoque/telefones-alerta/'),
    create: (data) => api.post('/estoque/telefones-alerta/', data),
    remove: (id)   => api.delete(`/estoque/telefones-alerta/${id}/`),
  },
  configuracaoIA: {
    get:    ()     => api.get('/estoque/configuracao-ia/1/'),
    update: (data) => api.patch('/estoque/configuracao-ia/1/', data),
  },
  notas: {
    importar:   (formData) => api.post('/estoque/notas/', formData, { headers: { 'Content-Type': undefined } }),
    list:       (params = {}) => api.get('/estoque/notas/', { params }),
    retrieve:   (id) => api.get(`/estoque/notas/${id}/`),
    editarItem: (notaId, itemId, data) => api.patch(`/estoque/notas/${notaId}/itens/${itemId}/`, data),
    confirmar:  (id) => api.post(`/estoque/notas/${id}/confirmar/`),
    descartar:  (id) => api.post(`/estoque/notas/${id}/descartar/`),
  },
}

// ─── RELATÓRIOS ───────────────────────────────────────────────────────────────

export const relatoriosApi = {
  ifood: (params = {}) => api.get('/relatorios/ifood/', { params }),
  produtosMaisVendidos: (params = {}) => api.get('/relatorios/produtos-mais-vendidos/', { params }),
  eventos: (params = {}) => api.get('/relatorios/eventos/', { params }),
  catalogo: (params = {}) => api.get('/relatorios/catalogo/', { params }),
}

// ─── DASHBOARD ────────────────────────────────────────────────────────────────

export const dashboardApi = {
  resumo: (params = {}) => api.get('/dashboard/resumo/', { params }),
}

// ─── FINANCEIRO ───────────────────────────────────────────────────────────────

export const financeiroApi = {
  categorias: {
    list:   (params = {}) => api.get('/financeiro/categorias/', { params }),
    create: (data)        => api.post('/financeiro/categorias/', data),
    update: (id, data)    => api.patch(`/financeiro/categorias/${id}/`, data),
    remove: (id)          => api.delete(`/financeiro/categorias/${id}/`),
  },
  contasBancarias: {
    list:   (params = {}) => api.get('/financeiro/contas-bancarias/', { params }),
    create: (data, empresa) => api.post('/financeiro/contas-bancarias/', data, { params: { empresa } }),
    update: (id, data)    => api.patch(`/financeiro/contas-bancarias/${id}/`, data),
  },
  fornecedores: {
    list:   (params = {}) => api.get('/financeiro/fornecedores/', { params }),
    create: (data)        => api.post('/financeiro/fornecedores/', data),
    update: (id, data)    => api.patch(`/financeiro/fornecedores/${id}/`, data),
    remove: (id)          => api.delete(`/financeiro/fornecedores/${id}/`),
  },
  contasPagar: {
    list:     (params = {}) => api.get('/financeiro/contas-pagar/', { params }),
    create:   (data, empresa) => api.post('/financeiro/contas-pagar/', data, { params: { empresa } }),
    update:   (id, data)    => api.patch(`/financeiro/contas-pagar/${id}/`, data),
    baixa:    (id, data, config = {}) => api.post(`/financeiro/contas-pagar/${id}/baixa/`, data, config),
    cancelar: (id)          => api.post(`/financeiro/contas-pagar/${id}/cancelar/`),
    resumo:   (params = {}) => api.get('/financeiro/contas-pagar/resumo/', { params }),
  },
  contasReceber: {
    list:   (params = {}) => api.get('/financeiro/contas-receber/', { params }),
    create: (data, empresa) => api.post('/financeiro/contas-receber/', data, { params: { empresa } }),
    update: (id, data)    => api.patch(`/financeiro/contas-receber/${id}/`, data),
    baixa:  (id, data, config = {}) => api.post(`/financeiro/contas-receber/${id}/baixa/`, data, config),
    resumo: (params = {}) => api.get('/financeiro/contas-receber/resumo/', { params }),
  },
  recorrentes: {
    list:   (params = {}) => api.get('/financeiro/recorrentes/', { params }),
    create: (data, empresa) => api.post('/financeiro/recorrentes/', data, { params: { empresa } }),
    update: (id, data)    => api.patch(`/financeiro/recorrentes/${id}/`, data),
  },
  movimentos: {
    list:   (params = {}) => api.get('/financeiro/movimentos/', { params }),
    manual: (data, config = {}) => api.post('/financeiro/movimentos/manual/', data, config),
  },
  conferencias: {
    list:   (params = {}) => api.get('/financeiro/conferencias/', { params }),
    create: (data)        => api.post('/financeiro/conferencias/', data),
  },
  // empresa: id da empresa ativa, ou 'todas' pro consolidado (ver MULTIEMPRESA.md Fase 4)
  fluxoCaixa: (dias = 14, empresa) => api.get('/financeiro/fluxo-caixa/', { params: { dias, empresa } }),
  configuracao: {
    get:    (empresa)       => api.get('/financeiro/configuracao/1/', { params: { empresa } }),
    update: (data, empresa) => api.patch('/financeiro/configuracao/1/', data, { params: { empresa } }),
  },
  telefonesAlerta: {
    list:   ()     => api.get('/financeiro/telefones-alerta/'),
    create: (data) => api.post('/financeiro/telefones-alerta/', data),
    remove: (id)   => api.delete(`/financeiro/telefones-alerta/${id}/`),
  },
}

// ─── EMPRESAS (multi-empresa — Fase 0) ─────────────────────────────────────────

export const empresasApi = {
  list:   (params = {}) => api.get('/empresas/', { params }),
  create: (data)        => api.post('/empresas/', data),
  update: (id, data)    => api.patch(`/empresas/${id}/`, data),
  // campo: 'logo_horizontal' | 'logo_negativo' | 'logo_simbolo' | 'timbre'
  // FormData (arquivo) precisa de Content-Type undefined — navegador define o boundary (ver CLAUDE.md)
  uploadArquivo: (id, campo, file) => {
    const formData = new FormData()
    formData.append(campo, file)
    return api.patch(`/empresas/${id}/`, formData, { headers: { 'Content-Type': undefined } })
  },
  removerArquivo: (id, campo) => api.patch(`/empresas/${id}/`, { [campo]: null }),
  brandingLogin:  ()          => api.get('/empresas/branding-login/'),
}

// ─── COBRANÇA (régua de cobrança de Eventos — ver COBRANCA.md) ────────────────

export const cobrancaApi = {
  configuracao: {
    get:    ()     => api.get('/cobranca/configuracao/1/'),
    update: (data) => api.patch('/cobranca/configuracao/1/', data),
  },
  etapas: {
    list:    ()         => api.get('/cobranca/etapas/', { params: { page_size: 100 } }),
    create:  (data)      => api.post('/cobranca/etapas/', data),
    update:  (id, data)  => api.patch(`/cobranca/etapas/${id}/`, data),
    preview: (data)      => api.post('/cobranca/etapas/preview/', data),
  },
  fila: {
    list: (params = {}) => api.get('/cobranca/fila/', { params }),
  },
  linhaDoTempo: (eventoId) => api.get(`/cobranca/eventos/${eventoId}/linha-do-tempo/`),
  envios: {
    list: (params = {}) => api.get('/cobranca/envios/', { params }),
  },
  ligacoes: {
    list:   (params = {}) => api.get('/cobranca/ligacoes/', { params }),
    create: (data)        => api.post('/cobranca/ligacoes/', data),
  },
  pausas: {
    list:     (params = {}) => api.get('/cobranca/pausas/', { params }),
    create:   (data)        => api.post('/cobranca/pausas/', data),
    encerrar: (id, data)    => api.post(`/cobranca/pausas/${id}/encerrar/`, data),
  },
}

// ─── ATENDIMENTO (chat iFood via extensão — ver ATENDIMENTO_IFOOD.md) ──────────

export const atendimentoApi = {
  configuracao: {
    get:    ()     => api.get('/atendimento/configuracao/'),
    update: (data) => api.patch('/atendimento/configuracao/', data),
  },
  modelos: {
    list:    ()         => api.get('/atendimento/modelos/'),
    update:  (id, data) => api.patch(`/atendimento/modelos/${id}/`, data),
    preview: (data)     => api.post('/atendimento/modelos/preview/', data),
  },
  mensagens: {
    list:     (params = {}) => api.get('/atendimento/mensagens/', { params }),
    manual:   (data)        => api.post('/atendimento/mensagens/manual/', data),
    cancelar: (id)          => api.post(`/atendimento/mensagens/${id}/cancelar/`),
    reenviar: (id)          => api.post(`/atendimento/mensagens/${id}/reenviar/`),
  },
  conversas: {
    list:    (params = {}) => api.get('/atendimento/conversas/', { params }),
    devolver: (id)         => api.post(`/atendimento/conversas/${id}/devolver/`),
  },
  statusExtensao: () => api.get('/atendimento/status-extensao/'),
  extensao: {
    getConfig:    ()     => api.get('/atendimento/configuracao-extensao/'),
    updateConfig: (data) => api.patch('/atendimento/configuracao-extensao/', data),
  },
  tokens: {
    list:    ()     => api.get('/atendimento/tokens/'),
    create:  (data) => api.post('/atendimento/tokens/', data),
    revogar: (id)   => api.post(`/atendimento/tokens/${id}/revogar/`),
  },
}

// ─── SISTEMA (versão — derivada do Git, ver CLAUDE.md) ─────────────────────────

export const sistemaApi = {
  versao: () => api.get('/versao/'),
}
export const avaliacoesApi = {
  configuracao: {
    get:    ()     => api.get('/avaliacoes/configuracao/'),
    update: (data) => api.patch('/avaliacoes/configuracao/', data),
  },
  list:        (params = {}) => api.get('/avaliacoes/avaliacoes/', { params }),
  detalhe:     (id)          => api.get(`/avaliacoes/avaliacoes/${id}/`),
  responder:   (id, texto)   => api.post(`/avaliacoes/avaliacoes/${id}/responder/`, { texto }),
  validarTexto:(texto)       => api.post('/avaliacoes/validar-texto/', { texto }),
  aprovar:     (id, texto)   => api.post(`/avaliacoes/avaliacoes/${id}/aprovar/`, { texto }),
  regerar:     (id)          => api.post(`/avaliacoes/avaliacoes/${id}/regerar/`),
  descartar:   (id, motivo)  => api.post(`/avaliacoes/avaliacoes/${id}/descartar/`, { motivo }),
  resumo:      ()            => api.get('/avaliacoes/resumo/'),
  pontuacao:   (params = {}) => api.get('/avaliacoes/pontuacao/', { params }),
  sincronizar: ()            => api.post('/avaliacoes/sincronizar/'),
  // Só existem na instância isolada de homologação (404 em produção)
  aoVivo: {
    listar:  (params = {}) => api.get('/avaliacoes/ao-vivo/avaliacoes/', { params }),
    detalhe: (reviewId)    => api.get(`/avaliacoes/ao-vivo/avaliacoes/${encodeURIComponent(reviewId)}/`),
  },
}
