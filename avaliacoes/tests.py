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


# ─── IA e motor ──────────────────────────────────────────────────────────────

from django.test import override_settings  # noqa: E402

from atendimento.models import TelefoneAlertaAtendimento  # noqa: E402

from . import ia_client  # noqa: E402
from .models import RespostaAvaliacao  # noqa: E402
from .prompt import montar_prompt  # noqa: E402

SAIDA_OK = {'acao': 'responder', 'texto': 'Obrigado pelo carinho, Maria!', 'motivo': 'elogio'}


def resp_http(corpo, status=200):
    r = mock.Mock(status_code=status, text='erro')
    r.json.return_value = corpo
    return r


@override_settings(API_IA='chave')
class IAClientTests(TestCase):
    def _gerar(self, resposta):
        with mock.patch('avaliacoes.ia_client.requests.post', return_value=resposta):
            return ia_client.gerar('s', 'u', modelo='m', timeout=1)

    def test_le_so_os_blocos_de_texto(self):
        corpo = {'stop_reason': 'end_turn', 'content': [
            {'type': 'thinking', 'thinking': ''},
            {'type': 'text', 'text': '{"acao":"responder","texto":"oi","motivo":"m"}'}]}
        self.assertEqual(self._gerar(resp_http(corpo))['texto'], 'oi')

    def test_falhas_viram_erro_proprio(self):
        ruins = [
            resp_http({}, status=500),
            resp_http({'stop_reason': 'max_tokens', 'content': []}),
            resp_http({'stop_reason': 'refusal', 'content': []}),
            resp_http({'stop_reason': 'end_turn', 'content': [{'type': 'text', 'text': 'não é json'}]}),
        ]
        for r in ruins:
            with self.assertRaises(ia_client.IAAvaliacaoError):
                self._gerar(r)

    @override_settings(API_IA='')
    def test_sem_chave(self):
        with self.assertRaises(ia_client.IAAvaliacaoError):
            ia_client.gerar('s', 'u', modelo='m', timeout=1)


class MotorBase(Base):
    def setUp(self):
        super().setUp()
        self.cfg = ConfiguracaoAvaliacoes.get(self.empresa)
        self.cfg.modo = 'sugestao'
        self.cfg.save()
        self.ifood = mock.patch('avaliacoes.servico.IFoodClient').start()
        self.ia = mock.patch('avaliacoes.servico.ia_client.gerar', return_value=dict(SAIDA_OK)).start()
        self.whats = mock.patch('avaliacoes.servico.notificar', return_value=True).start()
        self.addCleanup(mock.patch.stopall)

    def criar(self, rid='r1', **kw):
        sincronizar_config(self.config, cliente=ClienteFalso([item(rid, **kw)]))
        return AvaliacaoIFood.objects.get(review_id=rid)

    def rodar(self, **kw):
        r = servico.processar_empresa(self.cfg, **kw)
        return r


class MotorTests(MotorBase):
    def test_sugestao_nao_publica(self):
        av = self.criar()
        self.assertEqual(self.rodar()['geradas'], 1)
        av.refresh_from_db()
        self.assertEqual(av.situacao, 'sugerida')
        self.ifood.return_value.responder_avaliacao.assert_not_called()

    def test_automatico_publica_reaproveitando_a_sugestao_com_assinatura(self):
        self.cfg.modo, self.cfg.assinatura = 'automatico', 'Equipe {loja}'
        self.cfg.save()
        av = self.criar()
        self.rodar()
        r = av.respostas.get()
        self.assertEqual((r.status, r.origem, r.envio_automatico), ('enviada', 'ia', True))
        self.assertEqual(r.texto, f'{SAIDA_OK["texto"]} Equipe {self.empresa.nome}')

    def test_trocar_de_modo_nao_publica_a_fila_antiga(self):
        self.criar()
        self.rodar()
        self.cfg.modo = 'automatico'
        self.rodar()
        self.ifood.return_value.responder_avaliacao.assert_not_called()

    def test_pode_enviar_sozinho(self):
        resposta = RespostaAvaliacao(acao_ia='responder')
        casos = [('sugestao', 5, False), ('auto_positivas', 4, True), ('auto_positivas', 3, False),
                 ('automatico', 3, True), ('automatico', 2, False), ('desligado', 5, False)]
        for modo, nota, esperado in casos:
            self.cfg.modo = modo
            self.assertEqual(servico.pode_enviar_sozinho(AvaliacaoIFood(nota=nota), resposta, self.cfg), esperado,
                             (modo, nota))
        self.assertFalse(servico.pode_enviar_sozinho(AvaliacaoIFood(nota=5), RespostaAvaliacao(acao_ia='revisar'),
                                                     self.cfg))

    def test_compensacao_vai_para_revisao_mesmo_em_automatico(self):
        self.cfg.modo = 'automatico'
        self.ia.return_value = {'acao': 'responder', 'texto': 'Vamos mandar um cupom para você!', 'motivo': ''}
        av = self.criar()
        self.rodar()
        av.refresh_from_db()
        self.assertEqual(av.situacao, 'revisar')
        self.ifood.return_value.responder_avaliacao.assert_not_called()

    def test_duas_falhas_viram_revisar(self):
        self.ia.side_effect = ia_client.IAAvaliacaoError('timeout')
        av = self.criar()
        self.rodar()
        av.refresh_from_db()
        self.assertEqual((av.situacao, av.tentativas_ia), ('aguardando_ia', 1))
        self.rodar()
        av.refresh_from_db()
        self.assertEqual((av.situacao, av.tentativas_ia), ('revisar', 2))

    def test_texto_invalido_conta_como_falha(self):
        self.ia.return_value = {'acao': 'responder', 'texto': 'oi', 'motivo': ''}
        av = self.criar()
        self.rodar()
        av.refresh_from_db()
        self.assertEqual(av.tentativas_ia, 1)
        self.assertFalse(av.respostas.exists())

    def test_expira(self):
        av = self.criar(dias=6)
        self.assertEqual(self.rodar()['expiradas'], 1)
        av.refresh_from_db()
        self.assertEqual(av.situacao, 'expirada')
        self.ia.assert_not_called()

    def test_alerta_sai_uma_vez_e_agrupado(self):
        TelefoneAlertaAtendimento.objects.create(numero='86999999999')
        self.criar('a', dias=4.5)
        self.criar('b', dias=4.5)
        self.assertEqual(self.rodar()['alertadas'], 2)
        self.assertEqual(self.rodar()['alertadas'], 0)
        self.whats.assert_called_once()

    def test_dry_run_nao_grava_nem_envia(self):
        self.cfg.modo = 'automatico'
        av = self.criar()
        linhas = []
        self.rodar(dry_run=True, saida=linhas.append)
        av.refresh_from_db()
        self.assertEqual(av.situacao, 'aguardando_ia')
        self.assertFalse(RespostaAvaliacao.objects.exists())
        self.assertEqual(len(linhas), 1)
        self.ifood.return_value.responder_avaliacao.assert_not_called()

    def test_prompt_so_leva_o_primeiro_nome(self):
        system, usuario = montar_prompt(self.criar(), self.cfg)
        self.assertIn('Maria', usuario)
        self.assertNotIn('Souza', system + usuario)


