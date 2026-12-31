from django.utils import timezone
from rest_framework import serializers
from .models import (
    LocalEvento, Evento, ItemEvento, PagamentoEvento, Orcamento, ItemOrcamento,
    ImagemInspiracao, Contrato, AditivoContrato, ConfiguracaoContrato,
    ConfiguracaoAlertaEvento, TelefoneAlertaEvento, AdiamentoEvento, RemarcacaoEvento,
)
from .adiamento import data_referencia_contrato
from . import rescisao as regras_2027
from auditoria.models import LogAuditoria
from auditoria.utils import registrar


# ─── Local de Evento ──────────────────────────────────────────────────────────

class LocalEventoSerializer(serializers.ModelSerializer):
    endereco_completo = serializers.ReadOnlyField()

    class Meta:
        model  = LocalEvento
        fields = ['id', 'nome', 'endereco', 'bairro', 'cidade', 'referencia',
                  'endereco_completo', 'ativo']


# ─── Item de Evento ───────────────────────────────────────────────────────────

class ItemEventoSerializer(serializers.ModelSerializer):
    class Meta:
        model  = ItemEvento
        fields = ['id', 'produto', 'nome', 'preco_unit', 'quantidade',
                  'preco_total', 'observacao', 'natureza']
        read_only_fields = ['preco_total']


class ItemEventoCreateSerializer(serializers.ModelSerializer):
    """Criação de item: popula nome/preco_unit a partir do produto se não informados."""

    class Meta:
        model  = ItemEvento
        fields = ['produto', 'nome', 'preco_unit', 'quantidade', 'observacao', 'natureza']

    def validate(self, data):
        produto = data.get('produto')
        if produto:
            data.setdefault('nome',       produto.nome)
            data.setdefault('preco_unit', produto.preco)
        if not data.get('nome'):
            raise serializers.ValidationError({'nome': 'Informe o nome do item.'})
        if not data.get('preco_unit'):
            raise serializers.ValidationError({'preco_unit': 'Informe o preço unitário.'})
        return data


class ContratoResumoSerializer(serializers.ModelSerializer):
    """Versão enxuta de Contrato para embutir na listagem de Orçamento/Evento
    (reenvio de contrato) — não confundir com o ContratoSerializer completo."""
    status_display = serializers.CharField(source='get_status_display', read_only=True)

    class Meta:
        model  = Contrato
        fields = ['id', 'numero', 'status', 'status_display', 'contratante_nome']


class AditivoContratoResumoSerializer(serializers.ModelSerializer):
    """Versão enxuta de AditivoContrato para a aba/lista de histórico do
    Evento — não confundir com o AditivoContratoSerializer completo."""
    class Meta:
        model  = AditivoContrato
        fields = ['id', 'numero', 'valor_total_anterior', 'valor_total_novo', 'criado_em']
        read_only_fields = fields


def _valor_referencia_contrato(contrato):
    """Valor a comparar com o Evento.valor_total atual pra decidir se cabe
    emitir um aditivo novo — o valor_total_novo do último aditivo já emitido
    pra este contrato, senão o valor_total congelado do próprio contrato."""
    ultimo_aditivo = next(iter(contrato.aditivos.all()), None)
    return ultimo_aditivo.valor_total_novo if ultimo_aditivo else contrato.valor_total


def _divergencias_contrato(evento):
    """Lista de campos em que o Evento divergiu do contrato/último aditivo:
    'valor' e/ou 'data' (data ou hora). Vazia se não há contrato."""
    contrato = next(iter(evento.contratos.all()), None)
    if not contrato:
        return []
    divergencias = []
    if evento.valor_total != _valor_referencia_contrato(contrato):
        divergencias.append('valor')
    data_ref, hora_ref = data_referencia_contrato(evento)
    if evento.data_evento != data_ref or evento.hora_evento != hora_ref:
        divergencias.append('data')
    return divergencias


