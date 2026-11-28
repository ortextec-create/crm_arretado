from datetime import timedelta
from decimal import Decimal
from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.test import TestCase, TransactionTestCase
from django.utils import timezone
from rest_framework.test import APIClient

from atendimento.models import (
    TelefoneAlertaAtendimento,
    ConfiguracaoAtendimento, ConfiguracaoExtensao, MensagemChat, ModeloMensagemChat, TokenExtensao,
)
from atendimento.render import renderizar
from atendimento.servico import enfileirar
from auditoria.models import LogAuditoria
from empresas.models import Empresa
from ifood.models import ConfiguracaoIFood, ItemPedidoIFood, PedidoIFood
from ifood.polling_worker import EVENTOS_LOGISTICA, _criar_pedido, _processar_evento_pedido
from usuarios.models import Usuario, gerar_token


def _empresa(nome='Outra Loja'):
    return Empresa.objects.create(nome=nome)


def _pedido(empresa=None, order_id='o-1', **kw):
    empresa = empresa or Empresa.get_padrao()
    defaults = dict(
        ifood_order_id=order_id, ifood_merchant_id='m', empresa=empresa, display_id='1234',
        cliente_nome='maria da silva', status='PLACED', ifood_criado_em=timezone.now(),
    )
    defaults.update(kw)
    return PedidoIFood.objects.create(**defaults)


def _ligar(empresa=None, **kw):
    cfg = ConfiguracaoAtendimento.get(empresa or Empresa.get_padrao())
    cfg.chat_ativo = True
    for k, v in kw.items():
        setattr(cfg, k, v)
    cfg.save()
    return cfg


def _usuario(role='admin', email='adm@teste.com'):
    u = Usuario(name='Admin', email=email, role=role)
    u.set_password('x')
    u.auth_token = gerar_token()
    u.save()
    return u


def _client_usuario(u):
    c = APIClient()
    c.credentials(HTTP_AUTHORIZATION=f'Token {u.auth_token}')
    return c


def _client_extensao(token):
    c = APIClient()
    c.credentials(HTTP_X_EXTENSAO_TOKEN=token)
    return c


class ConfiguracaoTests(TestCase):
    def test_nasce_desligada_e_cria_padroes(self):
        cfg = ConfiguracaoAtendimento.get(Empresa.get_padrao())
        self.assertFalse(cfg.chat_ativo)
        self.assertEqual(cfg.modo_ia, 'desligado')
        self.assertEqual(ModeloMensagemChat.objects.filter(empresa=cfg.empresa).count(), 10)
        self.assertFalse(ModeloMensagemChat.objects.get(empresa=cfg.empresa, gatilho='cancelado').ativo)
        self.assertTrue(ModeloMensagemChat.objects.get(empresa=cfg.empresa, gatilho='confirmado').ativo)

    def test_garantir_padroes_nao_sobrescreve_edicao(self):
        emp = Empresa.get_padrao()
        ConfiguracaoAtendimento.get(emp)
        ModeloMensagemChat.objects.filter(empresa=emp, gatilho='confirmado').update(texto='meu texto', ativo=False)
        ConfiguracaoAtendimento.get(emp)
        m = ModeloMensagemChat.objects.get(empresa=emp, gatilho='confirmado')
        self.assertEqual((m.texto, m.ativo), ('meu texto', False))

    def test_textos_padrao_nao_citam_empresa_fixa(self):
        from atendimento.modelos_padrao import MODELOS_PADRAO
        for texto, _ in MODELOS_PADRAO.values():
            self.assertNotIn('Arretado', texto)


class RenderTests(TestCase):
    def test_todas_variaveis(self):
        p = _pedido(previsao_entrega=timezone.now())
        for nome, qtd in [('Bolo', 2), ('Brigadeiro', 1), ('Torta', 3), ('Pudim', 1)]:
            ItemPedidoIFood.objects.create(pedido=p, nome=nome, quantidade=qtd)
        r = renderizar('{loja}|{nome}|{primeiro_nome}|{pedido}|{itens_resumo}|{previsao}|{minutos_atraso}', p, {'minutos_atraso': 12})
        loja, nome, primeiro, num, itens, prev, atraso = r.split('|')
        self.assertEqual(loja, p.empresa.nome)
        self.assertEqual((nome, primeiro, num), ('maria da silva', 'Maria', '1234'))
        self.assertEqual(itens, '2x Bolo, 1x Brigadeiro e mais 2')
        self.assertRegex(prev, r'^\d\d:\d\d$')
        self.assertEqual(atraso, '12')

    def test_variavel_desconhecida_previsao_nula_e_nome_vazio(self):
        p = _pedido(cliente_nome='', previsao_entrega=None)
        r = renderizar('{xpto} {primeiro_nome} {previsao} [{minutos_atraso}]', p)
        self.assertEqual(r, '{xpto} cliente em breve []')

    def test_valor_com_chaves_nao_e_resubstituido(self):
        p = _pedido(cliente_nome='{pedido}')
        self.assertEqual(renderizar('{nome}', p), '{pedido}')


class SignalTests(TestCase):
    def setUp(self):
        self.emp = Empresa.get_padrao()

    def test_chat_desligado_nao_cria(self):
        p = _pedido(status='CONFIRMED')
        p.save()
        self.assertEqual(MensagemChat.objects.count(), 0)

    def test_uma_mensagem_por_gatilho_mesmo_com_varios_saves(self):
        _ligar()
        p = _pedido(status='CONFIRMED')
        for _ in range(4):
            p.save()
            p.save(update_fields=['atualizado_em'])
        msgs = MensagemChat.objects.filter(pedido=p)
        self.assertEqual(msgs.count(), 1)
        m = msgs.get()
        self.assertEqual((m.gatilho, m.status, m.origem, m.direcao), ('confirmado', 'pendente', 'automatico', 'saida'))
        self.assertIn('Maria', m.texto)
        self.assertIsNotNone(m.expira_em)

    def test_mapeamento_de_status_e_pronto_por_tipo(self):
        _ligar()
        casos = [
            ('PREPARATION_STARTED', 'DELIVERY', 'em_preparo'),
            ('READY_TO_PICKUP', 'TAKEOUT', 'pronto_retirada'),
            ('READY_TO_PICKUP', 'DELIVERY', 'pronto_entrega'),
            ('DISPATCHED', 'DELIVERY', 'saiu_entrega'),
            ('CONCLUDED', 'DELIVERY', 'concluido'),
        ]
        for i, (st, tp, gat) in enumerate(casos):
            p = _pedido(order_id=f'x{i}', status=st, order_type=tp)
            self.assertEqual(list(MensagemChat.objects.filter(pedido=p).values_list('gatilho', flat=True)), [gat])

    def test_placed_e_negociacao_nao_geram(self):
        _ligar()
        _pedido(order_id='a', status='PLACED')
        _pedido(order_id='b', status='CANCELLATION_REQUESTED')
        self.assertEqual(MensagemChat.objects.count(), 0)

    def test_modelo_inativo_nao_cria(self):
        _ligar()
        ModeloMensagemChat.objects.filter(empresa=self.emp, gatilho='confirmado').update(ativo=False)
        _pedido(status='CONFIRMED')
        self.assertEqual(MensagemChat.objects.count(), 0)

    def test_cancelado_inativo_por_padrao(self):
        _ligar()
        _pedido(status='CANCELLED')
        self.assertEqual(MensagemChat.objects.count(), 0)

    def test_fora_da_janela_nao_cria(self):
        _ligar(janela_maxima_horas=6)
        _pedido(status='CONFIRMED', ifood_criado_em=timezone.now() - timedelta(hours=7))
        self.assertEqual(MensagemChat.objects.count(), 0)

    def test_cancelled_cancela_pendentes_exceto_a_de_cancelado(self):
        _ligar()
        ModeloMensagemChat.objects.filter(empresa=self.emp, gatilho='cancelado').update(ativo=True)
        p = _pedido(status='CONFIRMED')
        self.assertEqual(MensagemChat.objects.get(pedido=p).status, 'pendente')
        p.status = 'CANCELLED'
        p.save()
        self.assertEqual(MensagemChat.objects.get(pedido=p, gatilho='confirmado').status, 'cancelada')
        self.assertEqual(MensagemChat.objects.get(pedido=p, gatilho='cancelado').status, 'pendente')

    def test_texto_e_snapshot(self):
        _ligar()
        p = _pedido(status='CONFIRMED')
        ModeloMensagemChat.objects.filter(empresa=self.emp, gatilho='confirmado').update(texto='OUTRO')
        self.assertIn('Maria', MensagemChat.objects.get(pedido=p).texto)

    def test_falha_do_servico_nunca_quebra_o_save(self):
        _ligar()
        with patch('atendimento.servico.enfileirar', side_effect=RuntimeError('boom')):
            p = _pedido(status='CONFIRMED')
        self.assertEqual(PedidoIFood.objects.get(pk=p.pk).status, 'CONFIRMED')


