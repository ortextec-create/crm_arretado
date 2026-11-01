// node --test extensao-ifood-chat/tests/
const test = require('node:test');
const assert = require('node:assert/strict');
const L = require('../leitura.js');

// ── Árvore falsa: só o que leitura.js usa (children, parentElement, textContent, getBoundingClientRect) ──
function no(tag, { texto = '', rect } = {}, ...filhos) {
  const e = {
    tag, children: filhos, parentElement: null, _texto: texto, _rect: rect,
    get textContent() { return this.children.length ? this.children.map((c) => c.textContent).join('') : this._texto; },
    getBoundingClientRect() { return this._rect || { left: 0, right: 0, top: 0, bottom: 0 }; },
  };
  filhos.forEach((f) => { f.parentElement = e; });
  return e;
}
const folha = (tag, texto, rect) => no(tag, { texto, rect });

// ── Lista de conversas: item com 3 colunas (avatar | centro | direita), como no Gestor real (#6733) ──
function itemLista({ numero = '#6733', nome = 'Orlando', preview = 'iFood (Mensagem automática)', hora = '14:20', contador } = {}) {
  const direita = no('div', {}, folha('div', hora), ...(contador ? [folha('div', contador)] : []));
  const centro = no('div', {}, folha('h2', numero), folha('h3', nome), no('div', {}, folha('span', preview)));
  return no('div', {}, no('div', {}, folha('img', '')), centro, direita);
}

test('lista: item lido (só o horário) → 0', () => {
  assert.equal(L.contadorDoItem(itemLista()), 0);
});

test('lista: item não lido (horário + "3") → 3', () => {
  assert.equal(L.contadorDoItem(itemLista({ contador: '3' })), 3);
});

test('lista: contador "99+" → 99', () => {
  assert.equal(L.contadorDoItem(itemLista({ contador: '99+' })), 99);
});

test('lista: número no preview/nome (coluna do centro) nunca conta como contador', () => {
  assert.equal(L.contadorDoItem(itemLista({ preview: '3', nome: '12' })), 0);
});

test('lista: o "#6733" e o horário não são confundidos com contador', () => {
  assert.equal(L.contadorDoItem(itemLista({ numero: '#6733', hora: '09:05' })), 0);
});

test('lista: item sem horário → 0 (sem lançar)', () => {
  assert.equal(L.contadorDoItem(no('div', {}, folha('h2', '#1111'))), 0);
});

test('total de não lidas pelo aria-label do chatToggleButton', () => {
  assert.equal(L.naoLidasDoLabel('Você tem 3 mensagens não lidas'), 3);
  assert.equal(L.naoLidasDoLabel('Você tem 1 mensagem não lida'), 1);
  assert.equal(L.naoLidasDoLabel('Conversas com clientes'), 0);
  assert.equal(L.naoLidasDoLabel(null), 0);
});

// ── Painel da conversa: 400px de largura; cliente à esquerda, loja à direita ──
const R_ESQ = { left: 10, right: 160 };
const R_DIR = { left: 240, right: 390 };

function balao(texto, hora, rect) {
  return no('div', {}, folha('span', texto, rect), folha('span', hora));
}
function balaoSistema(corpo, hora) {
  return no('div', {}, folha('span', 'iFood'), folha('span', 'Apenas você pode ver essa mensagem'),
    no('div', {}, folha('span', corpo, R_ESQ), folha('span', hora)));
}
// o DOM vem da MAIS NOVA para a mais antiga
const painelDe = (...maisNovaPrimeiro) => no('div', { rect: { left: 0, right: 400 } }, ...maisNovaPrimeiro);

test('balões: autor pela geometria e ordem invertida (cronológica)', () => {
  const p = painelDe(
    balao('Já estamos preparando!', '12:03', R_DIR),
    balao('Cadê meu pedido?', '12:02', R_ESQ),
    balao('Oi', '12:00', R_ESQ),
  );
  assert.deepEqual(L.baloes(p), [
    { autor: 'cliente', texto: 'Oi', horario: '12:00' },
    { autor: 'cliente', texto: 'Cadê meu pedido?', horario: '12:02' },
    { autor: 'loja', texto: 'Já estamos preparando!', horario: '12:03' },
  ]);
});

test('balões: aviso do iFood (rótulo + "Apenas você pode ver") é sistema, mesmo à esquerda', () => {
  const p = painelDe(balaoSistema('Sua loja demora um pouco pra responder', '12:01'));
  assert.deepEqual(L.baloes(p), [{ autor: 'sistema', texto: 'Sua loja demora um pouco pra responder', horario: '12:01' }]);
});

test('balões: cliente que escreve só "iFood" continua cliente', () => {
  const p = painelDe(balao('iFood', '12:00', R_ESQ));
  assert.deepEqual(L.baloes(p), [{ autor: 'cliente', texto: 'iFood', horario: '12:00' }]);
});

test('balões: fica só com os 10 mais novos', () => {
  const todos = [];
  for (let i = 12; i >= 1; i--) todos.push(balao(`msg ${i}`, `10:${String(i).padStart(2, '0')}`, R_ESQ));
  const r = L.baloes(painelDe(...todos), { max: 10 });
  assert.equal(r.length, 10);
  assert.equal(r[0].texto, 'msg 3');
  assert.equal(r[9].texto, 'msg 12');
});

test('balões: mensagem de várias linhas vira um balão só', () => {
  const grupo = no('div', {}, no('div', {}, folha('span', 'linha 1', R_ESQ), folha('span', 'linha 2', R_ESQ)), folha('span', '12:00'));
  assert.deepEqual(L.baloes(painelDe(grupo)), [{ autor: 'cliente', texto: 'linha 1\nlinha 2', horario: '12:00' }]);
});

test('balões: texto sem horário (separador de dia) é ignorado', () => {
  const p = painelDe(balao('oi', '12:00', R_ESQ), folha('div', 'Hoje'));
  assert.equal(L.baloes(p).length, 1);
});

test('geometria: balão encostado nos dois lados (ambíguo) cai em cliente', () => {
  assert.equal(L.autorPorGeometria({ left: 10, right: 392 }, { left: 0, right: 400 }), 'cliente');
  assert.equal(L.autorPorGeometria({ left: 240, right: 390 }, { left: 0, right: 400 }), 'loja');
});

test('painel vazio → nenhum balão', () => {
  assert.deepEqual(L.baloes(painelDe()), []);
});
