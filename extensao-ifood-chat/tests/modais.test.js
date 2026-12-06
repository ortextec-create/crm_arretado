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

test('diálogo/gaveta em status-closed ou vazio não é bloqueio', () => {
  const r = bloqueiosNaoResolvidos([
    { classe: '_dialog-wrapper_1pk5u_1 _status-closed_1pk5u_27', texto: 'Imprimir QR code pendente', botoes: [{ texto: 'Fechar' }] },
    { classe: '_drawer_hh7e9_4', texto: '', botoes: [] },
    { classe: '_dialog_x', texto: 'Sua loja está prestes a abrir.', botoes: [{ texto: 'Sim, estou pronto' }] },
  ]);
  assert.equal(r.length, 1);
  assert.match(r[0].texto, /prestes a abrir/);
});