class EnfileirarTests(TestCase):
    def test_manual_pula_modelo_janela_e_unicidade(self):
        p = _pedido(ifood_criado_em=timezone.now() - timedelta(days=3))
        a = enfileirar(p, 'manual', origem='manual', texto='oi')
        b = enfileirar(p, 'manual', origem='manual', texto='oi de novo')
        self.assertIsNotNone(a)
        self.assertIsNotNone(b)
        self.assertIsNone(a.expira_em)

    def test_texto_vazio_manual_devolve_none(self):
        self.assertIsNone(enfileirar(_pedido(), 'manual', origem='manual', texto='  '))

    def test_automatico_duplicado_devolve_none(self):
        _ligar()
        p = _pedido()
        self.assertIsNotNone(enfileirar(p, 'confirmado'))
        self.assertIsNone(enfileirar(p, 'confirmado'))


class ExtensaoAPITests(TestCase):
    def setUp(self):
        self.emp = Empresa.get_padrao()
        self.outra = _empresa()
        _ligar(self.emp)
        self.tok, self.raw = TokenExtensao.criar('Caixa', [self.emp])
        self.api = _client_extensao(self.raw)

    def _msg(self, pedido=None, texto='oi', **kw):
        pedido = pedido or _pedido(order_id=f'p{MensagemChat.objects.count()}')
        return MensagemChat.objects.create(
            empresa=pedido.empresa, pedido=pedido, gatilho='manual', origem='manual', texto=texto, **kw)

    def test_token_puro_nunca_gravado(self):
        self.assertNotEqual(self.tok.token_hash, self.raw)
        self.assertEqual(len(self.tok.token_hash), 64)
        self.assertEqual(self.tok.prefixo, self.raw[:8])

    def test_sem_token_invalido_e_revogado_dao_401(self):
        self.assertEqual(APIClient().post('/api/v1/atendimento/extensao/fila/reservar/').status_code, 401)
        self.assertEqual(_client_extensao('lixo').post('/api/v1/atendimento/extensao/fila/reservar/').status_code, 401)
        self.tok.ativo = False
        self.tok.save()
        self.assertEqual(self.api.post('/api/v1/atendimento/extensao/fila/reservar/').status_code, 401)

    def test_token_de_usuario_nao_serve_na_extensao(self):
        u = _usuario()
        r = _client_usuario(u).get('/api/v1/atendimento/extensao/config/')
        self.assertIn(r.status_code, (401, 403))

    def test_config_da_extensao(self):
        cfg = ConfiguracaoExtensao.get()
        cfg.seletores = {'messageInput': 'textarea.x'}
        cfg.save()
        r = self.api.get('/api/v1/atendimento/extensao/config/')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data['seletores'], {'messageInput': 'textarea.x'})
        self.assertEqual(r.data['intervalo_segundos'], 5)

    def test_heartbeat_grava_diagnostico(self):
        r = self.api.post('/api/v1/atendimento/extensao/heartbeat/',
                          {'versao': '1.0.0', 'aba_ok': True, 'seletores_ok': {'messageInput': True}, 'url': 'https://g'},
                          format='json')
        self.assertEqual(r.status_code, 204)
        self.tok.refresh_from_db()
        self.assertEqual(self.tok.versao_extensao, '1.0.0')
        self.assertTrue(self.tok.ultimo_diagnostico['seletores_ok']['messageInput'])
        self.assertIsNotNone(self.tok.ultimo_heartbeat)

    def test_reservar_fila_vazia_204(self):
        self.assertEqual(self.api.post('/api/v1/atendimento/extensao/fila/reservar/').status_code, 204)

    def test_reservar_mais_antiga_primeiro_e_nunca_repete(self):
        a = self._msg(texto='primeira')
        b = self._msg(texto='segunda')
        r1 = self.api.post('/api/v1/atendimento/extensao/fila/reservar/')
        r2 = self.api.post('/api/v1/atendimento/extensao/fila/reservar/')
        r3 = self.api.post('/api/v1/atendimento/extensao/fila/reservar/')
        self.assertEqual((r1.data['id'], r2.data['id'], r3.status_code), (a.id, b.id, 204))
        self.assertEqual(r1.data['display_id'], '1234')
        self.assertEqual(r1.data['ifood_order_id'], a.pedido.ifood_order_id)
        a.refresh_from_db()
        self.assertEqual((a.status, a.tentativas), ('enviando', 1))
        self.assertIsNotNone(a.reservado_em)

    def test_token_nao_ve_fila_de_outra_empresa(self):
        _ligar(self.outra)
        self._msg(pedido=_pedido(self.outra, order_id='x'))
        self.assertEqual(self.api.post('/api/v1/atendimento/extensao/fila/reservar/').status_code, 204)

    def test_lease_vencido_vira_incerta_e_nao_volta(self):
        m = self._msg()
        self.assertEqual(self.api.post('/api/v1/atendimento/extensao/fila/reservar/').status_code, 200)
        MensagemChat.objects.filter(pk=m.pk).update(reservado_em=timezone.now() - timedelta(seconds=500))
        self.assertEqual(self.api.post('/api/v1/atendimento/extensao/fila/reservar/').status_code, 204)
        m.refresh_from_db()
        self.assertEqual(m.status, 'incerta')
        self.assertEqual(self.api.post('/api/v1/atendimento/extensao/fila/reservar/').status_code, 204)
        m.refresh_from_db()
        self.assertEqual(m.status, 'incerta')

    def test_pendente_vencida_vira_expirada(self):
        m = self._msg(expira_em=timezone.now() - timedelta(minutes=1))
        self.assertEqual(self.api.post('/api/v1/atendimento/extensao/fila/reservar/').status_code, 204)
        m.refresh_from_db()
        self.assertEqual(m.status, 'expirada')

    def test_resultado_ok_e_falha(self):
        a = self._msg()
        b = self._msg()
        self.api.post('/api/v1/atendimento/extensao/fila/reservar/')
        self.api.post('/api/v1/atendimento/extensao/fila/reservar/')
        r = self.api.post(f'/api/v1/atendimento/extensao/fila/{a.id}/resultado/', {'ok': True, 'passos': ['abriu', 'enviou']}, format='json')
        self.assertEqual(r.status_code, 204)
        r = self.api.post(f'/api/v1/atendimento/extensao/fila/{b.id}/resultado/', {'ok': False, 'erro': 'modo_seguro', 'passos': ['x']}, format='json')
        self.assertEqual(r.status_code, 204)
        a.refresh_from_db()
        b.refresh_from_db()
        self.assertEqual((a.status, a.passos), ('enviada', ['abriu', 'enviou']))
        self.assertIsNotNone(a.enviado_em)
        self.assertEqual((b.status, b.erro), ('falha', 'modo_seguro'))

    def test_resultado_fora_de_enviando_409_e_outra_empresa_404(self):
        a = self._msg()
        r = self.api.post(f'/api/v1/atendimento/extensao/fila/{a.id}/resultado/', {'ok': True}, format='json')
        self.assertEqual(r.status_code, 409)
        _ligar(self.outra)
        alheia = self._msg(pedido=_pedido(self.outra, order_id='z'))
        r = self.api.post(f'/api/v1/atendimento/extensao/fila/{alheia.id}/resultado/', {'ok': True}, format='json')
        self.assertEqual(r.status_code, 404)

    # ── Nova tentativa automática (falha ANTES de enviar) ─────────────────────

    URL_RES = '/api/v1/atendimento/extensao/fila/{}/resultado/'
    URL_RESERVAR = '/api/v1/atendimento/extensao/fila/reservar/'

    def _falhar(self, m, erro='painel_nao_abriu', passos=None):
        r = self.api.post(self.URL_RES.format(m.id), {'ok': False, 'erro': erro, 'passos': passos or ['p']}, format='json')
        self.assertEqual(r.status_code, 204)
        m.refresh_from_db()

    def test_falha_pre_envio_volta_para_pendente_so_depois_do_intervalo(self):
        m = self._msg()
        self.api.post(self.URL_RESERVAR)
        antes = timezone.now()
        self._falhar(m)
        self.assertEqual(m.status, 'pendente')
        self.assertGreaterEqual(m.proxima_tentativa_em, antes + timedelta(seconds=29))
        self.assertEqual(self.api.post(self.URL_RESERVAR).status_code, 204)  # ainda no intervalo
        MensagemChat.objects.filter(pk=m.pk).update(proxima_tentativa_em=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.api.post(self.URL_RESERVAR).status_code, 200)
        m.refresh_from_db()
        self.assertEqual((m.status, m.tentativas), ('enviando', 2))

    def test_intervalo_cresce_e_para_em_max_tentativas(self):
        m = self._msg()
        intervalos = []
        for n in range(1, 4):
            self.api.post(self.URL_RESERVAR)
            self._falhar(m, passos=[f'a{n}'])
            if m.status == 'pendente':
                intervalos.append((m.proxima_tentativa_em - timezone.now()).total_seconds())
                MensagemChat.objects.filter(pk=m.pk).update(proxima_tentativa_em=None)
        self.assertEqual((m.status, m.tentativas), ('falha', 3))
        self.assertIsNone(m.proxima_tentativa_em)
        self.assertEqual(len(intervalos), 2)
        self.assertLess(intervalos[0], 31)
        self.assertGreater(intervalos[1], 80)
        # passos acumulados (concatenados, não sobrescritos)
        self.assertEqual([p for p in m.passos if not p.startswith('──')], ['a1', 'a2', 'a3'])

    def test_max_tentativas_configuravel(self):
        cfg = ConfiguracaoExtensao.get()
        cfg.max_tentativas = 1
        cfg.save()
        m = self._msg()
        self.api.post(self.URL_RESERVAR)
        self._falhar(m)
        self.assertEqual(m.status, 'falha')

    def test_nao_volta_se_expirou(self):
        m = self._msg(expira_em=timezone.now() + timedelta(minutes=5))
        self.api.post(self.URL_RESERVAR)
        MensagemChat.objects.filter(pk=m.pk).update(expira_em=timezone.now() - timedelta(seconds=1))
        self._falhar(m)
        self.assertEqual(m.status, 'falha')

    def test_erros_fora_da_lista_nunca_voltam(self):
        for erro in ('excecao', 'modo_seguro', 'lease_vencido', 'qualquer_coisa'):
            m = self._msg()
            self.api.post(self.URL_RESERVAR)
            self._falhar(m, erro=erro)
            self.assertEqual(m.status, 'falha', erro)

    def test_incerta_por_lease_nunca_volta(self):
        m = self._msg()
        self.api.post(self.URL_RESERVAR)
        MensagemChat.objects.filter(pk=m.pk).update(reservado_em=timezone.now() - timedelta(seconds=500))
        self.assertEqual(self.api.post(self.URL_RESERVAR).status_code, 204)
        m.refresh_from_db()
        self.assertEqual(m.status, 'incerta')
        r = self.api.post(self.URL_RES.format(m.id), {'ok': False, 'erro': 'painel_nao_abriu'}, format='json')
        self.assertEqual(r.status_code, 409)

    def test_sucesso_na_segunda_tentativa_limpa_proxima(self):
        m = self._msg()
        self.api.post(self.URL_RESERVAR)
        self._falhar(m)
        MensagemChat.objects.filter(pk=m.pk).update(proxima_tentativa_em=None)
        self.api.post(self.URL_RESERVAR)
        self.api.post(self.URL_RES.format(m.id), {'ok': True, 'passos': ['ok']}, format='json')
        m.refresh_from_db()
        self.assertEqual(m.status, 'enviada')
        self.assertEqual(m.erro, '')
        self.assertIsNone(m.proxima_tentativa_em)


