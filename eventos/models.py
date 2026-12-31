"""
App: eventos
Modelos para agendamento de eventos com entrega futura.

Estrutura:
  - LocalEvento    → locais de festa cadastráveis e reutilizáveis
  - Orcamento      → orçamento pré-evento (ORC-0001...) — pode ser convertido em Evento
  - ItemOrcamento  → itens do orçamento (snapshot de nome/preço)
  - Evento         → pedido agendado (casamento, aniversário, etc.)
  - ItemEvento     → itens do evento (doces, bolos, salgados, massas)

Ao salvar/atualizar um Evento, um signal espelha os dados
no PedidoUnificado (app pedidos), mantendo o histórico unificado
por cliente.
"""
from decimal import Decimal

from django.db import models
from django.utils import timezone
from clientes.models import Cliente

# Brindes e Permutas (ver BRINDES_PERMUTAS.md) — item com natureza != 'venda' não fatura em
# R$: preco_unit continua o preço de tabela (referência de "valor de mercado"), só preco_total
# zera. Compartilhado entre ItemOrcamento e ItemEvento (mesmo app, sem motivo de duplicar).
NATUREZA_ITEM_CHOICES = [
    ('venda', 'Venda'),
    ('brinde', 'Brinde'),
    ('permuta', 'Permuta'),
]


# ─────────────────────────────────────────────────────────────────────────────
# Orçamento (pré-evento)
# ─────────────────────────────────────────────────────────────────────────────

class Orcamento(models.Model):

    STATUS_CHOICES = [
        ('rascunho',   'Rascunho'),
        ('enviado',    'Enviado'),
        ('aprovado',   'Aprovado'),
        ('recusado',   'Recusado'),
        ('expirado',   'Expirado'),
        ('convertido', 'Convertido'),
    ]

    TIPO_EVENTO_CHOICES = [
        ('casamento',   'Casamento'),
        ('formatura',   'Formatura'),
        ('aniversario', 'Aniversário'),
        ('corporativo', 'Corporativo'),
        ('batizado',    'Batizado'),
        ('cha',         'Chá de bebê / revelação'),
        ('outro',       'Outro'),
    ]

    TIPO_ENTREGA_CHOICES = [
        ('retirada_loja',   'Retirada na loja'),
        ('entrega_local',   'Entrega no local da festa'),
    ]

    numero           = models.CharField(max_length=20, unique=True, db_index=True)

    cliente          = models.ForeignKey(
        Cliente,
        null=True, blank=True,
        on_delete=models.SET_NULL,
        related_name='orcamentos',
    )
    cliente_nome     = models.CharField(max_length=200, blank=True, default='')
    cliente_telefone = models.CharField(max_length=30,  blank=True, default='')

    tipo_evento      = models.CharField(max_length=30, choices=TIPO_EVENTO_CHOICES, blank=True, default='')
    data_evento      = models.DateField(null=True, blank=True)
    validade         = models.DateField(null=True, blank=True,
                                        help_text='Data limite de validade do orçamento')

    status           = models.CharField(
        max_length=20, choices=STATUS_CHOICES,
        default='rascunho', db_index=True,
    )

    # Entrega
    tipo_entrega     = models.CharField(max_length=20, choices=TIPO_ENTREGA_CHOICES, default='retirada_loja')
    local            = models.ForeignKey(
        'LocalEvento',
        null=True, blank=True,
        on_delete=models.SET_NULL,
        related_name='orcamentos',
    )
    endereco_avulso  = models.CharField(
        max_length=400, blank=True, default='',
        help_text='Endereço livre quando não for usar um local cadastrado'
    )
    bairro_entrega   = models.CharField(max_length=100, blank=True, default='')
    taxa_entrega     = models.DecimalField(max_digits=8, decimal_places=2, default=0)

    subtotal         = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    desconto         = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    valor_total      = models.DecimalField(max_digits=10, decimal_places=2, default=0)

    observacoes      = models.TextField(blank=True, default='')

    # Preenchido quando o orçamento é convertido em evento
    evento           = models.OneToOneField(
        'Evento',
        null=True, blank=True,
        on_delete=models.SET_NULL,
        related_name='orcamento_origem',
    )

    criado_em        = models.DateTimeField(auto_now_add=True)
    atualizado_em    = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name        = 'Orçamento'
        verbose_name_plural = 'Orçamentos'
        ordering            = ['-criado_em']
        indexes             = [models.Index(fields=['status', 'criado_em'])]

    def __str__(self):
        nome = self.cliente.nome if self.cliente else self.cliente_nome or '—'
        return f'{self.numero} — {nome}'

    @classmethod
    def proximo_numero(cls):
        ultimo = cls.objects.order_by('-id').first()
        if not ultimo:
            return 'ORC-0001'
        try:
            seq = int(ultimo.numero.split('-')[-1]) + 1
        except (ValueError, IndexError):
            seq = cls.objects.count() + 1
        return f'ORC-{seq:04d}'

    def recalcular_totais(self):
        self.subtotal    = sum(i.preco_total for i in self.itens.all())
        self.valor_total = max(self.subtotal - self.desconto, 0) + self.taxa_entrega
        self.save(update_fields=['subtotal', 'valor_total', 'atualizado_em'])

    @property
    def nome_cliente_display(self):
        if self.cliente:
            return self.cliente.nome
        return self.cliente_nome or '—'

    @property
    def telefone_display(self):
        if self.cliente:
            return self.cliente.telefone_principal or self.cliente_telefone
        return self.cliente_telefone

    @property
    def pode_enviar(self):
        return self.status == 'rascunho'

    @property
    def pode_aprovar(self):
        return self.status in ('rascunho', 'enviado')

    @property
    def pode_recusar(self):
        return self.status in ('rascunho', 'enviado')

    @property
    def pode_converter(self):
        return self.status == 'aprovado'

    @property
    def pode_cancelar(self):
        return self.status not in ('convertido', 'recusado', 'expirado')

    @property
    def pode_restaurar(self):
        return self.status == 'expirado'


