"""Motor das respostas (ver AVALIACOES.md). `enviar_resposta()` é o ÚNICO caminho de envio ao iFood."""
import logging
import re
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from atendimento.models import TelefoneAlertaAtendimento
from ifood.ifood_client import IFoodAPIError, IFoodClient
from notificacoes.servico import notificar

from . import ia_client
from .models import SITUACOES_TERMINAIS, AvaliacaoIFood, ConfiguracaoAvaliacoes, RespostaAvaliacao
from .prompt import montar_prompt
from .validacao import validar_texto

logger = logging.getLogger(__name__)

MAX_POR_EXECUCAO = 30
MAX_TENTATIVAS_IA = 2
MAX_SUGESTOES_IA = 4  # a primeira + 3 "gerar outra"
NOTA_NUNCA_AUTOMATICA = 2
SITUACOES_NA_FILA = ('sugerida', 'revisar', 'falha')
SITUACOES_ABERTAS = ('aguardando_ia',) + SITUACOES_NA_FILA
# Segunda trava além do prompt: texto de IA que toca nisso vai para um humano.
_TERMOS_SENSIVEIS = re.compile(
    r'reembols|estorn|cupo[mn]|desconto|brinde|gr[aá]tis|cortesia|compensa|whats|instagram|telefone|e-?mail',
    re.IGNORECASE,
)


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

        if resposta_ia and resposta_ia.status == 'sugerida' and resposta_ia.texto == _limpar(texto):
            resposta = resposta_ia  # texto igual ao sugerido: reaproveita o registro da IA
            resposta.texto = texto_final
        else:
            resposta = RespostaAvaliacao(avaliacao=av, origem=origem, texto=texto_final, status='sugerida')
        resposta.autor, resposta.autor_nome = autor, autor.name if autor else ''
        resposta.envio_automatico = autor is None and resposta.origem == 'ia'
        resposta.save()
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


# ─── Motor (cron `responder_avaliacoes`) ─────────────────────────────────────


def _limpar(texto):
    return re.sub(r'\s+', ' ', (texto or '').strip())


def consultar_ia(avaliacao, cfg):
    """
    Chama a IA e valida. Não grava nada. Devolve {'acao', 'texto', 'motivo'}.
    Levanta IAAvaliacaoError (falha da IA) ou ErroValidacao (texto de "responder" fora das regras).
    """
    system, usuario = montar_prompt(avaliacao, cfg)
    saida = ia_client.gerar(system, usuario, modelo=cfg.ia_modelo, timeout=cfg.ia_timeout_segundos)
    saida['texto'] = _limpar(saida['texto'])
    _, erros = validar_texto(saida['texto'], cfg.assinatura, avaliacao.empresa.nome)
    if erros:
        if saida['acao'] == 'responder':
            raise ErroValidacao(erros)
        saida['texto'] = ''
    if saida['acao'] == 'responder' and _TERMOS_SENSIVEIS.search(saida['texto']):
        saida['acao'], saida['motivo'] = 'revisar', 'O texto cita compensação ou contato externo.'
    return saida


def gerar_sugestao(avaliacao, cfg):
    """Gera e grava a sugestão de uma avaliação `aguardando_ia`. Devolve a RespostaAvaliacao ou None."""
    try:
        saida, falha = consultar_ia(avaliacao, cfg), ''
    except (ia_client.IAAvaliacaoError, ErroValidacao) as exc:
        saida, falha = None, str(exc)
        logger.warning('IA falhou na avaliação %s: %s', avaliacao.review_id, falha)

    with transaction.atomic():
        av = AvaliacaoIFood.objects.select_for_update().get(pk=avaliacao.pk)
        if av.situacao != 'aguardando_ia':  # mudou enquanto a IA respondia
            return None
        if falha:
            av.tentativas_ia += 1
            if av.tentativas_ia >= MAX_TENTATIVAS_IA:
                av.situacao = 'revisar'
            av.save(update_fields=['tentativas_ia', 'situacao', 'atualizado_em'])
            return None
        resposta = RespostaAvaliacao.objects.create(
            avaliacao=av, origem='ia', status='sugerida', texto=saida['texto'], acao_ia=saida['acao'],
            motivo_ia=saida['motivo'], modelo=cfg.ia_modelo,
        )
        av.situacao = 'sugerida' if saida['acao'] == 'responder' else 'revisar'
        av.save(update_fields=['situacao', 'atualizado_em'])
    return resposta


def pode_enviar_sozinho(avaliacao, resposta, cfg):
    if resposta.acao_ia != 'responder' or avaliacao.nota <= NOTA_NUNCA_AUTOMATICA:
        return False
    if cfg.modo == 'automatico':
        return True
    return cfg.modo == 'auto_positivas' and avaliacao.nota >= cfg.nota_minima_auto


def expirar(empresa, agora):
    return (AvaliacaoIFood.objects.filter(empresa=empresa, prazo_resposta_em__lt=agora)
            .exclude(situacao__in=SITUACOES_TERMINAIS)
            .update(situacao='expirada', atualizado_em=agora))


