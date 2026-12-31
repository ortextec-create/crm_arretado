from decimal import Decimal

from django.test import SimpleTestCase

from eventos import extenso
from eventos.models import ConfiguracaoContrato, Contrato
from eventos.pdf_contrato import gerar_pdf_contrato

from .tests_adiamento import BaseAdiamento
from .tests_contrato_snapshot import _texto


class ExtensoTests(SimpleTestCase):
    def test_reais(self):
        casos = {
            '0': 'zero real',
            '1': 'um real',
            '0.01': 'um centavo',
            '100': 'cem reais',
            '101.50': 'cento e um reais e cinquenta centavos',
            '1000': 'mil reais',
            '1500': 'mil e quinhentos reais',
            '1201': 'mil duzentos e um reais',
            '2350.75': 'dois mil trezentos e cinquenta reais e setenta e cinco centavos',
            '1000000': 'um milhão de reais',
        }
        for valor, esperado in casos.items():
            with self.subTest(valor=valor):
                self.assertEqual(extenso.reais(Decimal(valor)), esperado)


class Contrato2027Tests(BaseAdiamento):
    def _emitir(self, modelo):
        cfg = ConfiguracaoContrato.get()
        cfg.modelo_contrato = modelo
        cfg.inscricao_municipal = '731.402-7'
        cfg.multa_inadimplencia_pct = 2
        cfg.prazo_devolucao_dias = 10
        cfg.save()
        self.evento(contrato=True)
        return Contrato.objects.get()

    def test_modelo_novo_nasce_desativado(self):
        self.assertEqual(ConfiguracaoContrato.get().modelo_contrato, Contrato.MODELO_2026)
        self.evento(contrato=True)
        self.assertEqual(Contrato.objects.get().modelo_versao, Contrato.MODELO_2026)

    def test_texto_do_modelo_novo(self):
        contrato = self._emitir(Contrato.MODELO_2027)
        self.assertEqual(contrato.modelo_versao, Contrato.MODELO_2027)
        texto = ' '.join(_texto(gerar_pdf_contrato(contrato)).split())
        for trecho in (
            'em horário a combinar',
            'Inscrição Municipal nº 731.402-7', '(mil reais)', '2% (dois por cento) sobre o valor em atraso',
            '10 (dez) dias corridos', 'somada ao saldo do contrato', 'Cláusula 21ª', 'ANEXO 1',
        ):
            self.assertIn(trecho, texto)

    def test_ativar_modelo_novo_nao_muda_contrato_antigo(self):
        contrato = self._emitir(Contrato.MODELO_2026)
        antes = _texto(gerar_pdf_contrato(contrato))
        cfg = ConfiguracaoContrato.get()
        cfg.modelo_contrato = Contrato.MODELO_2027
        cfg.save()
        self.assertEqual(_texto(gerar_pdf_contrato(Contrato.objects.get())), antes)

    def test_api_nao_ativa_o_modelo(self):
        r = self.client.patch(
            '/api/v1/eventos/configuracao-contrato/1/', {'modelo_contrato': '2027.1'}, format='json',
        )
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(ConfiguracaoContrato.get().modelo_contrato, Contrato.MODELO_2026)
