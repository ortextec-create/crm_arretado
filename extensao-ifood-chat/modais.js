/**
 * Modais do Gestor que bloqueiam o painel (ex.: "Um pedido foi cancelado") — funções PURAS.
 *
 * Política: só fecha sozinha o que é INFORMATIVO (botão de mera ciência, lista fechada abaixo).
 * Modal que pede confirmação em nome da loja ("Sim, estou pronto", abrir/fechar loja...) NUNCA é
 * clicado: só é reportado, para a equipe decidir.
 */
(function (raiz) {
  const INFORMATIVOS = ['ok, entendi', 'entendi', 'ok'];

  const norm = (s) => String(s || '').replace(/\s+/g, ' ').trim().toLowerCase();

  /** Primeiro botão cujo texto é de ciência. `botoes`: [{texto, ...}] já filtrados por visíveis. */
  function botaoInformativo(botoes) {
    return (botoes || []).find((b) => INFORMATIVOS.includes(norm(b.texto))) || null;
  }

  /**
   * `dialogos`: [{texto, botoes:[{texto}]}] dos diálogos visíveis. Devolve os que ficam sem botão
   * informativo (bloqueio que a extensão não resolve) com um resumo curto para o heartbeat.
   */
  /** O Gestor deixa diálogos/gavetas no DOM com classe `status-closed` (animação de saída): não bloqueiam nada. */
  function dialogoAberto(d) {
    if (/status-closed/.test(String((d && d.classe) || ''))) return false;
    return norm(d && d.texto) !== '' || ((d && d.botoes) || []).some((b) => norm(b.texto) !== '');
  }

  function bloqueiosNaoResolvidos(dialogos) {
    return (dialogos || [])
      .filter(dialogoAberto)
      .filter((d) => !botaoInformativo(d.botoes))
      .map((d) => ({ texto: String(d.texto || '').replace(/\s+/g, ' ').trim().slice(0, 120), botoes: (d.botoes || []).map((b) => String(b.texto || '').trim().slice(0, 40)).slice(0, 4) }));
  }

  const api = { INFORMATIVOS, botaoInformativo, bloqueiosNaoResolvidos, dialogoAberto };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else raiz.ORTEX_MODAIS = api;
})(typeof window !== 'undefined' ? window : globalThis);
