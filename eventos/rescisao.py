"""
Regras do modelo de contrato 2027.1 (rescisão, desistência, mudança de data).

Só valem para evento regido por contrato 2027.1. Contrato 2026 segue as regras
de adiamento.py, sem mudança.
"""
import datetime
from decimal import Decimal

from django.db.models import Q
from django.utils import timezone

from . import adiamento as regras_adiamento
from .adiamento import _q
from .models import Contrato

ZERO = Decimal('0')

DESFECHOS = ('rescisao', 'rescisao_empresa', 'desistencia', 'forca_maior', 'acordo_manual')


def _contratos(evento):
    """Contratos não cancelados do evento, inclusive o emitido do orçamento
    antes da conversão (esse fica com `evento` vazio)."""
    return (
        Contrato.objects.filter(Q(evento=evento) | Q(orcamento__evento=evento))
        .exclude(status='cancelado').order_by('-criado_em', '-id').distinct()
    )


def contrato_2027(evento):
    """O contrato mais recente do evento, se for do modelo 2027.1; senão None."""
    contrato = _contratos(evento).first()
    return contrato if contrato and contrato.modelo_versao == Contrato.MODELO_2027 else None


def desistencia_ate(evento):
    """Último dia da desistência (10ª, parágrafo único), contado da primeira
    assinatura à distância — reemitir o contrato não reabre o prazo."""
    contrato = contrato_2027(evento)
    if not contrato:
        return None
    primeiro = _contratos(evento).filter(
        celebrado_a_distancia=True, modelo_versao=Contrato.MODELO_2027,
    ).last()
    if not primeiro:
        return None
    dias = primeiro.config_emissao().prazo_desistencia_dias
    return timezone.localdate(primeiro.criado_em) + datetime.timedelta(days=dias)


def valor_base_multa(contrato):
    """Valor total do contrato (ou do último aditivo) sem as multas de
    alteração de data já somadas — multa não incide sobre multa."""
    aditivo = contrato.aditivos.order_by('-criado_em', '-id').first()
    if aditivo:
        return aditivo.valor_total_novo - aditivo.multa_alteracao_data_novo
    return contrato.valor_total - contrato.multa_alteracao_data


def multa_remarcacao(evento, data_nova, hoje):
    """Cláusula 20ª, para pedido da CONTRATANTE: (percentual, valor) ou None."""
    contrato = contrato_2027(evento)
    if not contrato or data_nova == evento.data_evento:
        return None
    cfg = contrato.config_emissao()
    antecedencia = (evento.data_evento - hoje).days
    if antecedencia >= cfg.prazo_aviso_rescisao_dias:
        return None
    producao = evento.status in ('em_producao', 'pronto')
    pct = regras_adiamento.faixa_multa_pct(antecedencia, producao, cfg)
    return pct, _q(valor_base_multa(contrato) * pct / 100)


def calcular_acerto(desfecho, valor_pago, valor_contrato, multa_pct, indenizacao_pct,
                    produzido=ZERO, entregue=ZERO):
    """Devolve multa, retido, indenizacao e devolucao. Fecha sempre:
    multa + retido + devolucao - indenizacao == valor_pago.

    rescisao: retém max(multa, produzido não entregue) + entregue, limitado ao
    pago (11ª, §§ 1º e 2º).
    """
    pago = Decimal(valor_pago)
    multa = retido = indenizacao = ZERO
    if desfecho == 'rescisao':
        multa_cheia = _q(Decimal(valor_contrato) * Decimal(multa_pct) / 100)
        total = min(max(multa_cheia, Decimal(produzido)) + Decimal(entregue), pago)
        multa = min(multa_cheia, total)
        retido = total - multa
    elif desfecho == 'forca_maior':
        retido = min(Decimal(produzido) + Decimal(entregue), pago)
    elif desfecho == 'rescisao_empresa':
        indenizacao = _q(Decimal(valor_contrato) * Decimal(indenizacao_pct) / 100)
    elif desfecho != 'desistencia':
        raise ValueError(f'desfecho inválido: {desfecho}')
    return {
        'multa': _q(multa), 'retido': _q(retido), 'indenizacao': _q(indenizacao),
        'devolucao': _q(pago - multa - retido + indenizacao),
    }
