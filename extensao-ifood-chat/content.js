/**
 * content.js — roda dentro de gestordepedidos.ifood.com.br.
 *
 * Dirige o relógio (setInterval): a cada ciclo pergunta ao background se esta é a aba designada,
 * reserva UMA mensagem da fila do CRM, abre o chat do pedido, confere que a conversa é a certa,
 * escreve, envia e reporta. Toda a rede passa pelo background (CORS).
 *
 * Entrega no máximo uma vez: qualquer dúvida vira falha/incerta, nunca reenvio automático.
 *
 * Leitura (Fase 5A, só com `leitura_ativa` vindo do CRM): quando a fila de envio está vazia e o Gestor
 * mostra mensagens não lidas, abre UMA conversa por ciclo, lê os últimos balões e manda ao CRM.
 * Envio sempre tem prioridade. Falha de leitura vai no heartbeat, nunca vira falha de fila.
 */
(() => {
  if (window.__ORTEX_CHAT__) return;
  window.__ORTEX_CHAT__ = true;

  const VERSAO = chrome.runtime.getManifest().version;
  const LOG = (...a) => console.log('[Ortex Chat]', ...a);

  // ── Configuração (embutida + remota por cima, chave a chave) ──────────────

  const SELETORES = { ...(window.ORTEX_SELECTORS || {}) };
  const ROTA = window.ORTEX_ROTA_DETALHE || '#/home/order-display/expedition/';
  const CRITICOS = window.ORTEX_SELETORES_CRITICOS || ['messageInput', 'sendButton', 'chatToggleButton'];

  // Timeouts MÁXIMOS (esperamos por elemento, não por tempo fixo). Sleep fixo só onde não há o que esperar.
  const T = {
    abrirPainel: 4000,
    abrirConversa: 4000,
    abrirDetalhes: 6000,
    abrirChatDetalhes: 5000,
    aposNavegar: 400,
    aposPreencher: 400,
    aposEnviar: 1000,
    scrollPasso: 400,
    fechar: 500,
    entreMensagens: 2500,
    recarregarAposMs: 4 * 3600_000, // reciclagem preventiva da aba; 0 desliga (configurável em tempos_ms)
  };
  const INICIO_PAGINA = Date.now();

  const CFG = { intervalo_segundos: 5, pausa_interacao_segundos: 15 };
  const LEITURA = window.ORTEX_LEITURA;
  const LEITURA_BACKOFF_MS = 60_000; // depois de uma leitura que falhou, espera antes de tentar de novo
  const BALOES_POR_LEITURA = 10;
  let leituraAtiva = false;           // CRM: alguma empresa do token com `leitura_chat_ativa`
  let leituraBackoffAte = 0;
  let ultimaLeitura = null;           // {ok, erro, em} — vai no heartbeat
  const HEARTBEAT_MS = 30_000;
  const CONFIG_MS = 60_000;

  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const soDigitos = (s) => String(s || '').replace(/\D/g, '');

  // ── Erros de fluxo (viram `erro` no resultado) ────────────────────────────

  class FluxoErro extends Error {
    constructor(codigo, passo) { super(codigo); this.codigo = codigo; this.passo = passo; }
  }

  // ── Interação humana ──────────────────────────────────────────────────────
  // Cliques da própria extensão têm isTrusted === false; só gesto real do usuário conta.

  let ultimoHumanoEm = 0;
  const marcarHumano = (e) => { if (e.isTrusted) ultimoHumanoEm = Date.now(); };
  for (const ev of ['mousedown', 'keydown', 'wheel']) document.addEventListener(ev, marcarHumano, true);

  const humanoRecente = () => Date.now() - ultimoHumanoEm < CFG.pausa_interacao_segundos * 1000;

  let fluxoIniciadoEm = 0;
  function checarInterrupcao() {
    if (fluxoIniciadoEm && ultimoHumanoEm > fluxoIniciadoEm) throw new FluxoErro('interrompido_por_usuario');
  }

  // ── Helpers de seletor ────────────────────────────────────────────────────

  const lista = (key) => {
    const v = SELETORES[key];
    return Array.isArray(v) ? v : (typeof v === 'string' ? [v] : []);
  };

  function queryFirst(key, root = document) {
    for (const sel of lista(key)) {
      try {
        const el = root.querySelector(sel);
        if (el) return { el, sel };
      } catch { /* seletor inválido vindo do backend */ }
    }
    return { el: null, sel: null };
  }

  function queryAll(key, root = document) {
    for (const sel of lista(key)) {
      try {
        const els = root.querySelectorAll(sel);
        if (els.length) return { els: Array.from(els), sel };
      } catch { /* idem */ }
    }
    return { els: [], sel: null };
  }

  function isVisible(el) {
    if (!el) return false;
    const r = el.getBoundingClientRect();
    return r.width > 0 && r.height > 0;
  }

  // Confere SEMPRE depois do último sleep e só desiste após um mínimo de conferências (ver espera.js):
  // com a aba oculta/coberta o Chrome estica os timers e o relógio sozinho não é confiável.
  const waitUntil = window.ORTEX_ESPERA.criarWaitUntil({ sleep, antesDeConferir: () => checarInterrupcao() });

  async function waitFor(key, timeout) {
    const r = await waitUntil(() => {
      const q = queryAll(key);
      const el = q.els.find(isVisible);
      return el ? { el, sel: q.sel } : null;
    }, timeout);
    return r || { el: null, sel: null };
  }

  // ── Leitura de tela ───────────────────────────────────────────────────────

  /** "#4595 Walter" → "4595". Null se não começar com "#". Mantém zeros à esquerda. */
  function numeroDeRotulo(txt) {
    const m = String(txt || '').trim().match(/^#\s*(\d{2,6})\b/);
    return m ? m[1] : null;
  }

  /** Número da conversa aberta: sobe do campo de mensagem até achar o cabeçalho "#NNNN ...". */
  function numeroDaConversaAberta() {
    const input = queryFirst('messageInput').el;
    if (!input || !isVisible(input)) return null;
    let no = input;
    for (let i = 0; i < 12 && no.parentElement; i++) {
      no = no.parentElement;
      for (const sel of lista('conversationHeader')) {
        let achados = [];
        try { achados = no.querySelectorAll(sel); } catch { /* inválido */ }
        for (const h of achados) {
          const n = numeroDeRotulo(h.getAttribute('aria-label'));
          if (n) return n;
        }
      }
    }
    return null;
  }

  /** Título "Conversas" visível = painel aberto. Devolve o elemento ou null. */
  function tituloPainel() {
    return queryAll('conversationPanelTitle').els
      .find((e) => isVisible(e) && /^conversas$/i.test(e.textContent.trim())) || null;
  }

  function hashAtual() { return location.hash || ''; }

  // ── Escrita em input controlado pelo React ────────────────────────────────

  function preencher(el, texto) {
    el.focus();
    const setter = Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype, 'value')?.set;
    if (setter) setter.call(el, texto); else el.value = texto;
    el.dispatchEvent(new Event('input', { bubbles: true }));
    el.dispatchEvent(new Event('change', { bubbles: true }));
  }

  // ── Limpeza de estado ─────────────────────────────────────────────────────

  /** Fecha a conversa e o painel, se abertos. Nunca lança: roda também depois de falhas. */
  async function limparEstado() {
    try {
      const input = queryFirst('messageInput').el;
      if (input && isVisible(input)) {
        const c = queryAll('closeConversationButton').els.find(isVisible);
        if (c) { c.click(); await sleep(T.fechar); }
      }
      const titulo = tituloPainel();
      if (titulo) {
        // "visível mais próxima do painel": sobe do título até um ancestral que contenha um botão de fechar visível
        let no = titulo;
        for (let i = 0; i < 10 && no.parentElement; i++) {
          no = no.parentElement;
          const btn = queryAll('closeChatButton', no).els.find(isVisible);
          if (btn) { (btn.closest('button,[role="button"]') || btn).click(); await sleep(T.fechar); break; }
        }
      }
    } catch (e) { LOG('limparEstado falhou', e); }
  }

  // ── Fluxos para abrir a conversa ──────────────────────────────────────────

  /** Fluxo principal: rota de detalhe com o ID iFood. Cria a conversa se não existir. */
  async function abrirPorRota(orderId, passos) {
    location.hash = ROTA + String(orderId).trim();
    passos.push(`rota: navegou para ${ROTA}${orderId}`);
    await sleep(T.aposNavegar); // deixa a tela trocar antes de procurar o botão (evita o botão do pedido anterior)
    const chat = await waitFor('orderDetailsChatButton', T.abrirDetalhes);
    if (!chat.el) { passos.push('rota: botão de chat dos detalhes não apareceu'); throw new FluxoErro('rota_nao_abriu'); }
    chat.el.click();
    passos.push(`rota: clicou no chat via ${chat.sel}`);
    const input = await waitFor('messageInput', T.abrirChatDetalhes);
    if (!input.el) { passos.push('rota: campo de mensagem não apareceu'); throw new FluxoErro('rota_nao_abriu'); }
  }

  /** Abre o painel "Conversas" e devolve o elemento do título. */
  async function abrirPainel(passos) {
    const botao = queryFirst('chatToggleButton');
    if (!botao.el) { passos.push('lista: botão de conversas não encontrado'); throw new FluxoErro('painel_nao_abriu'); }
    botao.el.click();
    passos.push(`lista: clicou em ${botao.sel}`);
    const titulo = await waitUntil(tituloPainel, T.abrirPainel);
    if (!titulo) { passos.push('lista: título "Conversas" não apareceu'); throw new FluxoErro('painel_nao_abriu'); }
    passos.push('lista: painel aberto');
    return titulo;
  }

  /** Rolagem da lista do painel: sobe do título até um ancestral com a área rolável visível. */
  function scrollDoPainel(titulo) {
    let no = titulo; let scroll = null;
    for (let i = 0; i < 10 && no.parentElement && !scroll; i++) {
      no = no.parentElement;
      scroll = queryAll('conversationListScroll', no).els.find((s) => isVisible(s) && s.scrollHeight > s.clientHeight) || null;
    }
    return scroll;
  }

  /** Reserva: painel "Conversas" → h2 "#NNNN" na lista virtual. Só acha pedido que já tem conversa. */
  async function abrirPelaLista(displayId, passos) {
    const titulo = await abrirPainel(passos);
    await abrirItemDaLista(displayId, titulo, passos);
  }

  /** Com o painel aberto: acha o item "#NNNN" (rolando a lista virtual, se preciso), clica e espera a conversa. */
  async function abrirItemDaLista(displayId, titulo, passos) {
    const alvo = `#${displayId}`;
    const acharItem = () => {
      for (const e of queryAll('conversationOrderNumber').els) {
        if (!isVisible(e) || e.textContent.trim() !== alvo) continue;
        // Clica no próprio número: o clique sobe pelos ancestrais. Clicar no invólucro da lista virtual
        // (position:absolute) não abre a conversa na tela de 10/dez/2026.
        return e;
      }
      return null;
    };

    let item = await waitUntil(acharItem, T.abrirPainel);
    if (!item) {
      const scroll = scrollDoPainel(titulo);
      if (scroll) {
        scroll.scrollTop = 0;
        for (let i = 0; i < 15 && !item; i++) {
          checarInterrupcao();
          const antes = scroll.scrollTop;
          scroll.scrollTop += 250;
          await sleep(T.scrollPasso);
          item = acharItem();
          if (scroll.scrollTop === antes) break;
        }
      }
    }
    if (!item) { passos.push(`lista: conversa ${alvo} não está na lista`); throw new FluxoErro('conversa_nao_encontrada'); }
    item.click();
    const input = await waitFor('messageInput', T.abrirConversa);
    if (!input.el) { passos.push('lista: campo de mensagem não apareceu'); throw new FluxoErro('conversa_nao_identificada'); }
    passos.push('lista: conversa aberta');
  }

  // O fluxo por card está desligado até o formato do número no card ser confirmado (ver spec).

  // ── Processar uma mensagem ────────────────────────────────────────────────

  async function processar(m, modoSeguro) {
    // Cada passo também vai pro Console da aba (diagnóstico sem depender do CRM)
    const passos = [];
    const empurrar = passos.push.bind(passos);
    passos.push = (...novos) => { for (const p of novos) LOG(`#${m.display_id}`, p); return empurrar(...novos); };
    fluxoIniciadoEm = Date.now();
    try {
      await limparEstado();
      checarInterrupcao();

      // 1) Abrir: rota por ID (principal) → lista do painel (reserva)
      let falhaRota = null;
      if (m.ifood_order_id) {
        try { await abrirPorRota(m.ifood_order_id, passos); } catch (e) {
          if (!(e instanceof FluxoErro) || e.codigo === 'interrompido_por_usuario') throw e;
          falhaRota = e;
          await limparEstado();
        }
      } else {
        passos.push('rota: sem ifood_order_id, pulando');
      }
      if (!m.ifood_order_id || falhaRota) {
        try { await abrirPelaLista(m.display_id, passos); } catch (e) {
          // rota falhou E a lista também: a causa raiz é a rota (é o caminho principal, e o alerta
          // `rota_nao_abriu` do CRM depende disso); a falha da lista fica registrada nos passos
          if (e instanceof FluxoErro && falhaRota && e.codigo !== 'interrompido_por_usuario') {
            passos.push(`lista: também falhou (${e.codigo})`);
            throw falhaRota;
          }
          throw e;
        }
      }

      // 2) Trava: a conversa aberta é a do pedido certo?
      const aberto = await waitUntil(numeroDaConversaAberta, 2000);
      if (!aberto) { passos.push('ABORTADO: número da conversa aberta ilegível'); throw new FluxoErro('conversa_nao_identificada'); }
      if (aberto !== String(m.display_id)) { passos.push(`ABORTADO: conversa aberta é #${aberto}, esperado #${m.display_id}`); throw new FluxoErro('conversa_errada'); }
      passos.push(`conferido: conversa #${aberto}`);

      // 3) Escrever
      checarInterrupcao();
      const input = queryFirst('messageInput');
      preencher(input.el, m.texto);
      await sleep(T.aposPreencher);
      passos.push(`mensagem preenchida via ${input.sel}`);

      if (modoSeguro) {
        preencher(input.el, '');
        passos.push('MODO SEGURO: preenchida e NÃO enviada (campo limpo)');
        throw new FluxoErro('modo_seguro');
      }

      // 4) Enviar (última chance de abortar por interação humana)
      const btn = await waitUntil(() => {
        const q = queryAll('sendButton');
        const el = q.els.find((b) => isVisible(b) && !b.disabled);
        return el ? { el, sel: q.sel } : null;
      }, 2000);
      if (!btn) { passos.push('botão de enviar não encontrado/habilitado'); throw new FluxoErro('sem_botao_enviar'); }
      checarInterrupcao();
      fluxoIniciadoEm = 0; // a partir do clique não há mais como abortar
      btn.el.click();
      passos.push(`enviado via ${btn.sel}`);
      await sleep(T.aposEnviar);
      passos.push(`campo após envio: ${input.el.value === '' ? 'limpo' : 'ainda preenchido'}`);
      return { ok: true, passos, erro: '' };
    } catch (e) {
      if (e instanceof FluxoErro) {
        passos.push(`erro: ${e.codigo}`);
        return { ok: false, passos, erro: e.codigo };
      }
      passos.push(`exceção: ${e && e.message}`);
      LOG('exceção no fluxo', e);
      return { ok: false, passos, erro: 'excecao' };
    } finally {
      fluxoIniciadoEm = 0;
      await limparEstado();
    }
  }

  // ── Leitura de mensagens do cliente (Fase 5A) ─────────────────────────────

  /** Itens visíveis da lista de conversas: [{numero, contador}] na ordem da tela. */
  function itensVisiveis() {
    const r = [];
    for (const e of queryAll('conversationOrderNumber').els) {
      const n = numeroDeRotulo(e.textContent);
      if (!n || e.textContent.trim() !== `#${n}` || !isVisible(e)) continue;
      const item = itemDaLista(e);
      r.push({ numero: n, contador: item ? LEITURA.contadorDoItem(item) : 0 });
    }
    return r;
  }

  /**
   * Rola a lista virtual do topo até somar `total` nos contadores ou chegar ao fim.
   * Devolve o número (#NNNN) do primeiro item com contador > 0, ou null.
   */
  async function varrerNaoLidas(titulo, total, passos) {
    const vistos = new Map(); // numero → contador, em ordem de aparição (topo primeiro)
    const scroll = scrollDoPainel(titulo);
    if (scroll) { scroll.scrollTop = 0; await sleep(T.scrollPasso); }
    let soma = 0;
    for (let i = 0; i < 40; i++) {
      checarInterrupcao();
      for (const { numero, contador } of itensVisiveis()) if (contador > (vistos.get(numero) || 0) || !vistos.has(numero)) vistos.set(numero, contador);
      soma = Array.from(vistos.values()).reduce((a, b) => a + b, 0);
      if (soma >= total || !scroll) break;
      const antes = scroll.scrollTop;
      scroll.scrollTop += 250;
      await sleep(T.scrollPasso);
      if (scroll.scrollTop === antes) break; // fim da lista
    }
    passos.push(`leitura: ${vistos.size} conversa(s) na lista, ${soma} de ${total} não lida(s) contadas`);
    for (const [numero, contador] of vistos) if (contador > 0) return numero;
    return null;
  }

  const paneVisivel = () => queryAll('conversationPane').els.find(isVisible) || null;

  async function enviarBaloes(displayId, mensagens) {
    for (let tentativa = 0; tentativa < 2; tentativa++) {
      const r = await bg({ type: 'MENSAGENS_RECEBIDAS', display_id: displayId, mensagens });
      if (r?.ok) return true;
      await sleep(1000);
    }
    return false;
  }

  /**
   * UMA conversa por chamada. Só roda com a fila de envio vazia (quem chama garante).
   * Trava de conversa errada igual à do envio; interação humana aborta e fecha o painel.
   */
  async function lerUmaConversa() {
    const botao = queryFirst('chatToggleButton').el;
    const total = LEITURA.naoLidasDoLabel(botao && botao.getAttribute('aria-label'));
    if (!total || Date.now() < leituraBackoffAte) return;

    const passos = [];
    const log = (p) => { LOG('leitura', p); passos.push(p); };
    fluxoIniciadoEm = Date.now();
    let resultado;
    try {
      await limparEstado();
      checarInterrupcao();
      const titulo = await abrirPainel({ push: log });
      const alvo = await varrerNaoLidas(titulo, total, { push: log });
      if (!alvo) throw new FluxoErro('sem_conversa_nao_lida');
      await abrirItemDaLista(alvo, titulo, { push: log });

      const aberto = await waitUntil(numeroDaConversaAberta, 2000);
      if (!aberto) throw new FluxoErro('conversa_nao_identificada');
      if (aberto !== alvo) { log(`ABORTADO: conversa aberta é #${aberto}, esperado #${alvo}`); throw new FluxoErro('conversa_errada'); }
      log(`conferido: conversa #${aberto}`);

      const pane = await waitUntil(() => {
        const p = paneVisivel();
        return p && LEITURA.baloes(p, { max: BALOES_POR_LEITURA }).length ? p : null;
      }, 3000);
      const mensagens = pane ? LEITURA.baloes(pane, { max: BALOES_POR_LEITURA }) : [];
      checarInterrupcao();
      if (!mensagens.length) log('conversa sem balões legíveis');
      else if (!(await enviarBaloes(alvo, mensagens))) throw new FluxoErro('envio_falhou');
      else log(`${mensagens.length} balão(ões) enviado(s) ao CRM`);
      resultado = { ok: true, erro: '' };
      leituraBackoffAte = 0;
    } catch (e) {
      const codigo = e instanceof FluxoErro ? e.codigo : 'excecao';
      if (!(e instanceof FluxoErro)) LOG('exceção na leitura', e);
      log(`erro: ${codigo}`);
      resultado = { ok: false, erro: codigo };
      // interrupção humana não é defeito: o ciclo já fica pausado por `humanoRecente()`
      leituraBackoffAte = codigo === 'interrompido_por_usuario' ? 0 : Date.now() + LEITURA_BACKOFF_MS;
    } finally {
      fluxoIniciadoEm = 0;
      await limparEstado();
    }
    ultimaLeitura = { ...resultado, em: new Date().toISOString() };
    if (!resultado.ok) await heartbeat();
  }

  // ── Heartbeat e diagnóstico leve ──────────────────────────────────────────

  /** Cada chave testada sem clicar em nada. Só inclui chaves que fazem sentido na tela atual. */
  function seletoresOk() {
    const ok = {};
    const existe = (k) => queryAll(k).els.length > 0;
    ok.chatToggleButton = existe('chatToggleButton');
    const conversaAberta = queryAll('conversationPane').els.some(isVisible);
    if (conversaAberta) {
      for (const k of ['conversationPane', 'messageInput', 'sendButton', 'closeConversationButton']) ok[k] = existe(k);
    }
    if (hashAtual().startsWith(ROTA) && !conversaAberta) ok.orderDetailsChatButton = existe('orderDetailsChatButton');
    return ok;
  }

  const visivel = () => document.visibilityState === 'visible';

  function nivelEstado(ok, pausada) {
    const quebrado = CRITICOS.filter((k) => ok[k] === false);
    if (quebrado.length) return { nivel: 'vermelho', motivo: `Seletor quebrado: ${quebrado.join(', ')}` };
    if (!visivel()) return { nivel: 'amarelo', motivo: 'Aba do Gestor oculta: envios atrasados' };
    if (pausada) return { nivel: 'amarelo', motivo: 'Pausada: alguém está usando a aba' };
    return { nivel: 'verde', motivo: '' };
  }

  let ultimoHeartbeat = 0;
  async function heartbeat() {
    ultimoHeartbeat = Date.now();
    const ok = seletoresOk();
    await bg({ type: 'HEARTBEAT', dados: { aba_ok: ok.chatToggleButton === true, aba_visivel: visivel(), seletores_ok: ok, url: location.href.split('?')[0], ...(ultimaLeitura ? { leitura: ultimaLeitura } : {}), ...(modalBloqueando ? { modal_bloqueando: modalBloqueando } : {}) } });
    await bg({ type: 'ESTADO', ...nivelEstado(ok, humanoRecente()), visivel: visivel(), seletores_ok: ok });
  }

  let ultimaConfig = 0;
  async function carregarConfig() {
    ultimaConfig = Date.now();
    const r = await bg({ type: 'CONFIG' });
    if (!r?.ok || !r.dados) return;
    const d = r.dados;
    if (d.seletores && typeof d.seletores === 'object') {
      for (const [k, v] of Object.entries(d.seletores)) if (Array.isArray(v) || typeof v === 'string') SELETORES[k] = v;
    }
    if (d.tempos_ms && typeof d.tempos_ms === 'object') {
      for (const [k, v] of Object.entries(d.tempos_ms)) if (Number.isFinite(v) && v >= 0) T[k] = v;
    }
    leituraAtiva = d.leitura_ativa === true;
    const novo = Number(d.intervalo_segundos) || CFG.intervalo_segundos;
    CFG.pausa_interacao_segundos = Number(d.pausa_interacao_segundos) || CFG.pausa_interacao_segundos;
    if (novo !== CFG.intervalo_segundos) { CFG.intervalo_segundos = novo; reiniciarRelogio(); }
  }

  // ── Ponte com o background ────────────────────────────────────────────────

  let parado = false;
  async function bg(msg) {
    try { return await chrome.runtime.sendMessage(msg); } catch (e) {
      // Extensão recarregada/atualizada: este content script ficou órfão. Para de vez.
      if (/context invalidated/i.test(String(e && e.message))) pararRelogio();
      return null;
    }
  }

  // ── Modais bloqueantes (ver modais.js) ────────────────────────────────────

  const MODAIS = window.ORTEX_MODAIS;
  let modalBloqueando = null; // resumo dos diálogos que não sabemos fechar — vai no heartbeat

  /** Fecha modais informativos ("Ok, entendi"); os que pedem confirmação da loja só são reportados. */
  async function tratarModais() {
    if (!MODAIS) return;
    let fechados = 0;
    for (let i = 0; i < 3; i++) { // modais podem vir empilhados
      const botoes = Array.from(document.querySelectorAll('button')).filter(isVisible).map((el) => ({ el, texto: el.textContent }));
      const alvo = MODAIS.botaoInformativo(botoes);
      if (!alvo) break;
      alvo.el.click();
      fechados++;
      LOG('modal informativo fechado');
      await sleep(600);
    }
    const dialogos = Array.from(document.querySelectorAll('[role="dialog"],[aria-modal="true"]')).filter(isVisible).map((el) => ({
      classe: typeof el.className === 'string' ? el.className : '',
      texto: el.textContent,
      botoes: Array.from(el.querySelectorAll('button')).filter(isVisible).map((b) => ({ texto: b.textContent })),
    }));
    const bloqueios = MODAIS.bloqueiosNaoResolvidos(dialogos);
    modalBloqueando = bloqueios.length ? bloqueios : null;
    if (fechados || bloqueios.length) ultimoHeartbeat = 0; // reporta já no próximo ciclo
  }

  // ── Ciclo ─────────────────────────────────────────────────────────────────

  let processando = false;

  async function ciclo() {
    if (processando || parado) return;
    processando = true;
    try {
      const ctx = await bg({ type: 'CICLO' });
      if (!ctx?.ok || !ctx.designada || !ctx.ativo || !ctx.configurado) return;

      if (Date.now() - ultimaConfig > CONFIG_MS) await carregarConfig();
      if (!humanoRecente()) await tratarModais();
      if (Date.now() - ultimoHeartbeat > HEARTBEAT_MS) await heartbeat();
      if (humanoRecente()) return;

      // Esvazia a fila em série: uma mensagem por vez, 2,5 s entre elas.
      let filaVazia = false;
      for (;;) {
        if (humanoRecente()) return;
        // Relê a configuração também com fila acumulada, senão um conserto de seletor nunca chega.
        if (Date.now() - ultimaConfig > CONFIG_MS) await carregarConfig();
        const r = await bg({ type: 'RESERVAR' });
        if (!r?.ok) return; // erro de rede/token: nada de ler
        if (r.status === 204 || !r.dados) { filaVazia = true; break; }
        const m = r.dados;
        LOG('processando', m.id, `#${m.display_id}`);
        const res = await processar(m, ctx.modoSeguro);
        const enviado = await bg({ type: 'RESULTADO', id: m.id, ok: res.ok, passos: res.passos, erro: res.erro });
        if (!enviado?.ok) LOG('resultado não registrado', enviado); // lease vencido → `incerta`, nunca reenvia
        await heartbeat();
        await sleep(T.entreMensagens);
      }
      // Envio tem prioridade: só lê quando reservar/ devolveu 204, no máximo UMA conversa por ciclo.
      if (filaVazia && leituraAtiva && !humanoRecente()) await lerUmaConversa();
      if (window.ORTEX_ESPERA.deveRecarregar({ idadeMs: Date.now() - INICIO_PAGINA, maxMs: T.recarregarAposMs, filaVazia, humanoRecente: humanoRecente() })) {
        LOG('reciclando a aba do Gestor (reload preventivo)');
        pararRelogio();
        location.reload();
      }
    } catch (e) {
      LOG('erro no ciclo', e);
    } finally {
      processando = false;
    }
  }

  let relogio = null;
  function reiniciarRelogio() {
    if (relogio) clearInterval(relogio);
    relogio = setInterval(ciclo, CFG.intervalo_segundos * 1000);
  }
  function pararRelogio() {
    parado = true;
    if (relogio) clearInterval(relogio);
    relogio = null;
  }

  document.addEventListener('visibilitychange', () => {
    // Aba oculta: avisa na hora (o CRM mostra "envios atrasados"); voltou: limpa o aviso na hora.
    bg({ type: 'CICLO' }).then((ctx) => { if (ctx?.ok && ctx.designada && ctx.ativo && ctx.configurado) heartbeat(); });
  });

  // ── Diagnóstico completo (popup) ──────────────────────────────────────────

  function resumo(el) {
    const o = { tag: el.tagName.toLowerCase() };
    for (const a of ['data-test-id', 'data-testid', 'aria-label', 'placeholder', 'role']) {
      const v = el.getAttribute(a);
      if (v) o[a] = v.slice(0, 80);
    }
    return o;
  }

  /** Item clicável da lista de conversas: ancestral com position:absolute do h2 "#NNNN". */
  function itemDaLista(h2) {
    for (let el = h2.parentElement; el && el !== document.body; el = el.parentElement) {
      if ((el.style && el.style.position === 'absolute') || getComputedStyle(el).position === 'absolute') return el;
    }
    return null;
  }

  /** Subárvore do item em linhas "  tag[testid][aria][.classes] \"texto-folha\"" (profundidade = recuo). */
  function subarvore(raiz, max = 90) {
    const linhas = [];
    const visitar = (el, prof) => {
      if (linhas.length >= max) return;
      let l = `${'  '.repeat(prof)}${el.tagName.toLowerCase()}`;
      for (const a of ['data-test-id', 'data-testid', 'aria-label', 'role', 'title']) {
        const v = el.getAttribute(a);
        if (v) l += `[${a}="${v.slice(0, 80)}"]`;
      }
      const cls = typeof el.className === 'string' ? el.className.trim() : '';
      if (cls) l += ` .${cls.split(/\s+/).slice(0, 4).join('.')}`;
      if (!el.children.length) {
        const t = (el.textContent || '').trim().replace(/\s+/g, ' ');
        if (t) l += ` "${t.slice(0, 80)}"`;
      }
      linhas.push(l);
      for (const f of el.children) visitar(f, prof + 1);
    };
    visitar(raiz, 0);
    if (linhas.length >= max) linhas.push('… (truncado)');
    return linhas;
  }

  /** Diagnóstico da Fase 5 (só leitura): cada item da lista de conversas, para achar o marcador de não lida. */
  function itensConversas() {
    const itens = [];
    for (const h2 of document.querySelectorAll('h2')) {
      const numero = numeroDeRotulo(h2.textContent);
      if (!numero) continue;
      const item = itemDaLista(h2);
      itens.push({ numero, itemEncontrado: !!item, arvore: item ? subarvore(item) : [] });
      if (itens.length >= 15) break;
    }
    return itens;
  }

  function diagnosticar() {
    const seletores = {};
    for (const key of Object.keys(SELETORES)) {
      const { els, sel } = queryAll(key);
      seletores[key] = sel ? { ok: true, seletor: sel, qtd: els.length, visiveis: els.filter(isVisible).length } : { ok: false };
    }
    const testIds = new Set();
    document.querySelectorAll('[data-test-id],[data-testid]').forEach((e) => testIds.add(e.getAttribute('data-test-id') || e.getAttribute('data-testid')));
    return {
      versao: VERSAO,
      url: location.href,
      quando: new Date().toISOString(),
      visivel: visivel(),
      seletores,
      numeroConversaAberta: numeroDaConversaAberta(),
      painelConversasAberto: !!tituloPainel(),
      itensConversas: itensConversas(),
      // Fase 5A (só leitura): o que a leitura veria agora, para validar no Gestor real
      leitura: {
        leituraAtivaNoCrm: leituraAtiva,
        naoLidasTotal: LEITURA.naoLidasDoLabel((queryFirst('chatToggleButton').el || { getAttribute: () => '' }).getAttribute('aria-label')),
        contadoresVisiveis: itensVisiveis(),
        baloesConversaAberta: paneVisivel() ? LEITURA.baloes(paneVisivel(), { max: BALOES_POR_LEITURA }) : null,
        ultimaLeitura,
      },
      testIds: Array.from(testIds).sort(),
      botoesAriaLabel: Array.from(new Set(Array.from(document.querySelectorAll('button[aria-label]')).map((b) => resumo(b)['aria-label']))),
    };
  }

  chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
    if (msg?.type === 'DIAGNOSE') { sendResponse(diagnosticar()); return; }
  });

  reiniciarRelogio();
  ciclo();
  LOG(`content script v${VERSAO} carregado`);
})();