class ReservarConcorrenciaTests(TransactionTestCase):
    """Em Postgres o skip_locked garante; aqui garantimos o contrato sequencial de 2 extensões."""

    def test_duas_extensoes_nunca_pegam_a_mesma(self):
        emp = Empresa.get_padrao()
        _, raw1 = TokenExtensao.criar('A', [emp])
        _, raw2 = TokenExtensao.criar('B', [emp])
        p = _pedido()
        m = MensagemChat.objects.create(empresa=emp, pedido=p, gatilho='manual', origem='manual', texto='x')
        r1 = _client_extensao(raw1).post('/api/v1/atendimento/extensao/fila/reservar/')
        r2 = _client_extensao(raw2).post('/api/v1/atendimento/extensao/fila/reservar/')
        self.assertEqual((r1.status_code, r1.data['id'], r2.status_code), (200, m.id, 204))


class CrmAPITests(TestCase):
    def setUp(self):
        self.emp = Empresa.get_padrao()
        self.admin = _usuario()
        self.api = _client_usuario(self.admin)

    def test_exige_login(self):
        for url in ['configuracao/', 'modelos/', 'mensagens/', 'status-extensao/', 'tokens/', 'configuracao-extensao/']:
            self.assertEqual(APIClient().get(f'/api/v1/atendimento/{url}').status_code, 401, url)

    def test_configuracao_patch_audita(self):
        r = self.api.patch('/api/v1/atendimento/configuracao/', {'chat_ativo': True, 'janela_maxima_horas': 4}, format='json')
        self.assertEqual(r.status_code, 200)
        self.assertTrue(ConfiguracaoAtendimento.get(self.emp).chat_ativo)
        self.assertTrue(LogAuditoria.objects.filter(acao='config_atendimento_alterada').exists())

    def test_modelos_lista_garante_padroes_patch_e_sem_delete(self):
        r = self.api.get('/api/v1/atendimento/modelos/')
        self.assertEqual(len(r.data), 10)
        mid = next(m['id'] for m in r.data if m['gatilho'] == 'confirmado')
        r = self.api.patch(f'/api/v1/atendimento/modelos/{mid}/', {'texto': 'Novo {pedido}', 'ativo': False}, format='json')
        self.assertEqual(r.status_code, 200)
        self.assertTrue(LogAuditoria.objects.filter(acao='modelo_atendimento_alterado').exists())
        self.assertEqual(self.api.delete(f'/api/v1/atendimento/modelos/{mid}/').status_code, 405)
        r = self.api.patch(f'/api/v1/atendimento/modelos/{mid}/', {'gatilho': 'cancelado'}, format='json')
        self.assertEqual(ModeloMensagemChat.objects.get(pk=mid).gatilho, 'confirmado')

    def test_preview_ficticio_e_com_pedido(self):
        r = self.api.post('/api/v1/atendimento/modelos/preview/', {'texto': 'Oi {primeiro_nome} #{pedido} {itens_resumo}'}, format='json')
        self.assertEqual(r.data['renderizado'], 'Oi Maria #1234 2x Bolo de pote, 1x Brigadeiro')
        p = _pedido()
        r = self.api.post('/api/v1/atendimento/modelos/preview/', {'texto': '{nome}', 'pedido_id': p.id}, format='json')
        self.assertEqual(r.data['renderizado'], 'maria da silva')

    def test_manual_cria_pendente_com_autor(self):
        p = _pedido(status='CONFIRMED')
        r = self.api.post('/api/v1/atendimento/mensagens/manual/', {'pedido': p.id, 'texto': ' Olá! '}, format='json')
        self.assertEqual(r.status_code, 201)
        m = MensagemChat.objects.get(pk=r.data['id'])
        self.assertEqual((m.status, m.origem, m.gatilho, m.autor, m.texto), ('pendente', 'manual', 'manual', self.admin, 'Olá!'))

    def test_manual_rejeita_pedido_fechado_ha_mais_de_24h(self):
        p = _pedido(status='CONCLUDED')
        PedidoIFood.objects.filter(pk=p.pk).update(atualizado_em=timezone.now() - timedelta(hours=25))
        r = self.api.post('/api/v1/atendimento/mensagens/manual/', {'pedido': p.id, 'texto': 'oi'}, format='json')
        self.assertEqual(r.status_code, 400)

    def test_manual_pedido_de_outra_empresa_404(self):
        p = _pedido(_empresa())
        r = self.api.post('/api/v1/atendimento/mensagens/manual/', {'pedido': p.id, 'texto': 'oi'}, format='json')
        self.assertEqual(r.status_code, 404)

    def test_cancelar_so_pendente(self):
        p = _pedido()
        m = enfileirar(p, 'manual', origem='manual', texto='a')
        r = self.api.post(f'/api/v1/atendimento/mensagens/{m.id}/cancelar/')
        self.assertEqual((r.status_code, r.data['status']), (200, 'cancelada'))
        self.assertEqual(self.api.post(f'/api/v1/atendimento/mensagens/{m.id}/cancelar/').status_code, 400)

    def test_reenviar_cria_nova_manual_e_mantem_a_original(self):
        p = _pedido()
        m = enfileirar(p, 'manual', origem='manual', texto='a')
        self.assertEqual(self.api.post(f'/api/v1/atendimento/mensagens/{m.id}/reenviar/').status_code, 400)
        MensagemChat.objects.filter(pk=m.pk).update(status='incerta')
        r = self.api.post(f'/api/v1/atendimento/mensagens/{m.id}/reenviar/')
        self.assertEqual(r.status_code, 201)
        self.assertNotEqual(r.data['id'], m.id)
        self.assertEqual((r.data['status'], r.data['origem']), ('pendente', 'manual'))
        m.refresh_from_db()
        self.assertEqual(m.status, 'incerta')

    def test_lista_filtra_e_nao_tem_delete(self):
        p = _pedido()
        m = enfileirar(p, 'manual', origem='manual', texto='a')
        enfileirar(_pedido(order_id='o-2'), 'manual', origem='manual', texto='b')
        r = self.api.get(f'/api/v1/atendimento/mensagens/?pedido={p.id}')
        self.assertEqual([x['id'] for x in r.data['results']], [m.id])
        self.assertIn(self.api.delete(f'/api/v1/atendimento/mensagens/{m.id}/').status_code, (404, 405))

    def test_status_extensao(self):
        r = self.api.get('/api/v1/atendimento/status-extensao/')
        self.assertFalse(r.data['online'])
        tok, raw = TokenExtensao.criar('Caixa', [self.emp])
        _client_extensao(raw).post('/api/v1/atendimento/extensao/heartbeat/', {'versao': '1', 'seletores_ok': {'a': True}}, format='json')
        r = self.api.get('/api/v1/atendimento/status-extensao/')
        self.assertTrue(r.data['online'])
        self.assertEqual(r.data['seletores_ok'], {'a': True})
        TokenExtensao.objects.filter(pk=tok.pk).update(ultimo_heartbeat=timezone.now() - timedelta(seconds=80))
        self.assertTrue(self.api.get('/api/v1/atendimento/status-extensao/').data['online'])  # limiar de 90 s
        TokenExtensao.objects.filter(pk=tok.pk).update(ultimo_heartbeat=timezone.now() - timedelta(seconds=120))
        self.assertFalse(self.api.get('/api/v1/atendimento/status-extensao/').data['online'])

    def test_status_extensao_aba_visivel_e_falhas_de_rota(self):
        tok, raw = TokenExtensao.criar('Caixa', [self.emp])
        ext = _client_extensao(raw)
        ext.post('/api/v1/atendimento/extensao/heartbeat/', {'versao': '1', 'aba_visivel': False}, format='json')
        r = self.api.get('/api/v1/atendimento/status-extensao/')
        self.assertFalse(r.data['aba_visivel'])
        self.assertEqual(r.data['falhas_rota_recentes'], 0)
        for i in range(2):
            m = enfileirar(_pedido(order_id=f'rota-{i}'), 'manual', origem='manual', texto='x')
            MensagemChat.objects.filter(pk=m.pk).update(status='falha', erro='rota_nao_abriu')
        ext.post('/api/v1/atendimento/extensao/heartbeat/', {'versao': '1', 'aba_visivel': True}, format='json')
        r = self.api.get('/api/v1/atendimento/status-extensao/')
        self.assertTrue(r.data['aba_visivel'])
        self.assertEqual(r.data['falhas_rota_recentes'], 2)

    def test_tokens_so_admin_token_puro_uma_vez_e_revogar(self):
        atendente = _client_usuario(_usuario('atendente', 'at@teste.com'))
        self.assertEqual(atendente.get('/api/v1/atendimento/tokens/').status_code, 403)
        self.assertEqual(atendente.get('/api/v1/atendimento/configuracao-extensao/').status_code, 403)
        r = self.api.post('/api/v1/atendimento/tokens/', {'nome': 'Caixa', 'empresas_ids': [self.emp.id]}, format='json')
        self.assertEqual(r.status_code, 201)
        self.assertIn('token', r.data)
        tid = r.data['id']
        self.assertNotIn('token', self.api.get('/api/v1/atendimento/tokens/').data[0])
        self.assertEqual(_client_extensao(r.data['token']).get('/api/v1/atendimento/extensao/config/').status_code, 200)
        self.assertEqual(self.api.post(f'/api/v1/atendimento/tokens/{tid}/revogar/').status_code, 200)
        self.assertEqual(_client_extensao(r.data['token']).get('/api/v1/atendimento/extensao/config/').status_code, 401)
        self.assertIn(self.api.delete(f'/api/v1/atendimento/tokens/{tid}/').status_code, (404, 405))
        self.assertTrue(LogAuditoria.objects.filter(acao='token_extensao_criado').exists())
        self.assertTrue(LogAuditoria.objects.filter(acao='token_extensao_revogado').exists())

    def test_configuracao_extensao_patch_audita(self):
        r = self.api.patch('/api/v1/atendimento/configuracao-extensao/', {'seletores': {'sendButton': 'button.s'}, 'intervalo_segundos': 8}, format='json')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(ConfiguracaoExtensao.get().seletores, {'sendButton': 'button.s'})
        self.assertTrue(LogAuditoria.objects.filter(acao='config_extensao_alterada').exists())
        r = self.api.patch('/api/v1/atendimento/configuracao-extensao/', {'seletores': 'texto'}, format='json')
        self.assertEqual(r.status_code, 400)

    def test_gerar_token_extensao_command(self):
        out = StringIO()
        call_command('gerar_token_extensao', '--empresa', str(self.emp.id), '--nome', 'Teste', stdout=out)
        token = out.getvalue().strip().splitlines()[-1]
        self.assertEqual(_client_extensao(token).get('/api/v1/atendimento/extensao/config/').status_code, 200)


