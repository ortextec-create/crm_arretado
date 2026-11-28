"""Controle do container `gestor-bot` (Chromium + extensão) a partir do CRM — só quem roda como root (cron)."""
import logging
import re
import subprocess

logger = logging.getLogger(__name__)

CONTAINER_BOT = 'gestor-bot'


def reiniciar_chromium():
    """Reinicia só o Chromium do container (`supervisorctl restart chromium`). True se deu certo."""
    try:
        r = subprocess.run(['docker', 'exec', CONTAINER_BOT, 'supervisorctl', 'restart', 'chromium'],
                           capture_output=True, text=True, timeout=90)
    except Exception:
        logger.exception('Falha ao reiniciar o Chromium do %s', CONTAINER_BOT)
        return False
    if r.returncode != 0:
        logger.error('Reinício do Chromium falhou: %s', (r.stderr or r.stdout).strip()[:200])
        return False
    return True


def memoria_container_mib():
    """Memória em uso do container, em MiB (`docker stats`), ou None se não der pra ler."""
    try:
        r = subprocess.run(['docker', 'stats', '--no-stream', '--format', '{{.MemUsage}}', CONTAINER_BOT],
                           capture_output=True, text=True, timeout=30)
        m = re.match(r'\s*([\d.]+)\s*(KiB|MiB|GiB)', r.stdout or '')
        if r.returncode != 0 or not m:
            return None
        return float(m.group(1)) * {'KiB': 1 / 1024, 'MiB': 1, 'GiB': 1024}[m.group(2)]
    except Exception:
        logger.exception('Falha ao ler a memória do %s', CONTAINER_BOT)
        return None


def uptime_chromium_min():
    """Minutos desde que o supervisord subiu o Chromium (`supervisorctl status`), ou None se não der pra ler."""
    try:
        r = subprocess.run(['docker', 'exec', CONTAINER_BOT, 'supervisorctl', 'status', 'chromium'],
                           capture_output=True, text=True, timeout=30)
        m = re.search(r'RUNNING.*uptime\s+(?:(\d+) days?,\s*)?(\d+):(\d+):(\d+)', r.stdout or '')
        if not m:
            return None
        d, h, mi, _ = (int(x or 0) for x in m.groups())
        return d * 1440 + h * 60 + mi
    except Exception:
        logger.exception('Falha ao ler o uptime do Chromium do %s', CONTAINER_BOT)
        return None
