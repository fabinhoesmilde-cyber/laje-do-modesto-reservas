from rest_framework import serializers
from .models import (
    StatusReserva,
    Reserva,
    ReservaAdicional
)


class StatusReservaSerializer(serializers.ModelSerializer):
    class Meta:
        model = StatusReserva
        fields = "__all__"


class ReservaAdicionalSerializer(serializers.ModelSerializer):

    nome = serializers.CharField(
        source="adicional.nome",
        read_only=True
    )

    class Meta:
        model = ReservaAdicional

        fields = (
            "nome",
            "quantidade",
            "valor_unitario_momento",
            "valor_total",
        )


class ReservaSerializer(serializers.ModelSerializer):

    cliente_nome = serializers.CharField(
        source="cliente.nome",
        read_only=True
    )

    telefone = serializers.CharField(
        source="cliente.telefone",
        read_only=True
    )

    email = serializers.EmailField(
        source="cliente.email",
        read_only=True
    )

    cpf = serializers.CharField(
        source="cliente.cpf",
        read_only=True
    )

    status_nome = serializers.CharField(
        source="status.nome",
        read_only=True
    )

    cupom_codigo = serializers.CharField(
        source="cupom.codigo",
        read_only=True
    )

    adicionais = ReservaAdicionalSerializer(
        source="reservaadicional_set",
        many=True,
        read_only=True
    )

    alteracao = serializers.SerializerMethodField()
    pagamentos = serializers.SerializerMethodField()

    def get_alteracao(self, reserva):
        """Pedido de alteração aguardando decisão, ou o último decidido."""
        from .alteracao import dados_do_pedido
        from .models import PedidoAlteracao

        pedidos = reserva.pedidos_alteracao.all()
        pedido = (
            pedidos.filter(situacao=PedidoAlteracao.PENDENTE).first()
            or pedidos.filter(
                situacao__in=(
                    PedidoAlteracao.APROVADO, PedidoAlteracao.REJEITADO
                )
            ).order_by("-decidido_em").first()
        )

        return dados_do_pedido(pedido) if pedido else None

    def get_pagamentos(self, reserva):
        return [
            {
                "id": p.id,
                "forma": p.forma_pagamento,
                "status": p.status_pagamento,
                "valor_pago": str(p.valor_pago),
                "valor_reembolsado": str(p.valor_reembolsado),
                "data": p.data_pagamento,
                "codigo_transacao": p.codigo_transacao,
            }
            for p in reserva.pagamento_set.order_by("data_pagamento")
        ]

    class Meta:
        model = Reserva
        fields = "__all__"
        read_only_fields = (
            "taxa_cancelamento",
            "valor_reembolso",
            "cancelado_em",
            "expira_em",
            "pagamento_order_id",
            "pagamento_link",
    )