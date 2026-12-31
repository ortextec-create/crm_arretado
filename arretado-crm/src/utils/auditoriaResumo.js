// Compartilhado entre Auditoria.jsx (log geral, restrito a admin) e a seção/aba
// de "Histórico" dentro do modal de detalhe de Orçamento/Evento — mesmo shape
// de log (LogAuditoriaSerializer), mesma lógica de rótulo/cor/resumo.

export const ACAO_LABEL = {
  login_sucesso: 'Login',
  login_falha: 'Login falhou',
  logout: 'Logout',
  usuario_criado: 'Usuário criado',
  usuario_editado: 'Usuário editado',
  usuario_removido: 'Usuário removido',
  permissao_alterada: 'Permissão alterada',
  senha_redefinida: 'Senha redefinida',
  pagamento_registrado: 'Pagamento registrado',
  pagamento_removido: 'Pagamento removido',
  contrato_emitido: 'Contrato emitido',
  contrato_enviado: 'Contrato enviado',
  aditivo_emitido: 'Aditivo de contrato emitido',
  aditivo_enviado: 'Aditivo de contrato enviado',
  ajuste_linear_aplicado: 'Ajuste linear aplicado',
  ajuste_linear_desfeito: 'Ajuste linear desfeito',
  preco_materia_atualizado: 'Preço de matéria-prima atualizado',
  parametros_negocio_alterados: 'Parâmetros de negócio alterados',
  config_contrato_alterada: 'Configuração de contrato alterada',
  config_entrega_alterada: 'Configuração de entrega alterada',
  config_whatsapp_alterada: 'Configuração de WhatsApp alterada',
  config_alerta_evento_alterada: 'Configuração de alertas de evento alterada',
  registro_excluido: 'Registro excluído',
  registro_criado: 'Registro criado',
  registro_atualizado: 'Registro atualizado',
  status_alterado: 'Status alterado',
  item_adicionado: 'Item adicionado',
  orcamento_convertido_em_evento: 'Convertido em evento',
  cobranca_config_alterada: 'Configuração de cobrança alterada',
  cobranca_etapa_criada: 'Etapa da régua criada',
  cobranca_etapa_alterada: 'Etapa da régua alterada',
  cobranca_pausada: 'Régua de cobrança pausada',
  cobranca_retomada: 'Régua de cobrança retomada',
  cobranca_ligacao_registrada: 'Ligação de cobrança registrada',
  evento_remarcado: 'Evento remarcado',
  evento_adiado: 'Evento adiado',
  evento_retomado: 'Evento retomado',
  adiamento_prorrogado: 'Adiamento prorrogado',
  adiamento_encerrado: 'Adiamento encerrado',
  evento_rescindido: 'Evento rescindido',
  config_avaliacoes_alterada: 'Configuração de avaliações alterada',
  avaliacao_resposta_aprovada: 'Resposta de avaliação aprovada',
  avaliacao_resposta_manual: 'Resposta de avaliação escrita pela equipe',
  avaliacao_descartada: 'Avaliação marcada para não responder',
  avaliacao_resposta_aprovada: 'Resposta de avaliação aprovada',
  avaliacao_resposta_manual: 'Resposta de avaliação escrita pela equipe',
  avaliacao_descartada: 'Avaliação marcada para não responder',
}

export const ACAO_COR = {
  login_sucesso: 'var(--verde)',
  login_falha: '#ef4444',
  logout: 'var(--muted)',
  usuario_criado: 'var(--verde)',
  usuario_editado: 'var(--caramelo)',
  usuario_removido: '#ef4444',
  permissao_alterada: 'var(--caramelo)',
  senha_redefinida: 'var(--caramelo)',
  pagamento_registrado: 'var(--verde)',
  pagamento_removido: '#ef4444',
  contrato_emitido: 'var(--verde)',
  contrato_enviado: 'var(--caramelo)',
  aditivo_emitido: 'var(--verde)',
  aditivo_enviado: 'var(--caramelo)',
  ajuste_linear_aplicado: 'var(--caramelo)',
  ajuste_linear_desfeito: '#ef4444',
  preco_materia_atualizado: 'var(--caramelo)',
  parametros_negocio_alterados: 'var(--caramelo)',
  config_contrato_alterada: 'var(--caramelo)',
  config_entrega_alterada: 'var(--caramelo)',
  config_whatsapp_alterada: 'var(--caramelo)',
  config_alerta_evento_alterada: 'var(--caramelo)',
  registro_excluido: '#ef4444',
  registro_criado: 'var(--verde)',
  registro_atualizado: 'var(--caramelo)',
  status_alterado: 'var(--caramelo)',
  item_adicionado: 'var(--verde)',
  orcamento_convertido_em_evento: 'var(--verde)',
  cobranca_config_alterada: 'var(--caramelo)',
  cobranca_etapa_criada: 'var(--verde)',
  cobranca_etapa_alterada: 'var(--caramelo)',
  cobranca_pausada: 'var(--caramelo)',
  cobranca_retomada: 'var(--verde)',
  cobranca_ligacao_registrada: 'var(--caramelo)',
  evento_remarcado: 'var(--caramelo)',
  evento_adiado: 'var(--warning)',
  evento_retomado: 'var(--verde)',
  adiamento_prorrogado: 'var(--caramelo)',
  adiamento_encerrado: '#ef4444',
  evento_rescindido: '#ef4444',
  config_avaliacoes_alterada: 'var(--caramelo)',
  avaliacao_resposta_aprovada: 'var(--verde)',
  avaliacao_resposta_manual: 'var(--verde)',
  avaliacao_descartada: 'var(--warning)',
  avaliacao_resposta_aprovada: 'var(--verde)',
  avaliacao_resposta_manual: 'var(--verde)',
  avaliacao_descartada: '#ef4444',
}

