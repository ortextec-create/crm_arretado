"""Números por extenso (pt-BR) para o texto do contrato. Funções puras."""
from decimal import Decimal, ROUND_HALF_UP

UNIDADES = [
    'zero', 'um', 'dois', 'três', 'quatro', 'cinco', 'seis', 'sete', 'oito', 'nove', 'dez',
    'onze', 'doze', 'treze', 'quatorze', 'quinze', 'dezesseis', 'dezessete', 'dezoito', 'dezenove',
]
DEZENAS = ['', '', 'vinte', 'trinta', 'quarenta', 'cinquenta', 'sessenta', 'setenta', 'oitenta', 'noventa']
CENTENAS = [
    '', 'cento', 'duzentos', 'trezentos', 'quatrocentos', 'quinhentos',
    'seiscentos', 'setecentos', 'oitocentos', 'novecentos',
]


def _ate_999(n):
    if n == 100:
        return 'cem'
    centena, resto = divmod(n, 100)
    partes = [CENTENAS[centena]] if centena else []
    if resto:
        if resto < 20:
            partes.append(UNIDADES[resto])
        else:
            dezena, unidade = divmod(resto, 10)
            partes.append(DEZENAS[dezena] + (f' e {UNIDADES[unidade]}' if unidade else ''))
    return ' e '.join(partes)


def inteiro(n):
    """0 a 999.999.999."""
    if n == 0:
        return 'zero'
    milhoes, resto = divmod(n, 1_000_000)
    milhares, unidades = divmod(resto, 1000)
    partes = []  # (valor do grupo, texto)
    if milhoes:
        partes.append((milhoes, f'{_ate_999(milhoes)} {"milhão" if milhoes == 1 else "milhões"}'))
    if milhares:
        partes.append((milhares, 'mil' if milhares == 1 else f'{_ate_999(milhares)} mil'))
    if unidades:
        partes.append((unidades, _ate_999(unidades)))

    texto = partes[0][1]
    for i, (valor, parte) in enumerate(partes[1:], start=1):
        # "mil e quinhentos", "mil e um", mas "mil duzentos e um"
        liga_com_e = i == len(partes) - 1 and (valor < 100 or valor % 100 == 0)
        texto += (' e ' if liga_com_e else ' ') + parte
    return texto


def reais(valor):
    total = int((Decimal(valor) * 100).quantize(Decimal('1'), rounding=ROUND_HALF_UP))
    inteiros, centavos = divmod(total, 100)
    partes = []
    if inteiros:
        moeda = 'real' if inteiros == 1 else 'reais'
        if inteiros >= 1_000_000 and inteiros % 1_000_000 == 0:
            moeda = 'de reais'
        partes.append(f'{inteiro(inteiros)} {moeda}')
    if centavos:
        partes.append(f'{inteiro(centavos)} {"centavo" if centavos == 1 else "centavos"}')
    return ' e '.join(partes) or 'zero real'
