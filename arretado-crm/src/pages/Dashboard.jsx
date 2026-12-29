import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { avaliacoesApi, clientesApi, dashboardApi } from '../api/services'
import { useAuth } from '../hooks/useAuth'
import Topbar from '../components/layout/Topbar'
import { Btn, Avatar, StatusBadge, IntBadge, Spinner, Modal } from '../components/ui'
import styles from './Dashboard.module.css'

const brl = (v) =>
  (v ?? 0).toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' })

const dataCurta = (iso) =>
  new Date(`${iso}T00:00:00`).toLocaleDateString('pt-BR', { day: '2-digit', month: '2-digit' })

const CANAL_COR = {
  ifood:   '#D85A30',
  pdv:     '#1D9E75',
  eventos: '#7F77DD',
}

const fmtNota = (n) => (n == null ? '—' : n.toFixed(2).replace('.', ','))

// Gráfico de linha em SVG: média móvel de 30 dias (linha) + média do dia (pontos).
function GraficoPontuacao({ serie }) {
  const W = 760, H = 280, ml = 40, mr = 16, mt = 16, mb = 32
  const vals = serie.flatMap((s) => [s.media_dia, s.media_movel]).filter((v) => v != null)
  if (!vals.length) return <p className={styles.pontSemDados}>Sem avaliações no período.</p>
  const min = Math.max(1, Math.floor(Math.min(...vals) * 2) / 2 - 0.5)
  const max = 5
  const x = (i) => ml + (serie.length === 1 ? 0 : (i * (W - ml - mr)) / (serie.length - 1))
  const y = (v) => mt + ((max - v) / (max - min)) * (H - mt - mb)
  const linha = serie.map((s, i) => (s.media_movel == null ? null : `${x(i)},${y(s.media_movel)}`)).filter(Boolean).join(' ')
  const ticks = []
  for (let v = max; v >= min; v -= 0.5) ticks.push(v)
  const passo = Math.ceil(serie.length / 8)
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className={styles.pontSvg} role="img" aria-label="Pontuação diária da loja no iFood">
      {ticks.map((v) => (
        <g key={v}>
          <line x1={ml} x2={W - mr} y1={y(v)} y2={y(v)} stroke="var(--border)" strokeWidth="1" />
          <text x={ml - 6} y={y(v) + 4} textAnchor="end" fontSize="11" fill="var(--texto-muted)">{v.toFixed(1).replace('.', ',')}</text>
        </g>
      ))}
      <polyline points={linha} fill="none" stroke={CANAL_COR.ifood} strokeWidth="2.5" strokeLinejoin="round" />
      {serie.map((s, i) => (
        <g key={s.data}>
          {s.media_dia != null && (
            <circle cx={x(i)} cy={y(s.media_dia)} r="3.5" fill="var(--surface)" stroke={CANAL_COR.ifood} strokeWidth="1.5">
              <title>{`${dataCurta(s.data)} — média do dia ${fmtNota(s.media_dia)} (${s.quantidade} aval.) · pontuação ${fmtNota(s.media_movel)}`}</title>
            </circle>
          )}
          {i % passo === 0 && (
            <text x={x(i)} y={H - 10} textAnchor="middle" fontSize="11" fill="var(--texto-muted)">{dataCurta(s.data)}</text>
          )}
        </g>
      ))}
    </svg>
  )
}

function Sparkline({ serie }) {
  const pts = serie.map((s) => s.media_movel).filter((v) => v != null)
  if (pts.length < 2) return null
  const W = 140, H = 40
  const min = Math.min(...pts), max = Math.max(...pts)
  const span = max - min || 1
  const d = pts.map((v, i) => `${(i * W) / (pts.length - 1)},${H - 4 - ((v - min) / span) * (H - 8)}`).join(' ')
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className={styles.kpiSpark} aria-hidden="true">
      <polyline points={d} fill="none" stroke="currentColor" strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" />
    </svg>
  )
}

