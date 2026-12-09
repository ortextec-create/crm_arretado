from django.contrib import admin

from .models import AvaliacaoIFood, ConfiguracaoAvaliacoes, RespostaAvaliacao

admin.site.register(ConfiguracaoAvaliacoes)
admin.site.register(AvaliacaoIFood)
admin.site.register(RespostaAvaliacao)