class ItemOrcamento(models.Model):
    orcamento  = models.ForeignKey(Orcamento, on_delete=models.CASCADE, related_name='itens')
    produto    = models.ForeignKey(
        'pdv.Produto',
        null=True, blank=True,
        on_delete=models.SET_NULL,
        related_name='itens_orcamento',
    )
    nome        = models.CharField(max_length=200)
    preco_unit  = models.DecimalField(max_digits=10, decimal_places=2)
    quantidade  = models.PositiveIntegerField(default=1)
    preco_total = models.DecimalField(max_digits=10, decimal_places=2)
    observacao  = models.CharField(max_length=300, blank=True, default='')
    natureza    = models.CharField(max_length=10, choices=NATUREZA_ITEM_CHOICES, default='venda')

    class Meta:
        verbose_name = 'Item de Orçamento'
        ordering     = ['id']

    def __str__(self):
        return f'{self.quantidade}x {self.nome} — {self.orcamento.numero}'

    def save(self, *args, **kwargs):
        self.preco_total = (self.preco_unit * self.quantidade) if self.natureza == 'venda' else Decimal('0.00')
        super().save(*args, **kwargs)


class ImagemInspiracao(models.Model):
    # Exatamente um dos dois é preenchido (ver Meta.constraints): quando o Evento
    # veio de um Orçamento, a imagem continua anexada ao ORÇAMENTO de origem (mesma
    # galeria compartilhada entre Orçamento e Evento, sem duplicar — ver CLAUDE.md);
    # `evento` só é usado quando não existe orçamento de origem (evento criado direto),
    # permitindo anexar imagem de inspiração a qualquer momento também nesse caso.
    orcamento  = models.ForeignKey(
        Orcamento, null=True, blank=True, on_delete=models.CASCADE, related_name='imagens_inspiracao'
    )
    evento     = models.ForeignKey(
        'Evento', null=True, blank=True, on_delete=models.CASCADE, related_name='imagens_inspiracao_diretas'
    )
    imagem     = models.ImageField(upload_to='orcamentos/inspiracao/%Y/%m/')
    criado_em  = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Imagem de Inspiração'
        ordering     = ['criado_em']
        constraints  = [
            models.CheckConstraint(
                check=(
                    models.Q(orcamento__isnull=False, evento__isnull=True) |
                    models.Q(orcamento__isnull=True, evento__isnull=False)
                ),
                name='imageminspiracao_exatamente_um_dono',
            ),
        ]

    def __str__(self):
        dono = self.orcamento.numero if self.orcamento_id else self.evento.numero
        return f'Inspiração {dono} #{self.pk}'


# ─────────────────────────────────────────────────────────────────────────────
# Local do Evento
# ─────────────────────────────────────────────────────────────────────────────

class LocalEvento(models.Model):
    nome       = models.CharField(max_length=200)
    endereco   = models.CharField(max_length=300, blank=True, default='')
    bairro     = models.CharField(max_length=100, blank=True, default='')
    cidade     = models.CharField(max_length=100, blank=True, default='Teresina')
    referencia = models.CharField(
        max_length=300, blank=True, default='',
        help_text='Ex: portão azul, fundos, sala 3'
    )
    ativo      = models.BooleanField(default=True, db_index=True)
    criado_em  = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name        = 'Local de Evento'
        verbose_name_plural = 'Locais de Evento'
        ordering            = ['nome']

    def __str__(self):
        return self.nome

    @property
    def endereco_completo(self):
        partes = [self.endereco, self.bairro, self.cidade]
        return ', '.join(p for p in partes if p)


# ─────────────────────────────────────────────────────────────────────────────
# Evento (pedido agendado)
# ─────────────────────────────────────────────────────────────────────────────