class RemarcacaoEventoSerializer(serializers.ModelSerializer):
    origem_display = serializers.CharField(source='get_origem_display', read_only=True)

    class Meta:
        model  = RemarcacaoEvento
        fields = [
            'multa_pct', 'valor_multa', 'multa_dispensada',
            'id', 'origem', 'origem_display', 'adiamento',
            'data_anterior', 'hora_anterior', 'data_nova', 'hora_nova',
            'status_anterior', 'status_novo', 'motivo', 'solicitado_por',
            'criado_por_nome', 'criado_em',
        ]
        read_only_fields = fields


class AdiamentoEventoSerializer(serializers.ModelSerializer):
    desfecho_display = serializers.CharField(source='get_desfecho_display', read_only=True)
    vigente = serializers.ReadOnlyField()
    dias_para_limite = serializers.SerializerMethodField()
    prorrogacoes_restantes = serializers.SerializerMethodField()

    class Meta:
        model  = AdiamentoEvento
        fields = [
            'id', 'vigente', 'adiado_em', 'data_original', 'status_antes', 'motivo', 'solicitado_por',
            'limite', 'dias_para_limite', 'prorrogacoes', 'prorrogacoes_restantes',
            'retomar_contato_em', 'antecedencia_dias', 'producao_iniciada', 'multa_pct',
            'encerrado_em', 'desfecho', 'desfecho_display',
            'valor_pago_no_encerramento', 'valor_multa', 'valor_multa_sugerido',
            'valor_retido_producao', 'valor_devolucao', 'conta_pagar', 'observacao_encerramento',
            'criado_por_nome', 'encerrado_por_nome', 'criado_em',
        ]
        read_only_fields = fields

    def get_dias_para_limite(self, obj):
        return (obj.limite - timezone.localdate()).days

    def get_prorrogacoes_restantes(self, obj):
        if regras_2027.contrato_2027(obj.evento):
            return 0  # 2027.1: adiamento único, sem prorrogação
        maximo = ConfiguracaoContrato.get().prorrogacoes_adiamento_max
        return max(maximo - obj.prorrogacoes, 0)


# ─── Evento ───────────────────────────────────────────────────────────────────

class EventoListSerializer(serializers.ModelSerializer):
    status_display       = serializers.CharField(source='get_status_display',       read_only=True)
    tipo_evento_display  = serializers.CharField(source='get_tipo_evento_display',  read_only=True)
    tipo_entrega_display = serializers.CharField(source='get_tipo_entrega_display', read_only=True)
    cliente_nome_crm     = serializers.SerializerMethodField()
    local_nome           = serializers.SerializerMethodField()
    saldo_restante       = serializers.ReadOnlyField()
    nome_cliente_display = serializers.ReadOnlyField()
    telefone_display     = serializers.ReadOnlyField()
    ultima_modificacao   = serializers.SerializerMethodField()
    contrato             = serializers.SerializerMethodField()
    tem_orcamento_origem = serializers.SerializerMethodField()
    n_imagens_inspiracao = serializers.SerializerMethodField()
    aditivo_disponivel   = serializers.SerializerMethodField()
    pode_remarcar        = serializers.ReadOnlyField()
    pode_adiar           = serializers.ReadOnlyField()
    pode_retomar         = serializers.ReadOnlyField()
    adiado_limite        = serializers.SerializerMethodField()

    class Meta:
        model  = Evento
        fields = [
            'id', 'numero',
            'status', 'status_display',
            'tipo_evento', 'tipo_evento_display',
            'tipo_entrega', 'tipo_entrega_display',
            'data_evento', 'hora_evento',
            'cliente', 'cliente_nome', 'cliente_telefone',
            'cliente_nome_crm', 'nome_cliente_display', 'telefone_display',
            'local', 'local_nome', 'endereco_avulso', 'bairro_entrega', 'taxa_entrega',
            'subtotal', 'desconto', 'valor_total', 'sinal_pago', 'saldo_restante',
            'pode_confirmar', 'pode_iniciar_producao', 'pode_marcar_pronto',
            'pode_entregar', 'pode_cancelar',
            'criado_em', 'atualizado_em', 'ultima_modificacao', 'contrato', 'tem_orcamento_origem',
            'n_imagens_inspiracao', 'aditivo_disponivel',
            'pode_remarcar', 'pode_adiar', 'pode_retomar', 'adiado_limite',
        ]

    def get_cliente_nome_crm(self, obj):
        return obj.cliente.nome if obj.cliente else None

    def get_local_nome(self, obj):
        return obj.local.nome if obj.local else None

    def get_ultima_modificacao(self, obj):
        return (self.context.get('ultima_modificacao') or {}).get(obj.id)

    def get_contrato(self, obj):
        contrato = next(iter(obj.contratos.all()), None)
        return ContratoResumoSerializer(contrato).data if contrato else None

    def get_tem_orcamento_origem(self, obj):
        return bool(getattr(obj, 'orcamento_origem', None))

    def get_n_imagens_inspiracao(self, obj):
        # Usado pelo frontend só pra decidir se pergunta "incluir imagens?" antes
        # de imprimir o resumo de cozinha — ver eventosApi.resumoCozinha.
        return obj.galeria_imagens_inspiracao().count()

    def get_aditivo_disponivel(self, obj):
        # Botão "Emitir Aditivo" só aparece quando o Evento já tem contrato
        # emitido E o valor atual divergiu do que consta no contrato/último
        # aditivo — nunca depois de entregue/cancelado (ver CLAUDE.md).
        if obj.status in ('cancelado', 'entregue', 'adiado'):
            return False
        return bool(_divergencias_contrato(obj))

    def get_adiado_limite(self, obj):
        if obj.status != 'adiado':
            return None
        vigente = obj.adiamento_vigente
        return vigente.limite if vigente else None


