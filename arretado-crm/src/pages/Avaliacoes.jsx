import { useState, useEffect, useCallback } from 'react'
import { avaliacoesApi } from '../api/services'
import { useAuth } from '../hooks/useAuth'
import { Btn, Modal, Spinner, Toast, Field, Input, Empty } from '../components/ui'
import styles from './Avaliacoes.module.css'

const SITUACAO_COR = {
  aguardando_ia: 'st_alerta', sugerida: 'st_alerta', revisar: 'st_alerta', falha: 'st_critico',
  respondida: 'st_ok', respondida_fora: 'st_neutro', sem_comentario: 'st_neutro', ignorada: 'st_neutro', expirada: 'st_critico',
}
const PODE_RESPONDER = ['aguardando_ia', 'sugerida', 'revisar', 'falha']
const SITUACOES = [
  ['', 'Todas'], ['aguardando_ia', 'Aguardando IA'], ['sugerida', 'Sugerida'], ['revisar', 'Revisar'], ['falha', 'Falha no envio'], ['respondida', 'Respondida'],
  ['respondida_fora', 'Respondida fora do CRM'], ['sem_comentario', 'Sem comentário'], ['ignorada', 'Ignorada'], ['expirada', 'Expirada'],
]

const estrelas = (n) => { const q = Math.round(Number(n)); return '★'.repeat(q) + '☆'.repeat(5 - q) }
const fmtData = (iso) => iso ? new Date(iso).toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'short' }) : '—'
const paraIso = (v) => v ? new Date(v).toISOString() : ''
const json = (o) => JSON.stringify(o, null, 2)
const msgErro = (e, padrao) => {
  const d = e.response?.data
  if (!d || typeof d === 'string') return padrao
  return d.detail || Object.values(d).flat().join(' ') || padrao
}

// ─── Modal: responder ──────────────────────────────────────────────────────

function ModalResponder({ av, homologacao, onClose, onEnviado, onToast }) {
  const [texto, setTexto] = useState('')
  const [val, setVal] = useState(null)
  const [enviando, setEnviando] = useState(false)
  const [erro, setErro] = useState(null)

  useEffect(() => {
    const t = setTimeout(() => {
      avaliacoesApi.validarTexto(texto).then((r) => setVal(r.data)).catch(() => setVal(null))
    }, 400)
    return () => clearTimeout(t)
  }, [texto])

  const publicar = async () => {
    setEnviando(true); setErro(null)
    try {
      await avaliacoesApi.responder(av.id, texto)
      onToast('Resposta publicada no iFood.')
      onEnviado()
    } catch (e) {
      const d = e.response?.data || {}
      setErro({ status: e.response?.status, detail: d.detail || 'Não foi possível enviar.', ifood: d.ifood_status ? { status: d.ifood_status, corpo: d.ifood_corpo } : null })
    } finally { setEnviando(false) }
  }

  const ruim = val && !val.ok
  const bloqueado = enviando || (!homologacao && (!val || !val.ok))
  return (
    <Modal open onClose={onClose} title={`Responder avaliação do pedido #${av.pedido_display_id}`} width={560}
      footer={<>
        <Btn variant="ghost" onClick={onClose}>Cancelar</Btn>
        <Btn icon="send" loading={enviando} disabled={bloqueado} onClick={publicar}>Publicar resposta</Btn>
      </>}>
      <div className={styles.cards}>
        <div>
          <span className={styles.estrelas}>{estrelas(av.nota)}</span>{' '}
          <span className={styles.meta}>{av.cliente_primeiro_nome} · status iFood: {av.status_ifood}</span>
          <div className={av.comentario ? styles.comentario : styles.semComentario}>{av.comentario || 'Sem comentário'}</div>
        </div>
        {homologacao && (
          <div className={styles.banner} style={{ margin: 0 }}>
            <i className="ti ti-flask" /> Modo homologação: a validação local não bloqueia o envio — o iFood decide e a recusa aparece abaixo.
          </div>
        )}
        <Field label="Sua resposta (publicada no iFood)">
          <textarea className={styles.ta} value={texto} onChange={(e) => setTexto(e.target.value)} placeholder="Escreva a resposta pública…" />
          <div className={`${styles.contador} ${ruim ? styles.contadorRuim : ''}`}>{val ? `${val.tamanho}/${val.limite}` : '…'} caracteres (10 a 300)</div>
          {ruim && val.erros.map((m) => <p key={m} className={styles.erroLista}>{m}</p>)}
        </Field>
        {erro && (
          <div className={`${styles.banner} ${styles.bannerErro}`} style={{ margin: 0, flexDirection: 'column' }}>
            <b>{erro.detail}{erro.status ? ` (HTTP ${erro.status})` : ''}</b>
            {erro.ifood && <pre className={styles.json}>iFood respondeu {erro.ifood.status}:{'\n'}{typeof erro.ifood.corpo === 'string' ? erro.ifood.corpo : json(erro.ifood.corpo)}</pre>}
          </div>
        )}
      </div>
    </Modal>
  )
}

