"""Gravação das mensagens lidas pela extensão (Fase 5A). Só grava — nunca chama IA nem faz HTTP."""
import hashlib
import re
from datetime import timedelta

from django.db import IntegrityError, transaction
from django.utils import timezone

from ifood.models import PedidoIFood

from .models import ConversaChat, MensagemChat

AUTORES = ('cliente', 'loja', 'sistema')
MAX_BALOES = 20
MAX_TEXTO = 4000
JANELA_PEDIDO_HORAS = 24
HORARIO_RE = re.compile(r'^\d{1,2}:\d{2}$')
# Status de saída que o CRM mandou (ou pode ter mandado): o balão da loja com esse texto é "nosso".
STATUS_SAIDA_PROPRIA = ('enviada', 'enviando', 'incerta')


def normalizar(texto):
    return ' '.join(str(texto or '').split())


def hash_entrada(pedido_id, autor, texto, horario):
    return hashlib.sha256(f'{pedido_id}|{autor}|{texto}|{horario}'.encode('utf-8')).hexdigest()


def resolver_pedido(display_id, empresas_ids):
    """Pedido mais recente com esse #NNNN entre as empresas do token, criado nas últimas 24 h."""
    return (
        PedidoIFood.objects.select_related('empresa')
        .filter(
            display_id=str(display_id).strip(), empresa_id__in=empresas_ids,
            ifood_criado_em__gte=timezone.now() - timedelta(hours=JANELA_PEDIDO_HORAS),
        )
        .order_by('-ifood_criado_em').first()
    )


def limpar_baloes(brutos):
    """Valida o payload da extensão. Devolve lista de dicts {autor, texto, horario} ou None se inválido."""
    if not isinstance(brutos, list) or not brutos:
        return None
    limpos = []
    for b in brutos[:MAX_BALOES]:
        if not isinstance(b, dict):
            continue
        autor = b.get('autor')
        texto = str(b.get('texto') or '').strip()[:MAX_TEXTO]
        horario = str(b.get('horario') or '').strip()
        if autor not in AUTORES or not texto:
            continue
        limpos.append({'autor': autor, 'texto': texto, 'horario': horario if HORARIO_RE.match(horario) else ''})
    return limpos or None


def registrar_baloes(pedido, baloes):
    """Grava os balões novos (ordem cronológica). Devolve quantos foram gravados.

    - cliente → entrada/`cliente`; marca `aguardando_humano`.
    - sistema → entrada/`sistema`; nunca mexe no estado da conversa.
    - loja que não corresponde a nenhuma saída nossa → alguém digitou no Gestor: saída/`loja_gestor`,
      conversa em modo humano e deixa de aguardar.
    """
    novos = 0
    with transaction.atomic():
        conversa, _ = ConversaChat.objects.select_for_update().get_or_create(
            pedido=pedido, defaults={'empresa': pedido.empresa},
        )
        proprias = {
            normalizar(t) for t in MensagemChat.objects.filter(
                pedido=pedido, direcao='saida', status__in=STATUS_SAIDA_PROPRIA,
            ).values_list('texto', flat=True)
        }
        agora = timezone.now()
        for b in baloes:
            autor, texto, horario = b['autor'], b['texto'], b['horario']
            if autor == 'loja' and normalizar(texto) in proprias:
                continue  # eco de mensagem enviada pelo CRM
            h = hash_entrada(pedido.pk, autor, texto, horario)
            if MensagemChat.objects.filter(hash_entrada=h).exists():
                continue
            direcao, origem = {
                'cliente': ('entrada', 'cliente'), 'sistema': ('entrada', 'sistema'),
                'loja': ('saida', 'loja_gestor'),
            }[autor]
            try:
                with transaction.atomic():
                    MensagemChat.objects.create(
                        empresa=pedido.empresa, pedido=pedido, direcao=direcao, origem=origem, texto=texto,
                        status='recebida' if direcao == 'entrada' else 'enviada',
                        enviado_em=agora if direcao == 'saida' else None, hash_entrada=h,
                    )
            except IntegrityError:
                continue  # corrida entre dois requests: o hash único venceu
            novos += 1
            if autor == 'cliente':
                conversa.aguardando_humano = True
                conversa.ultima_entrada_em = agora
            elif autor == 'loja':
                conversa.aguardando_humano = False
                conversa.modo = 'humano'
        conversa.save()
    return novos
