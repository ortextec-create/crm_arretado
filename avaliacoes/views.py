import logging
from datetime import timedelta

from django.conf import settings
from django.db.models import Avg, Case, DateTimeField, F, IntegerField, Value, When
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from auditoria.models import LogAuditoria
from auditoria.utils import registrar
from empresas.models import Empresa
from ifood.ifood_client import REVIEWS_URL, IFoodAPIError, IFoodClient
from ifood.models import ConfiguracaoIFood
from usuarios.authentication import TokenAuthentication
from usuarios.permissions import IsAdminRole

from . import servico
from .ia_client import IAAvaliacaoError
from .models import AvaliacaoIFood, ConfiguracaoAvaliacoes, RespostaAvaliacao
from .serializers import AvaliacaoDetalheSerializer, AvaliacaoSerializer, ConfiguracaoAvaliacoesSerializer
from .sincronizacao import sincronizar
from .validacao import validar_texto

logger = logging.getLogger(__name__)


def modo_homologacao():
    """Só a instância isolada (config.settings_homologacao) liga isto. Em produção é sempre False."""
    return bool(getattr(settings, 'AVALIACOES_MODO_HOMOLOGACAO', False))


def _resolver_empresa(request):
    """`?empresa=<id>` > `empresa_ativa` do usuário > `Empresa.get_padrao()`. Não-admin só vê as suas."""
    param = request.query_params.get('empresa')
    if param and param != 'todas':
        empresa = get_object_or_404(Empresa, pk=param)
        if not IsAdminRole().has_permission(request, None):
            vinculadas = list(request.user.empresas.all()) or [Empresa.get_padrao()]
            if empresa not in vinculadas:
                raise Http404
        return empresa
    if getattr(request.user, 'empresa_ativa_id', None):
        return request.user.empresa_ativa
    return Empresa.get_padrao()


class CrmAuthMixin:
    authentication_classes = [TokenAuthentication]
    permission_classes = [IsAuthenticated]


class ConfiguracaoView(CrmAuthMixin, APIView):
    def _payload(self, cfg):
        return {**ConfiguracaoAvaliacoesSerializer(cfg).data, 'modo_homologacao': modo_homologacao()}

    def get(self, request):
        return Response(self._payload(ConfiguracaoAvaliacoes.get(_resolver_empresa(request))))

    def patch(self, request):
        cfg = ConfiguracaoAvaliacoes.get(_resolver_empresa(request))
        campos = list(request.data.keys())
        antes = {c: str(getattr(cfg, c)) for c in campos if hasattr(cfg, c)}
        ser = ConfiguracaoAvaliacoesSerializer(cfg, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        ser.save()
        depois = {c: str(getattr(cfg, c)) for c in campos if hasattr(cfg, c)}
        registrar(request.user, LogAuditoria.ACAO_CONFIG_AVALIACOES_ALTERADA,
                  detalhes={'empresa': cfg.empresa_id, 'antes': antes, 'depois': depois}, request=request)
        return Response(self._payload(cfg))


class AvaliacaoListView(CrmAuthMixin, APIView):
    """Filtros: situacao (repetível), nota_min, nota_max, data_inicio, data_fim, com_comentario, limit (máx. 200)."""

    def get(self, request):
        qs = AvaliacaoIFood.objects.filter(empresa=_resolver_empresa(request))
        p = request.query_params
        if p.getlist('situacao'):
            qs = qs.filter(situacao__in=p.getlist('situacao'))
        if p.get('nota_min'):
            qs = qs.filter(nota__gte=p['nota_min'])
        if p.get('nota_max'):
            qs = qs.filter(nota__lte=p['nota_max'])
        if p.get('data_inicio'):
            qs = qs.filter(criada_em_ifood__date__gte=p['data_inicio'])
        if p.get('data_fim'):
            qs = qs.filter(criada_em_ifood__date__lte=p['data_fim'])
        if p.get('com_comentario') in ('1', 'true'):
            qs = qs.exclude(comentario='')
        try:
            limit = max(1, min(int(p.get('limit', 100)), 200))
        except ValueError:
            raise ValidationError({'limit': 'Número inválido.'})
        # Fila primeiro (prazo mais curto no topo), depois o resto do mais novo para o mais antigo.
        qs = qs.annotate(
            grupo=Case(When(situacao__in=servico.SITUACOES_ABERTAS, then=Value(0)), default=Value(1),
                       output_field=IntegerField()),
            prazo_fila=Case(When(situacao__in=servico.SITUACOES_ABERTAS, then=F('prazo_resposta_em')),
                            output_field=DateTimeField()),
        ).order_by('grupo', 'prazo_fila', '-criada_em_ifood').prefetch_related('respostas')
        return Response(AvaliacaoSerializer(qs[:limit], many=True).data)


class AvaliacaoDetalheView(CrmAuthMixin, APIView):
    def get(self, request, pk):
        av = get_object_or_404(AvaliacaoIFood.objects.prefetch_related('respostas'), pk=pk,
                               empresa=_resolver_empresa(request))
        return Response(AvaliacaoDetalheSerializer(av).data)


class ResponderView(CrmAuthMixin, APIView):
    def post(self, request, pk):
        av = get_object_or_404(AvaliacaoIFood, pk=pk, empresa=_resolver_empresa(request))
        texto = request.data.get('texto', '')
        try:
            resposta = servico.enviar_resposta(av, texto, origem='humano', autor=request.user,
                                               homologacao=modo_homologacao())
        except servico.ErroValidacao as exc:
            return Response({'detail': ' '.join(exc.erros), 'erros': exc.erros}, status=status.HTTP_400_BAD_REQUEST)
        except servico.EnvioNaoPermitido as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_409_CONFLICT)
        except servico.ErroIFood as exc:
            return Response(
                {'detail': 'O iFood recusou a resposta.', 'ifood_status': exc.status_code, 'ifood_corpo': exc.corpo},
                status=status.HTTP_502_BAD_GATEWAY,
            )
        registrar(request.user, LogAuditoria.ACAO_AVALIACAO_RESPOSTA_MANUAL,
                  detalhes={'avaliacao': av.pk, 'review_id': av.review_id}, request=request)
        av.refresh_from_db()
        return Response(AvaliacaoDetalheSerializer(av).data)


