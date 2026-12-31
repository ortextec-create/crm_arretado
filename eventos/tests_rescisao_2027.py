import datetime
from decimal import Decimal

from django.test import SimpleTestCase
from django.utils import timezone

from eventos.models import ConfiguracaoContrato, Contrato, Evento, RescisaoEvento
from eventos.rescisao import calcular_acerto
from financeiro.models import ContaPagar

from .tests_adiamento import BaseAdiamento

D = Decimal


class AcertoTests(SimpleTestCase):
    def acerto(self, desfecho='rescisao', pago=500, produzido=0, entregue=0):
        r = calcular_acerto(desfecho, D(pago), D(1000), D(30), D(15), D(produzido), D(entregue))
        self.assertEqual(r['multa'] + r['retido'] + r['devolucao'] - r['indenizacao'], D(pago))
        return r['multa'], r['retido'], r['devolucao']

    def test_producao_nao_soma_com_a_multa(self):
        self.assertEqual(self.acerto(produzido=200), (D(300), D(0), D(200)))
        self.assertEqual(self.acerto(produzido=400), (D(300), D(100), D(100)))

    def test_entregue_soma_e_tudo_limitado_ao_pago(self):
        self.assertEqual(self.acerto(entregue=100), (D(300), D(100), D(100)))
        self.assertEqual(self.acerto(pago=200, produzido=900), (D(200), D(0), D(0)))

    def test_demais_desfechos(self):
        self.assertEqual(self.acerto('forca_maior', produzido=120), (D(0), D(120), D(380)))
        self.assertEqual(self.acerto('desistencia'), (D(0), D(0), D(500)))
        self.assertEqual(self.acerto('rescisao_empresa'), (D(0), D(0), D(650)))


class Base2027(BaseAdiamento):
    def ev(self, distancia=False, **kw):
        cfg = ConfiguracaoContrato.get()
        cfg.modelo_contrato = '2027.1'
        cfg.prazo_devolucao_dias = 10
        cfg.save()
        kw.setdefault('pago', 500)
        ev = self.evento(contrato=True, **kw)
        if distancia:
            Contrato.objects.update(celebrado_a_distancia=True)
        return ev

    def remarcar(self, ev, dias, **extra):
        return self.post(ev, 'remarcar', {
            'data_evento': self.nova_data(dias), 'motivo': 'm', 'solicitado_por': 'cliente', **extra,
        })


class RemarcacaoTests(Base2027):
    def test_pouca_antecedencia_cobra_multa_no_saldo(self):
        ev = self.ev(dias=20)
        r = self.remarcar(ev, 60)
        self.assertEqual(r.data['detail'], 'multa_remarcacao')
        r = self.remarcar(ev, 60, confirmar_multa=True)
        self.assertEqual(r.status_code, 200, r.data)
        ev.refresh_from_db()
        self.assertEqual(ev.valor_total, D(1300))
        ev.recalcular_totais()
        self.assertEqual(ev.valor_total, D(1300))
        # segunda multa continua sobre o valor do contrato, sem a primeira
        ev.data_evento = datetime.date.fromisoformat(self.nova_data(20))
        ev.save()
        self.assertEqual(self.remarcar(ev, 70).data['valor_multa'], D(300))

    def test_sem_multa(self):
        for caso, kw, extra in (
            ('antecedência', {'dias': 45}, {}),
            ('pedido da empresa', {'dias': 10}, {'solicitado_por': 'empresa'}),
            ('dispensada', {'dias': 10}, {'dispensar_multa': True}),
        ):
            with self.subTest(caso):
                ev = self.ev(**kw)
                self.assertEqual(self.remarcar(ev, 60, **extra).status_code, 200)
                ev.refresh_from_db()
                self.assertEqual(ev.valor_total, D(1000))

    def test_modelo_2026_nao_cobra(self):
        ev = self.evento(dias=10, contrato=True)
        self.assertEqual(self.remarcar(ev, 60).status_code, 200)