class PagamentoEventoSerializer(serializers.ModelSerializer):
    forma_pagamento_display = serializers.CharField(source='get_forma_pagamento_display', read_only=True)
    status_display          = serializers.CharField(source='get_status_display', read_only=True)

    class Meta:
        model  = PagamentoEvento
        fields = [
            'id', 'valor', 'forma_pagamento', 'forma_pagamento_display',
            'status', 'status_display', 'data_pagamento', 'observacao', 'comprovante', 'criado_em',
        ]


class EventoDetailSerializer(EventoListSerializer):
    itens = ItemEventoSerializer(many=True, read_only=True)
    local_detalhe = LocalEventoSerializer(source='local', read_only=True)
    pagamentos = PagamentoEventoSerializer(many=True, read_only=True)
    imagens_inspiracao = serializers.SerializerMethodField()
    aditivos = serializers.SerializerMethodField()
    adiamento_vigente = serializers.SerializerMethodField()
    adiamentos = AdiamentoEventoSerializer(many=True, read_only=True)
    remarcacoes = RemarcacaoEventoSerializer(many=True, read_only=True)
    data_original = serializers.SerializerMethodField()
    contrato_divergente = serializers.SerializerMethodField()
    contrato_divergencia = serializers.SerializerMethodField()
    regras_2027 = serializers.SerializerMethodField()
    desistencia_ate = serializers.SerializerMethodField()

    class Meta(EventoListSerializer.Meta):
        fields = EventoListSerializer.Meta.fields + [
            'itens', 'local_detalhe', 'pagamentos',
            'imagens_inspiracao', 'observacoes', 'observacoes_cozinha', 'aditivos',
            'adiamento_vigente', 'adiamentos', 'remarcacoes', 'data_original',
            'contrato_divergente', 'contrato_divergencia',
            'multa_alteracao_data', 'regras_2027', 'desistencia_ate',
        ]

    def get_regras_2027(self, obj):
        return regras_2027.contrato_2027(obj) is not None

    def get_desistencia_ate(self, obj):
        return regras_2027.desistencia_ate(obj)

    def get_adiamento_vigente(self, obj):
        vigente = obj.adiamento_vigente
        return AdiamentoEventoSerializer(vigente).data if vigente else None

    def get_data_original(self, obj):
        primeira = obj.remarcacoes.order_by('criado_em', 'id').first()
        return primeira.data_anterior if primeira and primeira.data_anterior else obj.data_evento

    def get_contrato_divergencia(self, obj):
        if obj.status in ('cancelado', 'entregue', 'adiado'):
            return []
        return _divergencias_contrato(obj)

    def get_contrato_divergente(self, obj):
        return bool(self.get_contrato_divergencia(obj))

    def get_imagens_inspiracao(self, obj):
        return ImagemInspiracaoSerializer(obj.galeria_imagens_inspiracao(), many=True).data

    def get_aditivos(self, obj):
        return AditivoContratoResumoSerializer(obj.aditivos.all(), many=True).data


