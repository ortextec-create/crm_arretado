from datetime import timedelta
from unittest import mock

from django.test import TestCase
from django.utils import timezone

from empresas.models import Empresa
from ifood.ifood_client import IFoodAPIError
from ifood.models import ConfiguracaoIFood

from .models import AvaliacaoIFood, ConfiguracaoAvaliacoes
from .sincronizacao import situacao_inicial, sincronizar, sincronizar_config


def item(rid, *, comment='Muito bom', status='NOT_REPLIED', replies=None, score=5.0, dias=1, order='o-' ):
    criada = (timezone.now() - timedelta(days=dias)).strftime('%Y-%m-%dT%H:%M:%S.%fZ')
    d = {'id': rid, 'score': score, 'status': status, 'replies': replies or [], 'createdAt': criada,
         'visibility': 'PUBLIC', 'order': {'id': order + rid, 'shortId': '1234'}}
    if comment is not None:
        d['comment'] = comment
    return d


class ClienteFalso:
    def __init__(self, itens, por_pagina=2, detalhe_falha=False):
        self.itens, self.por_pagina, self.detalhe_falha = itens, por_pagina, detalhe_falha
        self.chamadas_detalhe = []

    def listar_avaliacoes(self, **p):
        pg = p['page']
        fatia = self.itens[(pg - 1) * self.por_pagina: pg * self.por_pagina]
        paginas = -(-len(self.itens) // self.por_pagina)
        return {'page': pg, 'reviews': fatia, 'total': len(self.itens), 'pageCount': paginas}

    def obter_avaliacao(self, rid):
        self.chamadas_detalhe.append(rid)
        if self.detalhe_falha:
            raise IFoodAPIError('boom', status_code=500)
        return {'customerName': 'Maria Souza', 'questions': [{'type': 'RATING'}]}


class Base(TestCase):
    def setUp(self):
        self.empresa = Empresa.get_padrao() or Empresa.objects.create(nome='Loja', padrao=True)
        self.config = ConfiguracaoIFood.objects.create(
            empresa=self.empresa, client_id='x', client_secret='y', merchant_id='m1',
        )


class SituacaoInicialTests(TestCase):
    def test_cada_caso(self):
        self.assertEqual(situacao_inicial(item('a', comment=None, status='PUBLISHED')), 'sem_comentario')
        self.assertEqual(situacao_inicial(item('b', comment='  ')), 'sem_comentario')
        self.assertEqual(situacao_inicial(item('c', status='PUBLISHED')), 'respondida_fora')
        self.assertEqual(situacao_inicial(item('d', replies=[{'text': 'ok'}])), 'respondida_fora')
        self.assertEqual(situacao_inicial(item('e')), 'aguardando_ia')
        self.assertEqual(situacao_inicial(item('f', status='DISCARDED')), 'ignorada')
        self.assertEqual(situacao_inicial(item('g', status='INVALID', comment=None)), 'ignorada')


class SincronizarTests(Base):
    def test_cria_cada_situacao_e_pagina_ate_o_fim(self):
        itens = [item('1'), item('2', comment=None, status='PUBLISHED'), item('3', status='PUBLISHED'), item('4'), item('5')]
        r = sincronizar_config(self.config, cliente=ClienteFalso(itens))
        self.assertEqual(AvaliacaoIFood.objects.count(), 5)
        self.assertEqual(r['aguardando_ia'], 3)
        self.assertEqual(r['sem_comentario'], 1)
        self.assertEqual(r['respondida_fora'], 1)

    def test_duas_sincronizacoes_nao_duplicam(self):
        cli = ClienteFalso([item('1')])
        sincronizar_config(self.config, cliente=cli)
        sincronizar_config(self.config, cliente=cli)
        self.assertEqual(AvaliacaoIFood.objects.count(), 1)
        self.assertEqual(cli.chamadas_detalhe, ['1'])  # detalhe só na criação

    def test_detalhe_preenche_nome_e_questionario_e_prazo(self):
        sincronizar_config(self.config, cliente=ClienteFalso([item('1')]))
        a = AvaliacaoIFood.objects.get()
        self.assertEqual(a.cliente_nome, 'Maria Souza')
        self.assertEqual(a.questionario, [{'type': 'RATING'}])
        self.assertEqual(a.prazo_resposta_em - a.criada_em_ifood, timedelta(days=5))
        self.assertEqual(str(a.nota), '5.0')

    def test_falha_no_detalhe_nao_impede_gravar(self):
        sincronizar_config(self.config, cliente=ClienteFalso([item('1')], detalhe_falha=True))
        a = AvaliacaoIFood.objects.get()
        self.assertEqual(a.cliente_nome, '')
        self.assertEqual(a.situacao, 'aguardando_ia')

    def test_resposta_pelo_portal_vira_respondida_fora(self):
        sincronizar_config(self.config, cliente=ClienteFalso([item('1')]))
        sincronizar_config(self.config, cliente=ClienteFalso([item('1', status='PUBLISHED', replies=[{'text': 'Obrigado!'}])]))
        a = AvaliacaoIFood.objects.get()
        self.assertEqual(a.situacao, 'respondida_fora')
        self.assertEqual(a.resposta_ifood, 'Obrigado!')

    def test_terminal_nao_muda(self):
        sincronizar_config(self.config, cliente=ClienteFalso([item('1')]))
        AvaliacaoIFood.objects.update(situacao='respondida')
        sincronizar_config(self.config, cliente=ClienteFalso([item('1', status='PUBLISHED')]))
        self.assertEqual(AvaliacaoIFood.objects.get().situacao, 'respondida')

    def test_created_nao_grava_ate_virar_not_replied(self):
        r = sincronizar_config(self.config, cliente=ClienteFalso([item('1', status='CREATED')]))
        self.assertEqual(AvaliacaoIFood.objects.count(), 0)
        self.assertEqual(r['em_processamento'], 1)
        sincronizar_config(self.config, cliente=ClienteFalso([item('1')]))
        self.assertEqual(AvaliacaoIFood.objects.get().situacao, 'aguardando_ia')

    def test_removida_depois_vira_ignorada(self):
        sincronizar_config(self.config, cliente=ClienteFalso([item('1')]))
        sincronizar_config(self.config, cliente=ClienteFalso([item('1', status='DISCARDED')]))
        self.assertEqual(AvaliacaoIFood.objects.get().situacao, 'ignorada')

    def test_dry_run_nao_grava(self):
        sincronizar_config(self.config, cliente=ClienteFalso([item('1')]), dry_run=True)
        self.assertEqual(AvaliacaoIFood.objects.count(), 0)


class SincronizarEmpresasTests(Base):
    def test_desligada_por_padrao(self):
        self.assertEqual(sincronizar(), {})

    def test_403_grava_erro_e_nao_para_as_outras(self):
        cfg = ConfiguracaoAvaliacoes.get(self.empresa)
        cfg.sincronizacao_ativa = True
        cfg.save()
        with mock.patch('avaliacoes.sincronizacao.IFoodClient') as C:
            C.return_value.listar_avaliacoes.side_effect = IFoodAPIError('x', status_code=403)
            r = sincronizar()
        cfg.refresh_from_db()
        self.assertIn('403', cfg.ultimo_erro_sincronizacao)
        self.assertIn('erro', r[self.config.pk])
        self.assertIsNone(cfg.ultima_sincronizacao_em)

    def test_sucesso_limpa_erro(self):
        cfg = ConfiguracaoAvaliacoes.get(self.empresa)
        cfg.sincronizacao_ativa, cfg.ultimo_erro_sincronizacao = True, 'velho'
        cfg.save()
        with mock.patch('avaliacoes.sincronizacao.IFoodClient', return_value=ClienteFalso([item('1')])):
            sincronizar()
        cfg.refresh_from_db()
        self.assertEqual(cfg.ultimo_erro_sincronizacao, '')
        self.assertIsNotNone(cfg.ultima_sincronizacao_em)