class AdiamentoTests(Base2027):
    def adiar(self, ev):
        return self.post(ev, 'adiar', {'motivo': 'm', 'solicitado_por': 'cliente'})

    def test_antecedencia_minima(self):
        self.assertEqual(self.adiar(self.ev(dias=20)).data['detail'], 'antecedencia_insuficiente')

    def test_uma_vez_e_sem_prorrogacao(self):
        ev = self.ev()
        self.assertEqual(self.adiar(ev).status_code, 200)
        self.assertEqual(self.post(ev, 'adiamento/prorrogar', {'motivo': 'm'}).data['detail'], 'sem_prorrogacao')
        self.assertEqual(self.post(ev, 'retomar', {'data_evento': self.nova_data(120)}).status_code, 200)
        self.assertEqual(self.adiar(ev).data['detail'], 'adiamento_unico')

    def test_rescisao_de_adiado_usa_a_faixa_do_pedido(self):
        ev = self.ev()  # pedido com 90 dias: 15%
        self.adiar(ev)
        r = self.post(ev, 'adiamento/encerrar', {'desfecho': 'rescisao', 'observacao': 'o'})
        self.assertEqual(r.data['detail'], 'use_rescisao')
        r = self.post(ev, 'rescindir', {'desfecho': 'rescisao', 'observacao': 'o'})
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(RescisaoEvento.objects.get().valor_multa, D(150))
        self.assertIsNone(Evento.objects.get(pk=ev.pk).adiamento_vigente)


class RescisaoTests(Base2027):
    def test_cancelar_bloqueado_e_rescisao_gera_devolucao_em_dias_corridos(self):
        ev = self.ev(dias=45)
        self.assertEqual(self.post(ev, 'cancelar').data['detail'], 'use_rescisao')
        sim = self.client.get(f'/api/v1/eventos/{ev.id}/rescisao/simular/').data
        self.assertEqual((sim['multa'], sim['devolucao']), (D(250), D(250)))
        r = self.post(ev, 'rescindir', {'observacao': 'o'})
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data['status'], 'cancelado')
        conta = ContaPagar.objects.get()
        self.assertEqual(conta.valor, D(250))
        self.assertEqual(conta.data_vencimento, timezone.localdate() + datetime.timedelta(days=10))
        self.assertEqual(self.post(ev, 'rescindir', {'observacao': 'o'}).status_code, 400)
        self.assertEqual(ContaPagar.objects.count(), 1)

    def test_desistencia_a_distancia(self):
        ev = self.ev(distancia=True)
        r = self.post(ev, 'rescindir', {'desfecho': 'rescisao', 'observacao': 'o'})
        self.assertEqual(r.data['detail'], 'no_prazo_de_desistencia')
        self.post(ev, 'rescindir', {'desfecho': 'desistencia', 'observacao': 'o'})
        self.assertEqual(ContaPagar.objects.get().valor, D(500))

    def test_desistencia_so_no_prazo(self):
        ev = self.ev(distancia=True)
        Contrato.objects.update(criado_em=timezone.now() - datetime.timedelta(days=8))
        r = self.post(ev, 'rescindir', {'desfecho': 'desistencia', 'observacao': 'o'})
        self.assertEqual(r.data['detail'], 'fora_da_desistencia')

    def test_producao_no_prazo_de_desistencia_pede_confirmacao(self):
        ev = self.ev(distancia=True)
        self.assertEqual(self.post(ev, 'iniciar-producao').data['detail'], 'prazo_desistencia')
        self.assertEqual(self.post(ev, 'iniciar-producao', {'confirmar_desistencia': True}).status_code, 200)

    def test_contrato_emitido_do_orcamento_antes_da_conversao(self):
        ev = self.ev()
        contrato = Contrato.objects.get()
        contrato.orcamento.evento = ev
        contrato.orcamento.save()
        Contrato.objects.update(evento=None)
        self.assertEqual(self.post(ev, 'cancelar').data['detail'], 'use_rescisao')

    def test_modelo_2026_continua_cancelando_direto(self):
        ev = self.evento(contrato=True)
        self.assertEqual(self.post(ev, 'cancelar').status_code, 200)
        self.assertEqual(self.post(self.evento(), 'rescindir', {'observacao': 'o'}).data['detail'], 'sem_contrato_2027')