class AcaoAvaliacaoView(CrmAuthMixin, APIView):
    """Base das ações da fila: resolve a avaliação da empresa e traduz os erros do serviço."""

    def post(self, request, pk):
        av = get_object_or_404(AvaliacaoIFood.objects.prefetch_related('respostas'), pk=pk,
                               empresa=_resolver_empresa(request))
        try:
            self.executar(request, av)
        except servico.ErroValidacao as exc:
            return Response({'detail': ' '.join(exc.erros), 'erros': exc.erros}, status=status.HTTP_400_BAD_REQUEST)
        except servico.EnvioNaoPermitido as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_409_CONFLICT)
        except IAAvaliacaoError as exc:
            logger.warning('IA falhou ao gerar sugestão da avaliação %s: %s', av.review_id, exc)
            return Response({'detail': 'A IA não conseguiu gerar uma sugestão agora.'},
                            status=status.HTTP_502_BAD_GATEWAY)
        except servico.ErroIFood as exc:
            return Response(
                {'detail': 'O iFood recusou a resposta.', 'ifood_status': exc.status_code, 'ifood_corpo': exc.corpo},
                status=status.HTTP_502_BAD_GATEWAY,
            )
        atualizada = AvaliacaoIFood.objects.prefetch_related('respostas').get(pk=av.pk)
        return Response(AvaliacaoDetalheSerializer(atualizada).data)


class AprovarView(AcaoAvaliacaoView):
    """{texto?} — sem texto usa a sugestão atual."""

    def executar(self, request, av):
        if av.terminal:
            raise servico.EnvioNaoPermitido(f'Esta avaliação já está "{av.get_situacao_display()}".')
        atual = servico.sugestao_atual(av)
        texto = request.data.get('texto') or (atual.texto if atual else '')
        resposta_ia = atual if atual and atual.origem == 'ia' else None
        servico.enviar_resposta(av, texto, origem='humano', autor=request.user, resposta_ia=resposta_ia)
        registrar(request.user, LogAuditoria.ACAO_AVALIACAO_RESPOSTA_APROVADA,
                  detalhes={'avaliacao': av.pk, 'review_id': av.review_id}, request=request)


class RegerarView(AcaoAvaliacaoView):
    def executar(self, request, av):
        servico.regerar(av)


class DescartarView(AcaoAvaliacaoView):
    def executar(self, request, av):
        servico.descartar(av)
        registrar(request.user, LogAuditoria.ACAO_AVALIACAO_DESCARTADA,
                  detalhes={'avaliacao': av.pk, 'review_id': av.review_id,
                            'motivo': str(request.data.get('motivo', ''))[:300]}, request=request)


class ResumoView(CrmAuthMixin, APIView):
    def get(self, request):
        empresa = _resolver_empresa(request)
        cfg = ConfiguracaoAvaliacoes.get(empresa)
        agora = timezone.now()
        abertas = AvaliacaoIFood.objects.filter(
            empresa=empresa, situacao__in=servico.SITUACOES_ABERTAS, prazo_resposta_em__gte=agora)
        enviadas = RespostaAvaliacao.objects.filter(
            avaliacao__empresa=empresa, status='enviada', enviado_em__gte=agora - timedelta(days=7))
        media = AvaliacaoIFood.objects.filter(
            empresa=empresa, criada_em_ifood__gte=agora - timedelta(days=30)).aggregate(m=Avg('nota'))['m']
        return Response({
            'na_fila': abertas.count(),
            'vencendo_24h': abertas.filter(prazo_resposta_em__lte=agora + timedelta(hours=24)).count(),
            'respondidas_7d': enviadas.count(),
            'auto_7d': enviadas.filter(envio_automatico=True).count(),
            'nota_media_30d': round(float(media), 1) if media is not None else None,
            'ultima_sincronizacao_em': cfg.ultima_sincronizacao_em,
            'ultimo_erro_sincronizacao': cfg.ultimo_erro_sincronizacao,
        })


