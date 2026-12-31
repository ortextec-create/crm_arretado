from django.db import models

from usuarios.models import Usuario


class LogAuditoria(models.Model):
    ACAO_LOGIN_SUCESSO      = 'login_sucesso'
    ACAO_LOGIN_FALHA        = 'login_falha'
    ACAO_LOGOUT             = 'logout'
    ACAO_USUARIO_CRIADO     = 'usuario_criado'
    ACAO_USUARIO_EDITADO    = 'usuario_editado'
    ACAO_USUARIO_REMOVIDO   = 'usuario_removido'
    ACAO_PERMISSAO_ALTERADA = 'permissao_alterada'
    ACAO_SENHA_REDEFINIDA   = 'senha_redefinida'
    ACAO_PAGAMENTO_REGISTRADO = 'pagamento_registrado'
    ACAO_PAGAMENTO_REMOVIDO   = 'pagamento_removido'
    ACAO_CONTRATO_EMITIDO = 'contrato_emitido'
    ACAO_CONTRATO_ENVIADO = 'contrato_enviado'
    ACAO_ADITIVO_EMITIDO = 'aditivo_emitido'
    ACAO_ADITIVO_ENVIADO = 'aditivo_enviado'
    ACAO_AJUSTE_LINEAR_APLICADO = 'ajuste_linear_aplicado'
    ACAO_AJUSTE_LINEAR_DESFEITO = 'ajuste_linear_desfeito'
    ACAO_PRECO_MATERIA_ATUALIZADO = 'preco_materia_atualizado'
    ACAO_PARAMETROS_NEGOCIO_ALTERADOS = 'parametros_negocio_alterados'
    ACAO_CONFIG_CONTRATO_ALTERADA = 'config_contrato_alterada'
    ACAO_CONFIG_ENTREGA_ALTERADA = 'config_entrega_alterada'
    ACAO_CONFIG_WHATSAPP_ALTERADA = 'config_whatsapp_alterada'
    ACAO_CONFIG_ALERTA_EVENTO_ALTERADA = 'config_alerta_evento_alterada'
    ACAO_REGISTRO_EXCLUIDO = 'registro_excluido'
    ACAO_REGISTRO_CRIADO = 'registro_criado'
    ACAO_REGISTRO_ATUALIZADO = 'registro_atualizado'
    ACAO_STATUS_ALTERADO = 'status_alterado'
    ACAO_ITEM_ADICIONADO = 'item_adicionado'
    ACAO_ORCAMENTO_CONVERTIDO = 'orcamento_convertido_em_evento'
    ACAO_ENTRADA_ESTOQUE_REGISTRADA = 'entrada_estoque_registrada'
    ACAO_AJUSTE_INVENTARIO_REGISTRADO = 'ajuste_inventario_registrado'
    ACAO_PRODUCAO_REGISTRADA = 'producao_registrada'
    ACAO_CONFIG_ESTOQUE_ALTERADA = 'config_estoque_alterada'
    ACAO_ENTRADA_NOTA_CONFIRMADA = 'entrada_nota_confirmada'
    ACAO_CONFIG_IA_ALTERADA = 'config_ia_alterada'
    ACAO_CONFIG_FINANCEIRA_ALTERADA = 'config_financeira_alterada'
    ACAO_BAIXA_REGISTRADA = 'baixa_registrada'
    ACAO_CONTA_PAGAR_GERADA_NOTA = 'conta_pagar_gerada_nota'
    ACAO_MOVIMENTO_MANUAL = 'movimento_manual'
    ACAO_CONFIG_BACKUP_ALTERADA = 'config_backup_alterada'
    ACAO_EMPRESA_ALTERNADA = 'empresa_alternada'
    ACAO_COBRANCA_CONFIG_ALTERADA = 'cobranca_config_alterada'
    ACAO_COBRANCA_ETAPA_CRIADA = 'cobranca_etapa_criada'
    ACAO_COBRANCA_ETAPA_ALTERADA = 'cobranca_etapa_alterada'
    ACAO_COBRANCA_PAUSADA = 'cobranca_pausada'
    ACAO_COBRANCA_RETOMADA = 'cobranca_retomada'
    ACAO_COBRANCA_LIGACAO_REGISTRADA = 'cobranca_ligacao_registrada'
    ACAO_CONFIG_ATENDIMENTO_ALTERADA = 'config_atendimento_alterada'
    ACAO_MODELO_ATENDIMENTO_ALTERADO = 'modelo_atendimento_alterado'
    ACAO_CONVERSA_DEVOLVIDA_BOT = 'conversa_devolvida_bot'
    ACAO_CONFIG_EXTENSAO_ALTERADA = 'config_extensao_alterada'
    ACAO_TOKEN_EXTENSAO_CRIADO = 'token_extensao_criado'
    ACAO_TOKEN_EXTENSAO_REVOGADO = 'token_extensao_revogado'
    ACAO_EVENTO_REMARCADO = 'evento_remarcado'
    ACAO_EVENTO_ADIADO = 'evento_adiado'
    ACAO_EVENTO_RETOMADO = 'evento_retomado'
    ACAO_ADIAMENTO_PRORROGADO = 'adiamento_prorrogado'
    ACAO_ADIAMENTO_ENCERRADO = 'adiamento_encerrado'
    ACAO_EVENTO_RESCINDIDO = 'evento_rescindido'
    ACAO_CONFIG_AVALIACOES_ALTERADA = 'config_avaliacoes_alterada'
    ACAO_AVALIACAO_RESPOSTA_APROVADA = 'avaliacao_resposta_aprovada'
    ACAO_AVALIACAO_RESPOSTA_MANUAL = 'avaliacao_resposta_manual'
    ACAO_AVALIACAO_DESCARTADA = 'avaliacao_descartada'

    # NOTA: choices é só documentação/UI (dropdown do frontend) — o campo é
    # CharField livre por baixo, então futuros apps (pagamentos, contratos,
    # ajuste de preço, singletons) podem gravar ações novas via registrar()
    # sem quebrar nada; ao adicionar uma ação nova, também acrescentar aqui
    # pra manter o filtro do frontend íntegro.
    ACAO_CHOICES = [
        (ACAO_LOGIN_SUCESSO,      'Login com sucesso'),
        (ACAO_LOGIN_FALHA,        'Tentativa de login falhou'),
        (ACAO_LOGOUT,             'Logout'),
        (ACAO_USUARIO_CRIADO,     'Usuário criado'),
        (ACAO_USUARIO_EDITADO,    'Usuário editado'),
        (ACAO_USUARIO_REMOVIDO,   'Usuário removido'),
        (ACAO_PERMISSAO_ALTERADA, 'Permissão/role alterada'),
        (ACAO_SENHA_REDEFINIDA,   'Senha redefinida'),
        (ACAO_PAGAMENTO_REGISTRADO, 'Pagamento registrado'),
        (ACAO_PAGAMENTO_REMOVIDO,   'Pagamento removido'),
        (ACAO_CONTRATO_EMITIDO, 'Contrato emitido'),
        (ACAO_CONTRATO_ENVIADO, 'Contrato enviado'),
        (ACAO_ADITIVO_EMITIDO, 'Aditivo de contrato emitido'),
        (ACAO_ADITIVO_ENVIADO, 'Aditivo de contrato enviado'),
        (ACAO_AJUSTE_LINEAR_APLICADO, 'Ajuste linear de preços aplicado'),
        (ACAO_AJUSTE_LINEAR_DESFEITO, 'Ajuste linear de preços desfeito'),
        (ACAO_PRECO_MATERIA_ATUALIZADO, 'Preço de matéria-prima atualizado'),
        (ACAO_PARAMETROS_NEGOCIO_ALTERADOS, 'Parâmetros de negócio alterados'),
        (ACAO_CONFIG_CONTRATO_ALTERADA, 'Configuração de contrato alterada'),
        (ACAO_CONFIG_ENTREGA_ALTERADA, 'Configuração de entrega alterada'),
        (ACAO_CONFIG_WHATSAPP_ALTERADA, 'Configuração de WhatsApp alterada'),
        (ACAO_CONFIG_ALERTA_EVENTO_ALTERADA, 'Configuração de alertas de evento alterada'),
        (ACAO_REGISTRO_EXCLUIDO, 'Registro excluído'),
        (ACAO_REGISTRO_CRIADO, 'Registro criado'),
        (ACAO_REGISTRO_ATUALIZADO, 'Registro atualizado'),
        (ACAO_STATUS_ALTERADO, 'Status alterado'),
        (ACAO_ITEM_ADICIONADO, 'Item adicionado'),
        (ACAO_ORCAMENTO_CONVERTIDO, 'Orçamento convertido em evento'),
        (ACAO_ENTRADA_ESTOQUE_REGISTRADA, 'Entrada de estoque registrada'),
        (ACAO_AJUSTE_INVENTARIO_REGISTRADO, 'Ajuste de inventário registrado'),
        (ACAO_PRODUCAO_REGISTRADA, 'Produção registrada'),
        (ACAO_CONFIG_ESTOQUE_ALTERADA, 'Configuração de estoque alterada'),
        (ACAO_ENTRADA_NOTA_CONFIRMADA, 'Entrada de nota fiscal confirmada'),
        (ACAO_CONFIG_IA_ALTERADA, 'Configuração de IA alterada'),
        (ACAO_CONFIG_FINANCEIRA_ALTERADA, 'Configuração financeira alterada'),
        (ACAO_BAIXA_REGISTRADA, 'Baixa de conta registrada'),
        (ACAO_CONTA_PAGAR_GERADA_NOTA, 'Conta a pagar gerada a partir de nota fiscal'),
        (ACAO_MOVIMENTO_MANUAL, 'Movimento financeiro manual registrado'),
        (ACAO_CONFIG_BACKUP_ALTERADA, 'Configuração de backup alterada'),
        (ACAO_EMPRESA_ALTERNADA, 'Empresa ativa alternada'),
        (ACAO_COBRANCA_CONFIG_ALTERADA, 'Configuração de cobrança alterada'),
        (ACAO_COBRANCA_ETAPA_CRIADA, 'Etapa da régua de cobrança criada'),
        (ACAO_COBRANCA_ETAPA_ALTERADA, 'Etapa da régua de cobrança alterada'),
        (ACAO_COBRANCA_PAUSADA, 'Régua de cobrança pausada'),
        (ACAO_COBRANCA_RETOMADA, 'Régua de cobrança retomada'),
        (ACAO_COBRANCA_LIGACAO_REGISTRADA, 'Ligação de cobrança registrada'),
        (ACAO_CONFIG_ATENDIMENTO_ALTERADA, 'Configuração de atendimento alterada'),
        (ACAO_MODELO_ATENDIMENTO_ALTERADO, 'Mensagem de atendimento alterada'),
        (ACAO_CONVERSA_DEVOLVIDA_BOT, 'Conversa do chat devolvida para o bot'),
        (ACAO_CONFIG_EXTENSAO_ALTERADA, 'Configuração da extensão alterada'),
        (ACAO_TOKEN_EXTENSAO_CRIADO, 'Token da extensão criado'),
        (ACAO_TOKEN_EXTENSAO_REVOGADO, 'Token da extensão revogado'),
        (ACAO_EVENTO_REMARCADO, 'Evento remarcado'),
        (ACAO_EVENTO_ADIADO, 'Evento adiado'),
        (ACAO_EVENTO_RETOMADO, 'Evento retomado'),
        (ACAO_ADIAMENTO_PRORROGADO, 'Adiamento prorrogado'),
        (ACAO_ADIAMENTO_ENCERRADO, 'Adiamento encerrado'),
        (ACAO_EVENTO_RESCINDIDO, 'Evento rescindido'),
        (ACAO_CONFIG_AVALIACOES_ALTERADA, 'Configuração de avaliações alterada'),
        (ACAO_AVALIACAO_RESPOSTA_APROVADA, 'Resposta de avaliação aprovada'),
        (ACAO_AVALIACAO_RESPOSTA_MANUAL, 'Resposta de avaliação escrita pela equipe'),
        (ACAO_AVALIACAO_DESCARTADA, 'Avaliação marcada para não responder'),
    ]

    usuario = models.ForeignKey(
        Usuario, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='logs_auditoria', verbose_name='Usuário (ator)',
    )
    usuario_nome_snapshot = models.CharField('Nome do usuário (snapshot)', max_length=150, blank=True)
    acao      = models.CharField('Ação', max_length=40, choices=ACAO_CHOICES)
    detalhes  = models.JSONField('Detalhes', default=dict, blank=True)
    ip        = models.GenericIPAddressField('IP', null=True, blank=True)
    criado_em = models.DateTimeField('Criado em', auto_now_add=True)

    class Meta:
        db_table = 'auditoria_logs'
        verbose_name = 'Log de Auditoria'
        verbose_name_plural = 'Logs de Auditoria'
        ordering = ['-criado_em']
        indexes = [
            models.Index(fields=['acao']),
            models.Index(fields=['-criado_em']),
            models.Index(fields=['usuario']),
        ]

    def __str__(self):
        return f'{self.get_acao_display()} — {self.usuario_nome_snapshot} ({self.criado_em:%d/%m/%Y %H:%M})'


class PresencaEdicao(models.Model):
    """
    Heartbeat de "quem está vendo/editando este registro agora" — via polling
    REST (não WebSocket, ver CLAUDE.md). unique_together garante no máximo 1
    linha por usuário×objeto, então a tabela cresce por combinação única já
    visitada, não por visita — não precisa de limpeza periódica por ora.
    """
    usuario   = models.ForeignKey(Usuario, on_delete=models.CASCADE, related_name='presencas')
    model     = models.CharField(max_length=50)
    objeto_id = models.PositiveIntegerField()
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'auditoria_presenca_edicao'
        verbose_name = 'Presença de Edição'
        verbose_name_plural = 'Presenças de Edição'
        unique_together = [('usuario', 'model', 'objeto_id')]
        indexes = [
            models.Index(fields=['model', 'objeto_id']),
        ]

    def __str__(self):
        return f'{self.usuario.name} em {self.model}#{self.objeto_id} ({self.atualizado_em:%H:%M:%S})'
