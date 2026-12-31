"""Rescisão de evento com contrato 2027.1 — actions do EventoViewSet."""
import datetime
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.utils import timezone
from rest_framework.decorators import action
from rest_framework.response import Response

from auditoria.models import LogAuditoria
from auditoria.utils import registrar

from . import rescisao as regras
from .adiamento import faixa_multa_pct
from .models import RescisaoEvento

STATUS_RESCINDIVEIS = ('orcamento', 'confirmado', 'em_producao', 'pronto', 'adiado')


class Invalido(Exception):
    def __init__(self, detail, mensagem):
        self.detail, self.mensagem = detail, mensagem


def _valor(dados, campo):
    bruto = dados.get(campo)
    if bruto in (None, ''):
        return None
    try:
        valor = Decimal(str(bruto))
        if not valor.is_finite() or valor < 0:
            raise Invalido('valor_invalido', 'Valores devem ser números não negativos.')
    except InvalidOperation:
        raise Invalido('valor_invalido', 'Valores devem ser números não negativos.')
    return valor.quantize(Decimal('0.01'))


def _calcular(evento, dados):
    """Valida o pedido e devolve o acerto completo. Usado pela simulação e
    pela rescisão, pra nunca divergirem."""
    contrato = regras.contrato_2027(evento)
    if not contrato:
        raise Invalido('sem_contrato_2027', 'Este evento não tem contrato do modelo 2027.1.')
    if evento.status not in STATUS_RESCINDIVEIS:
        raise Invalido('status_invalido', 'Evento já foi entregue ou cancelado.')
    desfecho = dados.get('desfecho') or 'rescisao'
    if desfecho not in regras.DESFECHOS:
        raise Invalido('desfecho_invalido', 'Desfecho inválido.')

    cfg = contrato.config_emissao()
    hoje = timezone.localdate()
    ate = regras.desistencia_ate(evento)
    if desfecho == 'desistencia' and (not ate or hoje > ate):
        raise Invalido('fora_da_desistencia', 'Não há prazo de desistência em aberto para este contrato.')
    if desfecho == 'rescisao' and ate and hoje <= ate:
        raise Invalido(
            'no_prazo_de_desistencia',
            f'O cliente está no prazo de desistência (até {ate:%d/%m/%Y}) — use "Desistência".',
        )

    adiamento = evento.adiamento_vigente
    if adiamento and adiamento.multa_pct is not None:
        # Adiado sem nova data: vale a antecedência do pedido de adiamento (20ª, § único)
        antecedencia, producao, pct = adiamento.antecedencia_dias, adiamento.producao_iniciada, adiamento.multa_pct
    else:
        antecedencia = (evento.data_evento - hoje).days
        producao = evento.status in ('em_producao', 'pronto')
        pct = faixa_multa_pct(antecedencia, producao, cfg)

    produzido = _valor(dados, 'valor_producao') or regras.ZERO
    entregue = _valor(dados, 'valor_entregue') or regras.ZERO
    base = regras.valor_base_multa(contrato)
    pago = evento.sinal_pago

    if desfecho == 'acordo_manual':
        multa, devolucao = _valor(dados, 'valor_multa'), _valor(dados, 'valor_devolucao')
        acerto = {'multa': multa, 'retido': produzido, 'indenizacao': regras.ZERO, 'devolucao': devolucao}
    else:
        acerto = regras.calcular_acerto(
            desfecho, pago, base, pct, cfg.multa_rescisao_contratado_pct, produzido, entregue,
        )
    return {
        'contrato': contrato, 'adiamento': adiamento, 'desfecho': desfecho,
        'antecedencia_dias': antecedencia, 'producao_iniciada': producao,
        'multa_pct': pct if desfecho == 'rescisao' else None,
        'valor_contrato': base, 'valor_pago': pago,
        'valor_producao': produzido, 'valor_entregue': entregue,
        'vencimento_devolucao': hoje + datetime.timedelta(days=cfg.prazo_devolucao_dias),
        **acerto,
    }


def _erro(e):
    return Response({'detail': e.detail, 'mensagem': e.mensagem}, status=400)