// ─── Modal: detalhes ───────────────────────────────────────────────────────

function ModalDetalhe({ id, onClose }) {
  const [d, setD] = useState(null)
  useEffect(() => { avaliacoesApi.detalhe(id).then((r) => setD(r.data)).catch(() => setD(false)) }, [id])
  return (
    <Modal open onClose={onClose} title="Detalhes da avaliação" width={640}>
      {d === null && <Spinner />}
      {d === false && <Empty message="Não foi possível carregar." />}
      {d && (
        <div className={styles.cards}>
          <dl className={styles.kv}>
            <dt>Nota</dt><dd><span className={styles.estrelas}>{estrelas(d.nota)}</span> ({d.nota})</dd>
            <dt>Cliente</dt><dd>{d.cliente_primeiro_nome || '—'}</dd>
            <dt>Pedido</dt><dd>#{d.pedido_display_id}</dd>
            <dt>Criada em</dt><dd>{fmtData(d.criada_em_ifood)}</dd>
            <dt>Status iFood</dt><dd>{d.status_ifood} · {d.visibilidade}</dd>
            <dt>Situação no CRM</dt><dd>{d.situacao_display}</dd>
            <dt>Prazo p/ responder</dt><dd>{fmtData(d.prazo_resposta_em)}</dd>
            <dt>Comentário</dt><dd>{d.comentario || '—'}</dd>
            <dt>Resposta no iFood</dt><dd>{d.resposta_ifood || '—'}</dd>
          </dl>
          {d.questionario?.length > 0 && <>
            <h3 style={{ margin: 0, fontSize: 13 }}>Questionário</h3>
            <ul style={{ margin: 0, paddingLeft: 18, fontSize: 13 }}>
              {d.questionario.map((q) => <li key={q.id}>{q.title || q.type}: {q.answers?.map((a) => a.title).join(', ')}</li>)}
            </ul>
          </>}
          {d.respostas?.length > 0 && <>
            <h3 style={{ margin: 0, fontSize: 13 }}>Respostas enviadas pelo CRM</h3>
            {d.respostas.map((r) => (
              <div key={r.id} className={styles.respostaBox}>
                <div className={styles.meta}>{r.origem === 'ia' ? 'IA' : r.autor_nome || 'Equipe'} · {r.status} · {fmtData(r.criado_em)}</div>
                {r.texto}{r.erro && <div className={styles.erroLista}>{r.erro}</div>}
              </div>
            ))}
          </>}
          <details><summary style={{ cursor: 'pointer', fontSize: 12.5 }}>Payload bruto do iFood</summary><pre className={styles.json}>{json(d.payload)}</pre></details>
        </div>
      )}
    </Modal>
  )
}

// ─── Aba: fila de resposta ─────────────────────────────────────────────────

const prazoTexto = (iso) => {
  const h = Math.floor((new Date(iso) - Date.now()) / 3600000)
  if (h < 0) return 'prazo vencido'
  if (h < 1) return 'vence em menos de 1 h'
  return h < 24 ? `vence em ${h} h` : `vence em ${Math.floor(h / 24)} d ${h % 24} h`
}

