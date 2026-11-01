/**
 * Leitura de mensagens do cliente (Fase 5A) — funções PURAS sobre a árvore de elementos.
 *
 * Só usa `children`, `parentElement`, `textContent` e `getBoundingClientRect()`, então roda no content
 * script e nos testes de node (com uma árvore falsa). Nunca depende de classe CSS: o iFood gera classes
 * novas a cada deploy (sc-xyYTU, bHOmIZ...); só estrutura, texto e geometria.
 */
(function (raiz) {
  const HORARIO_RE = /^\d{1,2}:\d{2}$/;
  const CONTADOR_RE = /^\d+\+?$/;
  const NAO_LIDAS_RE = /(\d+)\s+mensage(?:m|ns)\s+não\s+lida/i;
  const ROTULO_SISTEMA = 'ifood';
  const AVISO_SISTEMA = 'apenas você pode ver essa mensagem';
  const TOLERANCIA_PX = 4; // diferença menor que isso entre as margens = lado ambíguo

  const texto = (el) => String(el.textContent || '').trim().replace(/\s+/g, ' ');
  const ehHorario = (el) => HORARIO_RE.test(texto(el));

  /** Elementos-folha (sem filhos elemento) com texto, na ordem do DOM. */
  function folhas(no) {
    const out = [];
    const visitar = (el) => {
      if (!el.children || !el.children.length) { if (texto(el)) out.push(el); return; }
      for (const f of el.children) visitar(f);
    };
    visitar(no);
    return out;
  }

  /** "Você tem 3 mensagens não lidas" → 3. Sem pendência → 0. */
  function naoLidasDoLabel(ariaLabel) {
    const m = NAO_LIDAS_RE.exec(String(ariaLabel || ''));
    return m ? parseInt(m[1], 10) : 0;
  }

  /**
   * Contagem de não lidas de UM item da lista de conversas (0 = lida).
   * A coluna da direita é o pai do nó-folha "HH:MM"; não lida = ali dentro há, além do horário, uma
   * folha "3" / "99+". Preview e nome (coluna do centro) nunca contam.
   */
  function contadorDoItem(item) {
    const hora = folhas(item).find(ehHorario);
    if (!hora || !hora.parentElement) return 0;
    for (const f of folhas(hora.parentElement)) {
      if (f === hora) continue;
      const t = texto(f);
      if (CONTADOR_RE.test(t)) return parseInt(t, 10);
    }
    return 0;
  }

  /** Centro do balão à direita do centro do painel = loja; à esquerda = cliente. Ambíguo → cliente. */
  function autorPorGeometria(rect, painel) {
    const dir = painel.right - rect.right;
    const esq = rect.left - painel.left;
    return esq - dir > TOLERANCIA_PX ? 'loja' : 'cliente';
  }

  /**
   * Últimos `max` balões do painel da conversa, em ordem cronológica.
   * O DOM vem da mais nova para a mais antiga: pega os `max` primeiros e inverte.
   * Cada balão = grupo (menor ancestral do "HH:MM" que tem texto próprio, sem outro horário).
   * Sistema (aviso do iFood, só a loja vê): rótulo "iFood" junto de mais texto, ou o aviso
   * "Apenas você pode ver essa mensagem".
   */
  function baloes(painel, { max = 10 } = {}) {
    const contaHoras = (no) => folhas(no).filter(ehHorario).length;
    const rectPainel = painel.getBoundingClientRect();
    const out = [];
    for (const h of folhas(painel).filter(ehHorario)) {
      let grupo = h.parentElement;
      let corpo = [];
      while (grupo && grupo !== painel) {
        const fs = folhas(grupo);
        if (fs.filter(ehHorario).length > 1) { grupo = null; break; }
        corpo = fs.filter((f) => !ehHorario(f));
        if (corpo.length) break;
        grupo = grupo.parentElement;
      }
      if (!grupo || grupo === painel || !corpo.length) continue;

      let largo = grupo;
      while (largo.parentElement && largo.parentElement !== painel && contaHoras(largo.parentElement) === 1) largo = largo.parentElement;
      const noLargo = folhas(largo).filter((f) => !ehHorario(f));
      const ehRotulo = (f) => texto(f).toLowerCase() === ROTULO_SISTEMA;
      const ehAviso = (f) => texto(f).toLowerCase().includes(AVISO_SISTEMA);
      const temAviso = noLargo.some(ehAviso);
      const temRotulo = noLargo.some(ehRotulo) && noLargo.some((f) => !ehRotulo(f));

      const horario = texto(h);
      if (temAviso || temRotulo) {
        const t = noLargo.filter((f) => !ehRotulo(f) && !ehAviso(f)).map(texto).join('\n');
        if (t) out.push({ autor: 'sistema', texto: t, horario });
      } else {
        out.push({ autor: autorPorGeometria(corpo[0].getBoundingClientRect(), rectPainel), texto: corpo.map(texto).join('\n'), horario });
      }
    }
    return out.slice(0, max).reverse();
  }

  const api = { naoLidasDoLabel, contadorDoItem, autorPorGeometria, baloes, folhas };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else raiz.ORTEX_LEITURA = api;
})(typeof window !== 'undefined' ? window : globalThis);