class RescisaoMixin:

    @action(detail=True, methods=['get'], url_path='rescisao/simular')
    def simular_rescisao(self, request, pk=None):
        evento = self.get_object()
        try:
            r = _calcular(evento, request.query_params)
        except Invalido as e:
            return _erro(e)
        r.pop('contrato')
        r.pop('adiamento')
        return Response({**r, 'desistencia_ate': regras.desistencia_ate(evento)})

    @action(detail=True, methods=['post'], url_path='rescindir')
    def rescindir(self, request, pk=None):
        from .views import MSG_EVENTO_CANCELADO, _nome_ator, _notificar_evento

        observacao = (request.data.get('observacao') or '').strip()
        with transaction.atomic():
            # Trava o evento: dois cliques não podem gerar duas devoluções
            type(self.get_object()).objects.select_for_update().get(pk=pk)
            evento = self.get_queryset().get(pk=pk)
            try:
                r = _calcular(evento, request.data)
                if not observacao:
                    raise Invalido('observacao_obrigatoria', 'Informe a observação da rescisão.')
                if r['desfecho'] == 'acordo_manual':
                    if r['multa'] is None or r['devolucao'] is None:
                        raise Invalido('valores_obrigatorios', 'No acordo manual, informe multa e devolução.')
                    if r['multa'] + r['retido'] + r['devolucao'] != r['valor_pago']:
                        raise Invalido(
                            'soma_invalida',
                            f'Multa + retido + devolução precisam somar o total pago ({r["valor_pago"]}).',
                        )
            except Invalido as e:
                return _erro(e)

            hoje = timezone.localdate()
            conta = None
            if r['devolucao'] > 0:
                from empresas.models import Empresa
                from financeiro.models import ContaPagar
                conta = ContaPagar.objects.create(
                    numero=ContaPagar.proximo_numero(), empresa=Empresa.get_padrao(), categoria=None,
                    origem='devolucao_evento',
                    descricao=f'Devolução — {evento.numero} ({evento.nome_cliente_display})'[:160],
                    valor=r['devolucao'], data_emissao=hoje, data_vencimento=r['vencimento_devolucao'],
                )
            adiamento = r['adiamento']
            RescisaoEvento.objects.create(
                evento=evento, contrato=r['contrato'], adiamento=adiamento, desfecho=r['desfecho'],
                observacao=observacao, antecedencia_dias=r['antecedencia_dias'],
                producao_iniciada=r['producao_iniciada'], multa_pct=r['multa_pct'],
                valor_contrato=r['valor_contrato'], valor_pago=r['valor_pago'],
                valor_multa=r['multa'], valor_producao=r['valor_producao'],
                valor_entregue=r['valor_entregue'], valor_retido=r['retido'],
                valor_indenizacao=r['indenizacao'], valor_devolucao=r['devolucao'],
                vencimento_devolucao=r['vencimento_devolucao'] if conta else None, conta_pagar=conta,
                criado_por=request.user, criado_por_nome=_nome_ator(request.user),
            )
            if adiamento:
                adiamento.encerrado_em = timezone.now()
                adiamento.desfecho = r['desfecho']
                adiamento.observacao_encerramento = observacao
                adiamento.encerrado_por = request.user
                adiamento.encerrado_por_nome = _nome_ator(request.user)
                adiamento.save()
            de = evento.status
            evento.status = 'cancelado'
            evento.save(update_fields=['status', 'atualizado_em'])
            registrar(
                request.user, LogAuditoria.ACAO_EVENTO_RESCINDIDO,
                detalhes={
                    'evento_id': evento.id, 'evento_numero': evento.numero,
                    'contrato_numero': r['contrato'].numero, 'desfecho': r['desfecho'],
                    **{k: str(r[k]) for k in (
                        'valor_pago', 'multa', 'retido', 'indenizacao', 'devolucao',
                        'valor_producao', 'valor_entregue',
                    )},
                    'conta_pagar': conta.numero if conta else None, 'observacao': observacao,
                },
                request=request,
            )
            self.log_mudanca_status(evento, de=de, para='cancelado')

        _notificar_evento(evento, MSG_EVENTO_CANCELADO.format(numero=evento.numero))
        return self._resposta_detalhe(evento)