class Evento(models.Model):

    TIPO_EVENTO_CHOICES = [
        ('casamento',    'Casamento'),
        ('formatura',    'Formatura'),
        ('aniversario',  'Aniversário'),
        ('corporativo',  'Corporativo'),
        ('batizado',     'Batizado'),
        ('cha',          'Chá de bebê / revelação'),
        ('outro',        'Outro'),
    ]

    TIPO_ENTREGA_CHOICES = [
        ('retirada_loja',   'Retirada na loja'),
        ('entrega_local',   'Entrega no local da festa'),
    ]

    STATUS_CHOICES = [
        ('orcamento',    'Orçamento'),
        ('confirmado',   'Confirmado'),
        ('em_producao',  'Em produção'),
        ('pronto',       'Pronto'),
        ('adiado',       'Adiado'),
        ('entregue',     'Entregue'),
        ('cancelado',    'Cancelado'),
    ]

    # Número sequencial legível (EV-001, EV-002…)
    numero = models.CharField(max_length=20, unique=True, db_index=True)

    # Vínculo com o CRM
    cliente = models.ForeignKey(
        Cliente,
        null=True, blank=True,
        on_delete=models.SET_NULL,
        related_name='eventos',
    )
    # Nome avulso para quando não há cliente no CRM
    cliente_nome     = models.CharField(max_length=200, blank=True, default='')
    cliente_telefone = models.CharField(max_length=30,  blank=True, default='')

    # Dados do evento
    tipo_evento   = models.CharField(max_length=30, choices=TIPO_EVENTO_CHOICES, default='aniversario')
    data_evento   = models.DateField(db_index=True)
    hora_evento   = models.TimeField(null=True, blank=True)

    # Entrega
    tipo_entrega      = models.CharField(max_length=20, choices=TIPO_ENTREGA_CHOICES, default='retirada_loja')
    local             = models.ForeignKey(
        LocalEvento,
        null=True, blank=True,
        on_delete=models.SET_NULL,
        related_name='eventos',
    )
    endereco_avulso   = models.CharField(
        max_length=400, blank=True, default='',
        help_text='Endereço livre quando não for usar um local cadastrado'
    )
    bairro_entrega    = models.CharField(max_length=100, blank=True, default='')
    taxa_entrega      = models.DecimalField(max_digits=8, decimal_places=2, default=0)

    # Status
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES,
        default='orcamento', db_index=True
    )

    # Financeiro
    subtotal      = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    desconto      = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    valor_total   = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    sinal_pago    = models.DecimalField(max_digits=10, decimal_places=2, default=0,
                                        help_text='Valor de entrada/sinal já recebido')

    # Cláusula 20ª do modelo 2027.1: entra no valor_total (e no saldo)
    multa_alteracao_data = models.DecimalField(max_digits=10, decimal_places=2, default=0)

    observacoes   = models.TextField(blank=True, default='')
    # Orientações internas para a equipe de cozinha — só sai no PDF de resumo de
    # cozinha, nunca em documento client-facing (orçamento/contrato).
    observacoes_cozinha = models.TextField(blank=True, default='')

    criado_em     = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name        = 'Evento'
        verbose_name_plural = 'Eventos'
        ordering            = ['data_evento', 'hora_evento']
        indexes             = [
            models.Index(fields=['data_evento', 'status']),
            models.Index(fields=['cliente', 'data_evento']),
        ]

    def __str__(self):
        nome = self.cliente.nome if self.cliente else self.cliente_nome or '—'
        return f'{self.numero} — {nome} ({self.get_tipo_evento_display()}) {self.data_evento}'

    # ── Numeração automática ───────────────────────────────────────────────
    @classmethod
    def proximo_numero(cls):
        ultimo = cls.objects.order_by('-id').first()
        if not ultimo:
            return 'EV-0001'
        try:
            seq = int(ultimo.numero.split('-')[-1]) + 1
        except (ValueError, IndexError):
            seq = cls.objects.count() + 1
        return f'EV-{seq:04d}'

    # ── Financeiro ────────────────────────────────────────────────────────
    def recalcular_totais(self):
        self.subtotal   = sum(i.preco_total for i in self.itens.all())
        self.valor_total = (
            max(self.subtotal - self.desconto, 0) + self.taxa_entrega + self.multa_alteracao_data
        )
        self.save(update_fields=['subtotal', 'valor_total', 'atualizado_em'])

    @property
    def saldo_restante(self):
        return max(self.valor_total - self.sinal_pago, 0)

    def recalcular_sinal_pago(self):
        from django.db.models import Sum
        total_pago = self.pagamentos.filter(status='pago').aggregate(
            t=Sum('valor')
        )['t'] or 0
        self.sinal_pago = total_pago
        self.save(update_fields=['sinal_pago', 'atualizado_em'])

    def galeria_imagens_inspiracao(self):
        """
        Imagens de inspiração visíveis para este evento — do Orçamento de
        origem quando existir (mesma galeria compartilhada, sem duplicar),
        senão as anexadas direto ao Evento (ver ImagemInspiracao em models.py
        e CLAUDE.md). Único ponto de resolução, reusado por
        EventoDetailSerializer/EventoListSerializer e pelo resumo de cozinha.
        """
        origem = getattr(self, 'orcamento_origem', None)
        return origem.imagens_inspiracao.all() if origem else self.imagens_inspiracao_diretas.all()

    # ── Permissões de transição ───────────────────────────────────────────
    @property
    def pode_confirmar(self):
        return self.status == 'orcamento'

    @property
    def pode_iniciar_producao(self):
        return self.status == 'confirmado'

    @property
    def pode_marcar_pronto(self):
        return self.status == 'em_producao'

    @property
    def pode_entregar(self):
        return self.status == 'pronto'

    @property
    def pode_cancelar(self):
        # 'adiado' sai só via adiamento/encerrar/ (acerto financeiro obrigatório)
        return self.status not in ('entregue', 'cancelado', 'adiado')

    @property
    def pode_remarcar(self):
        return self.status in ('orcamento', 'confirmado', 'em_producao', 'pronto')

    @property
    def pode_adiar(self):
        return self.status in ('confirmado', 'em_producao', 'pronto')

    @property
    def pode_retomar(self):
        return self.status == 'adiado'

    @property
    def adiamento_vigente(self):
        return self.adiamentos.filter(encerrado_em__isnull=True).first()

    @property
    def nome_cliente_display(self):
        if self.cliente:
            return self.cliente.nome
        return self.cliente_nome or '—'

    @property
    def telefone_display(self):
        if self.cliente:
            return self.cliente.telefone_principal or self.cliente_telefone
        return self.cliente_telefone


# ─────────────────────────────────────────────────────────────────────────────
# Item do Evento
# ─────────────────────────────────────────────────────────────────────────────