class IFoodIntegracaoTests(TestCase):
    def _detalhe(self, **extra):
        d = {
            'id': 'abc', 'displayId': '001', 'merchant': {'id': 'm'}, 'customer': {}, 'delivery': {},
            'payments': {}, 'total': {}, 'items': [], 'metadata': {}, 'schedule': {}, 'benefits': [],
            'fullCode': 'PLACED', 'orderType': 'DELIVERY',
        }
        d.update(extra)
        return d

    def setUp(self):
        self.config = ConfiguracaoIFood.objects.create(
            empresa=Empresa.get_padrao(), client_id='c', client_secret='s', merchant_id='m')

    def test_criar_pedido_sem_campos_de_previsao_grava_none(self):
        p = _criar_pedido(self._detalhe(), self.config)
        self.assertIsNone(p.previsao_entrega)
        self.assertIsNone(p.previsao_preparo_inicio)

    def test_criar_pedido_le_previsoes_com_prioridade(self):
        p = _criar_pedido(self._detalhe(
            preparationStartDateTime='2026-10-14T20:00:00Z',
            delivery={'deliveryDateTime': '2026-10-14T21:00:00Z'},
            takeout={'takeoutDateTime': '2026-10-14T22:00:00Z'},
            schedule={'scheduledDateTimeEnd': '2026-10-14T23:00:00Z'},
        ), self.config)
        self.assertEqual(p.previsao_preparo_inicio.hour, 20)
        self.assertEqual(p.previsao_entrega.hour, 21)
        p2 = _criar_pedido(self._detalhe(id='def', takeout={'takeoutDateTime': '2026-10-14T22:00:00Z'},
                                         schedule={'scheduledDateTimeEnd': '2026-10-14T23:00:00Z'}), self.config)
        self.assertEqual(p2.previsao_entrega.hour, 22)

    def test_evento_de_logistica_grava_timestamp_sem_mexer_no_status(self):
        _ligar()
        ModeloMensagemChat.objects.filter(empresa=self.config.empresa, gatilho='entregador_chegou').update(ativo=True)
        p = _pedido(order_id='ord-1', status='READY_TO_PICKUP')
        evt = {'fullCode': 'ARRIVED_AT_ORIGIN', 'orderId': 'ord-1', 'createdAt': '2026-10-14T20:10:00Z'}
        self.assertFalse(_processar_evento_pedido(None, evt, self.config))
        p.refresh_from_db()
        self.assertEqual(p.status, 'READY_TO_PICKUP')
        self.assertEqual(p.entregador_chegou_em.minute, 10)
        self.assertEqual(MensagemChat.objects.filter(pedido=p, gatilho='entregador_chegou').count(), 1)
        # reprocessar não duplica nem sobrescreve
        evt['createdAt'] = '2026-10-14T20:50:00Z'
        _processar_evento_pedido(None, evt, self.config)
        p.refresh_from_db()
        self.assertEqual(p.entregador_chegou_em.minute, 10)
        self.assertEqual(MensagemChat.objects.filter(pedido=p).count(), 2)  # pronto_entrega (criação) + entregador_chegou

    def test_collected_grava_coletado_em(self):
        p = _pedido(order_id='ord-2', status='DISPATCHED')
        _processar_evento_pedido(None, {'fullCode': 'COLLECTED', 'orderId': 'ord-2', 'createdAt': '2026-10-14T20:30:00Z'}, self.config)
        p.refresh_from_db()
        self.assertEqual(p.coletado_em.minute, 30)
        self.assertEqual(p.status, 'DISPATCHED')

    def test_views_do_ifood_nao_notificam_mais_por_whatsapp(self):
        import ifood.views as v
        self.assertFalse(hasattr(v, 'notificar'))
        self.assertFalse(hasattr(v, '_notificar_ifood'))

    def test_serializer_detalhe_expoe_campos_novos(self):
        from ifood.serializers import PedidoIFoodDetailSerializer
        data = PedidoIFoodDetailSerializer(_pedido()).data
        for c in ('previsao_preparo_inicio', 'previsao_entrega', 'entregador_chegou_em', 'coletado_em'):
            self.assertIn(c, data)


