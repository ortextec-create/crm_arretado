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
  function bloqueiosNaoResolvidos(dialogos) {
    return (dialogos || [])
      .filter((d) => !botaoInformativo(d.botoes))
      .map((d) => ({ texto: String(d.texto || '').replace(/\s+/g, ' ').trim().slice(0, 120), botoes: (d.botoes || []).map((b) => String(b.texto || '').trim().slice(0, 40)).slice(0, 4) }));
  }

  const api = { INFORMATIVOS, botaoInformativo, bloqueiosNaoResolvidos };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else raiz.ORTEX_MODAIS = api;
})(typeof window !== 'undefined' ? window : globalThis);