class ItemEvento(models.Model):
    evento     = models.ForeignKey(Evento, on_delete=models.CASCADE, related_name='itens')

    # Vínculo com catálogo (snapshot de nome/preço para histórico fiel)
    produto    = models.ForeignKey(
        'pdv.Produto',
        null=True, blank=True,
        on_delete=models.SET_NULL,
        related_name='itens_evento',
    )
    nome       = models.CharField(max_length=200)
    preco_unit = models.DecimalField(max_digits=10, decimal_places=2)
    quantidade = models.PositiveIntegerField(default=1)
    preco_total = models.DecimalField(max_digits=10, decimal_places=2)
    observacao = models.CharField(max_length=300, blank=True, default='')
    natureza   = models.CharField(max_length=10, choices=NATUREZA_ITEM_CHOICES, default='venda')

    class Meta:
        verbose_name        = 'Item de Evento'
        verbose_name_plural = 'Itens de Evento'
        ordering            = ['id']

    def __str__(self):
        return f'{self.quantidade}x {self.nome} — {self.evento.numero}'

    def save(self, *args, **kwargs):
        self.preco_total = (self.preco_unit * self.quantidade) if self.natureza == 'venda' else Decimal('0.00')
        super().save(*args, **kwargs)


# ─────────────────────────────────────────────────────────────────────────────
# Pagamento do Evento
# ─────────────────────────────────────────────────────────────────────────────

class PagamentoEvento(models.Model):

    FORMA_CHOICES = [
        ('pix',      'Pix'),
        ('dinheiro', 'Dinheiro'),
        ('cartao',   'Cartão'),
        ('outro',    'Outro'),
    ]

    STATUS_CHOICES = [
        ('pago',     'Pago'),
        ('pendente', 'Pendente'),
    ]

    evento          = models.ForeignKey(Evento, on_delete=models.CASCADE, related_name='pagamentos')
    valor           = models.DecimalField(max_digits=10, decimal_places=2)
    forma_pagamento = models.CharField(max_length=20, choices=FORMA_CHOICES, default='outro')
    status          = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pago')
    data_pagamento  = models.DateField(default=timezone.now)
    observacao      = models.CharField(max_length=300, blank=True, default='')
    comprovante     = models.FileField(upload_to='eventos/comprovantes/%Y/%m/', null=True, blank=True)

    criado_em       = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name        = 'Pagamento de Evento'
        verbose_name_plural  = 'Pagamentos de Evento'
        ordering             = ['data_pagamento', 'criado_em']

    def __str__(self):
        return f'{self.evento.numero} — {self.get_forma_pagamento_display()} — R$ {self.valor}'


# ─────────────────────────────────────────────────────────────────────────────
# Signal helper: sincroniza Evento → PedidoUnificado
# ─────────────────────────────────────────────────────────────────────────────

EVENTO_STATUS_MAP = {
    'orcamento':   'pendente',
    'confirmado':  'confirmado',
    'em_producao': 'em_preparo',
    'pronto':      'pronto',
    'adiado':      'pendente',
    'entregue':    'concluido',
    'cancelado':   'cancelado',
}

EVENTO_TIPO_MAP = {
    'retirada_loja':  'retirada',
    'entrega_local':  'delivery',
}


def sincronizar_evento(evento):
    """
    Cria ou atualiza o PedidoUnificado correspondente a um Evento.
    Chamado pelo signal post_save do Evento (eventos/signals.py).
    """
    from empresas.models import Empresa
    from pedidos.models import PedidoUnificado

    itens_snapshot = [
        {
            'nome':        item.nome,
            'quantidade':  item.quantidade,
            'preco_unit':  float(item.preco_unit),
            'preco_total': float(item.preco_total),
            'observacao':  item.observacao,
        }
        for item in evento.itens.all()
    ]

    defaults = {
        'empresa':    Empresa.get_padrao(),
        'cliente':    evento.cliente,
        'numero':     evento.numero,
        'status':     EVENTO_STATUS_MAP.get(evento.status, 'pendente'),
        'tipo':       EVENTO_TIPO_MAP.get(evento.tipo_entrega, 'retirada'),
        'total':          float(evento.valor_total),
        'itens_snapshot': itens_snapshot,
        'pedido_em':      evento.criado_em,
    }

    PedidoUnificado.objects.update_or_create(
        canal='eventos',
        origem_id=evento.pk,
        defaults=defaults,
    )


# ─────────────────────────────────────────────────────────────────────────────
# Configuração de Contrato (singleton) — ver Contrato.md
# ─────────────────────────────────────────────────────────────────────────────

