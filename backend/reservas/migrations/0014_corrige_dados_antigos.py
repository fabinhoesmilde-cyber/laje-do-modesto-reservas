"""
Corrige dados de antes do pagamento online (auditoria, item A6):

- reserva com status PENDENTE e sem nenhum pagamento vira EXPIRADA
  (nunca foi paga; o dia fica livre);
- pagamento gravado em minúsculas ("pago", "pix") fica no padrão do
  sistema ("APROVADO", "PIX").

Cada reserva corrigida ganha uma linha no histórico. Desfazer a migração
não volta os dados (não há como saber o valor antigo sem guardar).
"""
from django.db import migrations

SITUACOES = {"pago": "APROVADO", "aprovado": "APROVADO", "approved": "APROVADO"}


def corrigir(apps, schema_editor):
    StatusReserva = apps.get_model("reservas", "StatusReserva")
    Reserva = apps.get_model("reservas", "Reserva")
    Pagamento = apps.get_model("pagamentos", "Pagamento")
    Registro = apps.get_model("historico", "Registro")

    expirada = StatusReserva.objects.filter(nome="EXPIRADA").first()
    if expirada is not None:
        for reserva in Reserva.objects.filter(status__nome="PENDENTE"):
            if Pagamento.objects.filter(reserva=reserva).exists():
                continue
            reserva.status = expirada
            reserva.save(update_fields=["status"])
            Registro.objects.create(
                origem="SISTEMA",
                acao="DADOS_CORRIGIDOS",
                descricao=(
                    "Status antigo PENDENTE (de antes do pagamento online), "
                    "sem pagamento: reserva marcada como EXPIRADA."
                ),
                reserva=reserva,
                codigo_reserva=reserva.codigo_reserva or "",
            )

    for pagamento in Pagamento.objects.all():
        status_novo = SITUACOES.get(
            (pagamento.status_pagamento or "").strip().lower(),
            pagamento.status_pagamento,
        )
        forma = pagamento.forma_pagamento or ""
        forma_nova = forma.upper() if forma.islower() else forma
        if (status_novo, forma_nova) != (pagamento.status_pagamento, forma):
            pagamento.status_pagamento = status_novo
            pagamento.forma_pagamento = forma_nova
            pagamento.save(update_fields=["status_pagamento", "forma_pagamento"])


class Migration(migrations.Migration):
    dependencies = [
        ("reservas", "0013_devolucao_manual"),
        ("pagamentos", "0002_pagamento_reembolso"),
        ("historico", "0002_devolucao_manual"),
    ]

    operations = [migrations.RunPython(corrigir, migrations.RunPython.noop)]
