"""
Banco novo: as migrations criam todas as situações de reserva.

Os outros testes criam CONFIRMADA/CANCELADA no setUp e por isso não
pegavam o banco de produção recém-criado, onde elas faltavam.
"""
from importlib import import_module

from django.test import TestCase

from reservas.models import StatusReserva

migracao = import_module("reservas.migrations.0016_cria_todos_os_status")


class TesteStatusIniciais(TestCase):
    def test_migrations_criam_todos_os_status(self):
        existentes = set(StatusReserva.objects.values_list("nome", flat=True))
        self.assertLessEqual(set(migracao.TODOS_OS_STATUS), existentes)

    def test_lista_cobre_os_status_usados_no_pagamento(self):
        for nome in ("CONFIRMADA", "CANCELADA", "AGUARDANDO_PAGAMENTO", "EXPIRADA"):
            self.assertIn(nome, migracao.TODOS_OS_STATUS)