class ConfiguracaoContrato(models.Model):
    """Singleton — sempre acessado via ConfiguracaoContrato.get(). Nada pode ficar
    hardcoded no gerador de PDF, pois o CRM é revendável a outros clientes."""

    # CONTRATADA
    razao_social_contratada = models.CharField(max_length=200, blank=True, default='Arretado Doces')
    cnpj_contratada          = models.CharField(max_length=20,  blank=True, default='29.977.080/0001-11')
    endereco_contratada      = models.CharField(
        max_length=400, blank=True,
        default='Avenida João Antônio Leitão, nº 3733, Bairro Piçarreira, CEP 64.055-400, Teresina/PI',
    )
    inscricao_municipal      = models.CharField(max_length=30, blank=True, default='')
    instagram_contratada     = models.CharField(max_length=50, blank=True, default='@arretadodoces')
    telefone_contratada      = models.CharField(max_length=20, blank=True, default='(86) 99816-4324')

    # Representante da CONTRATADA
    representante_nome          = models.CharField(max_length=200, blank=True, default='Edvan Lima Silva')
    representante_nacionalidade = models.CharField(max_length=50,  blank=True, default='brasileiro')
    representante_estado_civil  = models.CharField(max_length=20,  blank=True, default='casado')
    representante_profissao     = models.CharField(max_length=100, blank=True, default='biomédico')
    representante_rg            = models.CharField(max_length=20,  blank=True, default='3158399 SSP-PB')
    representante_cpf           = models.CharField(max_length=14,  blank=True, default='081.465.044-93')
    representante_endereco      = models.CharField(
        max_length=400, blank=True,
        default='Rua Vereador Edmundo Genuíno de Oliveira, nº 2945, apto 101, Bairro São Cristóvão, '
                'CEP 64.055-030, Teresina/PI',
    )

    # Financeiro
    percentual_sinal      = models.DecimalField(max_digits=5, decimal_places=2, default=50)
    prazo_quitacao_dias   = models.PositiveIntegerField(default=7, help_text='Dias antes do evento')
    multa_inadimplencia_pct = models.DecimalField(max_digits=5, decimal_places=2, default=20)
    juros_mora_pct_mes    = models.DecimalField(max_digits=5, decimal_places=2, default=1)

    # Prazos
    prazo_personalizacao_dias      = models.PositiveIntegerField(default=15)
    prazo_aumento_quantidade_dias  = models.PositiveIntegerField(default=15)
    prazo_aviso_rescisao_dias      = models.PositiveIntegerField(default=30)

    # Multas de rescisão (por faixa de antecedência)
    multa_rescisao_acima_60_dias_pct   = models.DecimalField(max_digits=5, decimal_places=2, default=15)
    multa_rescisao_30_60_dias_pct      = models.DecimalField(max_digits=5, decimal_places=2, default=25)
    multa_rescisao_abaixo_30_dias_pct  = models.DecimalField(max_digits=5, decimal_places=2, default=30)
    multa_rescisao_abaixo_7_dias_pct   = models.DecimalField(max_digits=5, decimal_places=2, default=40)

    prazo_devolucao_dias = models.PositiveIntegerField(default=30)

    # Usados a partir do modelo 2027.1
    multa_rescisao_contratado_pct      = models.DecimalField(max_digits=5, decimal_places=2, default=15)
    prazo_desistencia_dias             = models.PositiveIntegerField(default=7)
    adiamento_antecedencia_minima_dias = models.PositiveIntegerField(default=30)
    prazo_informacoes_horas            = models.PositiveIntegerField(default=48)
    prazo_notificacao_saldo_horas      = models.PositiveIntegerField(default=24)

    # Adiamento de evento (ver ADIAMENTO.md)
    prazo_maximo_adiamento_dias = models.PositiveIntegerField(
        default=180, help_text='Nova data do evento até data original + N dias',
    )
    prorrogacoes_adiamento_max = models.PositiveSmallIntegerField(default=1)
    dias_followup_adiamento = models.PositiveIntegerField(default=30)

    # Modelo usado nos contratos novos. Fora da API de propósito: a ativação do
    # 2027.1 depende das regras de acerto/adiamento (fase 3).
    modelo_contrato = models.CharField(
        max_length=20, default='2026', choices=[('2026', '2026'), ('2027.1', '2027.1')],
    )

    # Foro
    foro_comarca = models.CharField(max_length=100, blank=True, default='Teresina')
    foro_estado  = models.CharField(max_length=100, blank=True, default='Piauí')

    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Configuração de Contrato'

    @classmethod
    def get(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    def __str__(self):
        return f'Config. Contrato — {self.razao_social_contratada}'

    def snapshot(self):
        """Valores em formato JSON, para gravar no Contrato emitido."""
        dados = {}
        for f in self._meta.concrete_fields:
            if f.name in ('id', 'atualizado_em', 'modelo_contrato'):
                continue
            valor = getattr(self, f.attname)
            dados[f.name] = str(valor) if isinstance(valor, Decimal) else valor
        return dados


# ─────────────────────────────────────────────────────────────────────────────
# Contrato — emitido a partir de um Orçamento aprovado (ver Contrato.md)
# ─────────────────────────────────────────────────────────────────────────────

class Contrato(models.Model):

    STATUS_CHOICES = [
        ('gerado',    'Gerado'),
        ('enviado',   'Enviado'),
        ('cancelado', 'Cancelado'),
    ]

    numero    = models.CharField(max_length=20, unique=True, db_index=True)
    orcamento = models.ForeignKey(Orcamento, on_delete=models.PROTECT, related_name='contratos')
    evento    = models.ForeignKey(Evento, null=True, blank=True, on_delete=models.SET_NULL, related_name='contratos')
    cliente   = models.ForeignKey(Cliente, null=True, blank=True, on_delete=models.SET_NULL, related_name='contratos')

    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='gerado', db_index=True)

    # ── Snapshot CONTRATANTE (no momento da emissão) ──
    contratante_nome          = models.CharField(max_length=200)
    contratante_nacionalidade = models.CharField(max_length=50)
    contratante_profissao     = models.CharField(max_length=100, blank=True, default='')
    contratante_rg            = models.CharField(max_length=20,  blank=True, default='')
    contratante_rg_orgao_emissor = models.CharField(max_length=20, blank=True, default='')
    contratante_cpf           = models.CharField(max_length=14)
    contratante_estado_civil  = models.CharField(max_length=20, blank=True, default='')
    contratante_endereco      = models.CharField(max_length=400)

    # ── Snapshot do evento (herdado de Orcamento/Evento) ──
    data_evento  = models.DateField()
    hora_evento  = models.TimeField(null=True, blank=True)
    local_evento = models.CharField(max_length=400, blank=True, default='')

    # ── Financeiro (snapshot da config no momento da emissão) ──
    valor_total      = models.DecimalField(max_digits=10, decimal_places=2)
    percentual_sinal = models.DecimalField(max_digits=5, decimal_places=2)
    valor_sinal      = models.DecimalField(max_digits=10, decimal_places=2)
    data_quitacao    = models.DateField()

    # Contratos emitidos antes do ADIAMENTO.md ficam False — sem a cláusula,
    # o sistema não calcula multa no encerramento de adiamento.
    possui_clausula_adiamento = models.BooleanField(default=False)

    # Fechado fora do estabelecimento (mensagem, internet, telefone): no modelo
    # 2027.1 dá direito de desistência (Cláusula 10ª, parágrafo único).
    celebrado_a_distancia = models.BooleanField(default=False)

    # Parte do valor_total que é multa de alteração de data (base da multa exclui)
    multa_alteracao_data = models.DecimalField(max_digits=10, decimal_places=2, default=0)

    # ── Modelo e dados da CONTRATADA na emissão ──
    # Reimpressão, aditivo e prazos/multas usam isto, nunca a configuração atual:
    # mudar a empresa (CNPJ, prazos, percentuais) não altera contrato já assinado.
    MODELO_2026 = '2026'
    MODELO_2027 = '2027.1'

    modelo_versao = models.CharField(max_length=20, default=MODELO_2026, editable=False)
    dados_emissao = models.JSONField(default=dict, blank=True, editable=False)

    # ── Snapshot da entrada paga no ato da assinatura (ver PAGAMENTOS_CONTRATO.md) ──
    # Só é a fonte da tabela de pagamentos do PDF quando `evento` (acima) é None —
    # com Evento vinculado, a tabela lê de `evento.pagamentos` (fonte única, nunca as duas juntas)
    valor_entrada_pago      = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    forma_pagamento_entrada = models.CharField(max_length=20, choices=PagamentoEvento.FORMA_CHOICES, blank=True, default='')
    data_pagamento_entrada  = models.DateField(null=True, blank=True)
    observacao_entrada      = models.CharField(max_length=300, blank=True, default='')

    criado_em     = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name        = 'Contrato'
        verbose_name_plural = 'Contratos'
        ordering            = ['-criado_em']

    def __str__(self):
        return f'{self.numero} — {self.contratante_nome}'

    def save(self, *args, **kwargs):
        if self._state.adding and not self.dados_emissao:
            cfg = ConfiguracaoContrato.get()
            self.modelo_versao = cfg.modelo_contrato
            self.dados_emissao = cfg.snapshot()
        super().save(*args, **kwargs)

    def config_emissao(self):
        """ConfiguracaoContrato (não salva) como era na emissão deste contrato."""
        if not self.dados_emissao:
            return ConfiguracaoContrato.get()
        campos = {f.name: f for f in ConfiguracaoContrato._meta.concrete_fields}
        return ConfiguracaoContrato(**{
            nome: campos[nome].to_python(valor)
            for nome, valor in self.dados_emissao.items() if nome in campos
        })

    @classmethod
    def proximo_numero(cls):
        ultimo = cls.objects.order_by('-id').first()
        if not ultimo:
            return 'CTR-0001'
        try:
            seq = int(ultimo.numero.split('-')[-1]) + 1
        except (ValueError, IndexError):
            seq = cls.objects.count() + 1
        return f'CTR-{seq:04d}'

    @property
    def pode_enviar(self):
        return self.status in ('gerado', 'enviado')


