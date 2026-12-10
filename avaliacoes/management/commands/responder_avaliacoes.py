from django.core.management.base import BaseCommand

from avaliacoes.models import ConfiguracaoAvaliacoes
from avaliacoes.servico import processar_empresa


class Command(BaseCommand):
    help = 'Gera sugestões de resposta com IA, publica quando o modo permite e alerta prazos (ver AVALIACOES.md).'

    def add_arguments(self, parser):
        parser.add_argument('--empresa', type=int)
        parser.add_argument('--dry-run', action='store_true',
                            help='Chama a IA e imprime. Não grava, não publica, não alerta.')

    def handle(self, *args, **options):
        dry_run = options['dry_run']
        qs = ConfiguracaoAvaliacoes.objects.select_related('empresa')
        if options['empresa']:
            qs = qs.filter(empresa_id=options['empresa'])
        if not dry_run:  # no dry-run vale ler as sugestões antes de ligar qualquer modo
            qs = qs.exclude(modo='desligado')
        for cfg in qs:
            contagem = processar_empresa(cfg, dry_run=dry_run, saida=self.stdout.write)
            self.stdout.write(f'{cfg.empresa.nome}: {contagem}')