class EventoCreateSerializer(serializers.ModelSerializer):
    itens = ItemEventoCreateSerializer(many=True, required=False)

    class Meta:
        model  = Evento
        fields = [
            'cliente', 'cliente_nome', 'cliente_telefone',
            'tipo_evento', 'data_evento', 'hora_evento',
            'tipo_entrega', 'local', 'endereco_avulso', 'bairro_entrega', 'taxa_entrega',
            'desconto', 'sinal_pago', 'observacoes', 'observacoes_cozinha',
            'itens',
        ]

    def validate(self, data):
        if data.get('tipo_entrega') == 'entrega_local':
            if not data.get('local') and not data.get('endereco_avulso'):
                raise serializers.ValidationError(
                    'Para entrega no local, informe o local cadastrado ou o endereço avulso.'
                )
        # Data/hora só mudam via remarcar/ ou retomar/ (ver ADIAMENTO.md) — valor
        # igual ao atual passa, o formulário de edição reenvia o objeto inteiro.
        if self.instance is not None:
            for campo in ('data_evento', 'hora_evento'):
                if campo in data and data[campo] != getattr(self.instance, campo):
                    raise serializers.ValidationError(
                        {campo: ['Use Remarcar para mudar a data do evento.']}
                    )
        return data

    def create(self, validated_data):
        itens_data = validated_data.pop('itens', [])
        sinal_pago = validated_data.pop('sinal_pago', 0) or 0
        validated_data['numero'] = Evento.proximo_numero()
        evento = Evento.objects.create(**validated_data)

        subtotal = 0
        for item_data in itens_data:
            qty   = item_data.get('quantidade', 1)
            price = item_data['preco_unit']
            total = price * qty
            item = ItemEvento.objects.create(
                evento=evento,
                preco_total=total,
                **item_data,
            )
            # item.preco_total (não a variável `total` acima) é a fonte da verdade —
            # o save() do model zera pra brinde/permuta (ver BRINDES_PERMUTAS.md)
            subtotal += item.preco_total

        evento.subtotal    = subtotal
        evento.valor_total = max(subtotal - evento.desconto, 0) + evento.taxa_entrega
        evento.save(update_fields=['subtotal', 'valor_total'])

        # Sinal informado na criação vira o primeiro PagamentoEvento — sinal_pago é
        # sempre derivado da soma dos pagamentos (ver recalcular_sinal_pago), nunca gravado direto.
        if sinal_pago:
            pagamento = PagamentoEvento.objects.create(
                evento=evento,
                valor=sinal_pago,
                forma_pagamento='outro',
                status='pago',
                data_pagamento=timezone.localtime(timezone.now()).date(),
                observacao='Sinal informado na criação do evento.',
            )
            evento.recalcular_sinal_pago()
            request = self.context.get('request')
            ator = getattr(request, 'user', None) if request else None
            ator = ator if getattr(ator, 'is_authenticated', False) else None
            registrar(
                ator, LogAuditoria.ACAO_PAGAMENTO_REGISTRADO,
                detalhes={
                    'evento_id': evento.id, 'evento_numero': evento.numero,
                    'pagamento_id': pagamento.id, 'valor': str(pagamento.valor),
                    'forma_pagamento': pagamento.forma_pagamento, 'origem': 'criacao_evento',
                },
                request=request,
            )
        return evento

    def update(self, instance, validated_data):
        # Itens não são atualizados em massa via PUT — use os endpoints de item
        validated_data.pop('itens', None)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        # taxa_entrega/desconto podem vir no payload — recalcula valor_total
        # (mesmo padrão de OrcamentoCreateSerializer.update()); sinal_pago não
        # entra aqui, é sempre derivado de PagamentoEvento via recalcular_sinal_pago()
        instance.valor_total = (
            max(instance.subtotal - instance.desconto, 0) + instance.taxa_entrega
            + instance.multa_alteracao_data
        )
        instance.save()
        return instance