# ─────────────────────────────────────────────────────────────────────────────
# Aditivo de Contrato — emitido quando o Evento (já com Contrato emitido)
# tem seus valores/itens alterados a pedido do cliente antes do evento
# acontecer (ver Contrato.md). Snapshot imutável, mesma filosofia do
# Contrato: nunca recalculado depois, mesmo que o Evento mude de novo — cada
# nova alteração de valor gera um Aditivo NOVO, referenciando o anterior.
# ─────────────────────────────────────────────────────────────────────────────

class AditivoContrato(models.Model):
    contrato = models.ForeignKey(Contrato, on_delete=models.PROTECT, related_name='aditivos')
    evento   = models.ForeignKey(Evento, on_delete=models.PROTECT, related_name='aditivos')
    cliente  = models.ForeignKey(
        Cliente, null=True, blank=True, on_delete=models.SET_NULL, related_name='aditivos_contrato',
    )

    numero = models.CharField(max_length=20, unique=True, db_index=True)

    # Valor total do Evento antes desta alteração — o valor do Contrato original
    # se este for o primeiro aditivo, senão o valor_total_novo do aditivo anterior.
    valor_total_anterior = models.DecimalField(max_digits=10, decimal_places=2)

    # ── Snapshot do Evento no momento da emissão deste aditivo (nunca recalculado depois) ──
    subtotal_novo     = models.DecimalField(max_digits=10, decimal_places=2)
    desconto_novo     = models.DecimalField(max_digits=10, decimal_places=2)
    taxa_entrega_novo = models.DecimalField(max_digits=10, decimal_places=2)
    valor_total_novo  = models.DecimalField(max_digits=10, decimal_places=2)
    multa_alteracao_data_novo = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    itens_snapshot    = models.JSONField(default=list)

    # Alteração de data (ADIAMENTO.md) — nulos = aditivo só de valor
    data_evento_anterior = models.DateField(null=True, blank=True)
    hora_evento_anterior = models.TimeField(null=True, blank=True)
    data_evento_nova     = models.DateField(null=True, blank=True)
    hora_evento_nova     = models.TimeField(null=True, blank=True)
    data_quitacao_nova   = models.DateField(null=True, blank=True)

    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name        = 'Aditivo de Contrato'
        verbose_name_plural = 'Aditivos de Contrato'
        ordering            = ['-criado_em']

    def __str__(self):
        return f'{self.numero} — aditivo ao {self.contrato.numero}'

    @classmethod
    def proximo_numero(cls):
        ultimo = cls.objects.order_by('-id').first()
        if not ultimo:
            return 'ADT-0001'
        try:
            seq = int(ultimo.numero.split('-')[-1]) + 1
        except (ValueError, IndexError):
            seq = cls.objects.count() + 1
        return f'ADT-{seq:04d}'

    @property
    def diferenca(self):
        return self.valor_total_novo - self.valor_total_anterior