class VerificarAtrasosTests(TestCase):
    def setUp(self):
        _ligar(atraso_tolerancia_min=10)
        self.agora = timezone.now()

    def _rodar(self):
        out = StringIO()
        call_command('verificar_atrasos_ifood', stdout=out)
        return out.getvalue()

    def _atrasado(self, order_id='a-1', minutos=30, **kw):
        # cria em PLACED (sem gatilho) e muda o status por update, pra isolar o efeito do comando
        status = kw.pop('status', 'PREPARATION_STARTED')
        p = _pedido(order_id=order_id, previsao_entrega=self.agora - timedelta(minutes=minutos), **kw)
        PedidoIFood.objects.filter(pk=p.pk).update(status=status)
        return p

    def test_dispara_antes_e_apos_despacho_com_minutos(self):
        a = self._atrasado('a-1', 30, status='PREPARATION_STARTED')
        b = self._atrasado('a-2', 25, status='DISPATCHED')
        self._rodar()
        ma = MensagemChat.objects.get(pedido=a, gatilho='atraso_antes_despacho')
        mb = MensagemChat.objects.get(pedido=b, gatilho='atraso_apos_despacho')
        self.assertIn('30', ma.texto)
        self.assertIn('25', mb.texto)

    def test_nao_duplica_rodando_duas_vezes(self):
        self._atrasado()
        self._rodar()
        self._rodar()
        self.assertEqual(MensagemChat.objects.filter(gatilho='atraso_antes_despacho').count(), 1)

    def test_dentro_da_tolerancia_nao_dispara(self):
        self._atrasado(minutos=5)
        self._rodar()
        self.assertEqual(MensagemChat.objects.count(), 0)

    def test_sem_previsao_nao_dispara(self):
        p = _pedido(order_id='s-1')
        PedidoIFood.objects.filter(pk=p.pk).update(status='PREPARATION_STARTED')
        self._rodar()
        self.assertEqual(MensagemChat.objects.count(), 0)

    def test_takeout_nao_dispara(self):
        self._atrasado(order_type='TAKEOUT')
        self._rodar()
        self.assertEqual(MensagemChat.objects.count(), 0)

    def test_chat_desligado_nao_dispara(self):
        cfg = ConfiguracaoAtendimento.get(Empresa.get_padrao())
        cfg.chat_ativo = False
        cfg.save()
        self._atrasado()
        self._rodar()
        self.assertEqual(MensagemChat.objects.count(), 0)

    def test_status_sem_gatilho_de_atraso_nao_dispara(self):
        self._atrasado('c-1', status='CONCLUDED')
        self._atrasado('c-2', status='CANCELLED')
        self._rodar()
        self.assertEqual(MensagemChat.objects.filter(gatilho__startswith='atraso').count(), 0)

    def test_pedido_fora_da_janela_nao_dispara(self):
        self._atrasado(ifood_criado_em=self.agora - timedelta(hours=10))
        self._rodar()
        self.assertEqual(MensagemChat.objects.count(), 0)

    def test_modelo_inativo_nao_dispara(self):
        ModeloMensagemChat.objects.filter(gatilho='atraso_antes_despacho').update(ativo=False)
        self._atrasado()
        self._rodar()
        self.assertEqual(MensagemChat.objects.count(), 0)

    def test_so_empresa_com_chat_ativo(self):
        outra = _empresa()
        p = self._atrasado('o-1', empresa=outra)
        self._rodar()
        self.assertFalse(MensagemChat.objects.filter(pedido=p).exists())


