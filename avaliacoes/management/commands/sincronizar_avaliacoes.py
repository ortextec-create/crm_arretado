from django.core.management.base import BaseCommand, CommandError

from avaliacoes.sincronizacao import listar_todas, sincronizar, situacao_inicial


class Command(BaseCommand):
    help = 'Busca as avaliações do iFood e grava/atualiza AvaliacaoIFood (nunca responde). Cron a cada 30 min.'

    def add_arguments(self, parser):
        parser.add_argument('--empresa', type=int)
        parser.add_argument('--dias', type=int, default=8)
        parser.add_argument('--dry-run', action='store_true', help='Só imprime, não grava.')
        parser.add_argument(
            '--teste', action='store_true',
            help='Usa IFOOD_*_TEST do .env contra a loja de teste (só leitura, nunca grava, implica --dry-run).',
        )

    def handle(self, *args, **opts):
        if opts['teste']:
            return self._teste(opts['dias'])
        resultado = sincronizar(empresa_id=opts['empresa'], dias=opts['dias'], dry_run=opts['dry_run'])
        if not resultado:
            self.stdout.write('Nenhuma empresa com sincronizacao_ativa.')
        for config_id, contagem in resultado.items():
            self.stdout.write(f'config {config_id}: {dict(contagem)}')

    def _teste(self, dias):
        from django.conf import settings
        from dotenv import dotenv_values

        from ifood.ifood_client import IFoodClient

        env = dotenv_values(settings.BASE_DIR / '.env')
        if not env.get('IFOOD_CLIENT_ID_TEST'):
            raise CommandError('IFOOD_CLIENT_ID_TEST/IFOOD_CLIENT_SECRET_TEST ausentes no .env.')

        class ConfigTeste:  # nunca persiste: token só em memória
            token_valido = False
            access_token = refresh_token = ''
            token_expira_em = None
            client_id = env['IFOOD_CLIENT_ID_TEST']
            client_secret = env['IFOOD_CLIENT_SECRET_TEST']
            merchant_id = env.get('IFOOD_MERCHANT_ID_TEST') or 'eacf8423-4b3e-4380-badc-11a681bbb7b0'

            def save(self, **kwargs):
                pass

        itens = listar_todas(IFoodClient(ConfigTeste()), dias)
        self.stdout.write(f'{len(itens)} avaliação(ões) na loja de teste (dry-run, nada gravado):')
        for i in itens:
            self.stdout.write(
                f"  {i['id'][:8]} nota={i.get('score')} status={i.get('status')} "
                f"pedido=#{(i.get('order') or {}).get('shortId')} -> {situacao_inicial(i)}"
            )
