from django.urls import path

from .views import (
    AoVivoDetalheView, AoVivoListarView, AprovarView, AvaliacaoDetalheView, AvaliacaoListView, ConfiguracaoView,
    DescartarView, PontuacaoView, RegerarView, ResponderView, ResumoView, SincronizarView, ValidarTextoView,
)

urlpatterns = [
    path('configuracao/', ConfiguracaoView.as_view()),
    path('avaliacoes/', AvaliacaoListView.as_view()),
    path('avaliacoes/<int:pk>/', AvaliacaoDetalheView.as_view()),
    path('avaliacoes/<int:pk>/responder/', ResponderView.as_view()),
    path('avaliacoes/<int:pk>/aprovar/', AprovarView.as_view()),
    path('avaliacoes/<int:pk>/regerar/', RegerarView.as_view()),
    path('avaliacoes/<int:pk>/descartar/', DescartarView.as_view()),
    path('resumo/', ResumoView.as_view()),
    path('pontuacao/', PontuacaoView.as_view()),
    path('validar-texto/', ValidarTextoView.as_view()),
    path('sincronizar/', SincronizarView.as_view()),
    path('ao-vivo/avaliacoes/', AoVivoListarView.as_view()),
    path('ao-vivo/avaliacoes/<str:review_id>/', AoVivoDetalheView.as_view()),
]
