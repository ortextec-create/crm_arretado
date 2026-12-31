"""
Gerador do modelo de contrato 2027.1 (texto do advogado, contrato_4).

Depois que o primeiro contrato deste modelo for assinado, o texto não muda mais:
modelo novo ganha gerador próprio. Números/prazos/percentuais vêm de
`contrato.config_emissao()`. Cabeçalho, pagamentos e timbre são os mesmos do
modelo 2026 (pdf_contrato.py).
"""
from functools import partial
from io import BytesIO
from xml.sax.saxutils import escape

from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.platypus import (
    HRFlowable, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
)

from . import extenso
from .pdf_contrato import (
    CARAMELO, CINZA_LIG, CINZA_MED, ESTILO_PRECO_RISCADO, LISTRA, MARROM, ML, MR, MW, W,
    _brl, _data, _estilos, _header_footer, _hora, _pct, _tabela_pagamentos,
)


def _num(n):
    """'7 (sete)'"""
    return f'{n} ({extenso.inteiro(int(n))})'


def _porcento(valor):
    """'50% (cinquenta por cento)'; com decimais, só o número."""
    if valor == int(valor):
        return f'{_pct(valor)}% ({extenso.inteiro(int(valor))} por cento)'
    return f'{_pct(valor)}%'


def gerar_conteudo(contrato) -> bytes:
    cfg = contrato.config_emissao()
    st = _estilos()
    razao = escape(cfg.razao_social_contratada)

    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4, leftMargin=ML, rightMargin=W - MR, topMargin=68, bottomMargin=64,
    )
    story = []

    def secao(texto):
        story.append(Paragraph(texto, st['secao']))

    def p(texto):
        story.append(Paragraph(texto, st['clausula']))

    def clausula(n, texto):
        p(f'<b>Cláusula {n}ª:</b> {texto}')

    def paragrafo(texto, rotulo='Parágrafo único'):
        p(f'<b>{rotulo}:</b> {texto}')

    story.append(Paragraph(f'CONTRATO DE AQUISIÇÃO DE PRODUTOS – {razao.upper()}', st['titulo']))

    # ── 1. Identificação das partes ─────────────────────────────────────────
    secao('1. IDENTIFICAÇÃO DAS PARTES')
    identidade = contrato.contratante_rg or '____________________'
    if contrato.contratante_rg_orgao_emissor:
        identidade += f' {contrato.contratante_rg_orgao_emissor}'
    p(
        f'<b>CONTRATANTE:</b> {escape(contrato.contratante_nome)}, nacionalidade '
        f'{escape(contrato.contratante_nacionalidade or "—")}, profissão '
        f'{escape(contrato.contratante_profissao or "—")}, identidade {escape(identidade)}, CPF '
        f'{escape(contrato.contratante_cpf)}, residente e domiciliado(a) na '
        f'{escape(contrato.contratante_endereco)}.'
    )
    inscricao = (
        f', Inscrição Municipal nº {escape(cfg.inscricao_municipal)}' if cfg.inscricao_municipal else ''
    )
    p(
        f'<b>CONTRATADO:</b> {razao}, pessoa jurídica de direito privado, inscrita no CNPJ sob o nº '
        f'{escape(cfg.cnpj_contratada)}{inscricao}, com sede na {escape(cfg.endereco_contratada)}, neste '
        'ato representada na forma de seu contrato social.'
    )

    # ── 2. Objeto ───────────────────────────────────────────────────────────
    secao('2. DO OBJETO DO CONTRATO')
    # Contrato emitido do orçamento não tem hora.
    hora = f'às {_hora(contrato.hora_evento)}' if contrato.hora_evento else 'em horário a combinar'
    clausula(1, (
        f'É objeto do presente o fornecimento de gêneros alimentícios da empresa {razao}, em evento que '
        f'se realizará na data {_data(contrato.data_evento)}, {hora}, no local: '
        f'{escape(contrato.local_evento or "a definir")}.'
    ))
    paragrafo(
        'O objeto do contrato consta especificado no Anexo 1 (nota de pedidos), devendo ocorrer a '
        f'entrega e organização {hora}, no local apontado na Cláusula 1ª pela parte CONTRATANTE.'
    )

    # ── 3. Obrigações da CONTRATANTE ────────────────────────────────────────
    secao('3. OBRIGAÇÕES DA CONTRATANTE')
    clausula(2, (
        'A CONTRATANTE deverá fornecer ao CONTRATADO, no ato da assinatura ou em até '
        f'{_num(cfg.prazo_informacoes_horas)} horas após, todas as informações necessárias sobre o seu '
        'evento (data, local e horário), sob pena de não ser garantida a disponibilidade para a data '
        'pretendida.'
    ))
    clausula(3, (
        'A CONTRATANTE deverá efetuar o pagamento na forma e nas condições estabelecidas nas Cláusulas '
        '7ª e 9ª.'
    ))
    clausula(4, (
        'A CONTRATANTE deverá entregar ao CONTRATADO os materiais de personalização (caixetas, tags e '
        f'derivados) no prazo MÁXIMO de {_num(cfg.prazo_personalizacao_dias)} dias anteriores à data do '
        'evento fixada na Cláusula 1ª.'
    ))

    # ── 4. Obrigações do CONTRATADO ─────────────────────────────────────────
    secao('4. OBRIGAÇÕES DO CONTRATADO')
    clausula(5, (
        'O CONTRATADO deverá fornecer à CONTRATANTE as informações necessárias sobre os gêneros '
        'alimentícios fornecidos, inclusive ingredientes, presença de alergênicos e forma de '
        'conservação, e emitir os documentos fiscais exigidos pela legislação, inclusive sobre '
        'pagamentos antecipados.'
    ))
    clausula(6, (
        'O CONTRATADO se compromete a fornecer os gêneros alimentícios à CONTRATANTE, conforme descrito '
        'no Anexo 1 (nota de pedidos) e acordado entre as partes.'
    ))
    paragrafo(
        'O CONTRATADO não se responsabiliza por danos à conservação dos produtos decorrentes de '
        'condições inadequadas de armazenamento ou climatização após a entrega e conferência pela '
        'CONTRATANTE. Eventuais vícios aparentes dos produtos devem ser apontados no ato da entrega, '
        'mediante anotação no comprovante de recebimento, ressalvados os vícios ocultos, que poderão ser '
        'reclamados nos prazos do art. 26 do Código de Defesa do Consumidor.'
    )

    # ── 5. Preço e pagamento ────────────────────────────────────────────────
    secao('5. DO PREÇO E DAS CONDIÇÕES DE PAGAMENTO')
    clausula(7, (
        'O fornecimento dos gêneros alimentícios, nos quantitativos descritos no Anexo 1, soma o valor '
        f'total de {_brl(contrato.valor_total)} ({extenso.reais(contrato.valor_total)}), incluídos todos '
        'os tributos incidentes, inclusive IBS e CBS (EC nº 132/2023 e LC nº 214/2025). O preço é fixo e '
        'não será alterado até a data do evento.'
    ))
    paragrafo(
        'Para a confirmação do pedido e a reserva da data, a CONTRATANTE pagará '
        f'{_porcento(contrato.percentual_sinal)} do valor total do contrato no ato da sua assinatura, '
        'como antecipação de parte do preço, sem natureza de arras.',
        'Parágrafo 1º',
    )
    paragrafo(
        'Os doces com caixetas de flores exigem caixas de transporte próprias, para preservar o formato '
        'e o acabamento. Cada caixa tem custo adicional, informado no Anexo 1 e somado ao preço total, e '
        'passa a pertencer à CONTRATANTE com a entrega.',
        'Parágrafo 2º',
    )
    clausula(8, (
        'O valor referido na Cláusula 7ª já contempla as despesas com frete, conforme especificado na '
        'nota de pedidos.'
    ))
    clausula(9, (
        f'A CONTRATANTE deverá quitar o saldo do contrato até {_num(cfg.prazo_quitacao_dias)} dias antes '
        f'da data do seu evento, ou seja, até {_data(contrato.data_quitacao)}.'
    ))
    paragrafo(
        'No caso de inadimplemento no prazo estabelecido nesta cláusula, incidirá multa moratória de '
        f'{_porcento(cfg.multa_inadimplencia_pct)} sobre o valor em atraso, juros moratórios de '
        f'{_porcento(cfg.juros_mora_pct_mes)} ao mês e correção monetária pelo IPCA, contados da data do '
        f'vencimento. Não pago o saldo em {_num(cfg.prazo_notificacao_saldo_horas)} horas após '
        'notificação, o CONTRATADO poderá suspender a produção e a entrega, aplicando-se a Cláusula 11ª.'
    )

    story.extend(_tabela_pagamentos(contrato, st))

    # ── 6. Rescisão ─────────────────────────────────────────────────────────
    secao('6. DA RESCISÃO')
    clausula(10, (
        'O presente contrato poderá ser rescindido unilateralmente por qualquer uma das partes, mediante '
        'comunicação por escrito, via e-mail ou aplicativo de mensagem, com os ônus previstos nas '
        'Cláusulas 11ª e 12ª.'
    ))
    paragrafo(
        'Se o contrato for celebrado fora do estabelecimento do CONTRATADO (por aplicativo de mensagem, '
        'internet ou telefone), a CONTRATANTE poderá desistir em até '
        f'{_num(cfg.prazo_desistencia_dias)} dias da assinatura, sem multa e com devolução integral dos '
        'valores pagos (art. 49 do Código de Defesa do Consumidor). Nesses contratos, a produção começará '
        'após esse prazo.'
    )
    clausula(11, (
        'Fora da hipótese do parágrafo único da Cláusula 10ª, na rescisão unilateral por iniciativa da '
        'CONTRATANTE, inclusive por cancelamento do evento pelo local ou por motivo pessoal, será devida '
        'multa compensatória calculada conforme a antecedência da comunicação em relação à data do '
        'evento, destinada a compensar custos administrativos, reserva de agenda, bloqueio de data e '
        'despesas incorridas:'
    ))
    tabela = Table(
        [
            ['Antecedência da comunicação', 'Multa sobre o valor total do contrato'],
            ['Acima de 60 dias', _porcento(cfg.multa_rescisao_acima_60_dias_pct)],
            ['Entre 30 e 60 dias', _porcento(cfg.multa_rescisao_30_60_dias_pct)],
            ['Entre 7 e 29 dias', _porcento(cfg.multa_rescisao_abaixo_30_dias_pct)],
            ['Menos de 7 dias ou após início da produção', _porcento(cfg.multa_rescisao_abaixo_7_dias_pct)],
        ],
        colWidths=[MW * 0.55, MW * 0.45],
    )
    tabela.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), MARROM),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 0), (-1, -1), 8.3),
        ('GRID', (0, 0), (-1, -1), 0.4, CINZA_LIG),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, LISTRA]),
        ('TOPPADDING', (0, 0), (-1, -1), 5),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
    ]))
    story.extend([Spacer(1, 3), tabela, Spacer(1, 6)])
    paragrafo(
        'A multa prevista nesta cláusula tem natureza indenizatória e é limitada ao montante já pago '
        'pela CONTRATANTE até a data da rescisão. Caso os valores pagos excedam a multa, acrescida do '
        'valor de itens efetivamente entregues à CONTRATANTE, o saldo remanescente será devolvido à '
        f'CONTRATANTE em até {_num(cfg.prazo_devolucao_dias)} dias corridos.',
        'Parágrafo 1º',
    )
    paragrafo(
        'Itens já produzidos ou personalizados e ainda não entregues até a data da rescisão, comprovados '
        'por registro fotográfico datado ou por notas de compra de insumos específicos, somente poderão '
        'ser cobrados ou retidos no que excederem o valor da multa, não se somando a ela.',
        'Parágrafo 2º',
    )
    clausula(12, (
        'No caso de rescisão unilateral por parte do CONTRATADO, salvo força maior, haverá devolução '
        'integral dos valores já quitados pela CONTRATANTE, no prazo de '
        f'{_num(cfg.prazo_devolucao_dias)} dias corridos, acrescidos de multa de '
        f'{_porcento(cfg.multa_rescisao_contratado_pct)} do valor total do contrato.'
    ))
    clausula(13, (
        'No caso de rescisão bilateral, as partes formalizarão Termo de Distrato, no qual serão '
        'definidos os valores a reter, a devolver e os respectivos prazos, observando como parâmetro '
        'mínimo a retenção proporcional aos itens já produzidos ou insumos adquiridos pelo CONTRATADO '
        'até a data do distrato.'
    ))
    clausula(14, (
        'Em caso de cancelamento do evento por motivo de força maior ou caso fortuito devidamente '
        'comprovado por documentação idônea (conforme art. 393 do Código Civil), as partes negociarão '
        'de boa-fé a retenção proporcional aos custos já incorridos pelo CONTRATADO, ficando afastada a '
        'multa compensatória prevista na Cláusula 11ª.'
    ))

    # ── 7. Condições gerais ─────────────────────────────────────────────────
    secao('7. DAS CONDIÇÕES GERAIS')
    clausula(15, (
        'Já estão inclusas as taxas com recursos humanos e materiais, assim como com os encargos '
        'fiscais, sociais, comerciais, trabalhistas e previdenciários e quaisquer outras despesas '
        'necessárias ao cumprimento das obrigações decorrentes do presente contrato.'
    ))
    clausula(16, (
        'A CONTRATANTE deverá ter um responsável para receber as mercadorias e conferir os gêneros '
        'alimentícios quanto à integridade, à quantidade e à qualidade acordadas. A ausência de '
        'apontamentos no ato da entrega implica aceitação dos produtos quanto aos vícios aparentes, '
        'ressalvados os vícios ocultos.'
    ))
    clausula(17, (
        'É de inteira responsabilidade da CONTRATANTE as condições de armazenamento e acondicionamento '
        'dos gêneros entregues após a conferência e aceite de que trata a Cláusula 16ª.'
    ))
    clausula(18, (
        'É de inteira responsabilidade da CONTRATANTE a entrega dos materiais de personalização '
        f'(caixetas, tags e derivados) no prazo MÁXIMO de {_num(cfg.prazo_personalizacao_dias)} dias '
        'anteriores à data do evento, não se responsabilizando o CONTRATADO pelo resultado da '
        'personalização em caso de atraso na entrega dos referidos materiais.'
    ))
    clausula(19, (
        'A CONTRATANTE poderá aumentar a quantidade do objeto deste contrato até '
        f'{_num(cfg.prazo_aumento_quantidade_dias)} dias antes da data do evento, mediante a '
        'disponibilidade do CONTRATADO e aditivo contratual por escrito. Não será admitida redução no '
        'quantitativo após a assinatura deste instrumento, salvo mediante acordo expresso entre as '
        'partes e eventual ajuste no valor contratual.'
    ))
    antecedencia_alteracao = _num(cfg.prazo_aviso_rescisao_dias)
    clausula(20, (
        'A alteração da data do evento somente será aceita mediante disponibilidade do CONTRATADO e '
        'comunicação por escrito. A impossibilidade de atender ao pedido mantém a data original, sem '
        f'multa. A alteração aceita com antecedência inferior a {antecedencia_alteracao} dias sujeita a '
        'CONTRATANTE à multa prevista na Cláusula 11ª, calculada conforme a antecedência da comunicação '
        'e somada ao saldo do contrato. O cancelamento do evento pela CONTRATANTE após a recusa da nova '
        'data segue a Cláusula 11ª.'
    ))
    paragrafo(
        'A CONTRATANTE poderá adiar o evento uma única vez, sem multa, mediante pedido escrito com '
        f'antecedência mínima de {_num(cfg.adiamento_antecedencia_minima_dias)} dias, para nova data em '
        f'até {_num(cfg.prazo_maximo_adiamento_dias)} dias da data original, conforme disponibilidade do '
        'CONTRATADO, mantidos o preço e os valores pagos. O adiamento será formalizado por aditivo, '
        'admitida a confirmação por e-mail ou aplicativo de mensagem. Se a nova data não for definida '
        'dentro desse prazo, ou se o evento for cancelado antes de sua definição, aplica-se a Cláusula '
        '11ª, calculada conforme a antecedência do pedido de adiamento em relação à data original. Se o '
        'evento for cancelado após a definição da nova data, a multa será calculada em relação à nova '
        'data.'
    )

    # ── 8. Foro ─────────────────────────────────────────────────────────────
    secao('8. DO FORO')
    clausula(21, (
        'Para dirimir quaisquer controvérsias oriundas do presente contrato, as partes elegem o foro da '
        f'comarca de {escape(cfg.foro_comarca)}, estado do {escape(cfg.foro_estado)}, ressalvado à '
        'CONTRATANTE o direito de propor ação no foro de seu domicílio. A CONTRATANTE declara ter lido e '
        'compreendido todas as cláusulas deste contrato, em especial as relativas a multas, rescisão e '
        'prazos. Admite-se a assinatura eletrônica, que dispensa testemunhas (art. 784, § 4º, do Código '
        'de Processo Civil). Por estarem assim justos e contratados, firmam o presente instrumento em '
        'duas vias de igual teor, juntamente com 2 (duas) testemunhas, quando assinado em papel.'
    ))

    # ── Anexo 1 — Nota de pedidos ───────────────────────────────────────────
    story.extend([Spacer(1, 14), HRFlowable(width='100%', thickness=1.2, color=CARAMELO, spaceAfter=8)])
    secao('ANEXO 1 — NOTA DE PEDIDOS')
    story.append(_tabela_anexo(contrato))

    # ── Assinaturas (depois do anexo, para a assinatura cobrir o pedido) ──
    criado = timezone.localdate(contrato.criado_em)
    meses = [
        'janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro',
        'outubro', 'novembro', 'dezembro',
    ]
    assinaturas = Table(
        [
            ['_' * 40, '_' * 40],
            ['CONTRATANTE', f'{cfg.razao_social_contratada}\nRepresentante Legal'],
        ],
        colWidths=[MW * 0.48, MW * 0.48],
    )
    assinaturas.setStyle(TableStyle([
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('TEXTCOLOR', (0, 0), (-1, 0), CINZA_LIG),
        ('FONTSIZE', (0, 1), (-1, 1), 8),
        ('TEXTCOLOR', (0, 1), (-1, 1), CINZA_MED),
    ]))
    story.append(KeepTogether([
        Spacer(1, 18),
        Paragraph(
            f'{escape(cfg.foro_comarca)}, {criado.day} de {meses[criado.month - 1]} de {criado.year}.',
            st['assinatura_label'],
        ),
        Spacer(1, 34),
        assinaturas,
        Spacer(1, 22),
        Paragraph('<b>Testemunhas (somente se assinado em papel):</b>', st['clausula']),
        Spacer(1, 10),
        Paragraph('1. ______________________________  CPF: _______________', st['clausula']),
        Spacer(1, 10),
        Paragraph('2. ______________________________  CPF: _______________', st['clausula']),
    ]))

    hf = partial(_header_footer, cfg=cfg)
    doc.build(story, onFirstPage=hf, onLaterPages=hf)
    return buf.getvalue()


