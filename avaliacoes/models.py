from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q

from empresas.models import Empresa
from ifood.models import ConfiguracaoIFood, PedidoIFood
from usuarios.models import Usuario


class ConfiguracaoAvaliacoes(models.Model):
    """1 linha por empresa — sempre via `.get(empresa)`. Nasce desligada (sync e IA)."""

    MODO_CHOICES = [
        ('desligado', 'Desligado'),
        ('sugestao', 'Sugestão (humano aprova)'),
        ('auto_positivas', 'Automático só para notas altas'),
        ('automatico', 'Automático'),
    ]

    empresa = models.OneToOneField(Empresa, on_delete=models.PROTECT, related_name='config_avaliacoes')
    sincronizacao_ativa = models.BooleanField(default=False)
    modo = models.CharField(max_length=16, choices=MODO_CHOICES, default='desligado')
    nota_minima_auto = models.DecimalField(max_digits=2, decimal_places=1, default=Decimal('4.0'))
    prazo_resposta_dias = models.PositiveSmallIntegerField(default=5)
    alerta_horas_antes = models.PositiveSmallIntegerField(default=24)
    ia_modelo = models.CharField(max_length=60, default='claude-haiku-5-5')
    ia_timeout_segundos = models.PositiveSmallIntegerField(default=30)
    instrucoes_tom = models.TextField(blank=True, default='')
    assinatura = models.CharField(max_length=60, blank=True, default='')
    ultima_sincronizacao_em = models.DateTimeField(null=True, blank=True)
    ultimo_erro_sincronizacao = models.TextField(blank=True, default='')
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Configuração de Avaliações'
        verbose_name_plural = 'Configurações de Avaliações'

    @classmethod
    def get(cls, empresa):
        obj, _ = cls.objects.get_or_create(empresa=empresa)
        return obj

    def clean(self):
        if not (Decimal('3.0') <= self.nota_minima_auto <= Decimal('5.0')):
            raise ValidationError({'nota_minima_auto': 'Deve ficar entre 3,0 e 5,0.'})
        if not (1 <= self.prazo_resposta_dias <= 6):
            raise ValidationError({'prazo_resposta_dias': 'Deve ficar entre 1 e 6 dias (o iFood fecha em 7).'})

    def __str__(self):
        return f'Avaliações ({self.empresa.nome})'


SITUACOES_TERMINAIS = ('sem_comentario', 'respondida', 'respondida_fora', 'ignorada', 'expirada')


class AvaliacaoIFood(models.Model):
    """Espelho da avaliação no iFood + estado do fluxo no CRM. Sem DELETE."""

    SITUACAO_CHOICES = [
        ('aguardando_ia', 'Aguardando IA'),
        ('sugerida', 'Sugerida'),
        ('revisar', 'Revisar'),
        ('falha', 'Falha no envio'),
        ('respondida', 'Respondida'),
        ('respondida_fora', 'Respondida fora do CRM'),
        ('sem_comentario', 'Sem comentário'),
        ('ignorada', 'Ignorada'),
        ('expirada', 'Expirada'),
    ]

    empresa = models.ForeignKey(Empresa, on_delete=models.PROTECT, related_name='avaliacoes_ifood')
    configuracao_ifood = models.ForeignKey(
        ConfiguracaoIFood, on_delete=models.PROTECT, related_name='avaliacoes',
    )
    review_id = models.CharField(max_length=100, unique=True)
    pedido = models.ForeignKey(
        PedidoIFood, on_delete=models.SET_NULL, null=True, blank=True, related_name='avaliacoes',
    )
    pedido_ifood_id = models.CharField(max_length=100, blank=True, default='')  # order.id do payload
    pedido_display_id = models.CharField(max_length=20, blank=True, default='')  # order.shortId
    nota = models.DecimalField(max_digits=2, decimal_places=1)
    comentario = models.TextField(blank=True, default='')
    cliente_nome = models.CharField(max_length=200, blank=True, default='')
    criada_em_ifood = models.DateTimeField()
    status_ifood = models.CharField(max_length=40, blank=True, default='')
    visibilidade = models.CharField(max_length=20, blank=True, default='')
    resposta_ifood = models.TextField(blank=True, default='')
    questionario = models.JSONField(default=list, blank=True)
    payload = models.JSONField(default=dict, blank=True)
    situacao = models.CharField(max_length=20, choices=SITUACAO_CHOICES, db_index=True)
    prazo_resposta_em = models.DateTimeField()
    tentativas_ia = models.PositiveSmallIntegerField(default=0)
    alerta_prazo_enviado_em = models.DateTimeField(null=True, blank=True)
    sincronizada_em = models.DateTimeField()
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Avaliação iFood'
        verbose_name_plural = 'Avaliações iFood'
        ordering = ['-criada_em_ifood']
        indexes = [
            models.Index(fields=['empresa', 'situacao']),
            models.Index(fields=['situacao', 'prazo_resposta_em']),
        ]

    @property
    def terminal(self):
        return self.situacao in SITUACOES_TERMINAIS

    def __str__(self):
        return f'Avaliação {self.nota} — pedido #{self.pedido_display_id or self.pedido_ifood_id[:8]}'


class RespostaAvaliacao(models.Model):
    """Log imutável de cada texto gerado ou escrito. Sem DELETE/PATCH — editar é criar outra."""

    ORIGEM_CHOICES = [('ia', 'IA'), ('humano', 'Humano')]
    STATUS_CHOICES = [
        ('sugerida', 'Sugerida'), ('enviada', 'Enviada'), ('falha', 'Falha'), ('descartada', 'Descartada'),
    ]

    avaliacao = models.ForeignKey(AvaliacaoIFood, on_delete=models.PROTECT, related_name='respostas')
    origem = models.CharField(max_length=8, choices=ORIGEM_CHOICES)
    texto = models.TextField()
    acao_ia = models.CharField(max_length=10, blank=True, default='')  # responder | revisar
    motivo_ia = models.TextField(blank=True, default='')
    modelo = models.CharField(max_length=60, blank=True, default='')
    status = models.CharField(max_length=12, choices=STATUS_CHOICES)
    autor = models.ForeignKey(Usuario, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    autor_nome = models.CharField(max_length=200, blank=True, default='')
    envio_automatico = models.BooleanField(default=False)
    erro = models.TextField(blank=True, default='')
    enviado_em = models.DateTimeField(null=True, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Resposta de Avaliação'
        verbose_name_plural = 'Respostas de Avaliação'
        ordering = ['criado_em']
        constraints = [
            models.UniqueConstraint(
                fields=['avaliacao'], condition=Q(status='enviada'), name='uniq_resposta_enviada_por_avaliacao',
            ),
        ]