class VerificarExtensaoTests(TestCase):
    def setUp(self):
        self.empresa = Empresa.get_padrao()
        self.token, _ = TokenExtensao.criar('bot', [self.empresa])
        TelefoneAlertaAtendimento.objects.create(numero='5586999990000')
        _ligar(self.empresa)

    def _heartbeat(self, minutos):
        self.token.ultimo_heartbeat = timezone.now() - timedelta(minutes=minutos)
        self.token.save(update_fields=['ultimo_heartbeat'])

    def _rodar(self):
        with patch('atendimento.management.commands.verificar_extensao.notificar') as n, \
                patch('atendimento.gestor_bot.reiniciar_chromium', return_value=True) as r:
            call_command('verificar_extensao', stdout=StringIO(), stderr=StringIO())
        self.reinicios = r.call_count
        return n

    def test_offline_com_trabalho_reinicia_chromium_uma_vez(self):
        _pedido(self.empresa, status='CONFIRMED')
        self._heartbeat(30)
        n = self._rodar()
        self.assertEqual(self.reinicios, 1)
        self.assertIn('reiniciado automaticamente', n.call_args.kwargs['mensagem'])
        self.assertIsNotNone(ConfiguracaoAtendimento.get(self.empresa).ultimo_reinicio_chromium_em)
        self.token.refresh_from_db()
        self.token.alertado_offline_em = None
        self.token.save(update_fields=['alertado_offline_em'])
        self._rodar()
        self.assertEqual(self.reinicios, 0)  # cooldown

    def test_offline_sem_trabalho_nao_reinicia(self):
        self._heartbeat(60)
        self._rodar()
        self.assertEqual(self.reinicios, 0)

    def test_online_nao_alerta(self):
        _pedido(self.empresa, status='CONFIRMED')
        self._heartbeat(1)
        self.assertEqual(self._rodar().call_count, 0)

    def test_offline_sem_trabalho_nao_alerta(self):
        self._heartbeat(60)
        self.assertEqual(self._rodar().call_count, 0)

    def test_offline_com_pedido_alerta_uma_vez_e_avisa_volta(self):
        _pedido(self.empresa, status='CONFIRMED')
        self._heartbeat(30)
        self.assertEqual(self._rodar().call_count, 1)
        self.assertEqual(self._rodar().call_count, 0)  # dedup dentro da janela de repetição
        self._heartbeat(0)
        n = self._rodar()
        self.assertEqual(n.call_count, 1)
        self.assertIn('voltou', n.call_args.kwargs['mensagem'])
        self.token.refresh_from_db()
        self.assertIsNone(self.token.alertado_offline_em)

    def test_repete_depois_da_janela(self):
        _pedido(self.empresa, status='CONFIRMED')
        self._heartbeat(300)
        self._rodar()
        self.token.alertado_offline_em = timezone.now() - timedelta(minutes=121)
        self.token.save(update_fields=['alertado_offline_em'])
        self.assertEqual(self._rodar().call_count, 1)

    def test_chat_desligado_nao_alerta(self):
        cfg = ConfiguracaoAtendimento.get(self.empresa)
        cfg.chat_ativo = False
        cfg.save()
        _pedido(self.empresa, status='CONFIRMED')
        self._heartbeat(60)
        self.assertEqual(self._rodar().call_count, 0)


class FilaParadaTests(TestCase):
    def setUp(self):
        self.empresa = Empresa.get_padrao()
        self.cfg = _ligar(self.empresa)
        self.token, _ = TokenExtensao.criar('bot', [self.empresa])
        self.token.ultimo_heartbeat = timezone.now()  # extensão online
        self.token.save(update_fields=['ultimo_heartbeat'])
        TelefoneAlertaAtendimento.objects.create(numero='5586999990000')
        self.pedido = _pedido(self.empresa)

    def _msg(self, minutos, **kw):
        m = MensagemChat.objects.create(
            empresa=self.empresa, pedido=self.pedido, texto='x', gatilho=kw.pop('gatilho', 'manual'),
            origem='manual', **kw,
        )
        MensagemChat.objects.filter(pk=m.pk).update(criado_em=timezone.now() - timedelta(minutes=minutos))
        return m

    def _rodar(self):
        with patch('atendimento.management.commands.verificar_extensao.notificar') as n:
            call_command('verificar_extensao', stdout=StringIO(), stderr=StringIO())
        return n

    def test_pendente_recente_nao_alerta(self):
        self._msg(3, status='pendente')
        self.assertEqual(self._rodar().call_count, 0)

    def test_pendente_antiga_alerta_uma_vez_e_avisa_normalizacao(self):
        m = self._msg(25, status='pendente')
        n = self._rodar()
        self.assertEqual(n.call_count, 1)
        self.assertIn('PARADA', n.call_args.kwargs['mensagem'])
        self.assertEqual(self._rodar().call_count, 0)
        MensagemChat.objects.filter(pk=m.pk).update(status='enviada')
        n = self._rodar()
        self.assertEqual(n.call_count, 1)
        self.assertIn('voltou a andar', n.call_args.kwargs['mensagem'])

    def test_pendente_aguardando_retentativa_nao_conta(self):
        self._msg(25, status='pendente', proxima_tentativa_em=timezone.now() + timedelta(minutes=5))
        self.assertEqual(self._rodar().call_count, 0)

    def test_pendente_velha_de_queda_antiga_ignorada(self):
        self._msg(60 * 5, status='pendente')
        self.assertEqual(self._rodar().call_count, 0)

    def test_falhas_sem_envio_alertam(self):
        for i in range(3):
            self._msg(5, status='falha', erro='painel_nao_abriu', gatilho='manual')
        self.assertEqual(self._rodar().call_count, 1)

    def test_falhas_com_envio_na_janela_nao_alertam(self):
        for i in range(3):
            self._msg(5, status='falha', erro='painel_nao_abriu')
        self._msg(4, status='enviada')
        self.assertEqual(self._rodar().call_count, 0)

    def test_modo_seguro_nao_conta(self):
        for i in range(4):
            self._msg(5, status='falha', erro='modo_seguro')
        self.assertEqual(self._rodar().call_count, 0)

    def test_extensao_offline_nao_duplica_aviso(self):
        self._msg(25, status='pendente')
        self.token.ultimo_heartbeat = timezone.now() - timedelta(minutes=30)
        self.token.save(update_fields=['ultimo_heartbeat'])
        n = self._rodar()
        self.assertEqual(n.call_count, 1)
        self.assertIn('OFFLINE', n.call_args.kwargs['mensagem'])

    def test_chat_desligado_nao_alerta(self):
        self.cfg.chat_ativo = False
        self.cfg.save()
        self._msg(25, status='pendente')
        self.assertEqual(self._rodar().call_count, 0)