function CardFila({ av, onMudou, onToast }) {
  const sug = av.sugestao
  const [texto, setTexto] = useState(sug?.texto || '')
  const [val, setVal] = useState(null)
  const [busy, setBusy] = useState('')
  const [confirmar, setConfirmar] = useState('') // 'publicar' | 'descartar'

  useEffect(() => { setTexto(sug?.texto || '') }, [sug?.texto])
  useEffect(() => {
    setVal(null); setConfirmar('')
    if (!texto.trim()) return undefined
    let atual = true
    const t = setTimeout(() => {
      avaliacoesApi.validarTexto(texto).then((r) => atual && setVal(r.data)).catch(() => {})
    }, 400)
    return () => { atual = false; clearTimeout(t) }
  }, [texto])

  const executar = async (nome, chamada, ok) => {
    setBusy(nome)
    try { await chamada(); onToast(ok); onMudou() }
    catch (e) {
      const d = e.response?.data
      onToast(`${msgErro(e, 'Não foi possível concluir.')}${d?.ifood_status ? ` (iFood ${d.ifood_status})` : ''}`, 'error')
      onMudou()
    } finally { setBusy(''); setConfirmar('') }
  }

  const respostasQuest = (av.questionario || []).filter((q) => q.type !== 'TEXT' && q.answers?.some((a) => a.title))
  const urgente = new Date(av.prazo_resposta_em) - Date.now() < 24 * 3600000

  return (
    <div className={styles.card}>
      <div className={styles.cardHead}>
        <span className={styles.estrelas}>{estrelas(av.nota)}</span>
        <span className={`${styles.badge} ${urgente ? styles.st_critico : styles.st_neutro}`}>{prazoTexto(av.prazo_resposta_em)}</span>
      </div>
      <div className={styles.meta}>
        <span>{av.cliente_primeiro_nome || 'Cliente'}</span>
        <span>Pedido #{av.pedido_display_id}</span>
        <span>{fmtData(av.criada_em_ifood)}</span>
      </div>
      <div className={styles.comentario}>{av.comentario}</div>
      {respostasQuest.length > 0 && (
        <details className={styles.meta}><summary>Questionário</summary>
          {respostasQuest.map((q) => <div key={q.id}>{q.title || 'Marcado'}: {q.answers.map((a) => a.title).filter(Boolean).join(', ')}</div>)}
        </details>
      )}
      {av.situacao === 'sugerida' && <span className={`${styles.badge} ${styles.st_ok} ${styles.etiqueta}`}>Sugerida pela IA</span>}
      {av.situacao === 'revisar' && <span className={`${styles.badge} ${styles.st_alerta} ${styles.etiqueta}`}>Revisar: {sug?.motivo_ia || 'a IA não conseguiu sugerir'}</span>}
      {av.situacao === 'falha' && <span className={`${styles.badge} ${styles.st_critico} ${styles.etiqueta}`}>O último envio falhou</span>}
      <textarea className={styles.ta} value={texto} onChange={(e) => setTexto(e.target.value)} placeholder="Escreva a resposta pública…" />
      <div className={`${styles.contador} ${val && !val.ok ? styles.contadorRuim : ''}`}>{val ? `${val.tamanho}/${val.limite}` : `${texto.length}/300`} caracteres</div>
      {val && !val.ok && val.erros.map((m) => <p key={m} className={styles.erroLista}>{m}</p>)}
      <div className={styles.acoes}>
        {confirmar === 'publicar' ? (<>
          <span className={styles.confirmacao}>Publicar no iFood? A resposta é pública.</span>
          <Btn variant="ghost" size="sm" onClick={() => setConfirmar('')}>Voltar</Btn>
          <Btn size="sm" icon="send" loading={busy === 'aprovar'} onClick={() => executar('aprovar', () => avaliacoesApi.aprovar(av.id, texto), 'Resposta publicada no iFood.')}>Sim, publicar</Btn>
        </>) : confirmar === 'descartar' ? (<>
          <span className={styles.confirmacao}>Deixar sem resposta? Não dá para desfazer.</span>
          <Btn variant="ghost" size="sm" onClick={() => setConfirmar('')}>Voltar</Btn>
          <Btn size="sm" loading={busy === 'descartar'} onClick={() => executar('descartar', () => avaliacoesApi.descartar(av.id, ''), 'Avaliação removida da fila.')}>Sim, não responder</Btn>
        </>) : (<>
          <Btn variant="ghost" size="sm" icon="x" disabled={!!busy} onClick={() => setConfirmar('descartar')}>Não responder</Btn>
          <Btn variant="ghost" size="sm" icon="sparkles" loading={busy === 'regerar'} onClick={() => executar('regerar', () => avaliacoesApi.regerar(av.id), 'Nova sugestão gerada.')}>{sug ? 'Gerar outra' : 'Sugerir com IA'}</Btn>
          <Btn size="sm" icon="send" disabled={!val?.ok || !!busy} onClick={() => setConfirmar('publicar')}>Aprovar e publicar</Btn>
        </>)}
      </div>
    </div>
  )
}

