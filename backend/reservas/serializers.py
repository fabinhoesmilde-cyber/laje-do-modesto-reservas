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
        """
        Pedido de alteração aguardando decisão; senão, o que ainda espera o
        cliente pagar a diferença; senão, o último decidido.
        """
        from .alteracao import dados_do_pedido
        from .models import PedidoAlteracao

        # .all() usa o que a lista já carregou (prefetch): sem consulta
        # por reserva. Vem do mais novo ao mais antigo.
        pedidos = list(reserva.pedidos_alteracao.all())

        pedido = next(
            (p for p in pedidos if p.situacao == PedidoAlteracao.PENDENTE),
            None,
        )

        if pedido is None:
            pedido = next(
                (
                    p for p in pedidos
                    if p.situacao == PedidoAlteracao.AGUARDANDO_PAGAMENTO
                    and not p.pagamento_vencido()
                ),
                None,
            )

        if pedido is None:
            decididos = [
                p for p in pedidos
                if p.situacao in (
                    PedidoAlteracao.APROVADO, PedidoAlteracao.REJEITADO
                )
            ]
            pedido = max(
                decididos,
                key=lambda p: (
                    p.decidido_em is not None,
                    p.decidido_em.timestamp() if p.decidido_em else 0,
                ),
                default=None,
            )

        if pedido is None:
            return None

        dados = dados_do_pedido(pedido, self._pagamentos(reserva))
        # O link de pagamento é só do cliente.
        dados.pop("pagamento", None)
        return dados

    @staticmethod
    def _pagamentos(reserva):
        return sorted(
            reserva.pagamento_set.all(),
            key=lambda p: (p.data_pagamento is None, p.data_pagamento or 0),
        )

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
            for p in self._pagamentos(reserva)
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