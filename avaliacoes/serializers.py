from rest_framework import serializers

from .models import AvaliacaoIFood, ConfiguracaoAvaliacoes, RespostaAvaliacao
from .servico import sugestao_atual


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
        fields = ['id', 'origem', 'texto', 'status', 'acao_ia', 'motivo_ia', 'autor_nome', 'envio_automatico',
                  'erro', 'enviado_em', 'criado_em']


class AvaliacaoSerializer(serializers.ModelSerializer):
    situacao_display = serializers.CharField(source='get_situacao_display', read_only=True)
    cliente_primeiro_nome = serializers.SerializerMethodField()
    sugestao = serializers.SerializerMethodField()

    class Meta:
        model = AvaliacaoIFood
        fields = [
            'id', 'review_id', 'pedido', 'pedido_display_id', 'nota', 'comentario', 'cliente_primeiro_nome',
            'criada_em_ifood', 'status_ifood', 'visibilidade', 'resposta_ifood', 'situacao', 'situacao_display',
            'prazo_resposta_em', 'questionario', 'sugestao',
        ]

    def get_sugestao(self, obj):
        """O que a fila mostra: texto aproveitável + parecer mais recente da IA."""
        atual = sugestao_atual(obj)
        ia = [r for r in obj.respostas.all() if r.origem == 'ia']
        ultima_ia = max(ia, key=lambda r: (r.criado_em, r.pk), default=None)
        if not atual and not ultima_ia:
            return None
        return {
            'texto': atual.texto if atual else '',
            'acao_ia': ultima_ia.acao_ia if ultima_ia else '',
            'motivo_ia': ultima_ia.motivo_ia if ultima_ia else '',
        }

    def get_cliente_primeiro_nome(self, obj):
        return (obj.cliente_nome or '').split(' ')[0]


class AvaliacaoDetalheSerializer(AvaliacaoSerializer):
    respostas = RespostaAvaliacaoSerializer(many=True, read_only=True)

    class Meta(AvaliacaoSerializer.Meta):
        fields = AvaliacaoSerializer.Meta.fields + ['respostas', 'payload']