export function dataFmt(iso) {
  if (!iso) return '—'
  return new Date(iso).toLocaleString('pt-BR', {
    day: '2-digit', month: '2-digit', year: '2-digit', hour: '2-digit', minute: '2-digit',
  })
}

export function resumo(log) {
  const d = log.detalhes || {}
  switch (log.acao) {
    case 'login_falha':
      return `Tentativa com ${d.email ?? '—'} (${d.motivo ?? '—'})`
    case 'usuario_criado':
      return `${d.criado_nome ?? '—'} (${d.role_inicial ?? '—'})`
    case 'usuario_removido':
      return `${d.removido_nome ?? '—'}`
    case 'permissao_alterada':
      return d.role_antes ? `role: ${d.role_antes} → ${d.role_depois}` : 'permissões alteradas'
    case 'senha_redefinida':
      return `${d.usuario_nome ?? '—'}`
    case 'pagamento_registrado':
    case 'pagamento_removido':
      return `Evento ${d.evento_numero ?? d.evento_id ?? '—'} · R$ ${d.valor ?? '—'} (${d.forma_pagamento ?? '—'})`
    case 'contrato_emitido':
      return `${d.contrato_numero ?? '—'} · ${d.cliente ?? '—'} · R$ ${d.valor_total ?? '—'}`
    case 'contrato_enviado':
      return `${d.contrato_numero ?? '—'} · ${d.cliente ?? '—'} · ${d.telefone ?? '—'}`
    case 'aditivo_emitido':
      return `${d.aditivo_numero ?? '—'} · R$ ${d.valor_total_anterior ?? '—'} → R$ ${d.valor_total_novo ?? '—'}`
    case 'aditivo_enviado':
      return `${d.aditivo_numero ?? '—'} · ${d.cliente ?? '—'} · ${d.telefone ?? '—'}`
    case 'ajuste_linear_aplicado':
      return `${d.descricao ?? '—'} (snapshot #${d.snapshot_id ?? '—'})`
    case 'ajuste_linear_desfeito':
      return `${d.descricao ?? '—'} · ${d.produtos_restaurados ?? 0} produto(s) restaurado(s)`
    case 'preco_materia_atualizado':
      return `${d.materia_nome ?? '—'}: R$ ${d.valor_antigo ?? '—'} → R$ ${d.valor_novo ?? '—'}`
    case 'parametros_negocio_alterados':
    case 'config_contrato_alterada':
    case 'config_entrega_alterada':
    case 'config_whatsapp_alterada':
    case 'config_alerta_evento_alterada':
      return Object.keys(d.depois ?? {}).join(', ') || '—'
    case 'registro_excluido':
      return `${d.model ?? '—'} #${d.id ?? '—'} — ${d.descricao ?? ''}`
    case 'registro_criado':
      return `${d.model ?? '—'} #${d.id ?? '—'} criado — ${d.descricao ?? ''}`
    case 'registro_atualizado':
      return `${d.model ?? '—'} #${d.id ?? '—'}: ${Object.keys(d.campos ?? {}).join(', ') || '—'}`
    case 'status_alterado':
      return `${d.model ?? '—'} ${d.numero ?? d.id ?? '—'}: ${d.de ?? '—'} → ${d.para ?? '—'}`
    case 'item_adicionado':
      return `${d.model ?? '—'} — ${d.nome ?? '—'} (R$ ${d.preco_total ?? '—'})`
    case 'orcamento_convertido_em_evento':
      return `${d.orcamento_numero ?? '—'} → ${d.evento_numero ?? '—'}`
    case 'cobranca_config_alterada':
      return Object.keys(d.depois ?? {}).join(', ') || '—'
    case 'cobranca_etapa_criada':
    case 'cobranca_etapa_alterada':
      return `D${d.dias > 0 ? '+' : ''}${d.dias ?? '—'}`
    case 'cobranca_pausada':
      return `Evento ${d.evento_numero ?? '—'} · até ${d.pausado_ate ?? '—'}`
    case 'cobranca_retomada':
      return `Evento ${d.evento_numero ?? '—'}`
    case 'cobranca_ligacao_registrada':
      return `Evento ${d.evento_numero ?? '—'} · ${d.atendeu ? 'atendeu' : 'não atendeu'}`
    case 'evento_remarcado':
    case 'evento_retomado':
      return `${d.data_anterior ?? '—'} → ${d.data_nova ?? '—'}`
    case 'evento_adiado':
      return `Evento ${d.evento_numero ?? '—'} · limite ${d.limite ?? '—'}`
    case 'adiamento_prorrogado':
      return `Novo limite ${d.limite ?? '—'}`
    case 'evento_rescindido':
      return `Evento ${d.evento_numero ?? '—'} · devolução ${d.devolucao ?? '—'}`
    case 'adiamento_encerrado':
      return `${d.desfecho ?? '—'}`
    default:
      return '—'
  }
}