def _tabela_anexo(contrato):
    # Com Evento vinculado lê os itens dele (podem ter divergido do orçamento).
    fonte = contrato.evento if contrato.evento_id else contrato.orcamento
    itens = list(fonte.itens.all())
    n = len(itens)

    linhas = [['Descrição', 'Qtd', 'Preço Unit.', 'Total']]
    for item in itens:
        nome = item.nome
        if item.natureza != 'venda':
            nome += f' — {item.get_natureza_display()}'
        if item.observacao:
            nome += f'  ({item.observacao})'
        preco_unit = (
            Paragraph(f'<strike>{_brl(item.preco_unit)}</strike>', ESTILO_PRECO_RISCADO)
            if item.natureza != 'venda' else _brl(item.preco_unit)
        )
        linhas.append([nome, str(item.quantidade), preco_unit, _brl(item.preco_total)])

    linhas.append(['', '', 'Subtotal', _brl(fonte.subtotal)])
    if fonte.desconto > 0:
        linhas.append(['', '', 'Desconto', f'− {_brl(fonte.desconto)}'])
    if fonte.taxa_entrega > 0:
        linhas.append(['', '', 'Taxa de entrega', _brl(fonte.taxa_entrega)])
    multa = getattr(fonte, 'multa_alteracao_data', 0)  # só Evento tem
    if multa > 0:
        linhas.append(['', '', 'Multa por alteração de data', _brl(multa)])
    linhas.append(['', '', 'TOTAL', _brl(fonte.valor_total)])
    ultima = len(linhas) - 1

    estilo = [
        ('BACKGROUND', (0, 0), (-1, 0), MARROM),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 8.3),
        ('LINEBELOW', (0, n), (-1, n), 0.8, CINZA_LIG),
        ('FONTNAME', (2, ultima), (-1, ultima), 'Helvetica-Bold'),
        ('TEXTCOLOR', (2, ultima), (-1, ultima), CARAMELO),
        ('ALIGN', (1, 0), (1, -1), 'CENTER'),
        ('ALIGN', (2, 0), (-1, -1), 'RIGHT'),
        ('GRID', (0, 0), (-1, n), 0.3, CINZA_LIG),
        ('TOPPADDING', (0, 0), (-1, -1), 5),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
    ]
    estilo += [('BACKGROUND', (0, i), (-1, i), LISTRA) for i in range(2, n + 1, 2)]

    tabela = Table(linhas, colWidths=[MW * 0.50, MW * 0.10, MW * 0.20, MW * 0.20], repeatRows=1)
    tabela.setStyle(TableStyle(estilo))
    return tabela