function AbaFila({ onToast, onMudou }) {
  const [lista, setLista] = useState(null)
  const load = useCallback(() => {
    const params = new URLSearchParams()
    ;['aguardando_ia', 'sugerida', 'revisar', 'falha'].forEach((s) => params.append('situacao', s))
    avaliacoesApi.list(params).then((r) => setLista(r.data)).catch(() => setLista([]))
  }, [])
  useEffect(() => { load() }, [load])
  const mudou = () => { load(); onMudou() }

  return (
    <div className={styles.body}>
      {lista === null ? <Spinner /> : lista.length === 0
        ? <Empty icon="star" message="Nenhuma avaliação esperando resposta." />
        : <div className={styles.cards}>{lista.map((a) => <CardFila key={a.id} av={a} onMudou={mudou} onToast={onToast} />)}</div>}
    </div>
  )
}

// ─── Aba: configuração ─────────────────────────────────────────────────────

const MODOS = [
  ['desligado', 'Desligado', 'A IA não roda sozinha. Dá para responder e pedir sugestão pela fila.'],
  ['sugestao', 'Sugestão', 'A IA prepara o texto e a equipe aprova antes de publicar.'],
  ['auto_positivas', 'Automático para notas altas', 'Publica sozinha a partir da nota mínima. O resto espera aprovação.'],
  ['automatico', 'Automático', 'Publica sozinha, exceto notas 1 e 2 e o que a IA mandar revisar.'],
]
const CAMPOS_CFG = ['sincronizacao_ativa', 'modo', 'nota_minima_auto', 'prazo_resposta_dias', 'alerta_horas_antes', 'instrucoes_tom', 'assinatura', 'ia_modelo']

function AbaConfiguracao({ cfg, onSalvo, onToast }) {
  const [f, setF] = useState(() => Object.fromEntries(CAMPOS_CFG.map((k) => [k, cfg[k]])))
  const [ciente, setCiente] = useState(false)
  const [salvando, setSalvando] = useState(false)
  const set = (k) => (e) => setF((s) => ({ ...s, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value }))
  const automatico = ['auto_positivas', 'automatico'].includes(f.modo)
  const precisaConfirmar = automatico && f.modo !== cfg.modo

  const salvar = async () => {
    setSalvando(true)
    try { await avaliacoesApi.configuracao.update(f); onToast('Configuração salva.'); onSalvo() }
    catch (e) { onToast(msgErro(e, 'Não foi possível salvar.'), 'error') }
    finally { setSalvando(false) }
  }

  return (
    <div className={styles.body}>
      <div className={styles.secao}>
        <h3>Funcionamento</h3>
        <label className={styles.opcao}><input type="checkbox" checked={f.sincronizacao_ativa} onChange={set('sincronizacao_ativa')} /> <span>Buscar avaliações do iFood automaticamente</span></label>
        {MODOS.map(([v, nome, desc]) => (
          <label key={v} className={styles.opcao}>
            <input type="radio" name="modo" value={v} checked={f.modo === v} onChange={(e) => { set('modo')(e); setCiente(false) }} />
            <span><b>{nome}</b><br /><span className={styles.meta}>{desc}</span></span>
          </label>
        ))}
        {automatico && (
          <div className={styles.banner} style={{ margin: 0 }}>
            <i className="ti ti-alert-triangle" />
            <div>Respostas serão publicadas no iFood <b>sem revisão</b>.
              {precisaConfirmar && <label className={styles.opcao}><input type="checkbox" checked={ciente} onChange={(e) => setCiente(e.target.checked)} /> <span>Entendi e quero ligar</span></label>}
            </div>
          </div>
        )}
      </div>
      <div className={styles.secao}>
        <h3>Respostas</h3>
        <Field label="Tom de voz"><textarea className={styles.ta} value={f.instrucoes_tom} onChange={set('instrucoes_tom')} placeholder="Como a loja fala com o cliente" /></Field>
        <Field label="Assinatura (opcional, aceita {loja})"><Input value={f.assinatura} maxLength={60} onChange={set('assinatura')} /></Field>
        <p className={styles.meta}>O que a IA pode afirmar sobre a loja vem do contexto da loja, na tela de Atendimento.</p>
        <div className={styles.filtros}>
          <label className={styles.filtro}>Nota mínima (automático para notas altas)<input className={styles.sel} type="number" min="3" max="5" step="0.5" value={f.nota_minima_auto} onChange={set('nota_minima_auto')} /></label>
          <label className={styles.filtro}>Prazo para responder (dias)<input className={styles.sel} type="number" min="1" max="6" value={f.prazo_resposta_dias} onChange={set('prazo_resposta_dias')} /></label>
          <label className={styles.filtro}>Alertar equipe (horas antes)<input className={styles.sel} type="number" min="1" value={f.alerta_horas_antes} onChange={set('alerta_horas_antes')} /></label>
          <label className={styles.filtro}>Modelo de IA<input className={styles.sel} value={f.ia_modelo} onChange={set('ia_modelo')} /></label>
        </div>
      </div>
      <div className={styles.acoes}>
        <Btn icon="device-floppy" loading={salvando} disabled={precisaConfirmar && !ciente} onClick={salvar}>Salvar</Btn>
      </div>
    </div>
  )
}

