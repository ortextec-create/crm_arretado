from rest_framework import serializers

from .models import AvaliacaoIFood, ConfiguracaoAvaliacoes, RespostaAvaliacao


class ConfiguracaoAvaliacoesSerializer(serializers.ModelSerializer):
    class Meta:
        model = ConfiguracaoAvaliacoes
        fields = [
            'sincronizacao_ativa', 'modo', 'nota_minima_auto', 'prazo_resposta_dias', 'alerta_horas_antes',
            'ia_modelo', 'ia_timeout_segundos', 'instrucoes_tom', 'assinatura',
            'ultima_sincronizacao_em', 'ultimo_erro_sincronizacao',
        ]
        read_only_fields = ['ultima_sincronizacao_em', 'ultimo_erro_sincronizacao']

    def validate(self, attrs):
        inst = self.instance
        for campo, (lo, hi) in {'nota_minima_auto': (3, 5), 'prazo_resposta_dias': (1, 6)}.items():
            if campo in attrs and not (lo <= attrs[campo] <= hi):
                raise serializers.ValidationError({campo: f'Deve ficar entre {lo} e {hi}.'})
        return attrs


class RespostaAvaliacaoSerializer(serializers.ModelSerializer):
    class Meta:
        model = RespostaAvaliacao
        fields = ['id', 'origem', 'texto', 'status', 'autor_nome', 'envio_automatico', 'erro', 'enviado_em', 'criado_em']


class AvaliacaoSerializer(serializers.ModelSerializer):
    situacao_display = serializers.CharField(source='get_situacao_display', read_only=True)
    cliente_primeiro_nome = serializers.SerializerMethodField()

    class Meta:
        model = AvaliacaoIFood
        fields = [
            'id', 'review_id', 'pedido', 'pedido_display_id', 'nota', 'comentario', 'cliente_primeiro_nome',
            'criada_em_ifood', 'status_ifood', 'visibilidade', 'resposta_ifood', 'situacao', 'situacao_display',
            'prazo_resposta_em',
        ]

    def get_cliente_primeiro_nome(self, obj):
        return (obj.cliente_nome or '').split(' ')[0]


class AvaliacaoDetalheSerializer(AvaliacaoSerializer):
    respostas = RespostaAvaliacaoSerializer(many=True, read_only=True)

    class Meta(AvaliacaoSerializer.Meta):
        fields = AvaliacaoSerializer.Meta.fields + ['questionario', 'respostas', 'payload']
