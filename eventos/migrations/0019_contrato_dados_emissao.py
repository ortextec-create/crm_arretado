from decimal import Decimal

from django.db import migrations, models


def preencher_contratos_existentes(apps, schema_editor):
    """Contratos já emitidos ficam com o modelo 2026 e os dados da empresa de hoje
    (CNPJ antigo), que é como foram assinados."""
    Contrato = apps.get_model('eventos', 'Contrato')
    Config = apps.get_model('eventos', 'ConfiguracaoContrato')
    if not Contrato.objects.exists():
        return
    cfg = Config.objects.filter(pk=1).first() or Config()
    dados = {}
    for f in Config._meta.concrete_fields:
        if f.name in ('id', 'atualizado_em'):
            continue
        valor = getattr(cfg, f.attname)
        # casas decimais fixas: o mesmo formato lido do banco
        dados[f.name] = str(Decimal(valor).quantize(Decimal('0.01'))) if isinstance(f, models.DecimalField) else valor
    Contrato.objects.filter(dados_emissao={}).update(dados_emissao=dados)


class Migration(migrations.Migration):

    dependencies = [('eventos', '0018_adiamentoevento_aditivocontrato_data_evento_anterior_and_more')]

    operations = [
        migrations.AddField(
            model_name='contrato', name='modelo_versao',
            field=models.CharField(default='2026', editable=False, max_length=20),
        ),
        migrations.AddField(
            model_name='contrato', name='dados_emissao',
            field=models.JSONField(blank=True, default=dict, editable=False),
        ),
        migrations.RunPython(preencher_contratos_existentes, migrations.RunPython.noop),
    ]
