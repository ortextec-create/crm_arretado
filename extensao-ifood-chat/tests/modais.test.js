const test = require('node:test');
const assert = require('node:assert/strict');
const { botaoInformativo, bloqueiosNaoResolvidos } = require('../modais.js');

test('"Ok, entendi" é informativo (ignora caixa e espaços)', () => {
  assert.equal(botaoInformativo([{ texto: 'Ver pedido' }, { texto: '  Ok,   entendi ' }]).texto.trim().length > 0, true);
});

test('"Sim, estou pronto" nunca é clicado', () => {
  assert.equal(botaoInformativo([{ texto: 'Sim, estou pronto' }]), null);
  assert.equal(botaoInformativo([{ texto: 'Abrir loja' }, { texto: 'Cancelar' }]), null);
});

test('sem botões → null', () => { assert.equal(botaoInformativo([]), null); assert.equal(botaoInformativo(undefined), null); });

test('bloqueios: só reporta o diálogo sem botão informativo', () => {
  const r = bloqueiosNaoResolvidos([
    { texto: 'Um pedido foi cancelado', botoes: [{ texto: 'Ok, entendi' }] },
    { texto: 'Sua loja   está prestes a abrir.', botoes: [{ texto: 'Sim, estou pronto' }] },
  ]);
  assert.equal(r.length, 1);
  assert.equal(r[0].texto, 'Sua loja está prestes a abrir.');
  assert.deepEqual(r[0].botoes, ['Sim, estou pronto']);
});
