#!/usr/bin/env python3
"""Hook PreToolUse (Bash): pede confirmação antes de comando que mexe em produção.

Cobre `npm run build`/`vite build`, `manage.py migrate` e `systemctl restart`.
Não enxerga comando escondido em `bash -c "..."`, `ssh` ou script .sh.
"""
import json
import re
import sys

# Início de um comando: começo da linha ou depois de ; & | ( — com VAR=x, sudo etc. opcionais.
INICIO = r'(?:^|[;&|(\n])\s*(?:(?:\w+=\S*|sudo|nohup|time|env)\s+)*'
# Resto do mesmo comando, até o próximo separador.
RESTO = r'(?P<args>[^;&|\n)]*)'

BUILD = re.compile(INICIO + r'(?:npm\s+(?:[^;&|\n]*?\s)?run\s+build\b|(?:npx\s+|\S*/)?vite\s+build\b)')
MIGRATE = re.compile(INICIO + r'(?:\S*python[\d.]*\s+(?:-\S+\s+)*)?\S*manage\.py\s+migrate\b' + RESTO)
RESTART = re.compile(INICIO + r'systemctl\s+(?:-\S+\s+)*(?:restart|try-restart|reload-or-restart)\b' + RESTO)


def motivos(comando):
    comando = comando.replace('\\\n', ' ')
    achados = []

    if BUILD.search(comando):
        achados.append('Build do frontend: grava em arretado-crm/dist/, servido direto em PRODUÇÃO.')

    if any(not re.search(r'--(plan|check)\b', m['args']) for m in MIGRATE.finditer(comando)):
        achados.append('Migration no banco de PRODUÇÃO (não há banco de dev).')

    servicos = []
    reinicios = list(RESTART.finditer(comando))
    for m in reinicios:
        servicos += [s.removesuffix('.service') for s in m['args'].split()]
    if reinicios:
        achados.append('Reinício de serviço em produção.')
    if 'arretado' in servicos and 'arretado-polling' not in servicos:
        achados.append(
            'ATENÇÃO: reinicia o arretado SEM o arretado-polling. Se o deploy tem migration ou mudou '
            'ifood/clientes/pedidos/empresas/atendimento, reinicie os dois (já houve perda de 245 pedidos).'
        )
    return achados


def main():
    try:
        comando = json.load(sys.stdin)['tool_input']['command']
    except (ValueError, KeyError, TypeError):
        return
    achados = motivos(comando)
    if achados:
        print(json.dumps({'hookSpecificOutput': {
            'hookEventName': 'PreToolUse',
            'permissionDecision': 'ask',
            'permissionDecisionReason': ' | '.join(achados),
        }}, ensure_ascii=False))


if __name__ == '__main__':
    main()