def alertar_prazo(cfg, agora):
    """Um WhatsApp agrupado por empresa para a equipe. Só marca como avisada se algum envio saiu."""
    ids = list(AvaliacaoIFood.objects.filter(
        empresa=cfg.empresa, situacao__in=SITUACOES_NA_FILA, alerta_prazo_enviado_em__isnull=True,
        prazo_resposta_em__gte=agora, prazo_resposta_em__lte=agora + timedelta(hours=cfg.alerta_horas_antes),
    ).values_list('pk', flat=True))
    if not ids:
        return 0
    mensagem = (f'{cfg.empresa.nome}: {len(ids)} avaliação(ões) do iFood vencem em até '
                f'{cfg.alerta_horas_antes} h sem resposta.')
    enviados = [notificar(t.numero, mensagem, tipo='alerta_avaliacao')
                for t in TelefoneAlertaAtendimento.objects.filter(ativo=True)]
    if not any(enviados):
        return 0
    AvaliacaoIFood.objects.filter(pk__in=ids).update(alerta_prazo_enviado_em=agora)
    return len(ids)


def processar_empresa(cfg, *, dry_run=False, saida=lambda linha: None):
    """Expira, gera, envia (quando o modo permite) e alerta. Em `dry_run` só chama a IA e imprime."""
    agora = timezone.now()
    contagem = {'expiradas': 0, 'geradas': 0, 'enviadas': 0, 'falhas': 0, 'alertadas': 0}
    if not dry_run:
        contagem['expiradas'] = expirar(cfg.empresa, agora)

    pendentes = (AvaliacaoIFood.objects
                 .filter(empresa=cfg.empresa, situacao='aguardando_ia', prazo_resposta_em__gte=agora)
                 .select_related('empresa', 'pedido', 'configuracao_ifood')
                 .order_by('criada_em_ifood')[:MAX_POR_EXECUCAO])
    for av in pendentes:
        try:
            if dry_run:
                r = consultar_ia(av, cfg)
                saida(f'[{av.nota}] {av.comentario}\n  -> {r["acao"]}: {r["texto"]} ({r["motivo"]})')
                contagem['geradas'] += 1
                continue
            resposta = gerar_sugestao(av, cfg)
            if not resposta:
                contagem['falhas'] += 1
                continue
            contagem['geradas'] += 1
            # Só envia o que foi gerado agora: trocar de modo nunca publica a fila antiga de uma vez.
            if pode_enviar_sozinho(av, resposta, cfg):
                enviar_resposta(av, resposta.texto, origem='ia', resposta_ia=resposta)
                contagem['enviadas'] += 1
        except Exception:  # noqa: BLE001 — uma avaliação ruim não para as demais
            logger.exception('Falha ao processar a avaliação %s', av.review_id)
            contagem['falhas'] += 1

    if not dry_run:
        contagem['alertadas'] = alertar_prazo(cfg, agora)
    return contagem


# ─── Ações humanas da fila ───────────────────────────────────────────────────


def sugestao_atual(avaliacao):
    """Texto mais recente ainda aproveitável (sugerido, ou que falhou no envio). Usa o prefetch de `respostas`."""
    respostas = [r for r in avaliacao.respostas.all() if r.texto and r.status in ('sugerida', 'falha')]
    return max(respostas, key=lambda r: (r.criado_em, r.pk), default=None)


def _travar_aberta(pk):
    av = AvaliacaoIFood.objects.select_for_update().get(pk=pk)
    if av.situacao not in SITUACOES_ABERTAS:
        raise EnvioNaoPermitido(f'Esta avaliação já está "{av.get_situacao_display()}".')
    if av.prazo_resposta_em < timezone.now():
        raise EnvioNaoPermitido('O prazo para responder esta avaliação já venceu.')
    return av


def regerar(avaliacao):
    """Nova sugestão pedida por um humano. Nunca publica."""
    cfg = ConfiguracaoAvaliacoes.get(avaliacao.empresa)
    with transaction.atomic():
        av = _travar_aberta(avaliacao.pk)
        if av.respostas.filter(origem='ia').count() >= MAX_SUGESTOES_IA:
            raise EnvioNaoPermitido('Limite de sugestões da IA atingido. Escreva a resposta.')

    saida = consultar_ia(avaliacao, cfg)  # fora da transação: é HTTP

    with transaction.atomic():
        av = _travar_aberta(avaliacao.pk)
        av.respostas.filter(status='sugerida').update(status='descartada')
        RespostaAvaliacao.objects.create(
            avaliacao=av, origem='ia', status='sugerida', texto=saida['texto'], acao_ia=saida['acao'],
            motivo_ia=saida['motivo'], modelo=cfg.ia_modelo,
        )
        av.situacao = 'sugerida' if saida['acao'] == 'responder' else 'revisar'
        av.save(update_fields=['situacao', 'atualizado_em'])


def descartar(avaliacao):
    """A equipe decidiu não responder."""
    with transaction.atomic():
        av = AvaliacaoIFood.objects.select_for_update().get(pk=avaliacao.pk)
        if av.terminal:
            raise EnvioNaoPermitido(f'Esta avaliação já está "{av.get_situacao_display()}".')
        av.respostas.filter(status='sugerida').update(status='descartada')
        av.situacao = 'ignorada'
        av.save(update_fields=['situacao', 'atualizado_em'])