class ReinicioChromiumTests(FilaParadaTests):
    CMD = 'atendimento.management.commands.verificar_extensao'

    def _rodar_reiniciando(self, rc=0):
        with patch('atendimento.gestor_bot.subprocess.run') as run:
            run.return_value.returncode = rc
            run.return_value.stdout = run.return_value.stderr = ''
            n = self._rodar()
        return run, n

    def _aba(self, ok):
        self.token.ultimo_diagnostico = {'aba_ok': ok}
        self.token.save(update_fields=['ultimo_diagnostico'])

    def test_fila_parada_com_aba_quebrada_reinicia_uma_vez(self):
        self._msg(25, status='pendente')
        self._aba(False)
        run, n = self._rodar_reiniciando()
        self.assertEqual(run.call_count, 1)
        self.assertIn('reiniciado automaticamente', n.call_args.kwargs['mensagem'])
        self.cfg.refresh_from_db()
        self.assertIsNotNone(self.cfg.ultimo_reinicio_chromium_em)
        self.cfg.alertado_fila_parada_em = None
        self.cfg.save(update_fields=['alertado_fila_parada_em'])
        run, _ = self._rodar_reiniciando()
        self.assertEqual(run.call_count, 0)  # cooldown

    def test_aba_ok_nao_reinicia(self):
        self._msg(25, status='pendente')
        self._aba(True)
        run, _ = self._rodar_reiniciando()
        self.assertEqual(run.call_count, 0)

    def test_falha_no_docker_so_alerta(self):
        self._msg(25, status='pendente')
        self._aba(False)
        run, n = self._rodar_reiniciando(rc=1)
        self.assertEqual(n.call_count, 1)
        self.cfg.refresh_from_db()
        self.assertIsNone(self.cfg.ultimo_reinicio_chromium_em)


class ReciclarChromiumTests(TestCase):
    G = 'atendimento.gestor_bot.'

    def _rodar(self, mem, up=300):
        with patch(self.G + 'memoria_container_mib', return_value=mem), \
                patch(self.G + 'uptime_chromium_min', return_value=up), \
                patch(self.G + 'reiniciar_chromium', return_value=True) as r:
            call_command('reciclar_chromium', stdout=StringIO(), stderr=StringIO())
        return r.call_count

    def test_memoria_baixa_nao_reinicia(self):
        self.assertEqual(self._rodar(1300), 0)

    def test_memoria_alta_reinicia(self):
        self.assertEqual(self._rodar(2600), 1)

    def test_memoria_ilegivel_nao_reinicia(self):
        self.assertEqual(self._rodar(None), 0)

    def test_chromium_recem_subido_nao_reinicia(self):
        self.assertEqual(self._rodar(2600, up=10), 0)

    def test_envio_em_andamento_adia(self):
        empresa = Empresa.get_padrao()
        MensagemChat.objects.create(empresa=empresa, pedido=_pedido(empresa), direcao='saida', status='enviando', texto='x')
        self.assertEqual(self._rodar(2600), 0)


class GestorBotParseTests(TestCase):
    def _stdout(self, texto):
        return patch('atendimento.gestor_bot.subprocess.run',
                     return_value=type('R', (), {'returncode': 0, 'stdout': texto, 'stderr': ''})())

    def test_memoria(self):
        from atendimento import gestor_bot
        with self._stdout('1.2GiB / 1.758GiB\n'.replace('1.2GiB', '1.2 GiB')):
            self.assertAlmostEqual(gestor_bot.memoria_container_mib(), 1228.8, places=1)
        with self._stdout('315.7MiB / 1.758GiB'):
            self.assertAlmostEqual(gestor_bot.memoria_container_mib(), 315.7)
        with self._stdout('lixo'):
            self.assertIsNone(gestor_bot.memoria_container_mib())

    def test_uptime(self):
        from atendimento import gestor_bot
        with self._stdout('chromium   RUNNING   pid 11, uptime 11:16:04'):
            self.assertEqual(gestor_bot.uptime_chromium_min(), 676)
        with self._stdout('chromium   RUNNING   pid 11, uptime 1 day, 2:00:00'):
            self.assertEqual(gestor_bot.uptime_chromium_min(), 1560)
        with self._stdout('chromium   STOPPED'):
            self.assertIsNone(gestor_bot.uptime_chromium_min())


URL_RECEBIDAS = '/api/v1/atendimento/extensao/mensagens-recebidas/'