class FilaEndpointTests(MotorBase):
    def setUp(self):
        super().setUp()
        self.user = self._usuario('admin', 'a@a.com')
        self.c = self._cliente(self.user)

    def _usuario(self, role, email):
        u = Usuario(name='Pessoa', email=email, role=role)
        u.set_password('x')
        u.auth_token = gerar_token()
        u.save()
        u.empresas.add(self.empresa)
        return u

    def _cliente(self, user):
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=f'Token {user.auth_token}')
        return c

    def post(self, av, acao, dados=None):
        return self.c.post(f'/api/v1/avaliacoes/avaliacoes/{av.pk}/{acao}/', dados or {}, format='json')

    def sugerida(self):
        av = self.criar()
        self.rodar()
        return av

    def test_aprovar_sem_texto_usa_a_sugestao(self):
        av = self.sugerida()
        r = self.post(av, 'aprovar')
        self.assertEqual((r.status_code, r.data['situacao']), (200, 'respondida'))
        resposta = av.respostas.get()
        self.assertEqual((resposta.origem, resposta.autor, resposta.envio_automatico), ('ia', self.user, False))

    def test_aprovar_editado_grava_resposta_humana(self):
        av = self.sugerida()
        self.post(av, 'aprovar', {'texto': 'Muito obrigado pela visita!'})
        self.assertEqual(av.respostas.get(status='enviada').origem, 'humano')

    def test_aprovar_invalido_400_e_terminal_409(self):
        av = self.sugerida()
        self.assertEqual(self.post(av, 'aprovar', {'texto': 'oi'}).status_code, 400)
        self.post(av, 'aprovar')
        self.assertEqual(self.post(av, 'aprovar').status_code, 409)

    def test_reenvio_depois_de_falha_nao_duplica_assinatura(self):
        self.cfg.assinatura = 'Equipe {loja}'
        self.cfg.save()
        av = self.sugerida()
        envio = self.ifood.return_value.responder_avaliacao
        envio.side_effect = IFoodAPIError('x', status_code=500, response=mock.Mock(text='erro'))
        self.assertEqual(self.post(av, 'aprovar').status_code, 502)
        envio.side_effect = None
        self.assertEqual(self.post(av, 'aprovar').status_code, 200)
        self.assertEqual(envio.call_args[0][1].count('Equipe'), 1)

    def test_regerar_limitado_a_3(self):
        av = self.sugerida()
        for _ in range(3):
            self.assertEqual(self.post(av, 'regerar').status_code, 200)
        self.assertEqual(self.post(av, 'regerar').status_code, 409)
        self.assertEqual(av.respostas.filter(status='sugerida').count(), 1)

    def test_regerar_com_ia_fora_502(self):
        av = self.sugerida()
        self.ia.side_effect = ia_client.IAAvaliacaoError('x')
        self.assertEqual(self.post(av, 'regerar').status_code, 502)
        self.assertEqual(av.respostas.get().status, 'sugerida')

    def test_descartar_audita(self):
        av = self.sugerida()
        self.assertEqual(self.post(av, 'descartar', {'motivo': 'teste'}).data['situacao'], 'ignorada')
        self.assertTrue(LogAuditoria.objects.filter(acao='avaliacao_descartada').exists())

    def test_resumo_e_lista_com_sugestao(self):
        self.sugerida()
        self.assertEqual(self.c.get('/api/v1/avaliacoes/resumo/').data['na_fila'], 1)
        item_lista = self.c.get('/api/v1/avaliacoes/avaliacoes/').data[0]
        self.assertEqual(item_lista['sugestao']['texto'], SAIDA_OK['texto'])

    def test_empresa_de_outro_usuario_nao_aparece(self):
        outra = Empresa.objects.create(nome='Outra')
        c = self._cliente(self._usuario('atendente', 'b@b.com'))
        self.assertEqual(c.get(f'/api/v1/avaliacoes/avaliacoes/?empresa={outra.pk}').status_code, 404)

    def test_sem_delete(self):
        av = self.criar()
        self.assertEqual(self.c.delete(f'/api/v1/avaliacoes/avaliacoes/{av.pk}/').status_code, 405)


from auditoria.models import LogAuditoria  # noqa: E402
