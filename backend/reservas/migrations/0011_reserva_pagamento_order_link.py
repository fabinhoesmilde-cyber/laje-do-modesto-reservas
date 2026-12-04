from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("reservas", "0010_reserva_expira_em_status_pagamento"),
    ]

    operations = [
        migrations.AddField(
            model_name="reserva",
            name="pagamento_order_id",
            field=models.CharField(
                blank=True, max_length=64, null=True, unique=True
            ),
        ),
        migrations.AddField(
            model_name="reserva",
            name="pagamento_link",
            field=models.URLField(blank=True, default="", max_length=500),
        ),
    ]
