"""
Gera as notificações do painel.

- Nova reserva: no mesmo momento do e-mail para a equipe
  (reservas.emails.agendar_aviso_admins_nova_reserva).
- Os outros tipos saem do histórico: `historico.registro.registrar` chama
  `notificar_pelo_registro` para cada registro gravado.

Quem fez a ação não é avisado dela. As notificações são gravadas na mesma
transação da ação (se ela for desfeita, somem junto) e o aviso no celular
(Web Push) só sai depois que a transação termina.
"""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from historico.models import Registro

from .models import Notificacao

# Lidas há mais de 12 meses são apagadas (tarefas_periodicas).
GUARDAR_LIDAS_DIAS = 365

# Registro do histórico -> (tipo, título na central)
POR_ACAO = {
    Registro.RESERVA_CANCELADA: (Notificacao.CANCELAMENTO, "Reserva cancelada"),
    Registro.CANCELAMENTO_PEDIDO: (Notificacao.CANCELAMENTO, "Pedido de cancelamento"),
    Registro.ALTERACAO_PEDIDA: (Notificacao.ALTERACAO_PEDIDA, "Pedido de alteração"),
    Registro.ALTERACAO_PAGA: (Notificacao.ALTERACAO_PEDIDA, "Diferença da alteração paga"),
    Registro.ALTERACAO_APROVADA: (Notificacao.RESERVA_ALTERADA, "Alteração aprovada"),
    Registro.RESERVA_EDITADA: (Notificacao.RESERVA_ALTERADA, "Reserva editada"),
    Registro.PAGAMENTO_DEVOLVIDO: (Notificacao.PAGAMENTO, "Pagamento devolvido"),
    Registro.ALTERACAO_DEVOLVIDA: (Notificacao.PAGAMENTO, "Diferença da alteração devolvida"),
    Registro.RESERVA_EXPIRADA: (Notificacao.PAGAMENTO, "Prazo de pagamento vencido"),
}


def destinatarios(exceto_id=None):
    usuarios = get_user_model().objects.filter(
        Q(is_staff=True) | Q(is_superuser=True), is_active=True
    )
    if exceto_id is not None:
        usuarios = usuarios.exclude(pk=exceto_id)
    return list(usuarios)


def notificar(tipo, titulo, texto="", *, reserva=None, exceto=None):
    """Grava uma notificação para cada administrador (menos `exceto`)."""
    exceto_id = getattr(exceto, "pk", exceto)
    usuarios = destinatarios(exceto_id)
    if not usuarios:
        return []

    agora = timezone.now()
    codigo = (reserva.codigo_reserva or "") if reserva is not None else ""
    criadas = Notificacao.objects.bulk_create([
        Notificacao(
            usuario=usuario,
            tipo=tipo,
            titulo=titulo[:120],
            texto=(texto or "")[:400],
            reserva=reserva,
            codigo_reserva=codigo,
            criada_em=agora,
        )
        for usuario in usuarios
    ])

    from .push import agendar_push

    ids = [u.pk for u in usuarios]
    transaction.on_commit(lambda: agendar_push(ids, tipo, codigo))
    return criadas


def notificar_pelo_registro(registro):
    tipo_e_titulo = POR_ACAO.get(registro.acao)
    if tipo_e_titulo is None:
        return []

    tipo, titulo = tipo_e_titulo
    exceto = registro.usuario_id if registro.origem == Registro.ADMIN else None
    return notificar(
        tipo, titulo, registro.descricao, reserva=registro.reserva, exceto=exceto
    )


def notificar_nova_reserva(reserva, exceto=None):
    cliente = getattr(reserva, "cliente", None)
    texto = f"Reserva para {reserva.data_reserva.strftime('%d/%m/%Y')}"
    if getattr(reserva, "hora_inicio", None):
        texto += f" às {reserva.hora_inicio.strftime('%H:%M')}"
    if cliente is not None and cliente.nome:
        texto += f". Cliente: {cliente.nome}"
    return notificar(
        Notificacao.NOVA_RESERVA, "Nova reserva confirmada", texto + ".",
        reserva=reserva, exceto=exceto,
    )


def apagar_lidas_antigas():
    limite = timezone.now() - timedelta(days=GUARDAR_LIDAS_DIAS)
    apagadas, _ = Notificacao.objects.filter(lida_em__lt=limite).delete()
    return apagadas
