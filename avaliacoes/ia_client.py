"""HTTP puro (sem SDK) à API de Messages. A chave vem só de settings.API_IA, nunca do banco."""
import json
import logging

import requests
from django.conf import settings

logger = logging.getLogger(__name__)

_URL = 'https://api.anthropic.com/v1/messages'
_VERSAO = '2023-06-01'
# Teto folgado: nos modelos atuais o raciocínio vem ligado por padrão e conta dentro de max_tokens.
_MAX_TOKENS = 2000

_SCHEMA = {
    'type': 'object',
    'properties': {
        'acao': {'type': 'string', 'enum': ['responder', 'revisar']},
        'texto': {'type': 'string'},
        'motivo': {'type': 'string'},
    },
    'required': ['acao', 'texto', 'motivo'],
    'additionalProperties': False,
}


class IAAvaliacaoError(Exception):
    pass


def gerar(system, usuario, *, modelo, timeout):
    """Devolve {'acao', 'texto', 'motivo'}. Qualquer falha vira IAAvaliacaoError."""
    chave = getattr(settings, 'API_IA', '')
    if not chave:
        raise IAAvaliacaoError('API_IA não configurada')

    corpo = {
        'model': modelo,
        'max_tokens': _MAX_TOKENS,
        'system': system,
        'messages': [{'role': 'user', 'content': usuario}],
        'output_config': {'format': {'type': 'json_schema', 'schema': _SCHEMA}},
    }
    headers = {'x-api-key': chave, 'anthropic-version': _VERSAO, 'content-type': 'application/json'}

    try:
        resp = requests.post(_URL, json=corpo, headers=headers, timeout=timeout)
    except requests.RequestException as exc:
        raise IAAvaliacaoError(f'falha de rede: {exc}') from exc
    if resp.status_code != 200:
        raise IAAvaliacaoError(f'HTTP {resp.status_code}: {resp.text[:200]}')

    try:
        dados = resp.json()
        if dados.get('stop_reason') != 'end_turn':
            raise IAAvaliacaoError(f'resposta incompleta (stop_reason={dados.get("stop_reason")})')
        texto = ''.join(b.get('text', '') for b in dados['content'] if b.get('type') == 'text')
        saida = json.loads(texto)
        if saida['acao'] not in ('responder', 'revisar'):
            raise IAAvaliacaoError('acao desconhecida')
        return {'acao': saida['acao'], 'texto': str(saida['texto']), 'motivo': str(saida['motivo'])}
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise IAAvaliacaoError(f'resposta da IA ilegível: {exc}') from exc
