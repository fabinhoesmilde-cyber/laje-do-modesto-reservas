from django.db import migrations, models


NOVOS_STATUS = ["AGUARDANDO_PAGAMENTO", "EXPIRADA"]


def criar_status_de_pagamento(apps, schema_editor):
    """
    Cria os dois status usados pelo pagamento online. Usa get_or_create:
    se o status já existir (criado à mão pelo administrador), não duplica.
    """
    StatusReserva = apps.get_model("reservas", "StatusReserva")

    for nome in NOVOS_STATUS:
        StatusReserva.objects.get_or_create(nome=nome)


class Migration(migrations.Migration):

    dependencies = [
        ("reservas", "0009_reserva_quantidade_convidados"),
    ]

    operations = [
        migrations.AddField(
            model_name="reserva",
            name="expira_em",
            field=models.DateTimeField(blank=True, null=True),
        ),
        # Não apaga os status ao desfazer a migration: reservas podem usá-los.
        migrations.RunPython(
            criar_status_de_pagamento,
            migrations.RunPython.noop,
        ),
    ]