class EventoAgendaSerializer(serializers.ModelSerializer):
    """Serializer leve para a view de calendário."""
    tipo_evento_display  = serializers.CharField(source='get_tipo_evento_display',  read_only=True)
    tipo_entrega_display = serializers.CharField(source='get_tipo_entrega_display', read_only=True)
    status_display       = serializers.CharField(source='get_status_display',       read_only=True)
    nome_cliente_display = serializers.ReadOnlyField()
    local_nome           = serializers.SerializerMethodField()

    class Meta:
        model  = Evento
        fields = [
            'id', 'numero', 'tipo_evento', 'tipo_evento_display',
            'data_evento', 'hora_evento',
            'status', 'status_display',
            'tipo_entrega', 'tipo_entrega_display',
            'nome_cliente_display', 'local_nome',
            'valor_total',
        ]

    def get_local_nome(self, obj):
        return obj.local.nome if obj.local else None


# ─── Orçamento ────────────────────────────────────────────────────────────────

class ItemOrcamentoSerializer(serializers.ModelSerializer):
    class Meta:
        model  = ItemOrcamento
        fields = ['id', 'produto', 'nome', 'preco_unit', 'quantidade',
                  'preco_total', 'observacao', 'natureza']
        read_only_fields = ['preco_total']


class ItemOrcamentoCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model  = ItemOrcamento
        fields = ['produto', 'nome', 'preco_unit', 'quantidade', 'observacao', 'natureza']

    def validate(self, data):
        produto = data.get('produto')
        if produto:
            data.setdefault('nome',       produto.nome)
            data.setdefault('preco_unit', produto.preco)
        if not data.get('nome'):
            raise serializers.ValidationError({'nome': 'Informe o nome do item.'})
        if not data.get('preco_unit'):
            raise serializers.ValidationError({'preco_unit': 'Informe o preço unitário.'})
        return data


class ImagemInspiracaoSerializer(serializers.ModelSerializer):
    class Meta:
        model  = ImagemInspiracao
        fields = ['id', 'imagem', 'criado_em']


class OrcamentoListSerializer(serializers.ModelSerializer):
    status_display       = serializers.CharField(source='get_status_display',      read_only=True)
    tipo_evento_display  = serializers.CharField(source='get_tipo_evento_display', read_only=True)
    tipo_entrega_display = serializers.CharField(source='get_tipo_entrega_display', read_only=True)
    nome_cliente_display = serializers.ReadOnlyField()
    telefone_display     = serializers.ReadOnlyField()
    cliente_nome_crm     = serializers.SerializerMethodField()
    evento_numero        = serializers.SerializerMethodField()
    local_nome           = serializers.SerializerMethodField()
    ultima_modificacao   = serializers.SerializerMethodField()
    contrato             = serializers.SerializerMethodField()

    class Meta:
        model  = Orcamento
        fields = [
            'id', 'numero',
            'status', 'status_display',
            'tipo_evento', 'tipo_evento_display',
            'data_evento', 'validade',
            'cliente', 'cliente_nome', 'cliente_telefone',
            'cliente_nome_crm', 'nome_cliente_display', 'telefone_display',
            'tipo_entrega', 'tipo_entrega_display',
            'local', 'local_nome', 'endereco_avulso', 'bairro_entrega', 'taxa_entrega',
            'subtotal', 'desconto', 'valor_total',
            'pode_enviar', 'pode_aprovar', 'pode_recusar',
            'pode_converter', 'pode_cancelar', 'pode_restaurar',
            'evento', 'evento_numero',
            'criado_em', 'atualizado_em', 'ultima_modificacao', 'contrato',
        ]

    def get_cliente_nome_crm(self, obj):
        return obj.cliente.nome if obj.cliente else None

    def get_evento_numero(self, obj):
        return obj.evento.numero if obj.evento else None

    def get_local_nome(self, obj):
        return obj.local.nome if obj.local else None

    def get_ultima_modificacao(self, obj):
        return (self.context.get('ultima_modificacao') or {}).get(obj.id)

    def get_contrato(self, obj):
        contrato = next(iter(obj.contratos.all()), None)
        return ContratoResumoSerializer(contrato).data if contrato else None


