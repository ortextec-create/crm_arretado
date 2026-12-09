"""
Instância ISOLADA para gravar os vídeos de homologação do iFood (módulo Review) — ver AVALIACOES.md.

Banco SQLite e mídia próprios, FORA do repositório e do backup de produção. Roda em outra porta (8100) e nunca toca
o Postgres real. Uso:

    DJANGO_SETTINGS_MODULE=config.settings_homologacao python manage.py migrate
    DJANGO_SETTINGS_MODULE=config.settings_homologacao python manage.py preparar_homologacao
    DJANGO_SETTINGS_MODULE=config.settings_homologacao python manage.py runserver 127.0.0.1:8100
"""
from pathlib import Path

from .logging_config import montar_logging
from .settings import *  # noqa

DIR_HOMOLOGACAO = Path('/var/lib/arretado-homologacao')
DIR_HOMOLOGACAO.mkdir(parents=True, exist_ok=True)

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': str(DIR_HOMOLOGACAO / 'db.sqlite3'),
    }
}
MEDIA_ROOT = str(DIR_HOMOLOGACAO / 'media')

# Nada do que roda aqui pode falar com o mundo real além da API de teste do iFood.
ZAPI_INSTANCE_ID = ZAPI_TOKEN = ZAPI_CLIENT_TOKEN = ''  # noqa: F405
SENTRY_DSN = ''
LOGGING = montar_logging(None, 'INFO')

DEBUG = True
ALLOWED_HOSTS = ['127.0.0.1', 'localhost']
AVALIACOES_MODO_HOMOLOGACAO = True

assert DATABASES['default']['ENGINE'].endswith('sqlite3'), 'Homologação nunca usa o banco de produção.'
