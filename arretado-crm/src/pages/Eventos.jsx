import { useState, useEffect, useCallback, Fragment } from 'react'
import { eventosApi, locaisEventoApi, clientesApi, contratosApi, aditivosApi, configContratoApi } from '../api/services'
import { pdvApi, taxasEntregaApi } from '../api/services'
import { Btn, Modal, Spinner, Toast, Empty, NaturezaBadge, SeletorNatureza } from '../components/ui'
import PresencaAtiva from '../components/ui/PresencaAtiva'
import CobrancaBadge from '../components/cobranca/CobrancaBadge'
import AtorAcao from '../components/ui/AtorAcao'
import { ACAO_LABEL, ACAO_COR, dataFmt, resumo } from '../utils/auditoriaResumo'
import styles from './Eventos.module.css'

// ─── Helpers ─────────────────────────────────────────────────────────────────

const TIPO_EVENTO_LABELS = {
  casamento:   'Casamento',
  formatura:   'Formatura',
  aniversario: 'Aniversário',
  corporativo: 'Corporativo',
  batizado:    'Batizado',
  cha:         'Chá de bebê / revelação',
  outro:       'Outro',
}

const TIPO_EVENTO_ICONS = {
  casamento:   'ti-heart',
  formatura:   'ti-school',
  aniversario: 'ti-cake',
  corporativo: 'ti-briefcase',
  batizado:    'ti-star',
  cha:         'ti-baby-carriage',
  outro:       'ti-calendar-event',
}

const STATUS_CONFIG = {
  orcamento:   { label: 'Orçamento',    color: '#6B7280' },
  confirmado:  { label: 'Confirmado',   color: '#2563EB' },
  em_producao: { label: 'Em produção',  color: '#D97706' },
  pronto:      { label: 'Pronto',       color: '#059669' },
  entregue:    { label: 'Entregue',     color: '#7C3AED' },
  cancelado:   { label: 'Cancelado',    color: '#DC2626' },
  adiado:      { label: 'Adiado',       color: '#0E7490' },
}

const STATUS_TABS = [
  { key: '',           label: 'Todos' },
  { key: 'orcamento',  label: 'Orçamento' },
  { key: 'confirmado', label: 'Confirmado' },
  { key: 'em_producao',label: 'Em produção' },
  { key: 'pronto',     label: 'Pronto' },
  { key: 'entregue',   label: 'Entregue' },
  { key: 'adiado',     label: 'Adiados', icon: 'ti-player-pause' },
]

// Sequência do stepper de status do modal de detalhe (exclui 'cancelado', tratado à parte)
const STATUS_STEPS = ['orcamento', 'confirmado', 'em_producao', 'pronto', 'entregue']

const FORMA_PAGAMENTO_LABELS = {
  pix:      'Pix',
  dinheiro: 'Dinheiro',
  cartao:   'Cartão',
  outro:    'Outro',
}

const PAGAMENTO_STATUS_LABELS = {
  pago:     'Pago',
  pendente: 'Pendente',
}

const fmt = (v) => Number(v || 0).toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' })
const fmtData = (d) => {
  if (!d) return '—'
  const [y, m, day] = d.split('-')
  return `${day}/${m}/${y}`
}
const hojeISO = () => {
  const n = new Date()
  return `${n.getFullYear()}-${String(n.getMonth() + 1).padStart(2, '0')}-${String(n.getDate()).padStart(2, '0')}`
}
const somaDiasISO = (iso, dias) => {
  const d = new Date(`${iso}T12:00:00`)
  d.setDate(d.getDate() + dias)
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}
const erroApi = (e, padrao) => e?.response?.data?.mensagem || e?.response?.data?.detail || padrao
const mesAtual = () => {
  const n = new Date()
  return `${n.getFullYear()}-${String(n.getMonth() + 1).padStart(2, '0')}`
}

// ─── Componente principal ─────────────────────────────────────────────────────