class OrcamentoDetailSerializer(OrcamentoListSerializer):
    itens = ItemOrcamentoSerializer(many=True, read_only=True)
    imagens_inspiracao = ImagemInspiracaoSerializer(many=True, read_only=True)

    class Meta(OrcamentoListSerializer.Meta):
        fields = OrcamentoListSerializer.Meta.fields + ['itens', 'imagens_inspiracao', 'observacoes']


class OrcamentoCreateSerializer(serializers.ModelSerializer):
    itens = ItemOrcamentoCreateSerializer(many=True, required=False)

    class Meta:
        model  = Orcamento
        fields = [
            'cliente', 'cliente_nome', 'cliente_telefone',
            'tipo_evento', 'data_evento', 'validade',
            'tipo_entrega', 'local', 'endereco_avulso', 'bairro_entrega', 'taxa_entrega',
            'desconto', 'observacoes',
            'itens',
        ]

    def validate(self, data):
        if data.get('tipo_entrega') == 'entrega_local':
            if not data.get('local') and not data.get('endereco_avulso'):
                raise serializers.ValidationError(
                    'Para entrega no local, informe o local cadastrado ou o endereço avulso.'
                )
        return data

    def create(self, validated_data):
        import datetime
        from django.conf import settings
        from django.utils import timezone

        itens_data = validated_data.pop('itens', [])
        validated_data['numero'] = Orcamento.proximo_numero()

        if not validated_data.get('validade'):
            from notificacoes.models import ConfiguracaoWhatsApp
            dias = ConfiguracaoWhatsApp.get().validade_orcamento_dias
            validated_data['validade'] = timezone.localtime(timezone.now()).date() + datetime.timedelta(days=dias)

        orcamento = Orcamento.objects.create(**validated_data)

        subtotal = 0
        for item_data in itens_data:
            qty   = item_data.get('quantidade', 1)
            price = item_data['preco_unit']
            total = price * qty
            item = ItemOrcamento.objects.create(
                orcamento=orcamento,
                preco_total=total,
                **item_data,
            )
            # item.preco_total (não a variável `total` acima) é a fonte da verdade —
            # o save() do model zera pra brinde/permuta (ver BRINDES_PERMUTAS.md)
            subtotal += item.preco_total

        orcamento.subtotal    = subtotal
        orcamento.valor_total = max(subtotal - orcamento.desconto, 0) + orcamento.taxa_entrega
        orcamento.save(update_fields=['subtotal', 'valor_total'])
        return orcamento

    def update(self, instance, validated_data):
        validated_data.pop('itens', None)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.valor_total = max(instance.subtotal - instance.desconto, 0) + instance.taxa_entrega
        instance.save()
        return instance


# ─── Contrato ─────────────────────────────────────────────────────────────────