export default function Dashboard() {
  const navigate = useNavigate()
  const { empresaAtiva, empresas } = useAuth()
  const multiEmpresa = (empresas?.length || 0) > 1
  const [todas, setTodas] = useState(false)
  const [resumo, setResumo] = useState(null)
  const [recentes, setRecentes] = useState([])
  const [loading, setLoading] = useState(true)
  const [pontuacao, setPontuacao] = useState(null)
  const [pontOpen, setPontOpen] = useState(false)

  const empresaParam = todas ? 'todas' : empresaAtiva?.id

  useEffect(() => {
    setLoading(true)
    Promise.all([
      dashboardApi.resumo({ empresa: empresaParam }),
      clientesApi.list({ ordering: '-criado_em', page: 1 }),
    ])
      .then(([r, c]) => {
        setResumo(r.data)
        setRecentes(c.data.results ?? c.data)
      })
      .catch(() => {
        setResumo(null)
        setRecentes([])
      })
      .finally(() => setLoading(false))
  }, [empresaParam])

  useEffect(() => {
    if (todas) { setPontuacao(null); return }
    avaliacoesApi.pontuacao({ empresa: empresaParam, dias: 30 })
      .then((r) => setPontuacao(r.data))
      .catch(() => setPontuacao(null))
  }, [empresaParam, todas])

  if (loading) {
    return (
      <div className={styles.page}>
        <Topbar
          title="Dashboard"
          actions={<Btn icon="plus" onClick={() => navigate('/clientes?novo=1')}>Novo Cliente</Btn>}
        />
        <div className={styles.content}><div className={styles.center}><Spinner size={28} /></div></div>
      </div>
    )
  }

  // Fase 5 do multi-empresa: resumo.empresa vem null quando ?empresa=todas (consolidado);
  // matrizView cobre matriz e consolidado — só uma empresa não-matriz (ex: MANGAIO) zera
  // PDV/Eventos/Estoque e ganha o card de repasse iFood (ver dashboard/views.py).
  const matrizView = !resumo?.empresa || resumo.empresa.padrao

  const canais = resumo?.canais ?? { ifood: null, pdv: null, eventos: null, anotaai: null }
  const grafico = resumo?.grafico_7dias ?? []
  const maxTotalDia = Math.max(1, ...grafico.map((d) => d.ifood + d.pdv + d.eventos))
  const aReceber = resumo?.a_receber ?? { total: 0, eventos: [] }
  const repasseIfood = resumo?.repasse_ifood_a_receber ?? 0
  const fila = resumo?.fila_operacional ?? { pendente: 0, em_preparo: 0, pronto: 0 }
  const proximosEventos = resumo?.proximos_eventos ?? []
  const alertas = resumo?.alertas ?? []
  const ticketMedio = resumo?.ticket_medio ?? { ifood: 0, pdv: 0, eventos: 0 }
  const maxTicket = Math.max(1, ticketMedio.ifood, ticketMedio.pdv, ticketMedio.eventos)
  const comparativo = resumo?.comparativo_ontem_pct

  return (
    <div className={styles.page}>
      <Topbar
        title="Dashboard"
        actions={
          <>
            {multiEmpresa && (
              <>
                {resumo?.empresa && <span className={styles.empresaBadge}>{resumo.empresa.nome}</span>}
                <button className={`${styles.chip} ${todas ? styles.chipActive : ''}`} onClick={() => setTodas((v) => !v)}>
                  Todas as empresas
                </button>
              </>
            )}
            <Btn icon="plus" onClick={() => navigate('/clientes?novo=1')}>Novo Cliente</Btn>
          </>
        }
      />

      <Modal open={pontOpen} onClose={() => setPontOpen(false)} title="Pontuação da loja no iFood" width={820}>
        {pontuacao && (
          <>
            <p className={styles.pontResumo}>
              <strong>{fmtNota(pontuacao.atual)}</strong> de 5 · média dos últimos {pontuacao.janela_dias} dias ({pontuacao.total_30d} avaliações)
            </p>
            <GraficoPontuacao serie={pontuacao.serie} />
            <p className={styles.pontNota}>
              Linha: pontuação (média móvel de {pontuacao.janela_dias} dias). Pontos: média das avaliações de cada dia.
              Calculado a partir das avaliações sincronizadas no CRM — pode diferir do número exibido pelo iFood.
            </p>
          </>
        )}
      </Modal>

      <div className={styles.content}>
        {/* KPI DESTACADO — pontuação da loja no iFood */}
        {pontuacao?.atual != null && (
          <button className={styles.kpiPontuacao} onClick={() => setPontOpen(true)}
            title="Clique para ver a evolução diária">
            <i className="ti ti-star-filled" aria-hidden="true" />
            <div className={styles.kpiTexto}>
              <div className={styles.kpiLabel}>Pontuação da loja no iFood</div>
              <div className={styles.kpiValor}>{fmtNota(pontuacao.atual)}<span> / 5</span></div>
              <div className={styles.kpiSub}>média dos últimos {pontuacao.janela_dias} dias · {pontuacao.total_30d} avaliações</div>
            </div>
            <Sparkline serie={pontuacao.serie} />
            <span className={styles.kpiVer}>Ver evolução <i className="ti ti-chevron-right" aria-hidden="true" /></span>
          </button>
        )}

        {/* LINHA 1 — CARDS DE CANAL */}
        <div className={styles.canaisGrid}>
          <div className={`${styles.canalCard} ${styles.canalIfood}`}>
            <i className="ti ti-shopping-bag" aria-hidden="true" />
            <div className={styles.canalLabel}>iFood</div>
            <div className={styles.canalValue}>{brl(canais.ifood?.total_hoje)}</div>
            <div className={styles.canalSub}>{canais.ifood?.pedidos_hoje ?? 0} pedidos hoje</div>
          </div>

          {matrizView ? (
            <>
              <div className={`${styles.canalCard} ${styles.canalPdv}`}>
                <i className="ti ti-building-store" aria-hidden="true" />
                <div className={styles.canalLabel}>PDV Próprio</div>
                <div className={styles.canalValue}>{brl(canais.pdv?.total_hoje)}</div>
                <div className={styles.canalSub}>{canais.pdv?.pedidos_hoje ?? 0} pedidos hoje</div>
              </div>

              <div className={`${styles.canalCard} ${styles.canalEventos}`}>
                <i className="ti ti-calendar-event" aria-hidden="true" />
                <div className={styles.canalLabel}>Eventos</div>
                <div className={styles.canalValue}>{brl(canais.eventos?.recebido_hoje)}</div>
                <div className={styles.canalSub}>
                  {canais.eventos?.criados_hoje ?? 0} criados · {canais.eventos?.entregues_hoje ?? 0} entregues hoje
                </div>
              </div>

              <div className={`${styles.canalCard} ${styles.canalEmBreve}`}>
                <i className="ti ti-device-mobile" aria-hidden="true" />
                <div className={styles.canalLabel}>Anota AI</div>
                <div className={styles.canalValue}>—</div>
                <div className={styles.canalSub}>Em breve</div>
              </div>
            </>
          ) : (
            <div className={`${styles.canalCard} ${styles.canalEventos}`}>
              <i className="ti ti-wallet" aria-hidden="true" />
              <div className={styles.canalLabel}>Repasse iFood a receber</div>
              <div className={styles.canalValue}>{brl(repasseIfood)}</div>
              <div className={styles.canalSub}>Pendente ou parcial</div>
            </div>
          )}
        </div>

        {/* ALERTAS (pagamento pendente / entrega próxima) */}
        {alertas.length > 0 && (
          <div className={styles.panel} style={{ marginBottom: 20 }}>
            <div className={styles.sectionLabel}>
              <i className="ti ti-bell-ringing" /> Alertas ({alertas.length})
            </div>
            {alertas.map((a) => (
              <div
                key={`${a.tipo}-${a.evento_id}`}
                className={styles.tableRow}
                style={{ gridTemplateColumns: '24px 1fr 110px 140px' }}
                onClick={() => navigate('/eventos')}
              >
                <i className={`ti ${a.tipo === 'pagamento_pendente' ? 'ti-currency-dollar' : 'ti-map-pin'}`} />
                <div>
                  <div className={styles.clientName}>{a.cliente}</div>
                  <div className={styles.clientSub}>
                    {a.numero} · {a.tipo === 'pagamento_pendente'
                      ? `Saldo: ${brl(a.saldo_restante)}`
                      : `${a.local || 'Local não informado'}${a.bairro ? ` — ${a.bairro}` : ''}`}
                  </div>
                </div>
                <div className={styles.clientSub}>{dataCurta(a.data_evento)}</div>
                <div className={styles.clientSub}>
                  {a.dias_restantes === 0 ? 'É hoje' : `Faltam ${a.dias_restantes} dia(s)`}
                </div>
              </div>
            ))}
          </div>
        )}

        {/* LINHA 2 */}
        <div className={styles.row2}>
          <div className={styles.panel}>
            <div className={styles.totalHeader}>
              <div>
                <div className={styles.sectionLabel}>Total recebido hoje</div>
                <div className={styles.totalValue}>{brl(resumo?.total_recebido_hoje)}</div>
              </div>
              {comparativo !== null && comparativo !== undefined && (
                <div className={`${styles.trend} ${comparativo >= 0 ? styles.trendUp : styles.trendDown}`}>
                  <i className={`ti ti-trending-${comparativo >= 0 ? 'up' : 'down'}`} />
                  {Math.abs(comparativo).toFixed(1)}% vs ontem
                </div>
              )}
            </div>

            <div className={styles.stackedChart}>
              {grafico.map((d) => {
                const total = d.ifood + d.pdv + d.eventos
                const scale = 110 / maxTotalDia
                return (
                  <div key={d.data} className={styles.stackedCol} title={`${dataCurta(d.data)} — ${brl(total)}`}>
                    <div className={styles.stackedBar}>
                      <div style={{ height: d.ifood * scale, background: CANAL_COR.ifood }} />
                      <div style={{ height: d.pdv * scale, background: CANAL_COR.pdv }} />
                      <div style={{ height: d.eventos * scale, background: CANAL_COR.eventos }} />
                    </div>
                    <span className={styles.stackedLabel}>{dataCurta(d.data)}</span>
                  </div>
                )
              })}
            </div>
            <div className={styles.legend}>
              <span><i style={{ background: CANAL_COR.ifood }} />iFood</span>
              <span><i style={{ background: CANAL_COR.pdv }} />PDV</span>
              <span><i style={{ background: CANAL_COR.eventos }} />Eventos</span>
            </div>
          </div>

          <div className={styles.stackedPanels}>
            {matrizView ? (
              <div className={styles.panel}>
                <div className={styles.sectionLabel}>A receber (eventos)</div>
                <div className={styles.aReceberTotal}>{brl(aReceber.total)}</div>
                {aReceber.eventos.length === 0 && <div className={styles.emptySmall}>Nenhum saldo pendente.</div>}
                {aReceber.eventos.map((e) => (
                  <div key={e.id} className={styles.aReceberRow} onClick={() => navigate('/eventos')}>
                    <div>
                      <div className={styles.aReceberCliente}>{e.cliente}</div>
                      <div className={styles.clientSub}>{e.numero} · {dataCurta(e.data_evento)}</div>
                    </div>
                    <div className={styles.aReceberValor}>{brl(e.saldo_restante)}</div>
                  </div>
                ))}
              </div>
            ) : (
              <div className={styles.panel}>
                <div className={styles.sectionLabel}>Repasse iFood a receber</div>
                <div className={styles.aReceberTotal}>{brl(repasseIfood)}</div>
                <div className={styles.emptySmall}>Soma das contas a receber do iFood pendentes/parciais.</div>
              </div>
            )}

            <div className={styles.panel}>
              <div className={styles.sectionLabel}>Fila operacional</div>
              <div className={styles.filaGrid}>
                <div className={`${styles.filaBadge} ${styles.filaWarning}`}>
                  <span className={styles.filaValue}>{fila.pendente}</span>
                  <span className={styles.filaLabel}>Pendentes</span>
                </div>
                <div className={`${styles.filaBadge} ${styles.filaWarning}`}>
                  <span className={styles.filaValue}>{fila.em_preparo}</span>
                  <span className={styles.filaLabel}>Em preparo</span>
                </div>
                <div className={`${styles.filaBadge} ${styles.filaSuccess}`}>
                  <span className={styles.filaValue}>{fila.pronto}</span>
                  <span className={styles.filaLabel}>Prontos</span>
                </div>
              </div>
            </div>
          </div>
        </div>

        {/* LINHA 3 */}
        <div className={styles.row3}>
          {matrizView && (
            <div>
              <div className={styles.sectionHeader}>
                <h3 className="serif">Próximos Eventos</h3>
                <Btn variant="ghost" size="sm" icon="arrow-right" onClick={() => navigate('/eventos')}>Ver todos</Btn>
              </div>
              <div className={styles.panel}>
                {proximosEventos.length === 0 && (
                  <div className={styles.emptyMsg}>
                    <i className="ti ti-calendar-event" />
                    <p>Nenhum evento confirmado nos próximos dias.</p>
                  </div>
                )}
                {proximosEventos.map((e) => (
                  <div key={e.id} className={styles.tableRow} style={{ gridTemplateColumns: '1fr 90px 90px' }} onClick={() => navigate('/eventos')}>
                    <div>
                      <div className={styles.clientName}>{e.cliente}</div>
                      <div className={styles.clientSub}>{e.numero} · {e.titulo}</div>
                    </div>
                    <div className={styles.clientSub}>
                      {dataCurta(e.data_evento)}{e.hora_evento ? ` ${e.hora_evento}` : ''}
                    </div>
                    <div className={styles.aReceberValor}>{brl(e.valor_total)}</div>
                  </div>
                ))}
              </div>
            </div>
          )}

          <div>
            <div className={styles.sectionHeader}>
              <h3 className="serif">Ticket Médio por Canal</h3>
            </div>
            <div className={styles.panel} style={{ padding: '14px 18px' }}>
              {[
                { label: 'iFood', value: ticketMedio.ifood, color: CANAL_COR.ifood },
                ...(matrizView ? [
                  { label: 'PDV', value: ticketMedio.pdv, color: CANAL_COR.pdv },
                  { label: 'Eventos', value: ticketMedio.eventos, color: CANAL_COR.eventos },
                ] : []),
              ].map(({ label, value, color }) => (
                <div key={label} className={styles.statusRow} style={{ padding: '10px 0' }}>
                  <div className={styles.statusDot} style={{ background: color }} />
                  <span className={styles.statusLabel}>{label}</span>
                  <div className={styles.statusBar}>
                    <div style={{ width: `${(value / maxTicket) * 100}%`, background: color, height: '100%', borderRadius: 2, opacity: 0.7 }} />
                  </div>
                  <span className={styles.statusValue} style={{ width: 'auto' }}>{brl(value)}</span>
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* CLIENTES RECENTES */}
        <div className={styles.sectionHeader}>
          <h3 className="serif">Clientes Recentes</h3>
          <Btn variant="ghost" size="sm" icon="arrow-right" onClick={() => navigate('/clientes')}>Ver todos</Btn>
        </div>
        <div className={styles.panel}>
          <div className={styles.tableHead}>
            <span />
            <span>Cliente</span>
            <span>Cidade</span>
            <span>Integrações</span>
            <span>Status</span>
          </div>
          {recentes.length === 0 && (
            <div className={styles.emptyMsg}>
              <i className="ti ti-users" />
              <p>Nenhum cliente cadastrado ainda.</p>
            </div>
          )}
          {recentes.slice(0, 6).map((c) => (
            <div key={c.id} className={styles.tableRow} onClick={() => navigate(`/clientes/${c.id}`)}>
              <Avatar name={c.nome} size="sm" />
              <div>
                <div className={styles.clientName}>{c.nome}</div>
                <div className={styles.clientSub}>{c.telefone_principal}</div>
              </div>
              <div className={styles.clientSub}>
                {c.endereco_principal ? `${c.endereco_principal.cidade}/${c.endereco_principal.estado}` : '—'}
              </div>
              <div className={styles.intBadges}>
                {c.tem_integracao_ifood && <IntBadge type="ifood" />}
                {c.tem_integracao_anotaai && <IntBadge type="anotaai" />}
                {!c.tem_integracao_ifood && !c.tem_integracao_anotaai && <span className={styles.clientSub}>—</span>}
              </div>
              <StatusBadge status={c.status} />
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
