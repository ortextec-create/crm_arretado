"""Envio de resposta ao iFood — ÚNICO caminho de envio (ver AVALIACOES.md)."""
import logging

from django.db import transaction
from django.utils import timezone

from ifood.ifood_client import IFoodAPIError, IFoodClient

from .models import AvaliacaoIFood, ConfiguracaoAvaliacoes, RespostaAvaliacao
from .validacao import validar_texto

logger = logging.getLogger(__name__)


class EnvioNaoPermitido(Exception):
    """Situação terminal, prazo vencido ou já respondida — 409."""


class ErroValidacao(Exception):
    def __init__(self, erros):
        super().__init__('; '.join(erros))
        self.erros = erros


class ErroIFood(Exception):
    """O iFood recusou ou falhou — 502. `corpo` é a resposta crua para mostrar na tela."""

    def __init__(self, status_code, corpo):
        super().__init__(f'iFood respondeu {status_code}')
        self.status_code = status_code
        self.corpo = corpo


def enviar_resposta(avaliacao, texto, *, origem='humano', autor=None, resposta_ia=None, homologacao=False):
    """
    Publica `texto` como resposta. Em `homologacao=True` (só na instância isolada) NÃO aplica a validação local nem
    a trava de situação: o pedido vai ao iFood de qualquer jeito, para o analista ver a recusa da própria API.
    """
    cfg = ConfiguracaoAvaliacoes.get(avaliacao.empresa)
    if homologacao:
        texto_final = texto or ''
    else:
        texto_final, erros = validar_texto(texto, cfg.assinatura, avaliacao.empresa.nome)
        if erros:
            raise ErroValidacao(erros)

    erro_ifood = None
    with transaction.atomic():
        av = AvaliacaoIFood.objects.select_for_update().get(pk=avaliacao.pk)
        if not homologacao:
            if av.terminal:
                raise EnvioNaoPermitido(f'Esta avaliação já está "{av.get_situacao_display()}".')
            if av.prazo_resposta_em < timezone.now():
                raise EnvioNaoPermitido('O prazo para responder esta avaliação já venceu.')
            if av.respostas.filter(status='enviada').exists():
                raise EnvioNaoPermitido('Esta avaliação já tem uma resposta enviada.')

        resposta = RespostaAvaliacao.objects.create(
            avaliacao=av, origem=origem, texto=texto_final, status='sugerida', autor=autor,
            autor_nome=autor.name if autor else '', envio_automatico=autor is None and origem == 'ia',
            modelo=(resposta_ia.modelo if resposta_ia else ''),
        )
        try:
            IFoodClient(av.configuracao_ifood).responder_avaliacao(av.review_id, texto_final)
        except IFoodAPIError as exc:
            corpo = exc.response.text[:500] if getattr(exc, 'response', None) is not None else str(exc)
            resposta.status, resposta.erro = 'falha', f'HTTP {exc.status_code}: {corpo}'
            if not av.terminal:
                av.situacao = 'respondida_fora' if exc.status_code == 409 else 'falha'
                av.save(update_fields=['situacao', 'atualizado_em'])
            erro_ifood = ErroIFood(exc.status_code, corpo)
            logger.warning('iFood recusou resposta da avaliação %s: %s', av.review_id, exc.status_code)
        except Exception as exc:  # noqa: BLE001 — rede/timeout: nunca reenvia sozinho
            resposta.status, resposta.erro = 'falha', f'erro de rede: {exc}'[:500]
            if not av.terminal:
                av.situacao = 'falha'
                av.save(update_fields=['situacao', 'atualizado_em'])
            erro_ifood = ErroIFood(None, str(exc)[:500])
            logger.exception('Falha ao enviar resposta da avaliação %s', av.review_id)
        else:
            resposta.status, resposta.enviado_em = 'enviada', timezone.now()
            av.situacao, av.resposta_ifood = 'respondida', texto_final
            av.save(update_fields=['situacao', 'resposta_ifood', 'atualizado_em'])
        resposta.save()

    if erro_ifood:
        raise erro_ifood
    return resposta
