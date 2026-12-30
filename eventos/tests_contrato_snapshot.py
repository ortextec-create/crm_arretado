from importlib import import_module
from io import BytesIO

from django.apps import apps
from pypdf import PdfReader

from eventos.models import ConfiguracaoContrato, Contrato
from eventos.pdf_contrato import gerar_pdf_contrato

from .tests_adiamento import BaseAdiamento

CNPJ_ANTIGO = '29.977.080/0001-11'
CNPJ_NOVO = '66.577.341/0001-32'


def _texto(pdf):
    return ' '.join(p.extract_text() for p in PdfReader(BytesIO(pdf)).pages)


class ContratoSnapshotTests(BaseAdiamento):
    def _trocar_empresa(self):
        cfg = ConfiguracaoContrato.get()
        cfg.cnpj_contratada = CNPJ_NOVO
        cfg.multa_inadimplencia_pct = 2
        cfg.prazo_devolucao_dias = 10
        cfg.save()

    def test_reimpressao_mantem_empresa_da_emissao(self):
        self.evento(contrato=True)
        self._trocar_empresa()
        contrato = Contrato.objects.get()
        texto = _texto(gerar_pdf_contrato(contrato))
        self.assertIn(CNPJ_ANTIGO, texto)
        self.assertNotIn(CNPJ_NOVO, texto)
        self.assertEqual(contrato.config_emissao().prazo_devolucao_dias, 30)

    def test_contrato_novo_usa_a_configuracao_nova(self):
        self._trocar_empresa()
        self.evento(contrato=True)
        self.assertIn(CNPJ_NOVO, _texto(gerar_pdf_contrato(Contrato.objects.get())))

    def test_modelo_desconhecido_nao_gera_pdf(self):
        self.evento(contrato=True)
        contrato = Contrato.objects.get()
        contrato.modelo_versao = 'x'
        with self.assertRaises(ValueError):
            gerar_pdf_contrato(contrato)

    def test_migration_preenche_contrato_existente(self):
        self.evento(contrato=True)
        antes = _texto(gerar_pdf_contrato(Contrato.objects.get()))
        Contrato.objects.update(dados_emissao={})

        migration = import_module('eventos.migrations.0019_contrato_dados_emissao')
        migration.preencher_contratos_existentes(apps, None)

        contrato = Contrato.objects.get()
        self.assertEqual(contrato.dados_emissao['cnpj_contratada'], CNPJ_ANTIGO)
        self._trocar_empresa()
        self.assertEqual(_texto(gerar_pdf_contrato(contrato)), antes)
