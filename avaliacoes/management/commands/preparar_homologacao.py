import secrets

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from dotenv import dotenv_values

from avaliacoes.models import ConfiguracaoAvaliacoes
from empresas.models import Empresa
from ifood.models import ConfiguracaoIFood
from usuarios.models import Usuario

MERCHANT_TESTE = 'eacf8423-4b3e-4380-badc-11a681bbb7b0'
EMAIL = 'homologacao@local.test'


class Command(BaseCommand):
    help = 'Popula o banco ISOLADO de homologação (empresa, admin, loja de teste do iFood). Recusa rodar em produção.'

    def handle(self, *args, **opts):
        if not getattr(settings, 'AVALIACOES_MODO_HOMOLOGACAO', False):
            raise CommandError('Só roda com DJANGO_SETTINGS_MODULE=config.settings_homologacao.')
        env = dotenv_values(settings.BASE_DIR / '.env')
        if not env.get('IFOOD_CLIENT_ID_TEST'):
            raise CommandError('IFOOD_CLIENT_ID_TEST/IFOOD_CLIENT_SECRET_TEST ausentes no .env.')

        empresa = Empresa.objects.filter(padrao=True).first() or Empresa.objects.create(
            nome='Loja de Teste (homologação)', padrao=True,
        )
        ConfiguracaoIFood.objects.update_or_create(
            empresa=empresa, merchant_id=env.get('IFOOD_MERCHANT_ID_TEST') or MERCHANT_TESTE,
            defaults={'client_id': env['IFOOD_CLIENT_ID_TEST'], 'client_secret': env['IFOOD_CLIENT_SECRET_TEST'],
                      'polling_ativo': False},
        )
        cfg = ConfiguracaoAvaliacoes.get(empresa)
        cfg.sincronizacao_ativa, cfg.modo = True, 'sugestao'
        cfg.save()

        usuario = Usuario.objects.filter(email=EMAIL).first()
        senha = None
        if not usuario:
            senha = secrets.token_urlsafe(9)
            usuario = Usuario(name='Homologação', email=EMAIL, role='admin')
            usuario.set_password(senha)
            usuario.save()
            usuario.empresas.add(empresa)
        self.stdout.write(self.style.SUCCESS('Banco de homologação pronto.'))
        self.stdout.write(f'  login: {EMAIL}')
        self.stdout.write(f'  senha: {senha}' if senha else '  senha: (já criada antes; use redefinir se perdeu)')