export default function Eventos() {
  const [view,       setView]       = useState('lista')   // 'lista' | 'agenda'
  const [eventos,    setEventos]    = useState([])
  const [stats,      setStats]      = useState(null)
  const [agenda,     setAgenda]     = useState({})
  const [loading,    setLoading]    = useState(true)
  const [statusTab,  setStatusTab]  = useState('')
  const [search,     setSearch]     = useState('')
  const [mes,        setMes]        = useState(mesAtual())
  const [toast,      setToast]      = useState(null)

  // Modais
  const [showNovo,    setShowNovo]    = useState(false)
  const [showDetalhe, setShowDetalhe] = useState(false)
  const [showEditar,  setShowEditar]  = useState(false)
  const [eventoAtivo, setEventoAtivo] = useState(null)
  const [reenviarInfo, setReenviarInfo] = useState(null) // { contrato, nomeCliente, telefoneDisplay }
  const [emitirEvento, setEmitirEvento] = useState(null) // evento ativo pro modal de Emitir Contrato
  const [aditivoEvento, setAditivoEvento] = useState(null) // evento ativo pro modal de Emitir Aditivo
  const [acaoData, setAcaoData] = useState(null) // { tipo: 'remarcar'|'adiar'|'retomar'|'encerrar'|'prorrogar'|'contato' }

  // ── Carregamento ──────────────────────────────────────────────────────────

  const loadEventos = useCallback(async () => {
    setLoading(true)
    try {
      const params = {}
      if (statusTab)  params.status = statusTab
      if (search)     params.search = search
      if (view === 'agenda') params.mes = mes
      const res = await eventosApi.list(params)
      let lista = res.data.results ?? res.data
      // Aba Adiados: fila de trabalho, limite mais próximo primeiro
      if (statusTab === 'adiado') {
        lista = [...lista].sort((a, b) => (a.adiado_limite || '9999').localeCompare(b.adiado_limite || '9999'))
      }
      setEventos(lista)
    } catch { /* silencioso */ }
    finally { setLoading(false) }
  }, [statusTab, search, view, mes])

  const loadStats = useCallback(async () => {
    try {
      const res = await eventosApi.estatisticas()
      setStats(res.data)
    } catch { /* silencioso */ }
  }, [])

  const loadAgenda = useCallback(async () => {
    try {
      const res = await eventosApi.agenda(mes)
      setAgenda(res.data.agenda ?? {})
    } catch { /* silencioso */ }
  }, [mes])

  useEffect(() => { loadEventos(); loadStats() }, [loadEventos, loadStats])
  useEffect(() => { if (view === 'agenda') loadAgenda() }, [view, loadAgenda])

  // ── Ação de status ────────────────────────────────────────────────────────

  const handleAcao = async (acao, eventoId) => {
    try {
      const fn = {
        confirmar:        () => eventosApi.confirmar(eventoId),
        iniciar_producao: () => eventosApi.iniciarProducao(eventoId),
        marcar_pronto:    () => eventosApi.marcarPronto(eventoId),
        entregar:         () => eventosApi.entregar(eventoId),
        cancelar:         () => eventosApi.cancelar(eventoId),
      }[acao]
      if (!fn) return
      let res
      try {
        res = await fn()
      } catch (e) {
        // Contrato 2027.1 à distância: produção dentro do prazo de desistência só confirmando
        if (e?.response?.data?.detail !== 'prazo_desistencia') throw e
        if (!window.confirm(`${e.response.data.mensagem}\n\nIniciar a produção mesmo assim?`)) return
        res = await eventosApi.iniciarProducao(eventoId, { confirmar_desistencia: true })
      }
      setEventoAtivo(res.data)
      loadEventos(); loadStats()
      setToast({ message: 'Status atualizado com sucesso.', type: 'success' })
    } catch {
      setToast({ message: 'Erro ao atualizar status.', type: 'error' })
    }
  }

  const abrirDetalhe = async (id) => {
    try {
      const res = await eventosApi.detail(id)
      setEventoAtivo(res.data)
      setShowDetalhe(true)
    } catch {
      setToast({ message: 'Erro ao carregar evento.', type: 'error' })
    }
  }

  const abrirReenviarContrato = (ev) => {
    if (!ev.contrato) return
    setReenviarInfo({
      contrato: ev.contrato,
      nomeCliente: ev.nome_cliente_display,
      telefoneDisplay: ev.telefone_display,
    })
  }

  const handleContratoReenviado = () => {
    setReenviarInfo(null)
    loadEventos()
    if (eventoAtivo) {
      eventosApi.detail(eventoAtivo.id).then(r => setEventoAtivo(r.data)).catch(() => {})
    }
    setToast({ message: 'Contrato reenviado por WhatsApp com sucesso!', type: 'success' })
  }

  const abrirEmitirContrato = (ev) => {
    if (!ev.tem_orcamento_origem) return
    setEmitirEvento(ev)
  }

  const abrirEmitirAditivo = (ev) => {
    if (!ev.aditivo_disponivel && !ev.contrato_divergente) return
    setAditivoEvento(ev)
  }

  const handleAditivoEmitido = () => {
    loadEventos()
    if (eventoAtivo) {
      eventosApi.detail(eventoAtivo.id).then(r => setEventoAtivo(r.data)).catch(() => {})
    }
    setToast({ message: 'Aditivo de contrato emitido com sucesso!', type: 'success' })
  }

  const handleResumoCozinha = async (eventoId, temImagens) => {
    const incluirImagens = temImagens
      ? window.confirm('Incluir as imagens de inspiração numa folha separada do PDF?')
      : false
    try {
      const res = await eventosApi.resumoCozinha(eventoId, incluirImagens)
      const url = URL.createObjectURL(new Blob([res.data], { type: 'application/pdf' }))
      window.open(url, '_blank')
    } catch {
      setToast({ message: 'Erro ao gerar resumo de cozinha.', type: 'error' })
    }
  }

  // Remarcar/adiar/retomar/encerrar: o modal devolve o evento atualizado (detalhe) e, na remarcação/retomada, aditivo_sugerido
  const handleAcaoDatas = (dados, mensagem) => {
    if (dados?.id) setEventoAtivo(dados)
    loadEventos(); loadStats()
    setToast({ message: mensagem, type: 'success' })
  }

  const handleContratoEmitido = () => {
    loadEventos()
    if (eventoAtivo) {
      eventosApi.detail(eventoAtivo.id).then(r => setEventoAtivo(r.data)).catch(() => {})
    }
    setToast({ message: 'Contrato emitido com sucesso!', type: 'success' })
  }

  // ── Render ────────────────────────────────────────────────────────────────

  return (
    <div className={styles.page}>
      {/* ── Topbar ──────────────────────────────────────────────────── */}
      <div className={styles.topbar}>
        <div className={styles.topbarLeft}>
          <h1 className={`serif ${styles.title}`}>Eventos</h1>
          <p className={styles.subtitle}>Agendamento de bolos, doces finos e salgados para festas</p>
        </div>
        <div className={styles.topbarRight}>
          <div className={styles.viewToggle}>
            <button
              className={`${styles.toggleBtn} ${view === 'lista'  ? styles.toggleActive : ''}`}
              onClick={() => setView('lista')}
            >
              <i className="ti ti-list" /> Lista
            </button>
            <button
              className={`${styles.toggleBtn} ${view === 'agenda' ? styles.toggleActive : ''}`}
              onClick={() => setView('agenda')}
            >
              <i className="ti ti-calendar-month" /> Agenda
            </button>
          </div>
          <Btn icon="plus" onClick={() => setShowNovo(true)}>Novo Evento</Btn>
        </div>
      </div>

      {/* ── Stats ───────────────────────────────────────────────────── */}
      {stats && (
        <div className={styles.statsRow}>
          <StatCard icon="ti-calendar-event"  label="Eventos este mês"       value={stats.eventos_mes} />
          <StatCard icon="ti-currency-dollar" label="Faturamento (entregues)" value={fmt(stats.faturamento_mes)} />
          <StatCard icon="ti-clock"           label="Próximos 7 dias"        value={stats.proximos_7_dias?.length ?? 0} />
          <StatCard
            icon="ti-alert-circle"
            label="Em produção"
            value={stats.por_status?.em_producao ?? 0}
            accent
          />
        </div>
      )}

      {/* ── Próximos eventos (mini-lista no topo) ───────────────────── */}
      {stats?.proximos_7_dias?.length > 0 && (
        <div className={styles.proximosCard}>
          <span className={styles.proximosTitle}>
            <i className="ti ti-bell-ringing" /> Próximos 7 dias
          </span>
          <div className={styles.proximosList}>
            {stats.proximos_7_dias.map(ev => (
              <button
                key={ev.id}
                className={styles.proximoItem}
                onClick={() => abrirDetalhe(ev.id)}
              >
                <i className={`ti ${TIPO_EVENTO_ICONS[ev.tipo_evento] || 'ti-calendar'}`} />
                <span className={styles.proximoData}>{fmtData(ev.data_evento)}</span>
                <span className={styles.proximoNome}>{ev.nome_cliente_display}</span>
                <span className={styles.proximoTipo}>{ev.tipo_evento_display}</span>
                <StatusBadge status={ev.status} />
              </button>
            ))}
          </div>
        </div>
      )}

      {/* ── Vista Lista ─────────────────────────────────────────────── */}
      {view === 'lista' && (
        <>
          <div className={styles.toolbar}>
            <div className={styles.tabs}>
              {STATUS_TABS.map(t => (
                <button
                  key={t.key}
                  className={`${styles.tab} ${statusTab === t.key ? styles.tabActive : ''}`}
                  onClick={() => setStatusTab(t.key)}
                >
                  {t.icon && <i className={`ti ${t.icon}`} />} {t.label}
                </button>
              ))}
            </div>
            <div className={styles.searchWrap}>
              <i className="ti ti-search" />
              <input
                className={styles.search}
                placeholder="Buscar por nome, número…"
                value={search}
                onChange={e => setSearch(e.target.value)}
              />
              {search && (
                <button className={styles.clearSearch} onClick={() => setSearch('')}>
                  <i className="ti ti-x" />
                </button>
              )}
            </div>
          </div>

          {loading ? (
            <div className={styles.center}><Spinner size={28} /></div>
          ) : eventos.length === 0 ? (
            <div className={styles.center}>
              <i className="ti ti-calendar-off" style={{ fontSize: 40, opacity: 0.3 }} />
              <p style={{ opacity: 0.5 }}>Nenhum evento encontrado.</p>
            </div>
          ) : (
            <div className={styles.tableWrap}>
              <table className={styles.table}>
                <thead>
                  <tr>
                    <th>Número</th>
                    <th>Tipo</th>
                    <th>Data</th>
                    <th>Cliente</th>
                    <th>Entrega</th>
                    <th>Total</th>
                    <th>Saldo</th>
                    <th>Status</th>
                    <th>Última modificação</th>
                    <th></th>
                  </tr>
                </thead>
                <tbody>
                  {eventos.map(ev => {
                    const um = ev.ultima_modificacao
                    return (
                    <tr key={ev.id} className={styles.tableRow} onClick={() => abrirDetalhe(ev.id)}>
                      <td className={styles.numero}>{ev.numero}</td>
                      <td>
                        <span className={styles.tipoEvento}>
                          <i className={`ti ${TIPO_EVENTO_ICONS[ev.tipo_evento] || 'ti-calendar'}`} />
                          {ev.tipo_evento_display}
                        </span>
                      </td>
                      <td>
                        {ev.status === 'adiado'
                          ? <span style={{ textDecoration: 'line-through', color: 'var(--texto-muted)' }}>{fmtData(ev.data_evento)}</span>
                          : fmtData(ev.data_evento)}
                        {ev.status === 'adiado' && ev.adiado_limite && (
                          <span className={styles.limiteAdiado} data-vencido={ev.adiado_limite < hojeISO() || undefined}>
                            limite {fmtData(ev.adiado_limite)}
                          </span>
                        )}
                      </td>
                      <td>{ev.nome_cliente_display}</td>
                      <td>
                        <span className={`${styles.entregaBadge} ${ev.tipo_entrega === 'entrega_local' ? styles.entregaLocal : ''}`}>
                          <i className={`ti ${ev.tipo_entrega === 'retirada_loja' ? 'ti-building-store' : 'ti-truck-delivery'}`} />
                          {ev.tipo_entrega_display}
                        </span>
                      </td>
                      <td className={styles.valor}>{fmt(ev.valor_total)}</td>
                      <td className={`${styles.valor} ${Number(ev.saldo_restante) > 0 ? styles.saldoPendente : styles.saldoQuitado}`}>
                        {Number(ev.saldo_restante) > 0 ? fmt(ev.saldo_restante) : '✓ Quitado'}
                      </td>
                      <td><StatusBadge status={ev.status} /></td>
                      <td>
                        {um ? (
                          <div className={styles.ultimaMod}>
                            <span className={styles.ultimaModNome}>{um.usuario || 'Sistema'}</span>
                            <span className={styles.ultimaModData}>{dataFmt(um.data)}</span>
                          </div>
                        ) : (
                          <span className={styles.ultimaModData}>—</span>
                        )}
                      </td>
                      <td onClick={e => e.stopPropagation()}>
                        <button
                          className={styles.linkContrato}
                          onClick={() => handleResumoCozinha(ev.id, ev.n_imagens_inspiracao > 0)}
                          title="Imprimir resumo de cozinha"
                        >
                          <i className="ti ti-printer" /> Cozinha
                        </button>
                        {ev.tem_orcamento_origem && (
                          <button
                            className={styles.linkContrato}
                            onClick={() => abrirEmitirContrato(ev)}
                            title="Emitir contrato com os dados atuais do evento"
                          >
                            <i className="ti ti-file-signature" /> Emitir
                          </button>
                        )}
                        {ev.contrato && (
                          <button
                            className={styles.linkContrato}
                            onClick={() => abrirReenviarContrato(ev)}
                            title={`Reenviar contrato ${ev.contrato.numero} por WhatsApp`}
                          >
                            <i className="ti ti-brand-whatsapp" /> Contrato
                          </button>
                        )}
                        {(ev.aditivo_disponivel || ev.contrato_divergente) && (
                          <button
                            className={styles.linkContrato}
                            onClick={() => abrirEmitirAditivo(ev)}
                            title="Emitir aditivo — o valor do evento mudou desde o contrato"
                          >
                            <i className="ti ti-file-diff" /> Aditivo
                          </button>
                        )}
                      </td>
                    </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}

      {/* ── Vista Agenda ────────────────────────────────────────────── */}
      {view === 'agenda' && (
        <AgendaView
          mes={mes}
          setMes={setMes}
          agenda={agenda}
          onClickEvento={abrirDetalhe}
        />
      )}

      {/* ── Modais ──────────────────────────────────────────────────── */}
      {showNovo && (
        <ModalNovoEvento
          onClose={() => setShowNovo(false)}
          onSaved={() => {
            setShowNovo(false)
            loadEventos()
            loadStats()
            setToast({ message: 'Evento criado com sucesso!', type: 'success' })
          }}
        />
      )}

      {showDetalhe && eventoAtivo && (
        <ModalDetalheEvento
          evento={eventoAtivo}
          onClose={() => { setShowDetalhe(false); setEventoAtivo(null) }}
          onAcao={handleAcao}
          onItemAdded={async () => {
            const r = await eventosApi.detail(eventoAtivo.id)
            setEventoAtivo(r.data)
            loadEventos()
          }}
          onToast={setToast}
          onEditar={() => setShowEditar(true)}
          onReenviarContrato={() => abrirReenviarContrato(eventoAtivo)}
          onEmitirContrato={() => abrirEmitirContrato(eventoAtivo)}
          onEmitirAditivo={() => abrirEmitirAditivo(eventoAtivo)}
          onAcaoDatas={(tipo) => setAcaoData({ tipo })}
          onResumoCozinha={() => handleResumoCozinha(eventoAtivo.id, (eventoAtivo.imagens_inspiracao?.length ?? 0) > 0)}
        />
      )}

      {acaoData && eventoAtivo && (() => {
        const fechar = () => setAcaoData(null)
        const comum = { evento: eventoAtivo, onClose: fechar }
        if (acaoData.tipo === 'remarcar') return (
          <ModalRemarcar {...comum} onFeito={(d) => { handleAcaoDatas(d, 'Evento remarcado.'); if (!d.aditivo_sugerido) fechar() }}
            onAditivo={() => { fechar(); abrirEmitirAditivo(eventoAtivo) }} />
        )
        if (acaoData.tipo === 'adiar') return (
          <ModalAdiar {...comum} onFeito={(d) => { handleAcaoDatas(d, 'Evento adiado.'); fechar() }} />
        )
        if (acaoData.tipo === 'retomar') return (
          <ModalRetomar {...comum} onFeito={(d) => { handleAcaoDatas(d, 'Evento retomado.'); if (!d.aditivo_sugerido) fechar() }}
            onProrrogar={() => setAcaoData({ tipo: 'prorrogar' })}
            onAditivo={() => { fechar(); abrirEmitirAditivo(eventoAtivo) }} />
        )
        if (acaoData.tipo === 'rescindir') return (
          <ModalRescindir {...comum} onFeito={(d) => { handleAcaoDatas(d, 'Contrato rescindido.'); fechar() }} />
        )
        if (acaoData.tipo === 'encerrar') return (
          <ModalEncerrarAdiamento {...comum} onFeito={(d) => { handleAcaoDatas(d, 'Adiamento encerrado.'); fechar() }} />
        )
        if (acaoData.tipo === 'prorrogar') return (
          <ModalProrrogarContato {...comum} modo="prorrogar" onFeito={(d) => { handleAcaoDatas(d, 'Prazo do adiamento prorrogado.'); fechar() }} />
        )
        if (acaoData.tipo === 'contato') return (
          <ModalProrrogarContato {...comum} modo="contato" onFeito={(d) => { handleAcaoDatas(d, 'Contato registrado.'); fechar() }} />
        )
        return null
      })()}

      {reenviarInfo && (
        <ModalReenviarContrato
          {...reenviarInfo}
          onClose={() => setReenviarInfo(null)}
          onEnviado={handleContratoReenviado}
        />
      )}

      {emitirEvento && (
        <ModalEmitirContratoEvento
          evento={emitirEvento}
          onClose={() => setEmitirEvento(null)}
          onGerado={handleContratoEmitido}
        />
      )}

      {aditivoEvento && (
        <ModalEmitirAditivo
          evento={aditivoEvento}
          onClose={() => setAditivoEvento(null)}
          onGerado={handleAditivoEmitido}
        />
      )}

      {showEditar && eventoAtivo && (
        <ModalEditarEvento
          evento={eventoAtivo}
          onClose={() => setShowEditar(false)}
          onSalvo={async () => {
            // PATCH responde com EventoCreateSerializer, que não traz valor_total/
            // subtotal/saldo_restante — sempre rebuscar o detalhe completo em vez
            // de usar a resposta do PATCH direto como novo estado (bug real: editar
            // taxa_entrega/desconto deixava o total/saldo exibidos desatualizados).
            const r = await eventosApi.detail(eventoAtivo.id)
            setEventoAtivo(r.data)
            setShowEditar(false)
            loadEventos()
            setToast({ message: 'Evento atualizado com sucesso!', type: 'success' })
          }}
        />
      )}

      {toast && <Toast message={toast.message} type={toast.type} onClose={() => setToast(null)} />}
    </div>
  )
}

// ─── Sub-componentes ──────────────────────────────────────────────────────────

function StatCard({ icon, label, value, accent }) {
  return (
    <div className={`${styles.statCard} ${accent ? styles.statAccent : ''}`}>
      <i className={`ti ${icon} ${styles.statIcon}`} />
      <div>
        <p className={styles.statValue}>{value}</p>
        <p className={styles.statLabel}>{label}</p>
      </div>
    </div>
  )
}

function StatusBadge({ status }) {
  const cfg = STATUS_CONFIG[status] || { label: status, color: '#6B7280' }
  return (
    <span className={styles.badge} style={{ '--badge-color': cfg.color }}>
      {cfg.label}
    </span>
  )
}

// ─── Vista Agenda (calendário mensal) ─────────────────────────────────────────

function AgendaView({ mes, setMes, agenda, onClickEvento }) {
  const [ano, m] = mes.split('-').map(Number)

  const navMes = (delta) => {
    const d = new Date(ano, m - 1 + delta, 1)
    setMes(`${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`)
  }

  const diasNoMes = new Date(ano, m, 0).getDate()
  const primeiroDia = new Date(ano, m - 1, 1).getDay()

  const MESES_PT = ['Janeiro','Fevereiro','Março','Abril','Maio','Junho',
                    'Julho','Agosto','Setembro','Outubro','Novembro','Dezembro']

  const celulas = []
  for (let i = 0; i < primeiroDia; i++) celulas.push(null)
  for (let d = 1; d <= diasNoMes; d++) celulas.push(d)

  return (
    <div className={styles.agendaWrap}>
      <div className={styles.agendaHeader}>
        <button className={styles.agendaNav} onClick={() => navMes(-1)}>
          <i className="ti ti-chevron-left" />
        </button>
        <h2 className={`serif ${styles.agendaMes}`}>
          {MESES_PT[m - 1]} {ano}
        </h2>
        <button className={styles.agendaNav} onClick={() => navMes(1)}>
          <i className="ti ti-chevron-right" />
        </button>
      </div>

      <div className={styles.agendaGrid}>
        {['Dom','Seg','Ter','Qua','Qui','Sex','Sáb'].map(d => (
          <div key={d} className={styles.agendaDiaSemana}>{d}</div>
        ))}
        {celulas.map((dia, idx) => {
          if (!dia) return <div key={`empty-${idx}`} className={styles.agendaCelula} />
          const key = `${ano}-${String(m).padStart(2,'0')}-${String(dia).padStart(2,'0')}`
          const evsDia = agenda[key] || []
          const hoje = new Date()
          const isHoje = hoje.getDate() === dia && hoje.getMonth() === m - 1 && hoje.getFullYear() === ano
          return (
            <div
              key={key}
              className={`${styles.agendaCelula} ${evsDia.length > 0 ? styles.agendaCelulaCom : ''} ${isHoje ? styles.agendaHoje : ''}`}
            >
              <span className={styles.agendaDiaNum}>{dia}</span>
              <div className={styles.agendaEventosDia}>
                {evsDia.map(ev => (
                  <button
                    key={ev.id}
                    className={styles.agendaEvento}
                    style={{ '--ev-color': STATUS_CONFIG[ev.status]?.color || '#6B7280' }}
                    onClick={() => onClickEvento(ev.id)}
                    title={`${ev.nome_cliente_display} — ${ev.tipo_evento_display}`}
                  >
                    <i className={`ti ${TIPO_EVENTO_ICONS[ev.tipo_evento] || 'ti-calendar'}`} />
                    <span>{ev.nome_cliente_display}</span>
                  </button>
                ))}
              </div>
            </div>
          )
        })}
      </div>
    </div>
  )
}

// ─── Modal Novo Evento ────────────────────────────────────────────────────────

function ModalNovoEvento({ onClose, onSaved }) {
  const STEPS = ['dados', 'entrega', 'itens', 'financeiro']
  const [step, setStep] = useState(0)

  // Dados do evento
  const [tipoEvento,  setTipoEvento]  = useState('aniversario')
  const [dataEvento,  setDataEvento]  = useState('')
  const [horaEvento,  setHoraEvento]  = useState('')
  const [observacoes, setObservacoes] = useState('')
  const [observacoesCozinha, setObservacoesCozinha] = useState('')

  // Cliente
  const [buscaCliente,    setBuscaCliente]    = useState('')
  const [clienteOptions,  setClienteOptions]  = useState([])
  const [clienteSel,      setClienteSel]      = useState(null)
  const [clienteNome,     setClienteNome]     = useState('')
  const [clienteTel,      setClienteTel]      = useState('')
  const [buscandoCliente, setBuscandoCliente] = useState(false)

  // Entrega
  const [tipoEntrega,   setTipoEntrega]   = useState('retirada_loja')
  const [locais,        setLocais]        = useState([])
  const [localSel,      setLocalSel]      = useState('')
  const [endAvulso,     setEndAvulso]     = useState('')
  const [taxasBairro,   setTaxasBairro]   = useState([])
  const [bairroEntrega, setBairroEntrega] = useState('')
  const [taxaEntrega,   setTaxaEntrega]   = useState('0')

  // Itens
  const [categorias, setCategorias] = useState([])
  const [produtos,   setProdutos]   = useState([])
  const [buscaProd,  setBuscaProd]  = useState('')
  const [catSel,     setCatSel]     = useState('')
  const [carrinho,   setCarrinho]   = useState([])

  // Financeiro
  const [desconto, setDesconto] = useState('0')
  const [sinal,    setSinal]    = useState('0')

  const [saving, setSaving] = useState(false)
  const [error,  setError]  = useState('')

  // ── Carrega locais e catálogo ─────────────────────────────────────────────
  // CORRIGIDO: usa pdvApi.listCategorias() e pdvApi.listProdutos()
  useEffect(() => {
    locaisEventoApi.list({ ativo: 'true' }).then(r => setLocais(r.data.results ?? r.data)).catch(() => {})
    pdvApi.listCategorias().then(r => setCategorias(r.data.results ?? r.data)).catch(() => {})
    pdvApi.listProdutos({ ativo: 'true', page_size: 500 }).then(r => setProdutos(r.data.results ?? r.data)).catch(() => {})
    taxasEntregaApi.list({ ativo: true }).then(r => setTaxasBairro(r.data.results ?? r.data)).catch(() => {})
  }, [])

  // Preenche a taxa automaticamente a partir do bairro do local cadastrado
  useEffect(() => {
    if (tipoEntrega !== 'entrega_local' || !localSel) return
    const local = locais.find(l => String(l.id) === String(localSel))
    if (!local?.bairro) return
    setBairroEntrega(local.bairro)
    const t = taxasBairro.find(x => x.bairro.toLowerCase() === local.bairro.toLowerCase())
    if (t) setTaxaEntrega(t.taxa)
  }, [localSel, locais, taxasBairro, tipoEntrega])

  const selecionarBairroAvulso = (bairro) => {
    setBairroEntrega(bairro)
    const t = taxasBairro.find(x => x.bairro === bairro)
    if (t) setTaxaEntrega(t.taxa)
  }

  // Busca de cliente
  useEffect(() => {
    if (!buscaCliente || buscaCliente.length < 2) { setClienteOptions([]); return }
    setBuscandoCliente(true)
    const t = setTimeout(async () => {
      try {
        const r = await clientesApi.list({ search: buscaCliente, status: 'ativo' })
        setClienteOptions(r.data.results ?? r.data)
      } finally { setBuscandoCliente(false) }
    }, 350)
    return () => clearTimeout(t)
  }, [buscaCliente])

  const produtosFiltrados = produtos.filter(p => {
    const okCat   = catSel ? p.categoria === Number(catSel) : true
    const okBusca = buscaProd ? p.nome.toLowerCase().includes(buscaProd.toLowerCase()) : true
    return okCat && okBusca
  })

  const atualizarPrecoItem = (produtoId, quantidade) => {
    pdvApi.precoPara(produtoId, { quantidade })
      .then(r => setCarrinho(c => c.map(i => (i.produto === produtoId ? { ...i, preco_unit: r.data.preco } : i))))
      .catch(() => {})
  }

  const addCarrinho = (prod) => {
    let novaQtd = 1
    setCarrinho(c => {
      const idx = c.findIndex(i => i.produto === prod.id)
      if (idx >= 0) {
        const n = [...c]; novaQtd = n[idx].quantidade + 1; n[idx] = { ...n[idx], quantidade: novaQtd }; return n
      }
      return [...c, { produto: prod.id, nome: prod.nome, preco_unit: prod.preco, quantidade: 1, observacao: '', natureza: 'venda' }]
    })
    atualizarPrecoItem(prod.id, novaQtd)
  }
  const setQty = (prodId, qty) => {
    if (qty <= 0) { setCarrinho(c => c.filter(i => i.produto !== prodId)); return }
    setCarrinho(c => c.map(i => i.produto === prodId ? { ...i, quantidade: qty } : i))
    atualizarPrecoItem(prodId, qty)
  }
  const setObs = (prodId, obs) => {
    setCarrinho(c => c.map(i => i.produto === prodId ? { ...i, observacao: obs } : i))
  }
  const setNatureza = (prodId, natureza) => {
    setCarrinho(c => c.map(i => i.produto === prodId ? { ...i, natureza } : i))
  }

  const subtotal = carrinho.reduce((s, i) => s + (i.natureza !== 'venda' ? 0 : Number(i.preco_unit) * i.quantidade), 0)
  const total    = Math.max(subtotal - Number(desconto || 0), 0) +
                   (tipoEntrega === 'entrega_local' ? Number(taxaEntrega || 0) : 0)

  const handleSalvar = async () => {
    setError('')
    if (!dataEvento) { setError('Informe a data do evento.'); return }
    if (!clienteSel && !clienteNome) { setError('Informe o cliente.'); return }
    setSaving(true)
    try {
      await eventosApi.create({
        cliente:          clienteSel?.id || null,
        cliente_nome:     clienteSel ? clienteSel.nome : clienteNome,
        cliente_telefone: clienteSel ? (clienteSel.telefone_principal || '') : clienteTel,
        tipo_evento:      tipoEvento,
        data_evento:      dataEvento,
        hora_evento:      horaEvento || null,
        tipo_entrega:     tipoEntrega,
        local:            tipoEntrega === 'entrega_local' && localSel ? Number(localSel) : null,
        endereco_avulso:  tipoEntrega === 'entrega_local' && !localSel ? endAvulso : '',
        bairro_entrega:   tipoEntrega === 'entrega_local' ? bairroEntrega : '',
        taxa_entrega:     tipoEntrega === 'entrega_local' ? Number(taxaEntrega || 0) : 0,
        desconto:         Number(desconto || 0),
        sinal_pago:       Number(sinal || 0),
        observacoes,
        observacoes_cozinha: observacoesCozinha,
        itens: carrinho.map(i => ({
          produto:    i.produto,
          nome:       i.nome,
          preco_unit: i.preco_unit,
          quantidade: i.quantidade,
          observacao: i.observacao,
          natureza:   i.natureza || 'venda',
        })),
      })
      onSaved()
    } catch {
      setError('Erro ao salvar evento. Verifique os dados e tente novamente.')
    } finally {
      setSaving(false)
    }
  }

  const STEP_LABELS = ['Dados do Evento', 'Entrega', 'Itens', 'Financeiro']

  return (
    <Modal open title="Novo Evento" onClose={onClose} wide>
      <AtorAcao acao="Criando" />
      {/* Stepper */}
      <div className={styles.stepper}>
        {STEP_LABELS.map((l, i) => (
          <div
            key={l}
            className={`${styles.stepItem} ${i === step ? styles.stepAtivo : ''} ${i < step ? styles.stepConcluido : ''}`}
            onClick={() => i < step && setStep(i)}
          >
            <div className={styles.stepCircle}>{i < step ? <i className="ti ti-check" /> : i + 1}</div>
            <span>{l}</span>
          </div>
        ))}
      </div>

      <div className={styles.stepContent}>

        {/* ── Step 0: Dados ──────────────────────────────────────────── */}
        {step === 0 && (
          <div className={styles.formGrid}>
            <div className={styles.formGroup}>
              <label>Tipo do Evento</label>
              <select value={tipoEvento} onChange={e => setTipoEvento(e.target.value)}>
                {Object.entries(TIPO_EVENTO_LABELS).map(([k, v]) => (
                  <option key={k} value={k}>{v}</option>
                ))}
              </select>
            </div>
            <div className={styles.formGroup}>
              <label>Data do Evento *</label>
              <input type="date" value={dataEvento} onChange={e => setDataEvento(e.target.value)} />
            </div>
            <div className={styles.formGroup}>
              <label>Hora do Evento</label>
              <input type="time" value={horaEvento} onChange={e => setHoraEvento(e.target.value)} />
            </div>

            {/* Busca cliente */}
            <div className={`${styles.formGroup} ${styles.fullRow}`}>
              <label>Cliente (buscar no CRM)</label>
              {clienteSel ? (
                <div className={styles.clienteSelecionado}>
                  <span>{clienteSel.nome}</span>
                  <button onClick={() => setClienteSel(null)}><i className="ti ti-x" /></button>
                </div>
              ) : (
                <div className={styles.clienteBusca}>
                  <input
                    placeholder="Digite o nome ou telefone…"
                    value={buscaCliente}
                    onChange={e => setBuscaCliente(e.target.value)}
                  />
                  {buscandoCliente && <Spinner size={14} />}
                  {clienteOptions.length > 0 && (
                    <div className={styles.clienteDropdown}>
                      {clienteOptions.map(c => (
                        <button key={c.id} onClick={() => { setClienteSel(c); setClienteOptions([]) }}>
                          <strong>{c.nome}</strong>
                          <span>{c.telefone_principal}</span>
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>

            {/* Cliente avulso (se não selecionou do CRM) */}
            {!clienteSel && (
              <>
                <div className={styles.formGroup}>
                  <label>Nome do cliente (avulso)</label>
                  <input value={clienteNome} onChange={e => setClienteNome(e.target.value)} placeholder="Nome completo" />
                </div>
                <div className={styles.formGroup}>
                  <label>Telefone</label>
                  <input value={clienteTel} onChange={e => setClienteTel(e.target.value)} placeholder="(86) 9 9999-9999" />
                </div>
              </>
            )}

            <div className={`${styles.formGroup} ${styles.fullRow}`}>
              <label>Observações</label>
              <textarea value={observacoes} onChange={e => setObservacoes(e.target.value)} rows={3} placeholder="Observações gerais do evento…" />
            </div>

            <div className={`${styles.formGroup} ${styles.fullRow}`}>
              <label>Orientações para a cozinha</label>
              <textarea value={observacoesCozinha} onChange={e => setObservacoesCozinha(e.target.value)} rows={3} placeholder="Detalhes internos para a produção — sai só no resumo de cozinha, nunca no orçamento/contrato…" />
            </div>
          </div>
        )}

        {/* ── Step 1: Entrega ─────────────────────────────────────────── */}
        {step === 1 && (
          <div className={styles.formGrid}>
            <div className={`${styles.formGroup} ${styles.fullRow}`}>
              <label>Tipo de entrega</label>
              <div className={styles.radioGroup}>
                <label className={`${styles.radioCard} ${tipoEntrega === 'retirada_loja' ? styles.radioCardActive : ''}`}>
                  <input type="radio" value="retirada_loja" checked={tipoEntrega === 'retirada_loja'} onChange={e => setTipoEntrega(e.target.value)} />
                  <i className="ti ti-building-store" /> Retirada na loja
                </label>
                <label className={`${styles.radioCard} ${tipoEntrega === 'entrega_local' ? styles.radioCardActive : ''}`}>
                  <input type="radio" value="entrega_local" checked={tipoEntrega === 'entrega_local'} onChange={e => setTipoEntrega(e.target.value)} />
                  <i className="ti ti-truck-delivery" /> Entrega no local
                </label>
              </div>
            </div>

            {tipoEntrega === 'entrega_local' && (
              <>
                <div className={`${styles.formGroup} ${styles.fullRow}`}>
                  <label>Local cadastrado</label>
                  <select value={localSel} onChange={e => setLocalSel(e.target.value)}>
                    <option value="">— Endereço avulso —</option>
                    {locais.map(l => (
                      <option key={l.id} value={l.id}>{l.nome} — {l.bairro}</option>
                    ))}
                  </select>
                </div>
                {!localSel && (
                  <>
                    <div className={`${styles.formGroup} ${styles.fullRow}`}>
                      <label>Endereço do local</label>
                      <input value={endAvulso} onChange={e => setEndAvulso(e.target.value)} placeholder="Rua, número, bairro…" />
                    </div>
                    <div className={styles.formGroup}>
                      <label>Bairro (para calcular a taxa)</label>
                      <select value={bairroEntrega} onChange={e => selecionarBairroAvulso(e.target.value)}>
                        <option value="">Selecione o bairro…</option>
                        {taxasBairro.map(t => (
                          <option key={t.id} value={t.bairro}>{t.bairro} — R$ {Number(t.taxa).toFixed(2)}</option>
                        ))}
                      </select>
                    </div>
                  </>
                )}
                <div className={styles.formGroup}>
                  <label>Taxa de entrega (R$)</label>
                  <input
                    type="number" min="0" step="0.01"
                    value={taxaEntrega}
                    onChange={e => setTaxaEntrega(e.target.value)}
                  />
                </div>
              </>
            )}
          </div>
        )}

        {/* ── Step 2: Itens ───────────────────────────────────────────── */}
        {step === 2 && (
          <div className={styles.itensStep}>
            <div className={styles.catalogoToolbar}>
              <input
                placeholder="Buscar produto…"
                value={buscaProd}
                onChange={e => setBuscaProd(e.target.value)}
              />
              <select value={catSel} onChange={e => setCatSel(e.target.value)}>
                <option value="">Todas as categorias</option>
                {categorias.map(c => <option key={c.id} value={c.id}>{c.nome}</option>)}
              </select>
            </div>

            <div className={styles.itensLayout}>
              {/* Catálogo */}
              <div className={styles.catalogo}>
                {produtosFiltrados.length === 0 ? (
                  <p className={styles.semItens}>Nenhum produto encontrado.</p>
                ) : produtosFiltrados.map(p => {
                  const noCarrinho = carrinho.find(i => i.produto === p.id)
                  return (
                    <div key={p.id} className={styles.produtoCard}>
                      <div className={styles.produtoInfo}>
                        <span className={styles.produtoNome}>{p.nome}</span>
                        <span className={styles.produtoPreco}>{fmt(p.preco)}</span>
                      </div>
                      {noCarrinho ? (
                        <div className={styles.qtyControl}>
                          <button onClick={() => setQty(p.id, noCarrinho.quantidade - 1)}>−</button>
                          <span>{noCarrinho.quantidade}</span>
                          <button onClick={() => setQty(p.id, noCarrinho.quantidade + 1)}>+</button>
                        </div>
                      ) : (
                        <button className={styles.addBtn} onClick={() => addCarrinho(p)}>
                          <i className="ti ti-plus" />
                        </button>
                      )}
                    </div>
                  )
                })}
              </div>

              {/* Carrinho */}
              <div className={styles.carrinho}>
                <h4>Carrinho</h4>
                {carrinho.length === 0 ? (
                  <p className={styles.semItens}>Nenhum item adicionado.</p>
                ) : carrinho.map(item => (
                  <div key={item.produto} className={styles.carrinhoItem}>
                    <div className={styles.carrinhoItemTop}>
                      <span>{item.nome} <NaturezaBadge natureza={item.natureza} /></span>
                      <button onClick={() => setQty(item.produto, 0)}><i className="ti ti-x" /></button>
                    </div>
                    <div className={styles.carrinhoItemBottom}>
                      <div className={styles.qtyControl}>
                        <button onClick={() => setQty(item.produto, item.quantidade - 1)}>−</button>
                        <span>{item.quantidade}</span>
                        <button onClick={() => setQty(item.produto, item.quantidade + 1)}>+</button>
                      </div>
                      <SeletorNatureza
                        value={item.natureza}
                        onChange={v => setNatureza(item.produto, v)}
                      />
                      <span style={item.natureza !== 'venda' ? { textDecoration: 'line-through', color: 'var(--texto-muted)' } : undefined}>
                        {fmt(Number(item.preco_unit) * item.quantidade)}
                      </span>
                    </div>
                    <input
                      className={styles.obsInput}
                      placeholder="Obs. (ex: sem nozes)"
                      value={item.observacao}
                      onChange={e => setObs(item.produto, e.target.value)}
                    />
                  </div>
                ))}
                {carrinho.length > 0 && (
                  <div className={styles.carrinhoTotal}>
                    <strong>Subtotal:</strong> {fmt(subtotal)}
                  </div>
                )}
              </div>
            </div>
          </div>
        )}

        {/* ── Step 3: Financeiro ──────────────────────────────────────── */}
        {step === 3 && (
          <div className={styles.formGrid}>
            <div className={styles.formGroup}>
              <label>Desconto (R$)</label>
              <input type="number" min="0" step="0.01" value={desconto} onChange={e => setDesconto(e.target.value)} />
            </div>
            <div className={styles.formGroup}>
              <label>Sinal pago (R$)</label>
              <input type="number" min="0" step="0.01" value={sinal} onChange={e => setSinal(e.target.value)} />
            </div>

            <div className={`${styles.resumoFinanceiro} ${styles.fullRow}`}>
              <div className={styles.resumoLinha}>
                <span>Subtotal</span><span>{fmt(subtotal)}</span>
              </div>
              <div className={styles.resumoLinha}>
                <span>Desconto</span><span>− {fmt(Number(desconto || 0))}</span>
              </div>
              {tipoEntrega === 'entrega_local' && Number(taxaEntrega || 0) > 0 && (
                <div className={styles.resumoLinha}>
                  <span>Taxa de entrega</span><span>{fmt(Number(taxaEntrega || 0))}</span>
                </div>
              )}
              <div className={`${styles.resumoLinha} ${styles.resumoTotal}`}>
                <span>Total</span><span>{fmt(total)}</span>
              </div>
              <div className={styles.resumoLinha}>
                <span>Sinal pago</span><span>{fmt(Number(sinal || 0))}</span>
              </div>
              <div className={`${styles.resumoLinha} ${styles.resumoSaldo}`}>
                <span>Saldo restante</span>
                <span>{fmt(Math.max(total - Number(sinal || 0), 0))}</span>
              </div>
            </div>

            {/* Resumo do evento */}
            <div className={`${styles.resumoEvento} ${styles.fullRow}`}>
              <p>
                <i className={`ti ${TIPO_EVENTO_ICONS[tipoEvento] || 'ti-calendar'}`} />
                {TIPO_EVENTO_LABELS[tipoEvento]} · {fmtData(dataEvento)}
                {horaEvento && ` às ${horaEvento}`}
              </p>
              <p>
                <i className="ti ti-user" />
                {clienteSel ? clienteSel.nome : clienteNome || '—'}
              </p>
              <p>
                <i className={`ti ${tipoEntrega === 'retirada_loja' ? 'ti-building-store' : 'ti-truck-delivery'}`} />{' '}
                {tipoEntrega === 'retirada_loja' ? 'Retirada na loja' : 'Entrega no local'}
              </p>
              <p>
                <i className="ti ti-shopping-cart" /> {carrinho.length} itens ·{' '}
                {carrinho.reduce((s, i) => s + i.quantidade, 0)} unidades
              </p>
            </div>
          </div>
        )}
      </div>

      {error && <p className={styles.error}><i className="ti ti-alert-circle" /> {error}</p>}

      {/* Navegação dos steps */}
      <div className={styles.stepNav}>
        {step > 0 && (
          <Btn variant="ghost" onClick={() => setStep(s => s - 1)}>
            <i className="ti ti-arrow-left" /> Voltar
          </Btn>
        )}
        <Btn variant="ghost" onClick={onClose}>Cancelar</Btn>
        {step < STEPS.length - 1 ? (
          <Btn onClick={() => setStep(s => s + 1)}>
            Próximo <i className="ti ti-arrow-right" />
          </Btn>
        ) : (
          <Btn onClick={handleSalvar} disabled={saving}>
            {saving ? <Spinner size={14} /> : <i className="ti ti-check" />}
            {saving ? 'Salvando…' : 'Salvar Evento'}
          </Btn>
        )}
      </div>
    </Modal>
  )
}

// ─── Modal Detalhe do Evento ──────────────────────────────────────────────────

function ModalDetalheEvento({ evento, onClose, onAcao, onItemAdded, onToast, onEditar, onReenviarContrato, onEmitirContrato, onEmitirAditivo, onAcaoDatas, onResumoCozinha }) {
  const [abaAtiva,    setAbaAtiva]    = useState('itens')
  const [addingItem,  setAddingItem]  = useState(false)
  const [produtos,    setProdutos]    = useState([])
  const [catSel,      setCatSel]      = useState('')
  const [buscaProd,   setBuscaProd]   = useState('')
  const [categorias,  setCategorias]  = useState([])
  const [carrinho,    setCarrinho]    = useState([])
  const [savingItems, setSavingItems] = useState(false)
  const [lightboxImg, setLightboxImg] = useState(null)
  const [uploadingImagens, setUploadingImagens] = useState(false)

  // Histórico (aba) — fetch lazy, só quando a aba é ativada pela 1ª vez
  const [historico,        setHistorico]        = useState(null)
  const [loadingHistorico, setLoadingHistorico]  = useState(false)

  useEffect(() => {
    if (abaAtiva === 'historico' && historico === null) {
      setLoadingHistorico(true)
      eventosApi.historico(evento.id)
        .then((r) => setHistorico(r.data))
        .catch(() => setHistorico([]))
        .finally(() => setLoadingHistorico(false))
    }
  }, [abaAtiva, historico, evento.id])

  // Orientações para a cozinha (aba) — editável em qualquer status
  const [cozinhaTexto,  setCozinhaTexto]  = useState(evento.observacoes_cozinha || '')
  const [savingCozinha, setSavingCozinha] = useState(false)

  useEffect(() => {
    setCozinhaTexto(evento.observacoes_cozinha || '')
  }, [evento.observacoes_cozinha])

  const cozinhaSujo = cozinhaTexto !== (evento.observacoes_cozinha || '')

  const salvarCozinha = async () => {
    setSavingCozinha(true)
    try {
      await eventosApi.update(evento.id, { observacoes_cozinha: cozinhaTexto })
      await onItemAdded()
      onToast({ message: 'Orientações para a cozinha salvas.', type: 'success' })
    } catch {
      onToast({ message: 'Erro ao salvar as orientações para a cozinha.', type: 'error' })
    } finally {
      setSavingCozinha(false)
    }
  }

  // Pagamentos
  const [registrandoPagamento, setRegistrandoPagamento] = useState(false)
  const [savingPagamento,      setSavingPagamento]      = useState(false)
  const [pagamentoForm,        setPagamentoForm]        = useState({
    valor: '', forma_pagamento: 'pix', status: 'pago',
    data_pagamento: new Date().toISOString().slice(0, 10), observacao: '',
  })
  const [comprovanteFile, setComprovanteFile] = useState(null)

  // CORRIGIDO: usa pdvApi.listProdutos() e pdvApi.listCategorias()
  useEffect(() => {
    if (addingItem) {
      pdvApi.listProdutos({ ativo: 'true', page_size: 500 }).then(r => setProdutos(r.data.results ?? r.data)).catch(() => {})
      pdvApi.listCategorias().then(r => setCategorias(r.data.results ?? r.data)).catch(() => {})
    }
  }, [addingItem])

  const prodsFiltrados = produtos.filter(p => {
    const okCat   = catSel ? p.categoria === Number(catSel) : true
    const okBusca = buscaProd ? p.nome.toLowerCase().includes(buscaProd.toLowerCase()) : true
    return okCat && okBusca
  })

  const atualizarPrecoItem = (produtoId, quantidade) => {
    pdvApi.precoPara(produtoId, { quantidade })
      .then(r => setCarrinho(c => c.map(i => (i.produto === produtoId ? { ...i, preco_unit: r.data.preco } : i))))
      .catch(() => {})
  }

  const addCarrinho = (prod) => {
    let novaQtd = 1
    setCarrinho(c => {
      const idx = c.findIndex(i => i.produto === prod.id)
      if (idx >= 0) { const n = [...c]; novaQtd = n[idx].quantidade + 1; n[idx] = { ...n[idx], quantidade: novaQtd }; return n }
      return [...c, { produto: prod.id, nome: prod.nome, preco_unit: prod.preco, quantidade: 1, observacao: '', natureza: 'venda' }]
    })
    atualizarPrecoItem(prod.id, novaQtd)
  }
  const setQty = (id, qty) => {
    if (qty <= 0) { setCarrinho(c => c.filter(i => i.produto !== id)); return }
    setCarrinho(c => c.map(i => i.produto === id ? { ...i, quantidade: qty } : i))
    atualizarPrecoItem(id, qty)
  }
  const setNatureza = (id, natureza) => {
    setCarrinho(c => c.map(i => i.produto === id ? { ...i, natureza } : i))
  }

  const salvarItens = async () => {
    setSavingItems(true)
    try {
      for (const item of carrinho) {
        await eventosApi.adicionarItem(evento.id, {
          produto:    item.produto,
          nome:       item.nome,
          preco_unit: item.preco_unit,
          quantidade: item.quantidade,
          observacao: item.observacao,
          natureza:   item.natureza || 'venda',
        })
      }
      setCarrinho([])
      setAddingItem(false)
      await onItemAdded()
      onToast({ message: 'Itens adicionados!', type: 'success' })
    } catch {
      onToast({ message: 'Erro ao adicionar itens.', type: 'error' })
    } finally {
      setSavingItems(false)
    }
  }

  const removerItem = async (itemId) => {
    try {
      await eventosApi.removerItem(evento.id, itemId)
      await onItemAdded()
      onToast({ message: 'Item removido.', type: 'success' })
    } catch {
      onToast({ message: 'Erro ao remover item.', type: 'error' })
    }
  }

  const salvarPagamento = async () => {
    const valor = parseFloat(pagamentoForm.valor)
    if (!valor || valor <= 0) {
      onToast({ message: 'Informe um valor válido para o pagamento.', type: 'error' })
      return
    }
    setSavingPagamento(true)
    try {
      if (comprovanteFile) {
        const formData = new FormData()
        formData.append('valor', valor)
        formData.append('forma_pagamento', pagamentoForm.forma_pagamento)
        formData.append('status', pagamentoForm.status)
        formData.append('data_pagamento', pagamentoForm.data_pagamento)
        formData.append('observacao', pagamentoForm.observacao)
        formData.append('comprovante', comprovanteFile)
        await eventosApi.adicionarPagamento(evento.id, formData, { headers: { 'Content-Type': undefined } })
      } else {
        await eventosApi.adicionarPagamento(evento.id, {
          valor,
          forma_pagamento: pagamentoForm.forma_pagamento,
          status:          pagamentoForm.status,
          data_pagamento:  pagamentoForm.data_pagamento,
          observacao:      pagamentoForm.observacao,
        })
      }
      setPagamentoForm({
        valor: '', forma_pagamento: 'pix', status: 'pago',
        data_pagamento: new Date().toISOString().slice(0, 10), observacao: '',
      })
      setComprovanteFile(null)
      setRegistrandoPagamento(false)
      await onItemAdded()
      onToast({ message: 'Pagamento registrado!', type: 'success' })
    } catch {
      onToast({ message: 'Erro ao registrar pagamento.', type: 'error' })
    } finally {
      setSavingPagamento(false)
    }
  }

  const removerPagamento = async (pagamentoId) => {
    if (!window.confirm('Remover este pagamento? O saldo do evento será recalculado.')) return
    try {
      await eventosApi.removerPagamento(evento.id, pagamentoId)
      await onItemAdded()
      onToast({ message: 'Pagamento removido.', type: 'success' })
    } catch {
      onToast({ message: 'Erro ao remover pagamento.', type: 'error' })
    }
  }

  const handleAddImagens = async (e) => {
    const files = Array.from(e.target.files || [])
    if (files.length === 0) return
    setUploadingImagens(true)
    try {
      const formData = new FormData()
      files.forEach(f => formData.append('imagens', f))
      await eventosApi.adicionarImagens(evento.id, formData)
      await onItemAdded()
    } catch {
      onToast({ message: 'Erro ao enviar imagem.', type: 'error' })
    } finally {
      setUploadingImagens(false)
      e.target.value = ''
    }
  }

  const handleRemoverImagem = async (imgId) => {
    try {
      await eventosApi.removerImagem(evento.id, imgId)
      await onItemAdded()
    } catch {
      onToast({ message: 'Erro ao remover imagem.', type: 'error' })
    }
  }

  const adVigente = evento.adiamento_vigente
  const adVencido = !!adVigente && adVigente.dias_para_limite < 0
  const divergeData = (evento.contrato_divergencia || []).includes('data')
  const dataMudou = evento.data_original && evento.data_original !== evento.data_evento
  const nRemarcacoes = (evento.remarcacoes || []).filter(r => r.origem === 'remarcacao').length
  const nDatas = (evento.remarcacoes?.length ?? 0) + (evento.adiamentos?.length ?? 0)
  const pctPrazo = (() => {
    if (!adVigente) return 0
    const ini = new Date(`${adVigente.adiado_em}T12:00:00`), lim = new Date(`${adVigente.limite}T12:00:00`)
    const total = Math.max((lim - ini) / 86400000, 1)
    const gasto = (new Date(`${hojeISO()}T12:00:00`) - ini) / 86400000
    return Math.min(Math.max(Math.round((gasto / total) * 100), 2), 100)
  })()

  const ACOES = [
    { key: 'confirmar',        label: 'Confirmar',         icon: 'ti-check',          show: evento.pode_confirmar,        variant: 'primary' },
    { key: 'iniciar_producao', label: 'Iniciar produção',  icon: 'ti-chef-hat',       show: evento.pode_iniciar_producao, variant: 'primary' },
    { key: 'marcar_pronto',    label: 'Marcar como pronto',icon: 'ti-package',         show: evento.pode_marcar_pronto,    variant: 'primary' },
    { key: 'entregar',         label: 'Entregar',          icon: 'ti-truck-delivery', show: evento.pode_entregar,         variant: 'primary' },
    { key: 'cancelar',         label: 'Cancelar',          icon: 'ti-ban',            show: evento.pode_cancelar && !evento.regras_2027, variant: 'danger' },
    { key: 'rescindir',        label: 'Rescindir contrato', icon: 'ti-ban',           show: evento.regras_2027 && !['entregue', 'cancelado'].includes(evento.status), variant: 'danger', onClick: () => onAcaoDatas('rescindir') },
    { key: 'remarcar',         label: 'Remarcar',          icon: 'ti-calendar-event', show: evento.pode_remarcar,         variant: 'secondary', onClick: () => onAcaoDatas('remarcar') },
    { key: 'adiar',            label: 'Adiar',             icon: 'ti-player-pause',   show: evento.pode_adiar,            variant: 'secondary', onClick: () => onAcaoDatas('adiar') },
    { key: 'retomar',          label: 'Retomar com nova data', icon: 'ti-player-play', show: evento.pode_retomar,         variant: 'primary', disabled: adVencido, title: adVencido ? 'Prorrogue o prazo para retomar' : '', onClick: () => onAcaoDatas('retomar') },
    { key: 'prorrogar',        label: 'Prorrogar prazo',   icon: 'ti-clock-plus',     show: evento.pode_retomar,          variant: 'secondary', disabled: (adVigente?.prorrogacoes_restantes ?? 0) < 1, title: (adVigente?.prorrogacoes_restantes ?? 0) < 1 ? 'Nenhuma prorrogação restante' : '', onClick: () => onAcaoDatas('prorrogar') },
    { key: 'contato',          label: 'Registrar contato', icon: 'ti-phone',          show: evento.pode_retomar,          variant: 'secondary', onClick: () => onAcaoDatas('contato') },
    { key: 'encerrar',         label: 'Encerrar adiamento', icon: 'ti-ban',           show: evento.pode_retomar && !evento.regras_2027, variant: 'danger', onClick: () => onAcaoDatas('encerrar') },
  ]

  const cfg = STATUS_CONFIG[evento.status] || {}
  const stepIdx = STATUS_STEPS.indexOf(evento.status)
  const podeEditarItens = evento.status === 'orcamento' || evento.status === 'confirmado'

  const nItens      = evento.itens?.length ?? 0
  const nPagamentos = evento.pagamentos?.length ?? 0
  const nImagens     = evento.imagens_inspiracao?.length ?? 0

  return (
    <Modal open title={`Evento ${evento.numero}`} onClose={onClose} width={920} expandable expandedWidth={1300}>
      <PresencaAtiva model="Evento" objetoId={evento.id} />

      {/* Stepper de status (ou badge de cancelado) */}
      {evento.status === 'cancelado' ? (
        <div className={styles.statusCanceladoBadge}>
          <i className="ti ti-ban" /> Evento cancelado
        </div>
      ) : evento.status === 'adiado' && adVigente ? (
        <div className={`${styles.adiadoBadge} ${adVencido ? styles.adiadoVencido : ''}`}>
          <div className={styles.adiadoBadgeTxt}>
            <strong><i className="ti ti-player-pause" /> {adVencido ? `Limite de adiamento vencido há ${Math.abs(adVigente.dias_para_limite)} dias` : 'Evento adiado'}</strong>
            <span>
              Desde {fmtData(adVigente.adiado_em)} · a pedido {adVigente.solicitado_por === 'cliente' ? 'da cliente' : 'da empresa'}
              {adVencido ? ` · limite era ${fmtData(adVigente.limite)}` : ` · status antes: ${STATUS_CONFIG[adVigente.status_antes]?.label || adVigente.status_antes}`}
            </span>
          </div>
          <div className={styles.adiadoPrazo}>
            <div className={styles.adiadoBarra}><span style={{ width: `${pctPrazo}%` }} /></div>
            <div className={styles.adiadoLeg}>
              <span>{fmtData(adVigente.adiado_em)}</span>
              <span>limite {fmtData(adVigente.limite)}{adVencido ? ' · vencido' : ` · ${adVigente.dias_para_limite} dias`}</span>
            </div>
          </div>
        </div>
      ) : (
        <div className={styles.statusStepper}>
          {STATUS_STEPS.map((s, i) => (
            <Fragment key={s}>
              <div
                className={`${styles.statusStepItem}
                  ${i === stepIdx ? styles.stepAtivo : ''}
                  ${i < stepIdx ? styles.stepConcluido : ''}`}
              >
                <span className={styles.statusStepDot}>{i < stepIdx ? <i className="ti ti-check" /> : i + 1}</span>
                <span>{STATUS_CONFIG[s]?.label}</span>
              </div>
              {i < STATUS_STEPS.length - 1 && <div className={styles.statusStepSep} />}
            </Fragment>
          ))}
        </div>
      )}

      {divergeData && evento.status !== 'adiado' && (
        <div className={styles.avisoDivergencia}>
          <i className="ti ti-file-alert" />
          <div>
            <strong>Contrato com data desatualizada.</strong>
            <span> O contrato ainda registra a data anterior do evento.</span>
          </div>
          <Btn variant="secondary" onClick={onEmitirAditivo}><i className="ti ti-file-diff" /> Emitir aditivo</Btn>
        </div>
      )}

      <div className={styles.detalheLayoutV2}>

        {/* Sidebar: dados + financeiro + ações */}
        <div className={styles.detalheSidebar}>
          <span className={styles.detalheTipo}>
            <i className={`ti ${TIPO_EVENTO_ICONS[evento.tipo_evento] || 'ti-calendar'}`} />
            {evento.tipo_evento_display}
          </span>

          <div className={styles.infoGrid}>
            <InfoRow
              icon="ti-calendar"
              label={evento.status === 'adiado' ? 'Última data' : 'Data'}
              value={evento.status === 'adiado'
                ? <span style={{ textDecoration: 'line-through', color: 'var(--texto-muted)' }}>{fmtData(evento.data_evento)}</span>
                : fmtData(evento.data_evento)}
            />
            {dataMudou && <InfoRow icon="ti-history" label="Original" value={<span style={{ textDecoration: 'line-through', color: 'var(--texto-muted)' }}>{fmtData(evento.data_original)}</span>} />}
            {adVigente?.retomar_contato_em && (
              <InfoRow icon="ti-phone" label="Contato" value={`${fmtData(adVigente.retomar_contato_em)} · prorrog. ${adVigente.prorrogacoes} de ${adVigente.prorrogacoes + adVigente.prorrogacoes_restantes}`} />
            )}
            {evento.hora_evento && <InfoRow icon="ti-clock" label="Hora" value={evento.hora_evento.slice(0,5)} />}
            <InfoRow icon="ti-user"    label="Cliente"  value={evento.nome_cliente_display} />
            {evento.telefone_display && <InfoRow icon="ti-phone" label="Telefone" value={evento.telefone_display} />}
            <InfoRow
              icon={evento.tipo_entrega === 'retirada_loja' ? 'ti-building-store' : 'ti-truck-delivery'}
              label="Entrega"
              value={evento.tipo_entrega_display}
            />
            {evento.local_nome && <InfoRow icon="ti-map-pin" label="Local" value={evento.local_nome} />}
            {evento.endereco_avulso && <InfoRow icon="ti-map-pin" label="Endereço" value={evento.endereco_avulso} />}
            {evento.observacoes && <InfoRow icon="ti-notes" label="Obs." value={evento.observacoes} />}
          </div>

          {evento.observacoes_cozinha && (
            <div
              className={styles.cozinhaCard}
              style={{ cursor: 'pointer' }}
              onClick={() => setAbaAtiva('cozinha')}
              title="Editar orientações para a cozinha"
            >
              <span className={styles.cozinhaCardTitulo}>
                <i className="ti ti-tools-kitchen-2" /> Orientações para a cozinha
              </span>
              <span className={styles.cozinhaCardTexto}>{evento.observacoes_cozinha}</span>
            </div>
          )}

          {/* Financeiro */}
          <div className={styles.financeiroCard}>
            <div className={styles.financeiroLinha}><span>Subtotal</span><span>{fmt(evento.subtotal)}</span></div>
            {Number(evento.desconto) > 0 && (
              <div className={styles.financeiroLinha}><span>Desconto</span><span>− {fmt(evento.desconto)}</span></div>
            )}
            {Number(evento.taxa_entrega) > 0 && (
              <div className={styles.financeiroLinha}>
                <span>Taxa de entrega{evento.bairro_entrega ? ` (${evento.bairro_entrega})` : ''}</span>
                <span>{fmt(evento.taxa_entrega)}</span>
              </div>
            )}
            <div className={`${styles.financeiroLinha} ${styles.financeiroTotal}`}><span>Total</span><span>{fmt(evento.valor_total)}</span></div>
            {Number(evento.multa_alteracao_data) > 0 && (
              <div className={styles.financeiroLinha}><span>Multa por alteração de data</span><span>{fmt(evento.multa_alteracao_data)}</span></div>
            )}
            <div className={styles.financeiroLinha}><span>Sinal pago</span><span>{fmt(evento.sinal_pago)}</span></div>
            <div className={`${styles.financeiroLinha} ${styles.financeiroTotal} ${Number(evento.saldo_restante) > 0 ? styles.saldoPendente : styles.saldoQuitado}`}>
              <span>Saldo restante</span>
              <span>{Number(evento.saldo_restante) > 0 ? fmt(evento.saldo_restante) : '✓ Quitado'}</span>
            </div>
            {Number(evento.saldo_restante) > 0 && (
              <div style={{ marginTop: 10 }}><CobrancaBadge eventoId={evento.id} /></div>
            )}
          </div>

          {/* Ações de status */}
          <div className={styles.acoesWrap}>
            <Btn variant="secondary" onClick={onEditar} title="Editar dados do evento">
              <i className="ti ti-edit" /> Editar
            </Btn>
            <Btn onClick={onResumoCozinha} style={{ background: 'var(--caramelo)' }} title="Imprimir resumo de cozinha">
              <i className="ti ti-printer" /> Resumo de Cozinha
            </Btn>
            {evento.tem_orcamento_origem && (
              <Btn onClick={onEmitirContrato} style={{ background: 'var(--caramelo)' }} title="Emitir contrato com os dados atuais do evento">
                <i className="ti ti-file-signature" /> Emitir Contrato
              </Btn>
            )}
            {evento.contrato && (
              <Btn variant="secondary" onClick={onReenviarContrato} title={`Reenviar contrato ${evento.contrato.numero} por WhatsApp`}>
                <i className="ti ti-brand-whatsapp" /> Reenviar Contrato
              </Btn>
            )}
            {(evento.aditivo_disponivel || divergeData) && evento.status !== 'adiado' && (
              <Btn onClick={onEmitirAditivo} style={{ background: 'var(--caramelo)' }} title="Emitir aditivo — o valor do evento mudou desde o contrato">
                <i className="ti ti-file-diff" /> Emitir Aditivo
              </Btn>
            )}
            {ACOES.filter(a => a.show).map(a => (
              <Btn
                key={a.key}
                variant={a.variant === 'danger' ? 'ghost' : a.variant}
                onClick={() => (a.onClick ? a.onClick() : onAcao(a.key, evento.id))}
                disabled={a.disabled}
                title={a.title || undefined}
                style={a.variant === 'danger' ? { color: '#DC2626', borderColor: '#DC2626' } : {}}
              >
                <i className={`ti ${a.icon}`} /> {a.label}
              </Btn>
            ))}
          </div>
        </div>

        {/* Área principal: abas */}
        <div className={styles.detalheMain}>
          <div className={styles.tabsNav}>
            <button className={`${styles.tabBtn} ${abaAtiva === 'itens' ? styles.tabBtnAtivo : ''}`} onClick={() => setAbaAtiva('itens')}>
              Itens ({nItens})
            </button>
            <button className={`${styles.tabBtn} ${abaAtiva === 'pagamentos' ? styles.tabBtnAtivo : ''}`} onClick={() => setAbaAtiva('pagamentos')}>
              Pagamentos ({nPagamentos})
            </button>
            <button className={`${styles.tabBtn} ${abaAtiva === 'imagens' ? styles.tabBtnAtivo : ''}`} onClick={() => setAbaAtiva('imagens')}>
              Imagens ({nImagens})
            </button>
            <button className={`${styles.tabBtn} ${abaAtiva === 'cozinha' ? styles.tabBtnAtivo : ''}`} onClick={() => setAbaAtiva('cozinha')}>
              Cozinha{evento.observacoes_cozinha ? ' •' : ''}
            </button>
            <button className={`${styles.tabBtn} ${abaAtiva === 'datas' ? styles.tabBtnAtivo : ''}`} onClick={() => setAbaAtiva('datas')}>
              <i className="ti ti-history" /> Datas ({nDatas})
            </button>
            <button className={`${styles.tabBtn} ${abaAtiva === 'historico' ? styles.tabBtnAtivo : ''}`} onClick={() => setAbaAtiva('historico')}>
              Histórico
            </button>
          </div>

          {/* ── Aba: Datas (remarcações + adiamentos) ───────────────────── */}
          {abaAtiva === 'datas' && <HistoricoDatas evento={evento} nRemarcacoes={nRemarcacoes} />}

          {/* ── Aba: Itens ──────────────────────────────────────────────── */}
          {abaAtiva === 'itens' && (
            <>
              <div className={styles.itensHeader}>
                <h4>Itens do evento</h4>
                {podeEditarItens && !addingItem && (
                  <Btn variant="ghost" onClick={() => setAddingItem(true)}>
                    <i className="ti ti-plus" /> Adicionar itens
                  </Btn>
                )}
              </div>

              {nItens === 0 ? (
                <p className={styles.semItens}>Nenhum item adicionado.</p>
              ) : (
                <div className={styles.itensList}>
                  {evento.itens.map(item => (
                    <div key={item.id} className={styles.itemRow}>
                      <div className={styles.itemInfo}>
                        <span className={styles.itemNome}>{item.nome}</span> <NaturezaBadge natureza={item.natureza} />
                        {item.observacao && <span className={styles.itemObs}>{item.observacao}</span>}
                      </div>
                      <div className={styles.itemNums}>
                        <span className={styles.itemQty}>{item.quantidade}×</span>
                        <span
                          className={styles.itemPreco}
                          style={item.natureza !== 'venda' ? { textDecoration: 'line-through', color: 'var(--texto-muted)' } : undefined}
                        >
                          {fmt(item.preco_unit)}
                        </span>
                        <span className={styles.itemTotal}>{fmt(item.preco_total)}</span>
                        {podeEditarItens && (
                          <button className={styles.removeItem} onClick={() => removerItem(item.id)}>
                            <i className="ti ti-trash" />
                          </button>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              )}

              {/* Painel de adicionar itens inline */}
              {addingItem && (
                <div className={styles.addItemsPanel}>
                  <div className={styles.catalogoToolbar}>
                    <input placeholder="Buscar…" value={buscaProd} onChange={e => setBuscaProd(e.target.value)} />
                    <select value={catSel} onChange={e => setCatSel(e.target.value)}>
                      <option value="">Todas</option>
                      {categorias.map(c => <option key={c.id} value={c.id}>{c.nome}</option>)}
                    </select>
                  </div>
                  <div className={styles.produtosListSmall}>
                    {prodsFiltrados.map(p => {
                      const noCarrinho = carrinho.find(i => i.produto === p.id)
                      return (
                        <div key={p.id} className={styles.produtoCardSm}>
                          <span>{p.nome} <NaturezaBadge natureza={noCarrinho?.natureza} /></span>
                          <span className={styles.produtoPreco}>{fmt(p.preco)}</span>
                          {noCarrinho ? (
                            <>
                              <div className={styles.qtyControl}>
                                <button onClick={() => setQty(p.id, noCarrinho.quantidade - 1)}>−</button>
                                <span>{noCarrinho.quantidade}</span>
                                <button onClick={() => setQty(p.id, noCarrinho.quantidade + 1)}>+</button>
                              </div>
                              <SeletorNatureza
                                value={noCarrinho.natureza}
                                onChange={v => setNatureza(p.id, v)}
                              />
                            </>
                          ) : (
                            <button className={styles.addBtn} onClick={() => addCarrinho(p)}>+</button>
                          )}
                        </div>
                      )
                    })}
                  </div>
                  {carrinho.length > 0 && (
                    <Btn onClick={salvarItens} disabled={savingItems}>
                      {savingItems ? <Spinner size={14} /> : <i className="ti ti-check" />}
                      {savingItems ? 'Salvando…' : `Salvar ${carrinho.length} item(s)`}
                    </Btn>
                  )}
                  <Btn variant="ghost" onClick={() => { setAddingItem(false); setCarrinho([]) }}>
                    Cancelar
                  </Btn>
                </div>
              )}
            </>
          )}

          {/* ── Aba: Pagamentos ─────────────────────────────────────────── */}
          {abaAtiva === 'pagamentos' && (
            <>
              <div className={styles.itensHeader}>
                <h4>Pagamentos</h4>
                {!registrandoPagamento && (
                  <Btn variant="ghost" onClick={() => setRegistrandoPagamento(true)}>
                    <i className="ti ti-plus" /> Registrar pagamento
                  </Btn>
                )}
              </div>

              {nPagamentos === 0 ? (
                <p className={styles.semItens}>Nenhum pagamento registrado.</p>
              ) : (
                <div className={styles.itensList}>
                  {evento.pagamentos.map(pg => (
                    <div key={pg.id} className={styles.pagamentoRow}>
                      <div className={styles.itemInfo}>
                        <span className={styles.itemNome}>
                          {pg.forma_pagamento_display} · {fmtData(pg.data_pagamento)}
                        </span>
                        {pg.observacao && <span className={styles.itemObs}>{pg.observacao}</span>}
                      </div>
                      <div className={styles.itemNums}>
                        {pg.comprovante && (
                          /\.pdf($|\?)/i.test(pg.comprovante) ? (
                            <a href={pg.comprovante} target="_blank" rel="noreferrer" className={styles.comprovanteLink} title="Ver comprovante (PDF)">
                              <i className="ti ti-file-type-pdf" />
                            </a>
                          ) : (
                            <button className={styles.comprovanteLink} onClick={() => setLightboxImg(pg.comprovante)} title="Ver comprovante">
                              <i className="ti ti-receipt" />
                            </button>
                          )
                        )}
                        <span
                          className={styles.badge}
                          style={{ '--badge-color': pg.status === 'pago' ? '#059669' : '#D97706' }}
                        >
                          {pg.status_display}
                        </span>
                        <span className={styles.itemTotal}>{fmt(pg.valor)}</span>
                        <button className={styles.removeItem} onClick={() => removerPagamento(pg.id)}>
                          <i className="ti ti-trash" />
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}

              {registrandoPagamento && (
                <div className={styles.addItemsPanel}>
                  <div className={styles.formGridPagamento}>
                    <div className={styles.formGroup}>
                      <label>Valor (R$) *</label>
                      <input
                        type="number" min="0" step="0.01"
                        value={pagamentoForm.valor}
                        onChange={e => setPagamentoForm(f => ({ ...f, valor: e.target.value }))}
                      />
                    </div>
                    <div className={styles.formGroup}>
                      <label>Forma de pagamento</label>
                      <select
                        value={pagamentoForm.forma_pagamento}
                        onChange={e => setPagamentoForm(f => ({ ...f, forma_pagamento: e.target.value }))}
                      >
                        {Object.entries(FORMA_PAGAMENTO_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                      </select>
                    </div>
                    <div className={styles.formGroup}>
                      <label>Status</label>
                      <select
                        value={pagamentoForm.status}
                        onChange={e => setPagamentoForm(f => ({ ...f, status: e.target.value }))}
                      >
                        {Object.entries(PAGAMENTO_STATUS_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                      </select>
                    </div>
                    <div className={styles.formGroup}>
                      <label>Data</label>
                      <input
                        type="date"
                        value={pagamentoForm.data_pagamento}
                        onChange={e => setPagamentoForm(f => ({ ...f, data_pagamento: e.target.value }))}
                      />
                    </div>
                    <div className={styles.formGroup} style={{ gridColumn: '1 / -1' }}>
                      <label>Observação</label>
                      <input
                        value={pagamentoForm.observacao}
                        onChange={e => setPagamentoForm(f => ({ ...f, observacao: e.target.value }))}
                        placeholder="Ex: Pix referente à 2ª parcela"
                      />
                    </div>
                    <div className={styles.formGroup} style={{ gridColumn: '1 / -1' }}>
                      <label>Comprovante (opcional)</label>
                      <input
                        type="file"
                        accept="image/*,application/pdf"
                        onChange={e => setComprovanteFile(e.target.files?.[0] ?? null)}
                      />
                      {comprovanteFile && (
                        <span className={styles.itemObs}>
                          <i className="ti ti-paperclip" /> {comprovanteFile.name}
                        </span>
                      )}
                    </div>
                  </div>
                  <div style={{ display: 'flex', gap: 8 }}>
                    <Btn onClick={salvarPagamento} disabled={savingPagamento}>
                      {savingPagamento ? <Spinner size={14} /> : <i className="ti ti-check" />}
                      {savingPagamento ? 'Salvando…' : 'Salvar pagamento'}
                    </Btn>
                    <Btn variant="ghost" onClick={() => { setRegistrandoPagamento(false); setComprovanteFile(null) }}>
                      Cancelar
                    </Btn>
                  </div>
                </div>
              )}
            </>
          )}

          {/* ── Aba: Imagens de Inspiração ──────────────────────────────── */}
          {abaAtiva === 'imagens' && (
            <>
              <div className={styles.itensHeader}>
                <h4>Imagens de Inspiração</h4>
              </div>
              <p className={styles.imagensAviso}>
                <i className="ti ti-lock" /> Uso interno — nunca aparece em PDFs ou WhatsApp.
              </p>
              {nImagens === 0 ? (
                <p className={styles.semItens}>Nenhuma imagem anexada.</p>
              ) : (
                <div className={styles.imagensInspiracaoGrid}>
                  {evento.imagens_inspiracao.map(img => (
                    <div key={img.id} className={styles.imagemInspiracaoThumb}>
                      <img src={img.imagem} alt="Inspiração" onClick={() => setLightboxImg(img.imagem)} />
                      <button
                        className={styles.imagemInspiracaoRemoverBtn}
                        onClick={() => handleRemoverImagem(img.id)}
                        title="Remover imagem"
                      >
                        <i className="ti ti-x" />
                      </button>
                    </div>
                  ))}
                </div>
              )}
              <label className={styles.uploadImagemBtn}>
                <i className="ti ti-photo-plus" /> {uploadingImagens ? 'Enviando...' : 'Adicionar imagens'}
                <input
                  type="file"
                  accept="image/*"
                  multiple
                  onChange={handleAddImagens}
                  disabled={uploadingImagens}
                  style={{ display: 'none' }}
                />
              </label>
            </>
          )}

          {/* ── Aba: Cozinha ────────────────────────────────────────────── */}
          {abaAtiva === 'cozinha' && (
            <>
              <div className={styles.itensHeader}>
                <h4><i className="ti ti-tools-kitchen-2" /> Orientações para a cozinha</h4>
              </div>
              <p className={styles.imagensAviso}>
                <i className="ti ti-lock" /> Uso interno — sai só no resumo de cozinha, nunca no orçamento ou contrato.
              </p>
              <textarea
                className={styles.cozinhaTextarea}
                rows={7}
                value={cozinhaTexto}
                onChange={e => setCozinhaTexto(e.target.value)}
                placeholder="Alergias, montagem no local, cor de cobertura, ordem de produção…"
              />
              <div className={styles.cozinhaAcoes}>
                {cozinhaSujo && (
                  <Btn variant="ghost" onClick={() => setCozinhaTexto(evento.observacoes_cozinha || '')} disabled={savingCozinha}>
                    Descartar
                  </Btn>
                )}
                <Btn onClick={salvarCozinha} disabled={savingCozinha || !cozinhaSujo}>
                  <i className="ti ti-device-floppy" /> {savingCozinha ? 'Salvando…' : 'Salvar orientações'}
                </Btn>
              </div>
            </>
          )}

          {/* ── Aba: Histórico ──────────────────────────────────────────── */}
          {abaAtiva === 'historico' && (
            <>
              <div className={styles.itensHeader}>
                <h4>Histórico de Alterações</h4>
              </div>
              {loadingHistorico ? (
                <div style={{ padding: 24, textAlign: 'center' }}><Spinner size={22} /></div>
              ) : !historico || historico.length === 0 ? (
                <Empty icon="history" message="Nenhuma alteração registrada ainda." />
              ) : (
                <div className={styles.historicoLista}>
                  {historico.map((log) => (
                    <div key={log.id} className={styles.historicoItem}>
                      <span className={styles.historicoBadge} style={{ color: ACAO_COR[log.acao] }}>
                        {ACAO_LABEL[log.acao] ?? log.acao_display}
                      </span>
                      <span className={styles.historicoResumo}>{resumo(log)}</span>
                      <span className={styles.historicoMeta}>
                        {log.usuario_nome_snapshot || 'Sistema'} · {dataFmt(log.criado_em)}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </>
          )}
        </div>
      </div>

      {lightboxImg && (
        <div className={styles.lightboxOverlay} onClick={() => setLightboxImg(null)}>
          <button className={styles.lightboxClose} onClick={() => setLightboxImg(null)} aria-label="Fechar">
            <i className="ti ti-x" />
          </button>
          <img className={styles.lightboxImg} src={lightboxImg} alt="Imagem ampliada" onClick={e => e.stopPropagation()} />
        </div>
      )}
    </Modal>
  )
}

// ─── Modal: Editar Evento ─────────────────────────────────────────────────────

function ModalEditarEvento({ evento, onClose, onSalvo }) {
  const [form, setForm] = useState({
    cliente_nome:     evento.cliente ? '' : (evento.cliente_nome || ''),
    cliente_telefone: evento.cliente ? '' : (evento.cliente_telefone || ''),
    tipo_evento:      evento.tipo_evento || '',
    data_evento:      evento.data_evento || '',
    hora_evento:      evento.hora_evento ? evento.hora_evento.slice(0, 5) : '',
    tipo_entrega:     evento.tipo_entrega || 'retirada_loja',
    local:            evento.local || '',
    endereco_avulso:  evento.endereco_avulso || '',
    bairro_entrega:   evento.bairro_entrega || '',
    taxa_entrega:     String(evento.taxa_entrega || '0'),
    desconto:         String(evento.desconto || '0'),
    observacoes:      evento.observacoes || '',
    observacoes_cozinha: evento.observacoes_cozinha || '',
  })
  const [locais,      setLocais]      = useState([])
  const [taxasBairro, setTaxasBairro] = useState([])
  const [saving,      setSaving]      = useState(false)
  const [erro,        setErro]        = useState('')

  // Busca de cliente CRM
  const [buscaCliente,    setBuscaCliente]    = useState('')
  const [clienteOptions,  setClienteOptions]  = useState([])
  const [clienteSel,      setClienteSel]      = useState(
    evento.cliente
      ? { id: evento.cliente, nome: evento.cliente_nome_crm || evento.nome_cliente_display, telefone_principal: evento.telefone_display }
      : null
  )
  const [buscandoCliente, setBuscandoCliente] = useState(false)

  useEffect(() => {
    locaisEventoApi.list({ ativo: 'true' }).then(r => setLocais(r.data.results ?? r.data)).catch(() => {})
    taxasEntregaApi.list({ ativo: true }).then(r => setTaxasBairro(r.data.results ?? r.data)).catch(() => {})
  }, [])

  useEffect(() => {
    if (!buscaCliente || buscaCliente.length < 2) { setClienteOptions([]); return }
    setBuscandoCliente(true)
    const t = setTimeout(async () => {
      try {
        const r = await clientesApi.list({ search: buscaCliente, status: 'ativo' })
        setClienteOptions(r.data.results ?? r.data)
      } finally { setBuscandoCliente(false) }
    }, 350)
    return () => clearTimeout(t)
  }, [buscaCliente])

  function set(field, value) { setForm(f => ({ ...f, [field]: value })) }

  function handleClienteSel(c) {
    setClienteSel(c)
    set('cliente_nome', '')
    set('cliente_telefone', '')
    setClienteOptions([])
    setBuscaCliente('')
  }

  function handleClienteClear() {
    setClienteSel(null)
  }

  function selecionarBairroAvulso(bairro) {
    const t = taxasBairro.find(x => x.bairro === bairro)
    setForm(f => ({ ...f, bairro_entrega: bairro, taxa_entrega: t ? String(t.taxa) : f.taxa_entrega }))
  }

  async function handleSalvar() {
    if (!clienteSel && !form.cliente_nome) { setErro('Informe o cliente ou nome do cliente.'); return }
    setSaving(true); setErro('')
    try {
      const payload = {
        cliente:          clienteSel ? clienteSel.id : null,
        cliente_nome:     clienteSel ? '' : form.cliente_nome,
        cliente_telefone: clienteSel ? '' : form.cliente_telefone,
        tipo_evento:      form.tipo_evento || '',
        tipo_entrega:     form.tipo_entrega,
        local:            form.tipo_entrega === 'entrega_local' && form.local ? Number(form.local) : null,
        endereco_avulso:  form.tipo_entrega === 'entrega_local' && !form.local ? form.endereco_avulso : '',
        bairro_entrega:   form.tipo_entrega === 'entrega_local' ? form.bairro_entrega : '',
        taxa_entrega:     form.tipo_entrega === 'entrega_local' ? (parseFloat(form.taxa_entrega) || 0) : 0,
        desconto:         parseFloat(form.desconto) || 0,
        observacoes:      form.observacoes,
        observacoes_cozinha: form.observacoes_cozinha,
      }
      const res = await eventosApi.update(evento.id, payload)
      onSalvo(res.data)
    } catch (e) {
      const errs = e?.response?.data
      setErro(typeof errs === 'string' ? errs : (errs?.detail || JSON.stringify(errs)))
    } finally {
      setSaving(false)
    }
  }

  return (
    <Modal open title={`Editar Evento ${evento.numero}`} onClose={onClose} wide>
      <AtorAcao acao="Editando" />
      <div className={styles.formGrid}>
        {/* Cliente */}
        <div className={`${styles.formGroup} ${styles.fullRow}`}>
          <label>Cliente do CRM</label>
          {clienteSel ? (
            <div className={styles.clienteSelecionado}>
              <span>{clienteSel.nome}</span>
              {clienteSel.telefone_principal && <span>{clienteSel.telefone_principal}</span>}
              <button onClick={handleClienteClear}><i className="ti ti-x" /></button>
            </div>
          ) : (
            <div className={styles.clienteBusca}>
              <input
                placeholder="Digite o nome ou telefone para buscar…"
                value={buscaCliente}
                onChange={e => setBuscaCliente(e.target.value)}
              />
              {buscandoCliente && <Spinner size={14} />}
              {clienteOptions.length > 0 && (
                <div className={styles.clienteDropdown}>
                  {clienteOptions.map(c => (
                    <button key={c.id} onClick={() => handleClienteSel(c)}>
                      <strong>{c.nome}</strong>
                      {c.telefone_principal && <span>{c.telefone_principal}</span>}
                    </button>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
        {!clienteSel && (
          <>
            <div className={styles.formGroup}>
              <label>Nome do cliente *</label>
              <input value={form.cliente_nome} onChange={e => set('cliente_nome', e.target.value)} placeholder="Nome completo" />
            </div>
            <div className={styles.formGroup}>
              <label>Telefone</label>
              <input value={form.cliente_telefone} onChange={e => set('cliente_telefone', e.target.value)} placeholder="(86) 9 0000-0000" />
            </div>
          </>
        )}

        {/* Tipo evento */}
        <div className={styles.formGroup}>
          <label>Tipo de evento</label>
          <select value={form.tipo_evento} onChange={e => set('tipo_evento', e.target.value)}>
            {Object.entries(TIPO_EVENTO_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </div>

        {/* Datas */}
        <div className={styles.formGroup}>
          <label>Data do evento</label>
          <input type="date" value={form.data_evento} disabled />
        </div>
        <div className={styles.formGroup}>
          <label>Hora do evento</label>
          <input type="time" value={form.hora_evento} disabled />
        </div>
        <p className={styles.hintDatas}>
          <i className="ti ti-info-circle" /> Para mudar a data ou a hora, use <strong>Remarcar</strong> no detalhe do evento — assim fica registrado no histórico.
        </p>
        <div className={styles.formGroup}>
          <label>Desconto (R$)</label>
          <input type="number" min="0" step="0.01" value={form.desconto} onChange={e => set('desconto', e.target.value)} />
        </div>

        {/* Entrega */}
        <div className={`${styles.formGroup} ${styles.fullRow}`}>
          <label>Tipo de entrega</label>
          <div className={styles.radioGroup}>
            <label className={`${styles.radioCard} ${form.tipo_entrega === 'retirada_loja' ? styles.radioCardActive : ''}`}>
              <input type="radio" value="retirada_loja" checked={form.tipo_entrega === 'retirada_loja'} onChange={e => set('tipo_entrega', e.target.value)} />
              <i className="ti ti-building-store" /> Retirada na loja
            </label>
            <label className={`${styles.radioCard} ${form.tipo_entrega === 'entrega_local' ? styles.radioCardActive : ''}`}>
              <input type="radio" value="entrega_local" checked={form.tipo_entrega === 'entrega_local'} onChange={e => set('tipo_entrega', e.target.value)} />
              <i className="ti ti-truck-delivery" /> Entrega no local
            </label>
          </div>
        </div>

        {form.tipo_entrega === 'entrega_local' && (
          <>
            <div className={`${styles.formGroup} ${styles.fullRow}`}>
              <label>Local cadastrado</label>
              <select value={form.local} onChange={e => set('local', e.target.value)}>
                <option value="">— Endereço avulso —</option>
                {locais.map(l => <option key={l.id} value={l.id}>{l.nome} — {l.bairro}</option>)}
              </select>
            </div>
            {!form.local && (
              <>
                <div className={`${styles.formGroup} ${styles.fullRow}`}>
                  <label>Endereço do local</label>
                  <input value={form.endereco_avulso} onChange={e => set('endereco_avulso', e.target.value)} placeholder="Rua, número, bairro…" />
                </div>
                <div className={styles.formGroup}>
                  <label>Bairro (para calcular a taxa)</label>
                  <select value={form.bairro_entrega} onChange={e => selecionarBairroAvulso(e.target.value)}>
                    <option value="">Selecione o bairro…</option>
                    {taxasBairro.map(t => (
                      <option key={t.id} value={t.bairro}>{t.bairro} — R$ {Number(t.taxa).toFixed(2)}</option>
                    ))}
                  </select>
                </div>
              </>
            )}
            <div className={styles.formGroup}>
              <label>Taxa de entrega (R$)</label>
              <input type="number" min="0" step="0.01" value={form.taxa_entrega} onChange={e => set('taxa_entrega', e.target.value)} />
            </div>
          </>
        )}

        {/* Observações */}
        <div className={`${styles.formGroup} ${styles.fullRow}`}>
          <label>Observações</label>
          <textarea rows={2} value={form.observacoes} onChange={e => set('observacoes', e.target.value)} />
        </div>

        {/* Orientações para a cozinha (internas — só saem no resumo de cozinha) */}
        <div className={`${styles.formGroup} ${styles.fullRow}`}>
          <label>Orientações para a cozinha</label>
          <textarea rows={2} value={form.observacoes_cozinha} onChange={e => set('observacoes_cozinha', e.target.value)}
            placeholder="Detalhes internos para a produção — sai só no resumo de cozinha, nunca no orçamento/contrato…" />
        </div>
      </div>

      {erro && <p className={styles.error}><i className="ti ti-alert-circle" /> {erro}</p>}

      <div className={styles.stepNav}>
        <Btn variant="ghost" onClick={onClose}>Cancelar</Btn>
        <Btn onClick={handleSalvar} disabled={saving}>
          {saving ? <Spinner size={14} /> : <i className="ti ti-check" />}
          {saving ? 'Salvando…' : 'Salvar alterações'}
        </Btn>
      </div>
    </Modal>
  )
}

// ─── Modal: Reenviar Contrato já emitido ──────────────────────────────────────
// Usado pela listagem e pelo modal de detalhe do Evento — o backend
// (ContratoViewSet.enviar_whatsapp) não trava por status do evento/contrato.

function ModalReenviarContrato({ contrato, nomeCliente, telefoneDisplay, onClose, onEnviado }) {
  const [mensagem, setMensagem] = useState('')
  const [sending,  setSending]  = useState(false)
  const [erro,     setErro]     = useState('')

  async function handleEnviar() {
    if (!window.confirm(`Enviar o contrato ${contrato.numero} por WhatsApp para ${nomeCliente || contrato.contratante_nome} (${telefoneDisplay || '—'})?`)) return
    setSending(true)
    setErro('')
    try {
      await contratosApi.enviarWhatsApp(contrato.id, { mensagem })
      onEnviado()
    } catch (e) {
      const data = e?.response?.data
      setErro(data?.mensagem || data?.detail || 'Erro ao enviar via WhatsApp. Verifique as credenciais Z-API em Configurações.')
    } finally {
      setSending(false)
    }
  }

  return (
    <Modal open title={`Reenviar Contrato ${contrato.numero}`} onClose={onClose}>
      <div className={styles.wppDestinatarioCard}>
        <i className="ti ti-brand-whatsapp" style={{ color: '#25D366', fontSize: 22 }} />
        <div>
          <div className={styles.wppLabel}>Destinatário</div>
          <div className={styles.wppNome}>{nomeCliente || contrato.contratante_nome}</div>
          <div className={styles.wppFone}>{telefoneDisplay || '—'}</div>
        </div>
      </div>

      <div className={styles.wppDocCard}>
        <i className="ti ti-file-type-pdf" style={{ color: '#DC2626', fontSize: 18 }} />
        <span>{contrato.numero}.pdf — Contrato de Aquisição de Produtos</span>
      </div>

      <div className={styles.formGroup} style={{ marginTop: 14 }}>
        <label>Mensagem que acompanha o PDF (opcional)</label>
        <textarea
          rows={3}
          value={mensagem}
          onChange={e => setMensagem(e.target.value)}
          placeholder="Segue novamente o contrato para assinatura. Qualquer dúvida, é só chamar!"
        />
      </div>

      {erro && <p className={styles.error}><i className="ti ti-alert-circle" /> {erro}</p>}

      <div className={styles.stepNav}>
        <Btn variant="ghost" onClick={onClose} disabled={sending}>Cancelar</Btn>
        <Btn onClick={handleEnviar} disabled={sending} className={styles.btnWppSend}>
          {sending ? <Spinner size={14} /> : <i className="ti ti-brand-whatsapp" />} Reenviar contrato
        </Btn>
      </div>
    </Modal>
  )
}

// ─── Modal: Emitir Contrato a partir dos dados atuais do Evento ───────────────
// Diferente do "Emitir Contrato" de Orçamentos.jsx (que usa o orçamento
// congelado), este usa evento.valor_total/itens ATUAIS — pode divergir do
// orçamento original se o evento foi editado após a conversão. Sempre gera
// um contrato NOVO (CTR-xxxx seguinte), nunca substitui um já existente.

const ESTADO_CIVIL_OPTS = [
  ['solteiro',      'Solteiro(a)'],
  ['casado',        'Casado(a)'],
  ['divorciado',    'Divorciado(a)'],
  ['viuvo',         'Viúvo(a)'],
  ['uniao_estavel', 'União Estável'],
]

function formatarCpf(v) {
  return v.replace(/\D/g, '').slice(0, 11)
    .replace(/(\d{3})(\d)/, '$1.$2')
    .replace(/(\d{3})(\d)/, '$1.$2')
    .replace(/(\d{3})(\d{1,2})$/, '$1-$2')
}

function ModalEmitirContratoEvento({ evento, onClose, onGerado }) {
  const [loadingCliente,       setLoadingCliente]       = useState(true)
  const [temEnderecoPrincipal, setTemEnderecoPrincipal] = useState(false)
  const [form, setForm] = useState({
    cpf: '', rg: '', rg_orgao_emissor: '', nacionalidade: 'brasileira',
    profissao: '', estado_civil: '', endereco_avulso: '', celebrado_a_distancia: false,
  })
  const [saving, setSaving] = useState(false)
  const [erro,   setErro]   = useState('')
  const [contrato, setContrato] = useState(null)

  const [mensagem,   setMensagem]   = useState('')
  const [sendingWpp, setSendingWpp] = useState(false)
  const [erroWpp,    setErroWpp]    = useState('')

  useEffect(() => {
    if (!evento.cliente) { setLoadingCliente(false); return }
    clientesApi.get(evento.cliente)
      .then(r => {
        const c = r.data
        setForm(f => ({
          ...f,
          cpf:              c.cpf || '',
          rg:               c.rg || '',
          rg_orgao_emissor: c.rg_orgao_emissor || '',
          nacionalidade:    c.nacionalidade || 'brasileira',
          profissao:        c.profissao || '',
          estado_civil:     c.estado_civil || '',
        }))
        setTemEnderecoPrincipal((c.enderecos || []).some(e => e.principal))
      })
      .finally(() => setLoadingCliente(false))
  }, [evento.cliente])

  function set(field, value) { setForm(f => ({ ...f, [field]: value })) }

  async function handleGerar() {
    if (!form.cpf || !form.rg || !form.nacionalidade || !form.profissao || !form.estado_civil) {
      setErro('Preencha CPF, RG, nacionalidade, profissão e estado civil do CONTRATANTE.')
      return
    }
    if (!/^\d{3}\.\d{3}\.\d{3}-\d{2}$/.test(form.cpf)) {
      setErro('CPF em formato inválido. Use 000.000.000-00.')
      return
    }
    if (!temEnderecoPrincipal && !form.endereco_avulso) {
      setErro('O cliente não tem endereço principal cadastrado — informe um endereço para o contrato.')
      return
    }
    setSaving(true); setErro('')
    try {
      const res = await eventosApi.gerarContrato(evento.id, form)
      setContrato(res.data)
      onGerado?.(res.data)
    } catch (e) {
      const data = e?.response?.data
      const msg = data?.mensagem
        || (data?.campos_faltando ? `Faltam: ${data.campos_faltando.join(', ')}` : null)
        || data?.detail
        || (Array.isArray(data?.cpf) ? `CPF: ${data.cpf[0]}` : null)
      setErro(msg || 'Erro ao emitir contrato.')
    } finally {
      setSaving(false)
    }
  }

  async function handleVerPdf() {
    try {
      const res = await contratosApi.pdf(contrato.id)
      const url = URL.createObjectURL(new Blob([res.data], { type: 'application/pdf' }))
      window.open(url, '_blank')
    } catch {
      setErro('Erro ao gerar PDF do contrato.')
    }
  }

  async function handleEnviarWpp() {
    if (!window.confirm(`Enviar o contrato ${contrato.numero} por WhatsApp para ${evento.nome_cliente_display} (${evento.telefone_display})?`)) return
    setSendingWpp(true); setErroWpp('')
    try {
      const res = await contratosApi.enviarWhatsApp(contrato.id, { mensagem })
      setContrato(res.data)
    } catch (e) {
      const data = e?.response?.data
      setErroWpp(data?.mensagem || data?.detail || 'Erro ao enviar via WhatsApp.')
    } finally {
      setSendingWpp(false)
    }
  }

  if (loadingCliente) {
    return (
      <Modal open title="Emitir Contrato" onClose={onClose}>
        <div style={{ padding: 24, textAlign: 'center' }}><Spinner size={22} /></div>
      </Modal>
    )
  }

  if (contrato) {
    return (
      <Modal open title={`Contrato ${contrato.numero}`} onClose={onClose}>
        <p>Contrato gerado com sucesso para <strong>{contrato.contratante_nome}</strong>.</p>
        <div className={styles.wppDocCard}>
          <i className="ti ti-file-type-pdf" style={{ color: '#DC2626', fontSize: 18 }} />
          <span>{contrato.numero}.pdf — Contrato de Aquisição de Produtos</span>
        </div>
        <div className={styles.formGroup} style={{ marginTop: 14 }}>
          <label>Mensagem que acompanha o PDF (opcional)</label>
          <textarea
            rows={3}
            value={mensagem}
            onChange={e => setMensagem(e.target.value)}
            placeholder="Segue o contrato para assinatura. Qualquer dúvida, é só chamar!"
          />
        </div>
        {erroWpp && <p className={styles.error}><i className="ti ti-alert-circle" /> {erroWpp}</p>}
        <div className={styles.stepNav}>
          <Btn variant="ghost" onClick={onClose}>Fechar</Btn>
          <Btn variant="secondary" onClick={handleVerPdf}>
            <i className="ti ti-file-type-pdf" /> Ver PDF
          </Btn>
          {contrato.status === 'enviado' ? (
            <span style={{ background: '#05966922', color: '#059669', padding: '6px 12px', borderRadius: 8, fontSize: 13, fontWeight: 600 }}>Enviado</span>
          ) : (
            <Btn onClick={handleEnviarWpp} disabled={sendingWpp} className={styles.btnWppSend}>
              {sendingWpp ? <Spinner size={14} /> : <i className="ti ti-brand-whatsapp" />} Enviar por WhatsApp
            </Btn>
          )}
        </div>
      </Modal>
    )
  }

  return (
    <Modal open title="Emitir Contrato" onClose={onClose}>
      <p>Complete os dados do CONTRATANTE para gerar o contrato do evento <strong>{evento.numero}</strong> com os dados atuais dele.</p>
      <div className={styles.formGrid}>
        <div className={styles.formGroup}>
          <label>CPF *</label>
          <input value={form.cpf} onChange={e => set('cpf', formatarCpf(e.target.value))} placeholder="000.000.000-00" maxLength={14} />
        </div>
        <div className={styles.formGroup}>
          <label>RG *</label>
          <input value={form.rg} onChange={e => set('rg', e.target.value)} />
        </div>
        <div className={styles.formGroup}>
          <label>Órgão emissor</label>
          <input value={form.rg_orgao_emissor} onChange={e => set('rg_orgao_emissor', e.target.value)} placeholder="SSP-PI" />
        </div>
        <div className={styles.formGroup}>
          <label>Nacionalidade *</label>
          <input value={form.nacionalidade} onChange={e => set('nacionalidade', e.target.value)} />
        </div>
        <div className={styles.formGroup}>
          <label>Profissão *</label>
          <input value={form.profissao} onChange={e => set('profissao', e.target.value)} />
        </div>
        <div className={styles.formGroup}>
          <label>Estado civil *</label>
          <select value={form.estado_civil} onChange={e => set('estado_civil', e.target.value)}>
            <option value="">— Selecione —</option>
            {ESTADO_CIVIL_OPTS.map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </div>
        {!temEnderecoPrincipal && (
          <div className={styles.formGroup} style={{ gridColumn: '1 / -1' }}>
            <label>Endereço do CONTRATANTE * (cliente sem endereço principal cadastrado)</label>
            <input
              value={form.endereco_avulso}
              onChange={e => set('endereco_avulso', e.target.value)}
              placeholder="Rua, número, bairro, cidade/estado"
            />
          </div>
        )}
      </div>

      <p style={{ fontSize: 13, color: 'var(--muted)', marginTop: 12 }}>
        <i className="ti ti-info-circle" /> Pagamentos deste evento já são gerenciados na aba
        Pagamentos — use-a para lançar novas parcelas. O contrato exibe automaticamente todos os
        pagamentos já registrados no evento.
      </p>

      <label style={{ display: 'flex', gap: 8, alignItems: 'center', margin: '12px 0' }}>
        <input
          type="checkbox"
          checked={form.celebrado_a_distancia}
          onChange={e => set('celebrado_a_distancia', e.target.checked)}
        />
        Contrato fechado à distância (WhatsApp, internet ou telefone)
      </label>

      {erro && <p className={styles.error}><i className="ti ti-alert-circle" /> {erro}</p>}
      <div className={styles.stepNav}>
        <Btn variant="ghost" onClick={onClose} disabled={saving}>Cancelar</Btn>
        <Btn onClick={handleGerar} disabled={saving}>
          {saving ? <Spinner size={14} /> : <i className="ti ti-file-signature" />} Gerar contrato
        </Btn>
      </div>
    </Modal>
  )
}

// ─── Modal: Emitir Aditivo de Contrato ─────────────────────────────────────────
// Aparece só quando evento.aditivo_disponivel (valor do evento divergiu do
// contrato/último aditivo já emitido) — documenta a alteração pedida pelo
// cliente antes do evento acontecer, com os novos valores. Diferente do
// "Emitir Contrato", não pede dados do CONTRATANTE de novo (já estão no
// contrato original) — é só confirmar e gerar.

function ModalEmitirAditivo({ evento, onClose, onGerado }) {
  const [saving, setSaving] = useState(false)
  const [erro,   setErro]   = useState('')
  const [aditivo, setAditivo] = useState(null)

  const [mensagem,   setMensagem]   = useState('')
  const [sendingWpp, setSendingWpp] = useState(false)
  const [erroWpp,    setErroWpp]    = useState('')
  const [enviado,    setEnviado]    = useState(false)

  async function handleGerar() {
    setSaving(true); setErro('')
    try {
      const res = await eventosApi.gerarAditivo(evento.id)
      setAditivo(res.data)
      onGerado?.(res.data)
    } catch (e) {
      const data = e?.response?.data
      setErro(data?.mensagem || data?.detail || 'Erro ao emitir aditivo.')
    } finally {
      setSaving(false)
    }
  }

  async function handleVerPdf() {
    try {
      const res = await aditivosApi.pdf(aditivo.id)
      const url = URL.createObjectURL(new Blob([res.data], { type: 'application/pdf' }))
      window.open(url, '_blank')
    } catch {
      setErroWpp('Erro ao gerar PDF do aditivo.')
    }
  }

  async function handleEnviarWpp() {
    if (!window.confirm(`Enviar o aditivo ${aditivo.numero} por WhatsApp para ${evento.nome_cliente_display} (${evento.telefone_display})?`)) return
    setSendingWpp(true); setErroWpp('')
    try {
      await aditivosApi.enviarWhatsApp(aditivo.id, { mensagem })
      setEnviado(true)
    } catch (e) {
      const data = e?.response?.data
      setErroWpp(data?.mensagem || data?.detail || 'Erro ao enviar via WhatsApp.')
    } finally {
      setSendingWpp(false)
    }
  }

  if (aditivo) {
    return (
      <Modal open title={`Aditivo ${aditivo.numero}`} onClose={onClose}>
        <p>Aditivo gerado com sucesso, referente ao contrato <strong>{aditivo.contrato_numero}</strong>.</p>
        <div className={styles.financeiroCard} style={{ marginBottom: 14 }}>
          <div className={styles.financeiroLinha}><span>Valor anterior</span><span>{fmt(aditivo.valor_total_anterior)}</span></div>
          <div className={`${styles.financeiroLinha} ${styles.financeiroTotal}`}><span>Novo valor total</span><span>{fmt(aditivo.valor_total_novo)}</span></div>
        </div>
        <div className={styles.wppDocCard}>
          <i className="ti ti-file-type-pdf" style={{ color: '#DC2626', fontSize: 18 }} />
          <span>{aditivo.numero}.pdf — Aditivo Contratual</span>
        </div>
        <div className={styles.formGroup} style={{ marginTop: 14 }}>
          <label>Mensagem que acompanha o PDF (opcional)</label>
          <textarea
            rows={3}
            value={mensagem}
            onChange={e => setMensagem(e.target.value)}
            placeholder="Segue o aditivo com os novos valores do pedido. Qualquer dúvida, é só chamar!"
          />
        </div>
        {erroWpp && <p className={styles.error}><i className="ti ti-alert-circle" /> {erroWpp}</p>}
        <div className={styles.stepNav}>
          <Btn variant="ghost" onClick={onClose}>Fechar</Btn>
          <Btn variant="secondary" onClick={handleVerPdf}>
            <i className="ti ti-file-type-pdf" /> Ver PDF
          </Btn>
          {enviado ? (
            <span style={{ background: '#05966922', color: '#059669', padding: '6px 12px', borderRadius: 8, fontSize: 13, fontWeight: 600 }}>Enviado</span>
          ) : (
            <Btn onClick={handleEnviarWpp} disabled={sendingWpp} className={styles.btnWppSend}>
              {sendingWpp ? <Spinner size={14} /> : <i className="ti ti-brand-whatsapp" />} Enviar por WhatsApp
            </Btn>
          )}
        </div>
      </Modal>
    )
  }

  return (
    <Modal open title="Emitir Aditivo de Contrato" onClose={onClose}>
      <p>
        O valor ou a data do evento <strong>{evento.numero}</strong> mudou desde o contrato (ou último aditivo)
        já emitido. Gerar um aditivo documenta essa alteração para o cliente, com os itens, o valor
        e a data atuais do evento.
      </p>
      <div className={styles.financeiroCard}>
        <div className={styles.financeiroLinha}><span>Valor atual do evento</span><span>{fmt(evento.valor_total)}</span></div>
      </div>
      {erro && <p className={styles.error}><i className="ti ti-alert-circle" /> {erro}</p>}
      <div className={styles.stepNav}>
        <Btn variant="ghost" onClick={onClose} disabled={saving}>Cancelar</Btn>
        <Btn onClick={handleGerar} disabled={saving}>
          {saving ? <Spinner size={14} /> : <i className="ti ti-file-diff" />} Gerar aditivo
        </Btn>
      </div>
    </Modal>
  )
}

// ─── Remarcação e adiamento (ver ADIAMENTO.md) ───────────────────────────────

const DESFECHO_LABEL = {
  retomado:      'Retomado com nova data',
  rescisao:      'Encerrado por rescisão',
  forca_maior:   'Encerrado por força maior',
  acordo_manual: 'Encerrado por acordo manual',
}

function HistoricoDatas({ evento, nRemarcacoes }) {
  const itens = []
  ;(evento.remarcacoes || []).forEach(r => itens.push({
    key: `r${r.id}`, quando: r.criado_em, tipo: r.origem === 'retomada' ? 'retomada' : 'remarc', r,
  }))
  ;(evento.adiamentos || []).forEach(a => itens.push({ key: `a${a.id}`, quando: a.criado_em, tipo: 'adiado', a }))
  itens.sort((x, y) => (y.quando || '').localeCompare(x.quando || ''))
  const dtHora = (iso) => (iso ? dataFmt(iso) : '')
  const hh = (h) => (h ? ` · ${h.slice(0, 5)}` : '')

  return (
    <div className={styles.datasWrap}>
      {nRemarcacoes > 0 && (
        <span className={styles.contadorDatas}>
          <i className="ti ti-calendar-event" /> Remarcado {nRemarcacoes}x · data original {fmtData(evento.data_original)}
        </span>
      )}
      <ol className={styles.linhaDatas}>
        {itens.map(it => (
          <li key={it.key}>
            {it.tipo === 'adiado' ? (
              <>
                <span className={`${styles.pino} ${styles.pinoAdiado}`}><i className="ti ti-player-pause" /></span>
                <div>
                  <div className={styles.linhaTitulo}>Adiado sem nova data</div>
                  <div className={styles.linhaDesc}>
                    {it.a.motivo}. Limite {fmtData(it.a.limite)}.
                    {it.a.encerrado_em && <> {DESFECHO_LABEL[it.a.desfecho] || it.a.desfecho_display}.</>}
                  </div>
                </div>
                <div className={styles.linhaQuando}>{dtHora(it.a.criado_em)}<br />{it.a.criado_por_nome}</div>
              </>
            ) : (
              <>
                <span className={`${styles.pino} ${styles.pinoRemarc}`}><i className="ti ti-calendar-event" /></span>
                <div>
                  <div className={styles.linhaTitulo}>
                    {fmtData(it.r.data_anterior)} <span className={styles.seta}>→</span> {fmtData(it.r.data_nova)}{hh(it.r.hora_nova)}
                    {it.tipo === 'retomada' && <span className={styles.linhaTag}>retomada</span>}
                  </div>
                  <div className={styles.linhaDesc}>
                    {it.r.motivo} <em>({it.r.solicitado_por === 'cliente' ? 'a pedido do cliente' : it.r.solicitado_por === 'empresa' ? 'a pedido da empresa' : ''})</em>
                  </div>
                </div>
                <div className={styles.linhaQuando}>{dtHora(it.r.criado_em)}<br />{it.r.criado_por_nome}</div>
              </>
            )}
          </li>
        ))}
        <li>
          <span className={`${styles.pino} ${styles.pinoOrig}`}><i className="ti ti-check" /></span>
          <div>
            <div className={styles.linhaTitulo}>{fmtData(evento.data_original)}</div>
            <div className={styles.linhaDesc}>Data original.</div>
          </div>
          <div className={styles.linhaQuando} />
        </li>
      </ol>
    </div>
  )
}

function SolicitadoPor({ value, onChange }) {
  return (
    <div className={styles.formGroup}>
      <label>Solicitado por</label>
      <div className={styles.radiosLinha}>
        {[['cliente', 'Cliente'], ['empresa', 'Empresa']].map(([v, l]) => (
          <label key={v} className={value === v ? styles.radioOn : ''}>
            <input type="radio" name="solicitado_por" checked={value === v} onChange={() => onChange(v)} /> {l}
          </label>
        ))}
      </div>
    </div>
  )
}

function ModalRemarcar({ evento, onClose, onFeito, onAditivo }) {
  const emProducao = ['em_producao', 'pronto'].includes(evento.status)
  const [data,    setData]    = useState('')
  const [hora,    setHora]    = useState(evento.hora_evento ? evento.hora_evento.slice(0, 5) : '')
  const [por,     setPor]     = useState('cliente')
  const [motivo,  setMotivo]  = useState('')
  const [ciente,  setCiente]  = useState(false)
  const [voltar,  setVoltar]  = useState(true)
  const [saving,  setSaving]  = useState(false)
  const [erro,    setErro]    = useState('')
  const [feito,   setFeito]   = useState(null)

  const podeSalvar = data && motivo.trim() && (!emProducao || ciente) && !saving

  async function salvar() {
    setSaving(true); setErro('')
    try {
      const body = { data_evento: data, hora_evento: hora || null, motivo: motivo.trim(), solicitado_por: por }
      if (emProducao) { body.confirmar_producao = true; body.voltar_para_confirmado = voltar }
      let res
      try {
        res = await eventosApi.remarcar(evento.id, body)
      } catch (e) {
        const d = e?.response?.data
        if (d?.detail !== 'multa_remarcacao') throw e
        if (window.confirm(`${d.mensagem}\n\nOK para remarcar COBRANDO a multa.`)) {
          res = await eventosApi.remarcar(evento.id, { ...body, confirmar_multa: true })
        } else if (window.confirm('Remarcar SEM cobrar a multa? A dispensa fica registrada na auditoria.')) {
          res = await eventosApi.remarcar(evento.id, { ...body, dispensar_multa: true })
        } else {
          return
        }
      }
      onFeito(res.data)
      if (res.data.aditivo_sugerido) setFeito(res.data)
    } catch (e) {
      setErro(erroApi(e, 'Erro ao remarcar o evento.'))
    } finally {
      setSaving(false)
    }
  }

  if (feito) {
    return (
      <Modal open title={`Remarcar ${evento.numero}`} onClose={onClose}>
        <div className={styles.sucessoBox}>
          <span className={styles.sucessoIco}><i className="ti ti-check" /></span>
          <h4>Evento remarcado para {fmtData(feito.data_evento)}</h4>
          <p>O contrato ainda tem a data antiga. Deseja emitir o aditivo de data agora?</p>
        </div>
        <div className={styles.stepNav}>
          <Btn variant="ghost" onClick={onClose}>Agora não</Btn>
          <Btn onClick={onAditivo}><i className="ti ti-file-diff" /> Emitir aditivo de data</Btn>
        </div>
      </Modal>
    )
  }

  return (
    <Modal open title={`Remarcar ${evento.numero}`} onClose={onClose}>
      <div className={styles.avisoInfo}>
        <i className="ti ti-calendar-event" />
        <div>
          <strong>Data atual: {fmtData(evento.data_evento)}{evento.hora_evento ? ` às ${evento.hora_evento.slice(0, 5)}` : ''}</strong>
          <span>O status continua o mesmo. A régua de cobrança passa a contar da nova data.</span>
        </div>
      </div>

      {emProducao && (
        <div className={styles.avisoCritico}>
          <i className="ti ti-tools-kitchen-2" />
          <div>
            <strong>A produção já começou.</strong>
            <span>Doces produzidos para {fmtData(evento.data_evento)} podem não servir para a nova data.</span>
            <label className={styles.checkLinha}><input type="checkbox" checked={ciente} onChange={e => setCiente(e.target.checked)} /> Estou ciente e quero remarcar mesmo assim</label>
            <label className={styles.checkLinha}><input type="checkbox" checked={voltar} onChange={e => setVoltar(e.target.checked)} /> Voltar o status para Confirmado</label>
          </div>
        </div>
      )}

      <div className={styles.grid2Datas}>
        <div className={styles.formGroup}>
          <label>Nova data *</label>
          <input type="date" min={hojeISO()} value={data} onChange={e => setData(e.target.value)} />
        </div>
        <div className={styles.formGroup}>
          <label>Hora</label>
          <input type="time" value={hora} onChange={e => setHora(e.target.value)} />
        </div>
      </div>
      <SolicitadoPor value={por} onChange={setPor} />
      <div className={styles.formGroup}>
        <label>Motivo *</label>
        <textarea rows={3} value={motivo} onChange={e => setMotivo(e.target.value)} />
      </div>
      {erro && <p className={styles.error}><i className="ti ti-alert-circle" /> {erro}</p>}
      <div className={styles.stepNav}>
        <Btn variant="ghost" onClick={onClose} disabled={saving}>Voltar</Btn>
        <Btn onClick={salvar} disabled={!podeSalvar}>
          {saving ? <Spinner size={14} /> : <i className="ti ti-calendar-event" />} Remarcar{data ? ` para ${fmtData(data)}` : ''}
        </Btn>
      </div>
    </Modal>
  )
}

function ModalAdiar({ evento, onClose, onFeito }) {
  const [cfg,    setCfg]    = useState({ prazo_maximo_adiamento_dias: 180, dias_followup_adiamento: 30 })
  const [por,    setPor]    = useState('cliente')
  const [motivo, setMotivo] = useState('')
  const [follow, setFollow] = useState('')
  const [saving, setSaving] = useState(false)
  const [erro,   setErro]   = useState('')

  useEffect(() => {
    configContratoApi.get().then(r => {
      setCfg(r.data)
      setFollow(somaDiasISO(hojeISO(), r.data.dias_followup_adiamento))
    }).catch(() => setFollow(somaDiasISO(hojeISO(), 30)))
  }, [])

  const limite = somaDiasISO(evento.data_evento, cfg.prazo_maximo_adiamento_dias)
  const noContrato = !!evento.contrato

  async function salvar() {
    setSaving(true); setErro('')
    try {
      const res = await eventosApi.adiar(evento.id, { motivo: motivo.trim(), solicitado_por: por, retomar_contato_em: follow || undefined })
      onFeito(res.data)
    } catch (e) {
      setErro(erroApi(e, 'Erro ao adiar o evento.'))
    } finally {
      setSaving(false)
    }
  }

  return (
    <Modal open title={`Adiar ${evento.numero}`} onClose={onClose}>
      <p className={styles.textoSec}>
        Use quando o evento não vai acontecer em {fmtData(evento.data_evento)} e ainda não existe nova data.
        Se a data já é conhecida, use <strong>Remarcar</strong>.
      </p>
      <div className={styles.resumoMini}>
        <div><span>Nova data até</span><strong>{fmtData(limite)}</strong><small>{cfg.prazo_maximo_adiamento_dias} dias após {fmtData(evento.data_evento)}</small></div>
        <div>
          <span>Multa se não houver nova data</span>
          <strong>{noContrato ? 'Definida ao adiar' : 'Sem contrato'}</strong>
          <small>{noContrato ? 'Faixa congelada hoje, se o contrato tiver a cláusula' : 'Valores informados manualmente no encerramento'}</small>
        </div>
      </div>
      <SolicitadoPor value={por} onChange={setPor} />
      <div className={styles.formGroup}>
        <label>Motivo *</label>
        <textarea rows={3} value={motivo} onChange={e => setMotivo(e.target.value)} />
      </div>
      <div className={styles.formGroup}>
        <label>Retomar contato em</label>
        <input type="date" min={hojeISO()} value={follow} onChange={e => setFollow(e.target.value)} />
        <span className={styles.ajudaCampo}>A equipe recebe um alerta nesse dia. Padrão: {cfg.dias_followup_adiamento} dias.</span>
      </div>
      {Number(evento.sinal_pago) > 0 && (
        <div className={styles.avisoInfo}>
          <i className="ti ti-cash" />
          <div><span>O pagamento de <strong>{fmt(evento.sinal_pago)}</strong> continua com o evento. Nada é estornado agora.</span></div>
        </div>
      )}
      {erro && <p className={styles.error}><i className="ti ti-alert-circle" /> {erro}</p>}
      <div className={styles.stepNav}>
        <Btn variant="ghost" onClick={onClose} disabled={saving}>Voltar</Btn>
        <Btn onClick={salvar} disabled={saving || !motivo.trim()}>
          {saving ? <Spinner size={14} /> : <i className="ti ti-player-pause" />} Adiar evento
        </Btn>
      </div>
    </Modal>
  )
}

function ModalRetomar({ evento, onClose, onFeito, onProrrogar, onAditivo }) {
  const adv = evento.adiamento_vigente
  const [data,   setData]   = useState('')
  const [hora,   setHora]   = useState(evento.hora_evento ? evento.hora_evento.slice(0, 5) : '')
  const [motivo, setMotivo] = useState('')
  const [saving, setSaving] = useState(false)
  const [erro,   setErro]   = useState('')
  const [foraPrazo, setForaPrazo] = useState(false)
  const [feito,  setFeito]  = useState(null)

  const passaDoLimite = !!adv && !!data && data > adv.limite

  async function salvar() {
    setSaving(true); setErro(''); setForaPrazo(false)
    try {
      const res = await eventosApi.retomar(evento.id, { data_evento: data, hora_evento: hora || null, motivo: motivo.trim() })
      onFeito(res.data)
      if (res.data.aditivo_sugerido) setFeito(res.data)
    } catch (e) {
      if (e?.response?.data?.detail === 'fora_do_prazo') setForaPrazo(true)
      setErro(erroApi(e, 'Erro ao retomar o evento.'))
    } finally {
      setSaving(false)
    }
  }

  if (feito) {
    return (
      <Modal open title={`Retomar ${evento.numero}`} onClose={onClose}>
        <div className={styles.sucessoBox}>
          <span className={styles.sucessoIco}><i className="ti ti-check" /></span>
          <h4>Evento retomado para {fmtData(feito.data_evento)}</h4>
          <p>O contrato ainda tem a data antiga. Deseja emitir o aditivo de data agora?</p>
        </div>
        <div className={styles.stepNav}>
          <Btn variant="ghost" onClick={onClose}>Agora não</Btn>
          <Btn onClick={onAditivo}><i className="ti ti-file-diff" /> Emitir aditivo de data</Btn>
        </div>
      </Modal>
    )
  }

  const podeProrrogar = (adv?.prorrogacoes_restantes ?? 0) > 0
  return (
    <Modal open title={`Retomar ${evento.numero}`} onClose={onClose}>
      <div className={styles.avisoInfo}>
        <i className="ti ti-player-play" />
        <div><span>O evento volta para <strong>Confirmado</strong> com a nova data. O pagamento de {fmt(evento.sinal_pago)} abate do total, e a régua de cobrança recomeça.</span></div>
      </div>
      <div className={styles.grid2Datas}>
        <div className={styles.formGroup}>
          <label>Nova data *</label>
          <input type="date" min={hojeISO()} value={data} onChange={e => setData(e.target.value)} />
          {adv && <span className={styles.ajudaCampo}>Até {fmtData(adv.limite)}</span>}
        </div>
        <div className={styles.formGroup}>
          <label>Hora</label>
          <input type="time" value={hora} onChange={e => setHora(e.target.value)} />
        </div>
      </div>
      {(passaDoLimite || foraPrazo) && (
        <div className={styles.avisoCritico}>
          <i className="ti ti-alert-triangle" />
          <div>
            <strong>Essa data passa do limite de {fmtData(adv?.limite)}.</strong>
            <span>{podeProrrogar ? 'Prorrogue o prazo primeiro.' : 'Não há mais prorrogações disponíveis; escolha uma data até o limite ou encerre o adiamento.'}</span>
          </div>
          {podeProrrogar && <Btn variant="secondary" onClick={onProrrogar}><i className="ti ti-clock-plus" /> Prorrogar</Btn>}
        </div>
      )}
      <div className={styles.formGroup}>
        <label>Observação <span style={{ color: 'var(--texto-muted)', fontWeight: 400 }}>(opcional)</span></label>
        <textarea rows={3} value={motivo} onChange={e => setMotivo(e.target.value)} />
      </div>
      {erro && !foraPrazo && <p className={styles.error}><i className="ti ti-alert-circle" /> {erro}</p>}
      <div className={styles.stepNav}>
        <Btn variant="ghost" onClick={onClose} disabled={saving}>Voltar</Btn>
        <Btn onClick={salvar} disabled={saving || !data || passaDoLimite}>
          {saving ? <Spinner size={14} /> : <i className="ti ti-player-play" />} Retomar evento
        </Btn>
      </div>
    </Modal>
  )
}

function ModalProrrogarContato({ evento, modo, onClose, onFeito }) {
  const adv = evento.adiamento_vigente
  const prorrogar = modo === 'prorrogar'
  const [motivo, setMotivo] = useState('')
  const [data,   setData]   = useState(adv?.retomar_contato_em || '')
  const [saving, setSaving] = useState(false)
  const [erro,   setErro]   = useState('')

  async function salvar() {
    setSaving(true); setErro('')
    try {
      const res = prorrogar
        ? await eventosApi.prorrogarAdiamento(evento.id, { motivo: motivo.trim() })
        : await eventosApi.contatoAdiamento(evento.id, { retomar_contato_em: data, observacao: motivo.trim() })
      onFeito(res.data)
    } catch (e) {
      setErro(erroApi(e, prorrogar ? 'Erro ao prorrogar o prazo.' : 'Erro ao registrar o contato.'))
    } finally {
      setSaving(false)
    }
  }

  return (
    <Modal open title={prorrogar ? `Prorrogar prazo · ${evento.numero}` : `Registrar contato · ${evento.numero}`} onClose={onClose}>
      {prorrogar ? (
        <div className={styles.avisoInfo}>
          <i className="ti ti-clock-plus" />
          <div><span>O limite atual é {fmtData(adv?.limite)}. Restam {adv?.prorrogacoes_restantes ?? 0} prorrogação(ões).</span></div>
        </div>
      ) : (
        <div className={styles.formGroup}>
          <label>Próximo contato em *</label>
          <input type="date" min={hojeISO()} value={data} onChange={e => setData(e.target.value)} />
        </div>
      )}
      <div className={styles.formGroup}>
        <label>{prorrogar ? 'Motivo *' : 'Observação'}</label>
        <textarea rows={3} value={motivo} onChange={e => setMotivo(e.target.value)} />
      </div>
      {erro && <p className={styles.error}><i className="ti ti-alert-circle" /> {erro}</p>}
      <div className={styles.stepNav}>
        <Btn variant="ghost" onClick={onClose} disabled={saving}>Voltar</Btn>
        <Btn onClick={salvar} disabled={saving || (prorrogar ? !motivo.trim() : !data)}>
          {saving ? <Spinner size={14} /> : <i className="ti ti-check" />} {prorrogar ? 'Prorrogar' : 'Registrar'}
        </Btn>
      </div>
    </Modal>
  )
}

function ModalEncerrarAdiamento({ evento, onClose, onFeito }) {
  const [desfecho, setDesfecho] = useState('rescisao')
  const [sim,      setSim]      = useState(null)    // resposta de simular-encerramento/
  const [semClausula, setSemClausula] = useState(false)
  const [multa,    setMulta]    = useState('')
  const [retido,   setRetido]   = useState('')
  const [devolucao, setDevolucao] = useState('')
  const [obs,      setObs]      = useState('')
  const [saving,   setSaving]   = useState(false)
  const [erro,     setErro]     = useState('')

  const num = (v) => { const n = parseFloat(v); return Number.isNaN(n) ? 0 : n }
  const cents = (v) => Math.round(num(v) * 100)

  // O cálculo sugerido vem sempre do backend; aqui só se preenchem os campos editáveis
  const carregar = useCallback(async (d, ret) => {
    try {
      const res = await eventosApi.simularEncerramento(evento.id, { desfecho: d, retido: ret || 0 })
      const r = res.data
      setSim(r)
      if (d === 'rescisao' && r.sem_clausula) { setSemClausula(true); setDesfecho('acordo_manual'); return }
      if (d === 'acordo_manual') { setMulta(''); setRetido(''); setDevolucao(''); return }
      setMulta(String(r.multa_sugerida ?? 0))
      setDevolucao(String(r.devolucao_sugerida ?? 0))
      if (ret === undefined) setRetido(String(r.valor_retido_producao ?? 0))
    } catch (e) {
      setErro(erroApi(e, 'Erro ao calcular o acerto.'))
    }
  }, [evento.id])

  useEffect(() => { carregar('rescisao') }, [carregar])

  const trocarDesfecho = (d) => { setDesfecho(d); setErro(''); carregar(d) }

  const pago = Number(sim?.valor_pago ?? evento.sinal_pago ?? 0)
  const soma = cents(multa) + cents(retido) + cents(devolucao)
  const bate = soma === Math.round(pago * 100)
  const vazio = multa === '' && retido === '' && devolucao === ''
  const manual = desfecho === 'acordo_manual'
  const dif = (campo, sug) => !manual && campo !== '' && sug != null && Math.abs(num(campo) - Number(sug)) > 0.004
  const difMulta = dif(multa, sim?.multa_sugerida)
  const difRet   = dif(retido, sim?.valor_retido_producao)
  const difDev   = dif(devolucao, sim?.devolucao_sugerida)
  const algumDif = difMulta || difRet || difDev
  const podeEncerrar = bate && !vazio && obs.trim() && !saving

  // Força maior: o retido abate a devolução — recalcula no backend
  const mudarRetido = (v) => {
    setRetido(v)
    if (desfecho === 'forca_maior') carregar('forca_maior', v === '' ? '0' : v)
  }

  async function encerrar() {
    setSaving(true); setErro('')
    try {
      const res = await eventosApi.encerrarAdiamento(evento.id, {
        desfecho, observacao: obs.trim(),
        valor_multa: multa === '' ? 0 : multa,
        valor_retido_producao: retido === '' ? 0 : retido,
        valor_devolucao: devolucao === '' ? 0 : devolucao,
      })
      onFeito(res.data)
    } catch (e) {
      setErro(erroApi(e, 'Erro ao encerrar o adiamento.'))
    } finally {
      setSaving(false)
    }
  }

  const adv = evento.adiamento_vigente
  const opcoes = [
    ['rescisao', 'Rescisão', semClausula
      ? 'Indisponível: o contrato deste evento não tem a cláusula de adiamento.'
      : `Prazo vencido ou cliente desistiu. Multa da cláusula contratual${adv?.multa_pct != null ? `, faixa congelada em ${fmtData(adv.adiado_em)}: ${Number(adv.multa_pct)}%` : ''}.`],
    ['forca_maior', 'Força maior', 'Sem multa. Retém só os custos já feitos, informados abaixo.'],
    ['acordo_manual', 'Acordo manual', 'Distrato negociado. Você informa os três valores.'],
  ]

  return (
    <Modal open title={`Encerrar adiamento · ${evento.numero}`} onClose={onClose} width={680}>
      <div className={styles.formGroup}>
        <label>Desfecho</label>
        <div className={styles.cardsDesfecho}>
          {opcoes.map(([v, t, d]) => (
            <label key={v} className={desfecho === v ? styles.radioOn : ''} style={v === 'rescisao' && semClausula ? { opacity: .5 } : undefined}>
              <input type="radio" name="desfecho" disabled={v === 'rescisao' && semClausula} checked={desfecho === v} onChange={() => trocarDesfecho(v)} />
              <b>{t}</b><span>{d}</span>
            </label>
          ))}
        </div>
      </div>

      <div className={styles.acerto}>
        <div className={`${styles.acertoLin} ${styles.acertoCab}`}><span>Destino do valor pago</span><span>Sugerido</span><span>Aplicar</span></div>
        <div className={`${styles.acertoLin} ${difMulta ? styles.acertoDif : ''}`}>
          <span>Multa retida<small>{desfecho === 'rescisao' && sim?.multa_pct != null ? `${Number(sim.multa_pct)}% de ${fmt(sim.valor_contrato)}, limitada ao pago` : desfecho === 'forca_maior' ? 'Sem multa na força maior' : 'Valor acordado no distrato'}</small></span>
          <span>{manual || sim?.multa_sugerida == null ? '—' : fmt(sim.multa_sugerida)}</span>
          <input type="number" min="0" step="0.01" value={multa} disabled={desfecho === 'forca_maior'} onChange={e => setMulta(e.target.value)} aria-label="Multa" />
        </div>
        <div className={`${styles.acertoLin} ${difRet ? styles.acertoDif : ''}`}>
          <span>Retido por produção<small>Insumos e itens já feitos</small></span>
          <span>{manual || !sim ? '—' : fmt(sim.valor_retido_producao)}</span>
          <input type="number" min="0" step="0.01" value={retido} onChange={e => mudarRetido(e.target.value)} aria-label="Retido por produção" />
        </div>
        <div className={`${styles.acertoLin} ${difDev ? styles.acertoDif : ''}`}>
          <span>Devolver à cliente<small>{sim?.vencimento_devolucao ? `Vence em ${fmtData(sim.vencimento_devolucao)} (dias úteis)` : ''}</small></span>
          <span>{manual || sim?.devolucao_sugerida == null ? '—' : fmt(sim.devolucao_sugerida)}</span>
          <input type="number" min="0" step="0.01" value={devolucao} onChange={e => setDevolucao(e.target.value)} aria-label="Devolução" />
        </div>
        <div className={`${styles.acertoLin} ${styles.acertoTotal}`}><span>Total pago</span><span>{fmt(pago)}</span><span>{fmt(soma / 100)}</span></div>
      </div>

      {!bate && !vazio && (
        <div className={styles.avisoCritico}>
          <i className="ti ti-alert-triangle" />
          <div>
            <strong>{soma > Math.round(pago * 100) ? `A soma passa do valor pago em ${fmt((soma - Math.round(pago * 100)) / 100)}.` : `Faltam ${fmt((Math.round(pago * 100) - soma) / 100)} para fechar a conta.`}</strong>
            <span>Multa, retido e devolução precisam somar {fmt(pago)}.</span>
          </div>
        </div>
      )}
      {algumDif && (
        <div className={styles.avisoAlerta}>
          <i className="ti ti-alert-triangle" />
          <div><span>Valores diferentes do sugerido ficam registrados na auditoria com o sugerido ao lado.</span></div>
        </div>
      )}

      <div className={styles.formGroup}>
        <label>Observação <span style={{ color: '#DC2626', fontWeight: 400 }}>obrigatória</span></label>
        <textarea rows={3} value={obs} onChange={e => setObs(e.target.value)} placeholder="Ex.: cliente desistiu do evento em ligação." />
      </div>
      <div className={styles.avisoInfo}>
        <i className="ti ti-ban" />
        <div><span>O evento vai para <strong>Cancelado</strong> e a cliente recebe o aviso de cancelamento por WhatsApp.</span></div>
      </div>
      {erro && <p className={styles.error}><i className="ti ti-alert-circle" /> {erro}</p>}
      <div className={styles.stepNav}>
        <Btn variant="ghost" onClick={onClose} disabled={saving}>Voltar</Btn>
        <Btn onClick={encerrar} disabled={!podeEncerrar} style={{ background: '#DC2626' }}>
          {saving ? <Spinner size={14} /> : <i className="ti ti-ban" />} {num(devolucao) > 0 ? 'Encerrar e gerar devolução' : 'Encerrar adiamento'}
        </Btn>
      </div>
    </Modal>
  )
}

// ─── Modal: Rescindir contrato 2027.1 ─────────────────────────────────────────
// O acerto é sempre calculado pelo backend (rescisao/simular/).

function ModalRescindir({ evento, onClose, onFeito }) {
  const noPrazo = !!evento.desistencia_ate && hojeISO() <= evento.desistencia_ate
  const [desfecho, setDesfecho] = useState(noPrazo ? 'desistencia' : 'rescisao')
  const [campos, setCampos] = useState({ valor_producao: '', valor_entregue: '', valor_multa: '', valor_devolucao: '' })
  const [sim,    setSim]    = useState(null)
  const [obs,    setObs]    = useState('')
  const [saving, setSaving] = useState(false)
  const [erro,   setErro]   = useState('')
  const manual = desfecho === 'acordo_manual'
  const comValores = ['rescisao', 'forca_maior', 'acordo_manual'].includes(desfecho)
  const corpo = () => ({
    desfecho,
    ...Object.fromEntries(Object.entries(campos).filter(([, v]) => v !== '')),
  })

  useEffect(() => {
    let atual = true
    setErro('')
    eventosApi.simularRescisao(evento.id, corpo())
      .then(r => { if (atual) setSim(r.data) })
      .catch(e => { if (atual) { setSim(null); setErro(erroApi(e, 'Erro ao calcular o acerto.')) } })
    return () => { atual = false }
  }, [evento.id, desfecho, campos]) // eslint-disable-line react-hooks/exhaustive-deps

  async function salvar() {
    setSaving(true); setErro('')
    try {
      const res = await eventosApi.rescindir(evento.id, { ...corpo(), observacao: obs.trim() })
      onFeito(res.data)
    } catch (e) {
      setErro(erroApi(e, 'Erro ao rescindir o contrato.'))
    } finally {
      setSaving(false)
    }
  }

  const campo = (nome, rotulo) => (
    <div className={styles.formGroup}>
      <label>{rotulo}</label>
      <input type="number" min="0" step="0.01" value={campos[nome]}
        onChange={e => setCampos(c => ({ ...c, [nome]: e.target.value }))} />
    </div>
  )
  const linha = (rotulo, valor) => (
    <div><span>{rotulo}</span><strong>{valor == null ? '—' : fmt(valor)}</strong></div>
  )

  return (
    <Modal open title={`Rescindir contrato · ${evento.numero}`} onClose={onClose} width={680}>
      <div className={styles.formGroup}>
        <label>Desfecho</label>
        <select value={desfecho} onChange={e => setDesfecho(e.target.value)}>
          {noPrazo
            ? <option value="desistencia">Desistência (até {fmtData(evento.desistencia_ate)})</option>
            : <option value="rescisao">Rescisão pelo cliente</option>}
          <option value="rescisao_empresa">Rescisão pela empresa</option>
          <option value="forca_maior">Força maior</option>
          <option value="acordo_manual">Acordo manual (distrato)</option>
        </select>
      </div>

      {comValores && (
        <div className={styles.grid2Datas}>
          {campo('valor_producao', manual ? 'Valor retido' : 'Produzido e não entregue (R$)')}
          {!manual && campo('valor_entregue', 'Já entregue (R$)')}
          {manual && campo('valor_multa', 'Multa (R$)')}
          {manual && campo('valor_devolucao', 'Devolução (R$)')}
        </div>
      )}

      {sim && (
        <div className={styles.resumoMini}>
          {linha('Total pago', sim.valor_pago)}
          {linha(sim.multa_pct != null ? `Multa (${Number(sim.multa_pct)}% de ${fmt(sim.valor_contrato)})` : 'Multa', sim.multa)}
          {linha('Retido', sim.retido)}
          {Number(sim.indenizacao) > 0 && linha('Multa da empresa', sim.indenizacao)}
          {linha('Devolver', sim.devolucao)}
        </div>
      )}
      {sim && Number(sim.devolucao) > 0 && (
        <p className={styles.textoSec}>A devolução vai para Contas a Pagar, com vencimento em {fmtData(sim.vencimento_devolucao)}.</p>
      )}

      <div className={styles.formGroup}>
        <label>Observação *</label>
        <textarea rows={3} value={obs} onChange={e => setObs(e.target.value)} />
      </div>
      <div className={styles.avisoInfo}>
        <i className="ti ti-ban" />
        <div><span>O evento vai para <strong>Cancelado</strong> e o cliente recebe o aviso por WhatsApp. Não dá para desfazer.</span></div>
      </div>
      {erro && <p className={styles.error}><i className="ti ti-alert-circle" /> {erro}</p>}
      <div className={styles.stepNav}>
        <Btn variant="ghost" onClick={onClose} disabled={saving}>Voltar</Btn>
        <Btn onClick={salvar} disabled={saving || !sim || !obs.trim()} style={{ background: '#DC2626' }}>
          {saving ? <Spinner size={14} /> : <i className="ti ti-ban" />} Rescindir
        </Btn>
      </div>
    </Modal>
  )
}

// ─── InfoRow helper ───────────────────────────────────────────────────────────

function InfoRow({ icon, label, value }) {
  return (
    <div className={styles.infoRow}>
      <i className={`ti ${icon} ${styles.infoIcon}`} />
      <span className={styles.infoLabel}>{label}</span>
      <span className={styles.infoValue}>{value}</span>
    </div>
  )
}