class LeituraChatTests(TestCase):
    """Fase 5A: leitura das mensagens do cliente (sem IA)."""

    def setUp(self):
        self.emp = Empresa.get_padrao()
        self.cfg = ConfiguracaoAtendimento.get(self.emp)
        self.tok, self.raw = TokenExtensao.criar('Caixa', [self.emp])
        self.api = _client_extensao(self.raw)
        self.pedido = _pedido(display_id='6733')

    def _enviar(self, mensagens, display_id='6733', api=None):
        return (api or self.api).post(URL_RECEBIDAS, {'display_id': display_id, 'mensagens': mensagens}, format='json')

    def _ligar_leitura(self):
        self.cfg.leitura_chat_ativa = True
        self.cfg.save()

    def test_nasce_desligada_e_config_da_extensao_reflete(self):
        self.assertFalse(self.cfg.leitura_chat_ativa)
        self.assertFalse(self.api.get('/api/v1/atendimento/extensao/config/').data['leitura_ativa'])
        self._ligar_leitura()
        self.assertTrue(self.api.get('/api/v1/atendimento/extensao/config/').data['leitura_ativa'])

    def test_leitura_ligada_so_vale_para_empresa_do_token(self):
        outra = _empresa()
        c = ConfiguracaoAtendimento.get(outra)
        c.leitura_chat_ativa = True
        c.save()
        self.assertFalse(self.api.get('/api/v1/atendimento/extensao/config/').data['leitura_ativa'])

    def test_desligada_nao_grava_nada(self):
        r = self._enviar([{'autor': 'cliente', 'texto': 'oi', 'horario': '12:00'}])
        self.assertEqual(r.status_code, 204)
        self.assertEqual(MensagemChat.objects.count(), 0)

    def test_payload_invalido_da_400(self):
        self._ligar_leitura()
        self.assertEqual(self._enviar([]).status_code, 400)
        self.assertEqual(self._enviar([{'autor': 'robo', 'texto': 'x'}]).status_code, 400)
        self.assertEqual(self._enviar([{'autor': 'cliente', 'texto': 'x'}], display_id='').status_code, 400)

    def test_grava_cliente_e_sistema_e_marca_aguardando(self):
        self._ligar_leitura()
        self._enviar([
            {'autor': 'sistema', 'texto': 'Sua loja demora', 'horario': '12:00'},
            {'autor': 'cliente', 'texto': 'cadê meu pedido?', 'horario': '12:01'},
        ])
        cli = MensagemChat.objects.get(origem='cliente')
        self.assertEqual((cli.direcao, cli.status), ('entrada', 'recebida'))
        self.assertEqual(MensagemChat.objects.get(origem='sistema').direcao, 'entrada')
        conv = self.pedido.conversa_chat
        self.assertTrue(conv.aguardando_humano)
        self.assertEqual(conv.modo, 'bot')
        self.assertIsNotNone(conv.ultima_entrada_em)

    def test_so_sistema_nao_aguarda_humano(self):
        self._ligar_leitura()
        self._enviar([{'autor': 'sistema', 'texto': 'aviso', 'horario': '12:00'}])
        self.assertFalse(self.pedido.conversa_chat.aguardando_humano)

    def test_mesma_leitura_duas_vezes_nao_duplica(self):
        self._ligar_leitura()
        msgs = [{'autor': 'cliente', 'texto': 'oi', 'horario': '12:01'}]
        self._enviar(msgs)
        self._enviar(msgs)
        self.assertEqual(MensagemChat.objects.filter(origem='cliente').count(), 1)

    def test_mesmo_texto_em_outro_minuto_e_outra_mensagem(self):
        self._ligar_leitura()
        self._enviar([{'autor': 'cliente', 'texto': 'oi', 'horario': '12:01'}])
        self._enviar([{'autor': 'cliente', 'texto': 'oi', 'horario': '12:05'}])
        self.assertEqual(MensagemChat.objects.filter(origem='cliente').count(), 2)

    def test_eco_de_mensagem_enviada_pelo_crm_e_ignorado(self):
        self._ligar_leitura()
        MensagemChat.objects.create(
            empresa=self.emp, pedido=self.pedido, gatilho='manual', origem='manual', status='enviada',
            texto='Seu pedido  está\nem preparo',
        )
        self._enviar([{'autor': 'loja', 'texto': 'Seu pedido está em preparo', 'horario': '12:00'}])
        self.assertFalse(MensagemChat.objects.filter(origem='loja_gestor').exists())
        self.assertEqual(self.pedido.conversa_chat.modo, 'bot')

    def test_loja_digitando_no_gestor_poe_em_modo_humano(self):
        self._ligar_leitura()
        self._enviar([
            {'autor': 'cliente', 'texto': 'oi', 'horario': '12:00'},
            {'autor': 'loja', 'texto': 'já vou ver', 'horario': '12:02'},
        ])
        m = MensagemChat.objects.get(origem='loja_gestor')
        self.assertEqual((m.direcao, m.status), ('saida', 'enviada'))
        conv = self.pedido.conversa_chat
        self.assertEqual(conv.modo, 'humano')
        self.assertFalse(conv.aguardando_humano)  # a loja falou por último

    def test_cliente_depois_da_loja_volta_a_aguardar(self):
        self._ligar_leitura()
        self._enviar([{'autor': 'loja', 'texto': 'oi', 'horario': '12:00'}])
        self._enviar([{'autor': 'cliente', 'texto': 'valeu', 'horario': '12:03'}])
        conv = self.pedido.conversa_chat
        self.assertEqual(conv.modo, 'humano')
        self.assertTrue(conv.aguardando_humano)

    def test_loja_gestor_nao_conta_como_saida_nossa_nem_vira_fila(self):
        self._ligar_leitura()
        self._enviar([{'autor': 'loja', 'texto': 'oi', 'horario': '12:00'}])
        r = self.api.post('/api/v1/atendimento/extensao/fila/reservar/')
        self.assertEqual(r.status_code, 204)  # origem loja_gestor entra já `enviada`

    def test_pedido_desconhecido_ou_velho_ou_de_outra_empresa_da_204_sem_gravar(self):
        self._ligar_leitura()
        self.assertEqual(self._enviar([{'autor': 'cliente', 'texto': 'x', 'horario': '1:00'}], display_id='9999').status_code, 204)
        PedidoIFood.objects.filter(pk=self.pedido.pk).update(ifood_criado_em=timezone.now() - timedelta(hours=30))
        self.assertEqual(self._enviar([{'autor': 'cliente', 'texto': 'x', 'horario': '1:00'}]).status_code, 204)
        self.assertEqual(MensagemChat.objects.count(), 0)

    def test_resolve_o_pedido_mais_recente_com_o_mesmo_numero(self):
        self._ligar_leitura()
        novo = _pedido(order_id='o-novo', display_id='6733', ifood_criado_em=timezone.now() + timedelta(minutes=1))
        self._enviar([{'autor': 'cliente', 'texto': 'oi', 'horario': '12:00'}])
        self.assertEqual(MensagemChat.objects.get(origem='cliente').pedido_id, novo.pk)

    def test_token_nao_grava_em_empresa_fora_do_vinculo(self):
        outra = _empresa()
        c = ConfiguracaoAtendimento.get(outra)
        c.leitura_chat_ativa = True
        c.save()
        _pedido(empresa=outra, order_id='o-x', display_id='5555')
        self.assertEqual(self._enviar([{'autor': 'cliente', 'texto': 'x', 'horario': '1:00'}], display_id='5555').status_code, 204)
        self.assertEqual(MensagemChat.objects.count(), 0)

    def test_heartbeat_guarda_resultado_da_leitura(self):
        self.api.post('/api/v1/atendimento/extensao/heartbeat/', {
            'versao': '1.0.6', 'aba_ok': True,
            'leitura': {'ok': False, 'erro': 'conversa_errada', 'em': '2026-11-01T12:00:00Z'},
        }, format='json')
        self.tok.refresh_from_db()
        self.assertEqual(self.tok.ultimo_diagnostico['leitura']['erro'], 'conversa_errada')
        self.assertFalse(self.tok.ultimo_diagnostico['leitura']['ok'])


class ConversasAPITests(TestCase):
    def setUp(self):
        self.emp = Empresa.get_padrao()
        self.user = _usuario()
        self.api = _client_usuario(self.user)
        self.p1 = _pedido(order_id='a', display_id='1111')
        self.p2 = _pedido(order_id='b', display_id='2222')
        from atendimento.models import ConversaChat
        self.c1 = ConversaChat.objects.create(pedido=self.p1, empresa=self.emp, modo='humano')
        self.c2 = ConversaChat.objects.create(pedido=self.p2, empresa=self.emp, aguardando_humano=True)
        MensagemChat.objects.create(empresa=self.emp, pedido=self.p2, direcao='entrada', origem='cliente',
                                    status='recebida', texto='cadê?')

    def test_lista_com_aguardando_humano_primeiro(self):
        r = self.api.get('/api/v1/atendimento/conversas/')
        self.assertEqual(r.status_code, 200)
        itens = r.data['results']
        self.assertEqual([i['display_id'] for i in itens], ['2222', '1111'])
        self.assertEqual(itens[0]['ultima_texto'], 'cadê?')
        self.assertEqual(itens[0]['ultima_origem'], 'cliente')

    def test_filtro_aguardando(self):
        r = self.api.get('/api/v1/atendimento/conversas/?aguardando_humano=1')
        self.assertEqual([i['display_id'] for i in r.data['results']], ['2222'])

    def test_exige_login(self):
        self.assertEqual(APIClient().get('/api/v1/atendimento/conversas/').status_code, 401)

    def test_nao_ve_conversa_de_outra_empresa(self):
        outra = _empresa()
        from atendimento.models import ConversaChat
        ConversaChat.objects.create(pedido=_pedido(empresa=outra, order_id='z', display_id='3333'), empresa=outra)
        r = self.api.get('/api/v1/atendimento/conversas/')
        self.assertEqual(len(r.data['results']), 2)

    def test_devolver_para_o_bot_audita(self):
        r = self.api.post(f'/api/v1/atendimento/conversas/{self.c2.pk}/devolver/')
        self.assertEqual(r.status_code, 200)
        self.c2.refresh_from_db()
        self.assertEqual((self.c2.modo, self.c2.aguardando_humano), ('bot', False))
        self.assertTrue(LogAuditoria.objects.filter(acao='conversa_devolvida_bot').exists())

    def test_sem_delete_nem_patch(self):
        # não há rota de detalhe: só lista + devolver/
        self.assertIn(self.api.delete(f'/api/v1/atendimento/conversas/{self.c1.pk}/').status_code, (404, 405))
        self.assertIn(self.api.patch(f'/api/v1/atendimento/conversas/{self.c1.pk}/', {'modo': 'bot'}).status_code, (404, 405))
        self.c1.refresh_from_db()
        self.assertEqual(self.c1.modo, 'humano')

    def test_mensagem_manual_pelo_crm_limpa_aguardando(self):
        self.api.post('/api/v1/atendimento/mensagens/manual/', {'pedido': self.p2.pk, 'texto': 'oi!'})
        self.c2.refresh_from_db()
        self.assertFalse(self.c2.aguardando_humano)
