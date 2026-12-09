"""Sincronização das avaliações do iFood (ver AVALIACOES.md). Só lê do iFood — nunca responde."""
import logging
from collections import Counter
from datetime import timedelta
from decimal import Decimal

from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from ifood.ifood_client import IFoodAPIError, IFoodClient
from ifood.models import ConfiguracaoIFood, PedidoIFood

from .models import AvaliacaoIFood, ConfiguracaoAvaliacoes

logger = logging.getLogger(__name__)

PAGE_SIZE = 50
MAX_PAGINAS = 200  # trava de segurança contra loop infinito


STATUS_REMOVIDA = ('INVALID', 'DISCARDED')  # violou diretrizes / removida pelo iFood
STATUS_EM_PROCESSAMENTO = 'CREATED'  # ainda não elegível; entra quando virar NOT_REPLIED


def _tem_resposta(item):
    return item.get('status') != 'NOT_REPLIED' or bool(item.get('replies'))


def situacao_inicial(item):
    """Decide a situação de uma avaliação NOVA a partir do payload (função pura)."""
    if item.get('status') in STATUS_REMOVIDA:
        return 'ignorada'
    if not (item.get('comment') or '').strip():
        return 'sem_comentario'
    if _tem_resposta(item):
        return 'respondida_fora'
    return 'aguardando_ia'


def _texto_resposta_existente(item):
    replies = item.get('replies') or []
    if not replies:
        return ''
    r = replies[-1]
    return (r.get('text') or r.get('comment') or '') if isinstance(r, dict) else str(r)


def _mensagem_erro(exc):
    if getattr(exc, 'status_code', None) == 403:
        return 'iFood recusou (403): módulo de Avaliações não habilitado no app do Portal do Desenvolvedor.'
    return str(exc)[:500]


def listar_todas(cliente, dias):
    """Pagina a listagem até o fim. Devolve a lista de itens."""
    desde = (timezone.now() - timedelta(days=dias)).strftime('%Y-%m-%dT%H:%M:%SZ')
    itens, pagina = [], 1
    while pagina <= MAX_PAGINAS:
        dados = cliente.listar_avaliacoes(
            page=pagina, pageSize=PAGE_SIZE, addCount='true', sort='DESC', sortBy='CREATED_AT', dateFrom=desde,
        )
        itens.extend(dados.get('reviews') or [])
        if pagina >= (dados.get('pageCount') or 0):
            break
        pagina += 1
    return itens


def _detalhe_ou_vazio(cliente, review_id):
    try:
        return cliente.obter_avaliacao(review_id)
    except Exception:  # noqa: BLE001 — detalhe é complemento, nunca derruba a sincronização
        logger.exception('Falha ao obter detalhe da avaliação %s', review_id)
        return {}


def _upsert(config_ifood, cfg, cliente, item, agora, dry_run):
    """Devolve a situação resultante (ou 'atualizada:<situacao>' sem criar). Nunca responde nada."""
    review_id = item['id']
    existente = AvaliacaoIFood.objects.filter(review_id=review_id).first()
    status_ifood = item.get('status', '')
    visibilidade = item.get('visibility', '')

    if existente:
        if dry_run:
            return existente.situacao
        existente.status_ifood = status_ifood
        existente.visibilidade = visibilidade
        existente.resposta_ifood = _texto_resposta_existente(item) or existente.resposta_ifood
        existente.payload = item
        existente.sincronizada_em = agora
        if not existente.terminal and status_ifood in STATUS_REMOVIDA:
            existente.situacao = 'ignorada'
        elif not existente.terminal and _tem_resposta(item) and status_ifood != STATUS_EM_PROCESSAMENTO:
            existente.situacao = 'respondida_fora'
        existente.save()
        return existente.situacao

    if status_ifood == STATUS_EM_PROCESSAMENTO:
        return 'em_processamento'  # não grava: a próxima sincronização pega quando virar NOT_REPLIED
    situacao = situacao_inicial(item)
    if dry_run:
        return situacao
    detalhe = _detalhe_ou_vazio(cliente, review_id)
    pedido_info = item.get('order') or {}
    pedido = PedidoIFood.objects.filter(ifood_order_id=pedido_info.get('id', '')).first() if pedido_info.get('id') else None
    criada = parse_datetime(item['createdAt'])
    AvaliacaoIFood.objects.create(
        empresa=config_ifood.empresa,
        configuracao_ifood=config_ifood,
        review_id=review_id,
        pedido=pedido,
        pedido_ifood_id=pedido_info.get('id', ''),
        pedido_display_id=pedido_info.get('shortId', ''),
        nota=Decimal(str(item.get('score', 0))),
        comentario=(item.get('comment') or '').strip(),
        cliente_nome=detalhe.get('customerName') or (pedido.cliente_nome if pedido else ''),
        criada_em_ifood=criada,
        status_ifood=status_ifood,
        visibilidade=visibilidade,
        resposta_ifood=_texto_resposta_existente(item),
        questionario=detalhe.get('questions') or [],
        payload=item,
        situacao=situacao,
        prazo_resposta_em=criada + timedelta(days=cfg.prazo_resposta_dias),
        sincronizada_em=agora,
    )
    return situacao


def sincronizar_config(config_ifood, *, dias=8, dry_run=False, cliente=None):
    """Sincroniza um merchant. Devolve Counter de situações. Levanta IFoodAPIError se a listagem falhar."""
    cfg = ConfiguracaoAvaliacoes.get(config_ifood.empresa)
    cliente = cliente or IFoodClient(config_ifood)
    itens = listar_todas(cliente, dias)
    contagem, agora = Counter(), timezone.now()
    for item in itens:
        try:
            with transaction.atomic():
                contagem[_upsert(config_ifood, cfg, cliente, item, agora, dry_run)] += 1
        except Exception:  # noqa: BLE001 — uma avaliação ruim não para as demais
            logger.exception('Falha ao gravar avaliação %s', item.get('id'))
            contagem['erro'] += 1
    return contagem


def sincronizar(*, empresa_id=None, dias=8, dry_run=False):
    """Percorre as ConfiguracaoIFood de empresas com `sincronizacao_ativa`. Erro numa não para as outras."""
    qs = ConfiguracaoIFood.objects.select_related('empresa')
    if empresa_id:
        qs = qs.filter(empresa_id=empresa_id)
    resultado = {}
    for config in qs:
        cfg = ConfiguracaoAvaliacoes.get(config.empresa)
        if not cfg.sincronizacao_ativa:
            continue
        try:
            contagem = sincronizar_config(config, dias=dias, dry_run=dry_run)
            resultado[config.pk] = contagem
            if not dry_run:
                cfg.ultima_sincronizacao_em = timezone.now()
                cfg.ultimo_erro_sincronizacao = ''
                cfg.save(update_fields=['ultima_sincronizacao_em', 'ultimo_erro_sincronizacao', 'atualizado_em'])
        except IFoodAPIError as exc:
            logger.warning('Sincronização de avaliações falhou (config %s): %s', config.pk, exc)
            resultado[config.pk] = {'erro': _mensagem_erro(exc)}
            if not dry_run:
                cfg.ultimo_erro_sincronizacao = _mensagem_erro(exc)
                cfg.save(update_fields=['ultimo_erro_sincronizacao', 'atualizado_em'])
        except Exception as exc:  # noqa: BLE001
            logger.exception('Erro inesperado na sincronização de avaliações (config %s)', config.pk)
            resultado[config.pk] = {'erro': str(exc)[:500]}
    return resultado