class ContratoSerializer(serializers.ModelSerializer):
    status_display  = serializers.CharField(source='get_status_display', read_only=True)
    orcamento_numero = serializers.CharField(source='orcamento.numero', read_only=True)

    class Meta:
        model  = Contrato
        fields = [
            'id', 'numero', 'orcamento', 'orcamento_numero', 'evento', 'cliente',
            'status', 'status_display',
            'contratante_nome', 'contratante_nacionalidade', 'contratante_profissao',
            'contratante_rg', 'contratante_rg_orgao_emissor', 'contratante_cpf',
            'contratante_estado_civil', 'contratante_endereco',
            'data_evento', 'hora_evento', 'local_evento',
            'valor_total', 'percentual_sinal', 'valor_sinal', 'data_quitacao',
            'valor_entrada_pago', 'forma_pagamento_entrada', 'data_pagamento_entrada',
            'observacao_entrada', 'modelo_versao', 'celebrado_a_distancia',
            'criado_em', 'atualizado_em',
        ]
        read_only_fields = fields


class AditivoContratoSerializer(serializers.ModelSerializer):
    contrato_numero = serializers.CharField(source='contrato.numero', read_only=True)
    evento_numero   = serializers.CharField(source='evento.numero', read_only=True)
    cliente_nome    = serializers.CharField(source='cliente.nome', read_only=True, default=None)
    diferenca       = serializers.ReadOnlyField()

    class Meta:
        model  = AditivoContrato
        fields = [
            'id', 'numero', 'contrato', 'contrato_numero', 'evento', 'evento_numero',
            'cliente', 'cliente_nome',
            'valor_total_anterior', 'subtotal_novo', 'desconto_novo', 'taxa_entrega_novo',
            'valor_total_novo', 'diferenca', 'itens_snapshot',
            'data_evento_anterior', 'hora_evento_anterior', 'data_evento_nova',
            'hora_evento_nova', 'data_quitacao_nova', 'criado_em',
        ]
        read_only_fields = fields


class ConfiguracaoContratoSerializer(serializers.ModelSerializer):
    class Meta:
        model  = ConfiguracaoContrato
        fields = [
            'id',
            'razao_social_contratada', 'cnpj_contratada', 'endereco_contratada',
            'inscricao_municipal', 'instagram_contratada', 'telefone_contratada',
            'representante_nome', 'representante_nacionalidade', 'representante_estado_civil',
            'representante_profissao', 'representante_rg', 'representante_cpf', 'representante_endereco',
            'percentual_sinal', 'prazo_quitacao_dias', 'multa_inadimplencia_pct', 'juros_mora_pct_mes',
            'prazo_personalizacao_dias', 'prazo_aumento_quantidade_dias', 'prazo_aviso_rescisao_dias',
            'multa_rescisao_acima_60_dias_pct', 'multa_rescisao_30_60_dias_pct',
            'multa_rescisao_abaixo_30_dias_pct', 'multa_rescisao_abaixo_7_dias_pct',
            'prazo_devolucao_dias', 'foro_comarca', 'foro_estado',
            'multa_rescisao_contratado_pct', 'prazo_desistencia_dias', 'adiamento_antecedencia_minima_dias',
            'prazo_informacoes_horas', 'prazo_notificacao_saldo_horas',
            'prazo_maximo_adiamento_dias', 'prorrogacoes_adiamento_max', 'dias_followup_adiamento',
            'atualizado_em',
        ]
        read_only_fields = ['id', 'atualizado_em']


class ConfiguracaoAlertaEventoSerializer(serializers.ModelSerializer):
    class Meta:
        model  = ConfiguracaoAlertaEvento
        fields = [
            'id',
            'ativo_pagamento', 'dias_antes_pagamento', 'repetir_pagamento_dias',
            'ativo_entrega', 'dias_antes_entrega', 'repetir_entrega_dias',
            'ativo_adiamento', 'dias_antes_limite_adiamento', 'repetir_adiamento_dias',
            'atualizado_em',
        ]
        read_only_fields = ['id', 'atualizado_em']


class TelefoneAlertaEventoSerializer(serializers.ModelSerializer):
    class Meta:
        model  = TelefoneAlertaEvento
        fields = ['id', 'numero', 'nome', 'ativo', 'criado_em']
        read_only_fields = ['id', 'criado_em']