class PontuacaoView(CrmAuthMixin, APIView):
    """Pontuação da loja calculada das avaliações já sincronizadas (não é o número oficial do iFood).

    `atual` = média dos últimos 30 dias. `serie` = 1 ponto por dia (últimos `dias`, máx. 90) com a média do dia
    e a média móvel de 30 dias terminando naquele dia.
    """
    JANELA = 30

    def get(self, request):
        empresa = _resolver_empresa(request)
        try:
            dias = min(max(int(request.query_params.get('dias', 30)), 7), 90)
        except ValueError:
            dias = 30
        hoje = timezone.localdate()
        inicio = hoje - timedelta(days=dias - 1)
        busca_ini = inicio - timedelta(days=self.JANELA - 1)
        por_dia = {}
        qs = AvaliacaoIFood.objects.filter(
            empresa=empresa, nota__isnull=False,
            criada_em_ifood__date__gte=busca_ini - timedelta(days=1)).values_list('criada_em_ifood', 'nota')
        for criada, nota in qs:
            d = timezone.localtime(criada).date()
            if busca_ini <= d <= hoje:
                soma, n = por_dia.get(d, (0.0, 0))
                por_dia[d] = (soma + float(nota), n + 1)

        def media(d_ini, d_fim):
            soma = n = 0
            for i in range((d_fim - d_ini).days + 1):
                s, q = por_dia.get(d_ini + timedelta(days=i), (0.0, 0))
                soma += s
                n += q
            return (round(soma / n, 2) if n else None), n

        serie = []
        for i in range(dias):
            d = inicio + timedelta(days=i)
            soma, n = por_dia.get(d, (0.0, 0))
            movel, _ = media(d - timedelta(days=self.JANELA - 1), d)
            serie.append({'data': d.isoformat(), 'media_dia': round(soma / n, 2) if n else None,
                          'quantidade': n, 'media_movel': movel})
        atual, total = media(hoje - timedelta(days=self.JANELA - 1), hoje)
        return Response({'atual': atual, 'total_30d': total, 'janela_dias': self.JANELA, 'serie': serie})


class ValidarTextoView(CrmAuthMixin, APIView):
    """Contador da tela: não envia nada."""

    def post(self, request):
        cfg = ConfiguracaoAvaliacoes.get(_resolver_empresa(request))
        final, erros = validar_texto(request.data.get('texto', ''), cfg.assinatura, cfg.empresa.nome)
        return Response({'ok': not erros, 'tamanho': len(final), 'limite': 300, 'erros': erros})


class SincronizarView(CrmAuthMixin, APIView):
    permission_classes = [IsAuthenticated, IsAdminRole]

    def post(self, request):
        empresa = _resolver_empresa(request)
        resultado = sincronizar(empresa_id=empresa.pk, dias=int(request.data.get('dias', 8)))
        cfg = ConfiguracaoAvaliacoes.get(empresa)
        return Response({
            'resultado': {str(k): dict(v) for k, v in resultado.items()},
            'ultima_sincronizacao_em': cfg.ultima_sincronizacao_em,
            'ultimo_erro_sincronizacao': cfg.ultimo_erro_sincronizacao,
        })


# ─── Ao vivo (só instância de homologação) ─────────────────────────────────────

PARAMS_LISTAGEM = ('page', 'pageSize', 'dateFrom', 'dateTo', 'sort', 'sortBy', 'addCount')


class AoVivoBase(CrmAuthMixin, APIView):
    """Repassa a chamada ao iFood e devolve a requisição + a resposta CRUA (inclusive erros), para a gravação."""

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if not modo_homologacao():
            raise Http404

    def _config(self, request):
        config = ConfiguracaoIFood.objects.filter(empresa=_resolver_empresa(request)).order_by('pk').first()
        if not config:
            raise ValidationError({'detail': 'Empresa sem ConfiguracaoIFood.'})
        return config

    def _chamar(self, config, sufixo='', params=None):
        url = REVIEWS_URL.format(merchant_id=config.merchant_id) + sufixo
        cliente = IFoodClient(config)
        try:
            resp = cliente._request('GET', url, params=params or {})
            http, corpo = resp.status_code, resp.json()
        except IFoodAPIError as exc:
            http = exc.status_code
            try:
                corpo = exc.response.json()
            except Exception:  # noqa: BLE001
                corpo = {'raw': exc.response.text[:500] if exc.response is not None else str(exc)}
        return Response({
            'requisicao': {'metodo': 'GET', 'url': url, 'params': params or {}},
            'status_http': http,
            'resposta': corpo,
        })


class AoVivoListarView(AoVivoBase):
    def get(self, request):
        params = {k: request.query_params[k] for k in PARAMS_LISTAGEM if request.query_params.get(k)}
        return self._chamar(self._config(request), params=params)


class AoVivoDetalheView(AoVivoBase):
    def get(self, request, review_id):
        return self._chamar(self._config(request), sufixo=f'/{review_id}')