# ─────────────────────────────────────────────────────────────────────────────
# Alertas de Evento (pagamento pendente / aviso de entrega) — cron diário
# ver eventos/management/commands/alertar_eventos.py
# ─────────────────────────────────────────────────────────────────────────────

class ConfiguracaoAlertaEvento(models.Model):
    """Singleton — sempre acessado via ConfiguracaoAlertaEvento.get()."""

    # Pagamento pendente
    ativo_pagamento        = models.BooleanField('Alerta de pagamento pendente ativo', default=True)
    dias_antes_pagamento   = models.PositiveIntegerField(
        'Disparar a partir de quantos dias antes do evento', default=10,
    )
    repetir_pagamento_dias = models.PositiveIntegerField(
        'Repetir a cada quantos dias (enquanto não pago)', default=1,
    )

    # Aviso de local/horário de entrega
    ativo_entrega        = models.BooleanField('Alerta de local/horário de entrega ativo', default=True)
    dias_antes_entrega   = models.PositiveIntegerField(
        'Disparar a partir de quantos dias antes do evento', default=30,
    )
    repetir_entrega_dias = models.PositiveIntegerField('Repetir a cada quantos dias', default=5)

    # Evento adiado (ver ADIAMENTO.md)
    ativo_adiamento = models.BooleanField('Alerta de evento adiado ativo', default=True)
    dias_antes_limite_adiamento = models.PositiveIntegerField(
        'Avisar a partir de quantos dias antes do limite do adiamento', default=15,
    )
    repetir_adiamento_dias = models.PositiveIntegerField('Repetir a cada quantos dias', default=7)

    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Configuração de Alertas de Evento'

    @classmethod
    def get(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    def __str__(self):
        return 'Configuração de Alertas de Evento'


class TelefoneAlertaEvento(models.Model):
    """Telefones internos da equipe que recebem os alertas de evento (não é o cliente)."""

    numero    = models.CharField(max_length=30)
    nome      = models.CharField('Nome/label (opcional)', max_length=100, blank=True, default='')
    ativo     = models.BooleanField(default=True)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name        = 'Telefone de Alerta de Evento'
        verbose_name_plural = 'Telefones de Alerta de Evento'
        ordering            = ['nome', 'numero']

    def __str__(self):
        return f'{self.nome or "—"} ({self.numero})'


class AlertaEventoEnviado(models.Model):
    """
    Rastreia o envio mais recente de cada tipo de alerta por evento, pra
    controlar o intervalo de repetição (repetir_pagamento_dias/
    repetir_entrega_dias em ConfiguracaoAlertaEvento). Não usa
    notificacoes.HistoricoMensagem pra isso porque HistoricoMensagem.cliente
    é FK pra Cliente, não pra Evento, e os destinatários aqui são telefones
    da equipe (sem Cliente associado).
    """

    TIPO_CHOICES = [
        ('pagamento_pendente', 'Pagamento pendente'),
        ('aviso_entrega',      'Aviso de entrega'),
        ('adiamento_contato',  'Follow-up de adiamento'),
        ('adiamento_limite',   'Adiamento próximo do limite'),
        ('adiamento_vencido',  'Limite de adiamento vencido'),
    ]

    evento     = models.ForeignKey(Evento, on_delete=models.CASCADE, related_name='alertas_enviados')
    tipo       = models.CharField(max_length=30, choices=TIPO_CHOICES)
    enviado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name        = 'Alerta de Evento Enviado'
        verbose_name_plural = 'Alertas de Evento Enviados'
        ordering            = ['-enviado_em']
        indexes = [
            models.Index(fields=['evento', 'tipo', '-enviado_em']),
        ]

    def __str__(self):
        return f'{self.evento.numero} — {self.get_tipo_display()} ({self.enviado_em:%d/%m %H:%M})'


# ─────────────────────────────────────────────────────────────────────────────
# Remarcação e Adiamento (ver ADIAMENTO.md)
# ─────────────────────────────────────────────────────────────────────────────

SOLICITADO_POR_CHOICES = [
    ('cliente', 'Cliente'),
    ('empresa', 'Empresa'),
]


class AdiamentoEvento(models.Model):
    """Um registro por adiamento. Vigente = encerrado_em IS NULL (uma por evento).
    limite/multa_pct/antecedencia_dias são snapshot — nunca recalculados da config."""

    DESFECHO_CHOICES = [
        ('retomado', 'Retomado'),
        ('rescisao', 'Rescisão'),
        ('forca_maior', 'Força maior'),
        ('acordo_manual', 'Acordo manual'),
        ('rescisao_empresa', 'Rescisão pela empresa'),
        ('desistencia', 'Desistência'),
    ]

    evento = models.ForeignKey(Evento, on_delete=models.PROTECT, related_name='adiamentos')
    adiado_em = models.DateField()
    data_original = models.DateField()
    status_antes = models.CharField(max_length=20)
    motivo = models.CharField(max_length=300)
    solicitado_por = models.CharField(max_length=10, choices=SOLICITADO_POR_CHOICES)
    limite = models.DateField()
    prorrogacoes = models.PositiveSmallIntegerField(default=0)
    retomar_contato_em = models.DateField(null=True, blank=True)
    antecedencia_dias = models.IntegerField()
    producao_iniciada = models.BooleanField(default=False)
    multa_pct = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)

    encerrado_em = models.DateTimeField(null=True, blank=True)
    desfecho = models.CharField(max_length=20, choices=DESFECHO_CHOICES, blank=True, default='')
    valor_pago_no_encerramento = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    valor_multa = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    valor_multa_sugerido = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    valor_retido_producao = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    valor_devolucao = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    conta_pagar = models.OneToOneField(
        'financeiro.ContaPagar', null=True, blank=True, on_delete=models.PROTECT,
        related_name='adiamento_evento',
    )
    observacao_encerramento = models.TextField(blank=True, default='')

    criado_por = models.ForeignKey(
        'usuarios.Usuario', null=True, blank=True, on_delete=models.SET_NULL, related_name='+',
    )
    criado_por_nome = models.CharField(max_length=150, blank=True, default='')
    encerrado_por = models.ForeignKey(
        'usuarios.Usuario', null=True, blank=True, on_delete=models.SET_NULL, related_name='+',
    )
    encerrado_por_nome = models.CharField(max_length=150, blank=True, default='')
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name        = 'Adiamento de Evento'
        verbose_name_plural = 'Adiamentos de Evento'
        ordering            = ['-criado_em']
        constraints = [
            models.UniqueConstraint(
                fields=['evento'], condition=models.Q(encerrado_em__isnull=True),
                name='um_adiamento_vigente_por_evento',
            ),
        ]

    def __str__(self):
        return f'{self.evento.numero} — adiado em {self.adiado_em}'

    @property
    def vigente(self):
        return self.encerrado_em is None


