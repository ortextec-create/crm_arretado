"""Validação do texto de resposta pública (função pura). Vale para texto de IA e de humano."""
import re

MIN_CHARS = 10
MAX_CHARS = 300

_URL = re.compile(r'(https?://|www\.|\b[\w-]+\.(com|com\.br|net|org|br)\b)', re.IGNORECASE)
_EMAIL = re.compile(r'[\w.+-]+@[\w-]+\.[\w.-]+')


def montar_assinatura(assinatura, loja):
    return (assinatura or '').replace('{loja}', loja or '').strip()


def validar_texto(texto, assinatura='', loja=''):
    """Devolve (texto_final, erros). `texto_final` já inclui a assinatura. Sem erros → pode enviar."""
    limpo = re.sub(r'\s+', ' ', (texto or '').strip())
    assin = montar_assinatura(assinatura, loja)
    # Não repete a assinatura se o texto já termina com ela (ex.: reenvio depois de uma falha).
    final = f'{limpo} {assin}'.strip() if assin and not limpo.endswith(assin) else limpo
    erros = []
    if len(final) < MIN_CHARS:
        erros.append(f'A resposta precisa ter pelo menos {MIN_CHARS} caracteres (tem {len(final)}).')
    if len(final) > MAX_CHARS:
        erros.append(f'A resposta pode ter no máximo {MAX_CHARS} caracteres (tem {len(final)}).')
    if _URL.search(final):
        erros.append('A resposta não pode conter link ou endereço de site.')
    if _EMAIL.search(final):
        erros.append('A resposta não pode conter e-mail.')
    if len(re.sub(r'\D', '', final)) >= 8:
        erros.append('A resposta não pode conter telefone ou sequência longa de números.')
    if '{' in final or '}' in final:
        erros.append('A resposta contém chaves { } sobrando.')
    return final, erros
