"""
Management command: python manage.py reciclar_chromium
Roda a cada 15 minutos (cron, como root). O Gestor de Pedidos web vaza memória na aba: ao longo de horas o
Chromium do `gestor-bot` chega ao limite do container e o kernel mata a aba (OOM) sem o supervisord/watchdog
perceberem (27/11 12:41 e 28/11 15:27/2026 — extensão ficou offline; o limite do container subiu de 1,8 para 3 GB). Este comando reinicia o Chromium de
forma preventiva, em momento seguro, antes de estourar:

- só se a memória do container passou de LIMITE_MIB (rede de segurança — a base do Gestor já é ~1,1 GiB);
- nunca com mensagem `enviando` (entrega em andamento — viraria `incerta`);
- nunca se o Chromium subiu há menos de UPTIME_MIN_MIN minutos (evita loop se a memória não baixar);
- `--dry-run` só informa. Ver ATENDIMENTO_IFOOD.md.
"""
import logging

from django.core.management.base import BaseCommand

from atendimento import gestor_bot
from atendimento.models import MensagemChat

logger = logging.getLogger(__name__)

LIMITE_MIB = 2400        # rede de segurança: container tem 3 GiB (3072 MiB); base do Gestor ~1,1 GiB, picos ~1,3 GiB
UPTIME_MIN_MIN = 60


class Command(BaseCommand):
    help = 'Reinicia preventivamente o Chromium do gestor-bot quando a memória do container está alta'

    def add_arguments(self, parser):
        parser.add_argument('--dry-run', action='store_true')

    def handle(self, *args, **options):
        mem = gestor_bot.memoria_container_mib()
        if mem is None:
            self.stdout.write('Memória do gestor-bot ilegível — nada a fazer.')
            return
        if mem < LIMITE_MIB:
            self.stdout.write(f'Memória {mem:.0f} MiB (< {LIMITE_MIB}) — ok.')
            return
        up = gestor_bot.uptime_chromium_min()
        if up is not None and up < UPTIME_MIN_MIN:
            self.stdout.write(f'Memória {mem:.0f} MiB, mas o Chromium subiu há {up} min — aguardando.')
            return
        if MensagemChat.objects.filter(direcao='saida', status='enviando').exists():
            self.stdout.write(f'Memória {mem:.0f} MiB, mas há envio em andamento — tenta no próximo ciclo.')
            return
        if options['dry_run']:
            self.stdout.write(f'[dry-run] reiniciaria o Chromium (memória {mem:.0f} MiB, uptime {up} min).')
            return
        if gestor_bot.reiniciar_chromium():
            logger.warning('Chromium do gestor-bot reciclado preventivamente (memória %.0f MiB, uptime %s min)', mem, up)
            self.stdout.write(f'Chromium reiniciado (memória {mem:.0f} MiB).')
