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


# ─── Validação de texto, envio e endpoints ───────────────────────────────────

from rest_framework.test import APIClient  # noqa: E402

from usuarios.models import Usuario, gerar_token  # noqa: E402

from . import servico  # noqa: E402
from .validacao import validar_texto  # noqa: E402


class ValidarTextoTests(TestCase):
    def test_limites(self):
        self.assertTrue(validar_texto('curto')[1])
        self.assertTrue(validar_texto('a' * 301)[1])
        self.assertFalse(validar_texto('a' * 300)[1])
        self.assertFalse(validar_texto('Obrigado pelo carinho!')[1])

    def test_rejeita_contato_externo(self):
        for ruim in ['Me chame em www.loja.com.br ok', 'fale com a@b.com sim', 'ligue 86 99999-1234 agora', 'Oi {loja} tudo bem']:
            self.assertTrue(validar_texto(ruim)[1], ruim)

    def test_assinatura_entra_no_limite(self):
        final, erros = validar_texto('Obrigado pelo carinho!', 'Equipe {loja}', 'Arretado')
        self.assertEqual(final, 'Obrigado pelo carinho! Equipe Arretado')
        self.assertFalse(erros)


class EnvioTests(Base):
    def _av(self, **kw):
        cli = ClienteFalso([item('r1')])
        sincronizar_config(self.config, cliente=cli)
        av = AvaliacaoIFood.objects.get()
        for k, v in kw.items():
            setattr(av, k, v)
        av.save()
        return av

    def _patch(self, exc=None):
        m = mock.patch('avaliacoes.servico.IFoodClient')
        C = m.start()
        self.addCleanup(m.stop)
        if exc:
            C.return_value.responder_avaliacao.side_effect = exc
        return C

    def test_sucesso(self):
        av = self._av()
        C = self._patch()
        r = servico.enviar_resposta(av, 'Obrigado pelo carinho!')
        av.refresh_from_db()
        self.assertEqual((r.status, av.situacao), ('enviada', 'respondida'))
        C.return_value.responder_avaliacao.assert_called_once_with('r1', 'Obrigado pelo carinho!')

    def test_texto_invalido_nem_chama_o_ifood(self):
        av = self._av()
        C = self._patch()
        with self.assertRaises(servico.ErroValidacao):
            servico.enviar_resposta(av, 'oi')
        C.return_value.responder_avaliacao.assert_not_called()

    def test_terminal_nao_envia_exceto_homologacao(self):
        av = self._av(situacao='respondida_fora')
        C = self._patch()
        with self.assertRaises(servico.EnvioNaoPermitido):
            servico.enviar_resposta(av, 'Obrigado pelo carinho!')
        C.return_value.responder_avaliacao.assert_not_called()
        servico.enviar_resposta(av, 'Obrigado pelo carinho!', homologacao=True)  # deixa o iFood decidir
        C.return_value.responder_avaliacao.assert_called_once()

    def test_homologacao_deixa_texto_curto_ir_ao_ifood(self):
        av = self._av()
        resp = mock.Mock(text='{"errorMessage":"text too short"}')
        self._patch(IFoodAPIError('x', status_code=400, response=resp))
        with self.assertRaises(servico.ErroIFood) as ctx:
            servico.enviar_resposta(av, 'oi', homologacao=True)
        self.assertEqual(ctx.exception.status_code, 400)
        av.refresh_from_db()
        self.assertEqual(av.situacao, 'falha')
        self.assertEqual(av.respostas.get().status, 'falha')

    def test_409_vira_respondida_fora(self):
        av = self._av()
        self._patch(IFoodAPIError('x', status_code=409, response=mock.Mock(text='conflict')))
        with self.assertRaises(servico.ErroIFood):
            servico.enviar_resposta(av, 'Obrigado pelo carinho!')
        av.refresh_from_db()
        self.assertEqual(av.situacao, 'respondida_fora')


class EndpointTests(Base):
    def setUp(self):
        super().setUp()
        self.user = Usuario(name='Admin', email='a@a.com', role='admin')
        self.user.set_password('x')
        self.user.auth_token = gerar_token()
        self.user.save()
        self.user.empresas.add(self.empresa)
        self.c = APIClient()
        self.c.credentials(HTTP_AUTHORIZATION=f'Token {self.user.auth_token}')

    def test_exige_login(self):
        self.assertEqual(APIClient().get('/api/v1/avaliacoes/avaliacoes/').status_code, 401)

    def test_ao_vivo_some_fora_da_homologacao(self):
        self.assertEqual(self.c.get('/api/v1/avaliacoes/ao-vivo/avaliacoes/').status_code, 404)

    def test_configuracao_expoe_modo_e_audita(self):
        r = self.c.get('/api/v1/avaliacoes/configuracao/')
        self.assertFalse(r.data['modo_homologacao'])
        self.assertFalse(r.data['sincronizacao_ativa'])  # nasce desligada
        self.assertEqual(self.c.patch('/api/v1/avaliacoes/configuracao/', {'prazo_resposta_dias': 9}, format='json').status_code, 400)

    def test_lista_e_responde_texto_invalido_400(self):
        sincronizar_config(self.config, cliente=ClienteFalso([item('r1')]))
        av = AvaliacaoIFood.objects.get()
        self.assertEqual(len(self.c.get('/api/v1/avaliacoes/avaliacoes/').data), 1)
        r = self.c.post(f'/api/v1/avaliacoes/avaliacoes/{av.pk}/responder/', {'texto': 'oi'}, format='json')
        self.assertEqual(r.status_code, 400)

    def test_ao_vivo_devolve_erro_cru_do_ifood(self):
        from django.test import override_settings
        with override_settings(AVALIACOES_MODO_HOMOLOGACAO=True), mock.patch('avaliacoes.views.IFoodClient') as C:
            resp = mock.Mock(text='{"errorMessage":"page size can\'t exceed 50"}')
            resp.json.return_value = {'errorMessage': "page size can't exceed 50"}
            C.return_value._request.side_effect = IFoodAPIError('x', status_code=400, response=resp)
            r = self.c.get('/api/v1/avaliacoes/ao-vivo/avaliacoes/?pageSize=100')
        self.assertEqual(r.data['status_http'], 400)
        self.assertIn('exceed 50', r.data['resposta']['errorMessage'])
        self.assertEqual(r.data['requisicao']['params'], {'pageSize': '100'})