class RemarcacaoEvento(models.Model):
    """Log imutável de toda mudança de data/hora do Evento."""

    ORIGEM_CHOICES = [
        ('remarcacao', 'Remarcação'),
        ('retomada', 'Retomada de adiamento'),
    ]

    evento = models.ForeignKey(Evento, on_delete=models.PROTECT, related_name='remarcacoes')
    origem = models.CharField(max_length=12, choices=ORIGEM_CHOICES, default='remarcacao')
    adiamento = models.ForeignKey(
        AdiamentoEvento, null=True, blank=True, on_delete=models.PROTECT, related_name='remarcacoes',
    )
    data_anterior = models.DateField(null=True, blank=True)
    hora_anterior = models.TimeField(null=True, blank=True)
    data_nova = models.DateField(null=True, blank=True)
    hora_nova = models.TimeField(null=True, blank=True)
    status_anterior = models.CharField(max_length=20)
    status_novo = models.CharField(max_length=20)
    motivo = models.CharField(max_length=300)
    solicitado_por = models.CharField(max_length=10, choices=SOLICITADO_POR_CHOICES)
    multa_pct = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    valor_multa = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    multa_dispensada = models.BooleanField(default=False)
    criado_por = models.ForeignKey(
        'usuarios.Usuario', null=True, blank=True, on_delete=models.SET_NULL, related_name='+',
    )
    criado_por_nome = models.CharField(max_length=150, blank=True, default='')
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name        = 'Remarcação de Evento'
        verbose_name_plural = 'Remarcações de Evento'
        ordering            = ['-criado_em']

    def __str__(self):
        return f'{self.evento.numero}: {self.data_anterior} → {self.data_nova}'


class RescisaoEvento(models.Model):
    """Acerto de rescisão de evento com contrato 2027.1. Imutável."""

    DESFECHO_CHOICES = [
        ('rescisao', 'Rescisão pelo cliente'),
        ('rescisao_empresa', 'Rescisão pela empresa'),
        ('desistencia', 'Desistência'),
        ('forca_maior', 'Força maior'),
        ('acordo_manual', 'Acordo manual'),
    ]

    evento = models.OneToOneField(Evento, on_delete=models.PROTECT, related_name='rescisao')
    contrato = models.ForeignKey(Contrato, on_delete=models.PROTECT, related_name='rescisoes')
    adiamento = models.ForeignKey(
        AdiamentoEvento, null=True, blank=True, on_delete=models.PROTECT, related_name='rescisoes',
    )
    desfecho = models.CharField(max_length=20, choices=DESFECHO_CHOICES)
    observacao = models.TextField()
    antecedencia_dias = models.IntegerField()
    producao_iniciada = models.BooleanField(default=False)
    multa_pct = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    valor_contrato = models.DecimalField(max_digits=10, decimal_places=2)
    valor_pago = models.DecimalField(max_digits=10, decimal_places=2)
    valor_multa = models.DecimalField(max_digits=10, decimal_places=2)
    valor_producao = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    valor_entregue = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    valor_retido = models.DecimalField(max_digits=10, decimal_places=2)
    valor_indenizacao = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    valor_devolucao = models.DecimalField(max_digits=10, decimal_places=2)
    vencimento_devolucao = models.DateField(null=True, blank=True)
    conta_pagar = models.OneToOneField(
        'financeiro.ContaPagar', null=True, blank=True, on_delete=models.PROTECT,
        related_name='rescisao_evento',
    )
    criado_por = models.ForeignKey(
        'usuarios.Usuario', null=True, blank=True, on_delete=models.SET_NULL, related_name='+',
    )
    criado_por_nome = models.CharField(max_length=150, blank=True, default='')
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name        = 'Rescisão de Evento'
        verbose_name_plural = 'Rescisões de Evento'
        ordering            = ['-criado_em']

    def __str__(self):
        return f'{self.evento.numero} — {self.get_desfecho_display()}'