// ─── Aba: histórico ────────────────────────────────────────────────────────

function AbaAvaliacoes({ homologacao, onToast }) {
  const [lista, setLista] = useState(null)
  const [situacao, setSituacao] = useState('')
  const [de, setDe] = useState('')
  const [ate, setAte] = useState('')
  const [resp, setResp] = useState(null)
  const [det, setDet] = useState(null)

  const load = useCallback(() => {
    const params = {}
    if (situacao) params.situacao = situacao
    if (de) params.data_inicio = de
    if (ate) params.data_fim = ate
    avaliacoesApi.list(params).then((r) => setLista(r.data)).catch(() => setLista([]))
  }, [situacao, de, ate])
  useEffect(() => { load() }, [load])

  return (
    <div className={styles.body}>
      <div className={styles.filtros}>
        <label className={styles.filtro}>Situação
          <select className={styles.sel} value={situacao} onChange={(e) => setSituacao(e.target.value)}>
            {SITUACOES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </select>
        </label>
        <label className={styles.filtro}>De<input className={styles.sel} type="date" value={de} onChange={(e) => setDe(e.target.value)} /></label>
        <label className={styles.filtro}>Até<input className={styles.sel} type="date" value={ate} onChange={(e) => setAte(e.target.value)} /></label>
      </div>
      {lista === null ? <Spinner /> : lista.length === 0 ? <Empty icon="star" message="Nenhuma avaliação neste filtro. Use “Sincronizar agora”." /> : (
        <div className={styles.cards}>
          {lista.map((a) => (
            <div key={a.id} className={styles.card}>
              <div className={styles.cardHead}>
                <span className={styles.estrelas}>{estrelas(a.nota)}</span>
                <span className={`${styles.badge} ${styles[SITUACAO_COR[a.situacao] || 'st_neutro']}`}>{a.situacao_display}</span>
              </div>
              <div className={styles.meta}>
                <span>{a.cliente_primeiro_nome || 'Cliente'}</span><span>Pedido #{a.pedido_display_id}</span>
                <span>{fmtData(a.criada_em_ifood)}</span><span>Status iFood: {a.status_ifood}</span>
              </div>
              <div className={a.comentario ? styles.comentario : styles.semComentario}>{a.comentario || 'Sem comentário'}</div>
              {a.resposta_ifood && <div className={styles.respostaBox}><b>Resposta:</b> {a.resposta_ifood}</div>}
              <div className={styles.acoes}>
                <Btn variant="ghost" size="sm" icon="eye" onClick={() => setDet(a.id)}>Detalhes</Btn>
                {(homologacao || PODE_RESPONDER.includes(a.situacao)) && (
                  <Btn size="sm" icon="message-reply" onClick={() => setResp(a)}>Responder</Btn>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
      {resp && <ModalResponder av={resp} homologacao={homologacao} onClose={() => setResp(null)} onToast={onToast}
        onEnviado={() => { setResp(null); load() }} />}
      {det && <ModalDetalhe id={det} onClose={() => setDet(null)} />}
    </div>
  )
}

// ─── Aba: ao vivo (só homologação) ─────────────────────────────────────────

function Envelope({ env }) {
  if (!env) return null
  const ok = env.status_http >= 200 && env.status_http < 300
  const reviews = Array.isArray(env.resposta?.reviews) ? env.resposta.reviews : null
  return (
    <div className={styles.cards}>
      <div className={styles.req}>{env.requisicao.metodo} {env.requisicao.url}{Object.keys(env.requisicao.params).length ? `?${new URLSearchParams(env.requisicao.params)}` : ''}</div>
      <div>HTTP <span className={ok ? styles.httpOk : styles.httpErro}>{env.status_http}</span></div>
      {reviews && (
        <div className={styles.respostaBox}>
          {reviews.map((r) => (
            <div key={r.id}>{estrelas(r.score)} · {r.status} · pedido #{r.order?.shortId} · {fmtData(r.createdAt)} · {r.comment || <i>sem comentário</i>}</div>
          ))}
          {reviews.length === 0 && 'Nenhuma avaliação.'}
        </div>
      )}
      <pre className={styles.json}>{json(env.resposta)}</pre>
    </div>
  )
}

function AbaAoVivo() {
  const [p, setP] = useState({ page: '1', pageSize: '10', dateFrom: '', dateTo: '' })
  const [lista, setLista] = useState(null)
  const [rid, setRid] = useState('')
  const [det, setDet] = useState(null)
  const [busy, setBusy] = useState(false)
  const set = (k) => (e) => setP((s) => ({ ...s, [k]: e.target.value }))

  const listar = async () => {
    setBusy(true)
    const params = { page: p.page, pageSize: p.pageSize, addCount: 'true', sort: 'DESC', sortBy: 'CREATED_AT' }
    if (p.dateFrom) params.dateFrom = paraIso(p.dateFrom)
    if (p.dateTo) params.dateTo = paraIso(p.dateTo)
    try { setLista((await avaliacoesApi.aoVivo.listar(params)).data) } catch (e) { setLista(null) } finally { setBusy(false) }
  }
  const detalhar = async () => {
    setBusy(true)
    try { setDet((await avaliacoesApi.aoVivo.detalhe(rid.trim())).data) } catch (e) { setDet(null) } finally { setBusy(false) }
  }

  return (
    <div className={styles.body}>
      <div className={styles.secao}>
        <h3>1. Listar avaliações (GET /reviews)</h3>
        <div className={styles.filtros}>
          <label className={styles.filtro}>Página<input className={styles.sel} style={{ width: 70 }} value={p.page} onChange={set('page')} /></label>
          <label className={styles.filtro}>Itens por página<input className={styles.sel} style={{ width: 90 }} value={p.pageSize} onChange={set('pageSize')} /></label>
          <label className={styles.filtro}>dateFrom<input className={styles.sel} type="datetime-local" value={p.dateFrom} onChange={set('dateFrom')} /></label>
          <label className={styles.filtro}>dateTo<input className={styles.sel} type="datetime-local" value={p.dateTo} onChange={set('dateTo')} /></label>
          <Btn icon="list" loading={busy} onClick={listar}>Listar</Btn>
        </div>
        <Envelope env={lista} />
      </div>
      <div className={styles.secao}>
        <h3>2. Obter detalhes (GET /reviews/{'{reviewId}'})</h3>
        <div className={styles.filtros}>
          <label className={styles.filtro} style={{ flex: 1, minWidth: 280 }}>reviewId
            <input className={styles.sel} value={rid} onChange={(e) => setRid(e.target.value)} placeholder="Cole um id (ou um inexistente)" /></label>
          <Btn icon="search" loading={busy} disabled={!rid.trim()} onClick={detalhar}>Obter detalhes</Btn>
        </div>
        <Envelope env={det} />
      </div>
    </div>
  )
}

// ─── Página ────────────────────────────────────────────────────────────────

export default function Avaliacoes() {
  const { empresaAtiva } = useAuth()
  const [aba, setAba] = useState('fila')
  const [cfg, setCfg] = useState(null)
  const [toast, setToast] = useState(null)
  const [sync, setSync] = useState(false)
  const [versao, setVersao] = useState(0)
  const [resumo, setResumo] = useState(null)
  const showToast = (msg, tipo = 'success') => setToast({ msg, tipo })

  const loadCfg = useCallback(() => {
    avaliacoesApi.configuracao.get().then((r) => setCfg(r.data)).catch(() => {})
  }, [])
  const loadResumo = useCallback(() => {
    avaliacoesApi.resumo().then((r) => setResumo(r.data)).catch(() => setResumo(null))
  }, [])
  useEffect(() => { setCfg(null); setResumo(null); loadCfg(); loadResumo() }, [empresaAtiva?.id, loadCfg, loadResumo])

  const sincronizar = async () => {
    setSync(true)
    try { await avaliacoesApi.sincronizar(); showToast('Sincronização concluída.'); loadCfg(); loadResumo(); setVersao((v) => v + 1) }
    catch (e) { showToast(msgErro(e, 'Falha ao sincronizar.'), 'error'); loadCfg() }
    finally { setSync(false) }
  }

  const homologacao = !!cfg?.modo_homologacao
  const abas = [
    ['fila', 'Fila', 'inbox'], ['historico', 'Histórico', 'history'], ['config', 'Configuração', 'settings'],
    ...(homologacao ? [['aovivo', 'Ao vivo (iFood)', 'plug-connected']] : []),
  ]
  const cards = resumo && [
    ['Na fila', resumo.na_fila], ['Vencendo em 24 h', resumo.vencendo_24h],
    ['Respondidas em 7 dias', resumo.respondidas_7d], ['Nota média em 30 dias', resumo.nota_media_30d ?? '—'],
  ]

  return (
    <div className={styles.page}>
      <div className={styles.header}>
        <div>
          <h1 className={`serif ${styles.title}`}><i className="ti ti-star" /> Avaliações iFood</h1>
          <p className={styles.subtitle}>Avaliações dos clientes e respostas públicas, pela API oficial do iFood.</p>
        </div>
        <div className={styles.headerAcoes}>
          {cfg && <span className={styles.pill}><i className="ti ti-refresh" />
            {cfg.ultima_sincronizacao_em ? `Sincronizado em ${fmtData(cfg.ultima_sincronizacao_em)}` : 'Nunca sincronizado'}</span>}
          <Btn icon="refresh" loading={sync} onClick={sincronizar}>Sincronizar agora</Btn>
        </div>
      </div>
      {homologacao && (
        <div className={styles.banner}><i className="ti ti-flask" />
          <span><b>Instância de homologação iFood</b> — banco isolado, loja de teste. Nada aqui afeta a operação real.</span></div>
      )}
      {cfg?.ultimo_erro_sincronizacao && (
        <div className={`${styles.banner} ${styles.bannerErro}`}><i className="ti ti-alert-triangle" />{cfg.ultimo_erro_sincronizacao}</div>
      )}
      {cards && (
        <div className={styles.resumo}>
          {cards.map(([l, v]) => <div key={l} className={styles.resumoCard}><span>{l}</span><b>{v}</b></div>)}
        </div>
      )}
      <div className={styles.tabBar}>
        {abas.map(([k, l, ic]) => (
          <button key={k} className={`${styles.tab} ${aba === k ? styles.tabActive : ''}`} onClick={() => setAba(k)}>
            <i className={`ti ti-${ic}`} /> {l}
          </button>
        ))}
      </div>
      <div key={`${empresaAtiva?.id}-${aba}-${versao}`} style={{ flex: 1, overflow: 'hidden', display: 'flex', flexDirection: 'column' }}>
        {aba === 'fila' && cfg && <AbaFila onToast={showToast} onMudou={loadResumo} />}
        {aba === 'historico' && cfg && <AbaAvaliacoes homologacao={homologacao} onToast={showToast} />}
        {aba === 'config' && cfg && <AbaConfiguracao cfg={cfg} onSalvo={loadCfg} onToast={showToast} />}
        {aba === 'aovivo' && <AbaAoVivo />}
      </div>
      {toast && <Toast message={toast.msg} type={toast.tipo} onClose={() => setToast(null)} />}
    </div>
  )
}
