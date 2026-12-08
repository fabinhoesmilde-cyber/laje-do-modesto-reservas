"""Aceite dos documentos no fluxo real: criar reserva, alterar e Minha conta."""
from datetime import time, timedelta
from decimal import Decimal

from django.test import RequestFactory, TestCase
from django.utils import timezone
from rest_framework.throttling import BaseThrottle

from clientes.models import Cliente
from configuracao_laje.models import ConfiguracaoReserva
from reservas.apoio_testes import criar_login_do_cliente, postar_reserva
from reservas.models import Reserva, StatusReserva

from .models import Aceite, Documento


def publicar(tipo, exige=True):
    return Documento.objects.create(
        tipo=tipo, versao=Documento.proxima_versao(tipo), titulo=tipo,
        conteudo="Texto", exige_novo_aceite=exige,
    ).publicar()


TRES = (Documento.LOCACAO, Documento.REGULAMENTO, Documento.PRIVACIDADE)


class Base(TestCase):
    def setUp(self):
        for nome in ("CONFIRMADA", "CANCELADA", "ALTERACAO_SOLICITADA",
                     "CANCELAMENTO_SOLICITADO", "AGUARDANDO_PAGAMENTO", "EXPIRADA"):
            StatusReserva.objects.get_or_create(nome=nome)
        ConfiguracaoReserva.objects.update_or_create(
            pk=1, defaults={"valor_base": Decimal("700.00"), "valor_hora_extra": Decimal("100.00")},
        )
        self.cliente = Cliente.objects.create(
            nome="Maria Teste", cpf="529.982.247-25", telefone="21999999999", email="maria@teste.com",
        )
        self.cabecalho = criar_login_do_cliente(self.cliente)
        self.data = timezone.localdate() + timedelta(days=40)

    def reservar(self, aceites=None):
        corpo = {"data": self.data.isoformat(), "hora_inicio": "18:00", "horas_extras": 0,
                 "adicionais": [], "convidados": 50}
        if aceites is not None:
            corpo["aceites"] = aceites
        return postar_reserva(self.client, corpo, REMOTE_ADDR="200.1.2.3",
                              HTTP_USER_AGENT="Teste/1.0", **self.cabecalho)


class TesteCriarReserva(Base):
    def test_sem_documento_publicado_reserva_como_antes(self):
        self.assertEqual(self.reservar().status_code, 201)
        self.assertEqual(Aceite.objects.count(), 0)

    def test_sem_aceite_nao_reserva(self):
        for tipo in TRES:
            publicar(tipo)
        resposta = self.reservar()
        self.assertEqual(resposta.status_code, 400)
        self.assertCountEqual(resposta.json()["aceites_faltando"], list(TRES))
        self.assertEqual(Reserva.objects.count(), 0)

    def test_aceite_parcial_nao_reserva(self):
        for tipo in TRES:
            publicar(tipo)
        resposta = self.reservar({Documento.LOCACAO: 1})
        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(Reserva.objects.count(), 0)

    def test_com_aceites_grava_a_prova(self):
        for tipo in TRES:
            publicar(tipo)
        resposta = self.reservar({t: 1 for t in TRES})
        self.assertEqual(resposta.status_code, 201, resposta.content)

        reserva = Reserva.objects.get()
        aceites = Aceite.objects.filter(reserva=reserva)
        self.assertEqual(aceites.count(), 3)
        for aceite in aceites:
            self.assertEqual(aceite.cliente, self.cliente)
            self.assertEqual(aceite.origem, Aceite.RESERVA_ONLINE)
            self.assertEqual(aceite.ip, "200.1.2.3")
            self.assertEqual(aceite.navegador, "Teste/1.0")
            self.assertEqual(aceite.registrado_por, self.cliente.user)
            self.assertEqual(aceite.hash_conteudo, aceite.documento.hash_conteudo)
        self.assertEqual(
            aceites.get(documento__tipo=Documento.PRIVACIDADE).natureza, Aceite.CIENCIA
        )

    def test_versao_desatualizada_pede_nova_leitura(self):
        for tipo in TRES:
            publicar(tipo)
        publicar(Documento.REGULAMENTO)  # vigente agora é a 2
        resposta = self.reservar({t: 1 for t in TRES})
        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(resposta.json()["aceites_desatualizados"], [Documento.REGULAMENTO])
        self.assertEqual(Reserva.objects.count(), 0)


class TesteAlteracaoEMinhaConta(Base):
    def setUp(self):
        super().setUp()
        for tipo in TRES:
            publicar(tipo)
        self.assertEqual(self.reservar({t: 1 for t in TRES}).status_code, 201)
        self.reserva = Reserva.objects.get()

    def alterar(self, aceites=None):
        corpo = {"horas_extras": 1}
        if aceites is not None:
            corpo["aceites"] = aceites
        return self.client.post(
            f"/api/cliente/minhas-reservas/{self.reserva.codigo_reserva}/alterar/",
            corpo, content_type="application/json", **self.cabecalho,
        )

    def detalhe(self):
        return self.client.get(
            f"/api/cliente/minhas-reservas/{self.reserva.codigo_reserva}/", **self.cabecalho
        ).json()

    def test_minha_conta_mostra_os_aceites(self):
        dados = self.detalhe()
        self.assertEqual(len(dados["aceites"]), 3)
        self.assertEqual(dados["novo_aceite"], [])

    def test_sem_mudanca_relevante_altera_sem_novo_aceite(self):
        publicar(Documento.PRIVACIDADE, exige=False)
        resposta = self.alterar()
        self.assertEqual(resposta.status_code, 200, resposta.content)

    def test_mudanca_relevante_exige_novo_aceite(self):
        publicar(Documento.LOCACAO, exige=True)
        self.assertEqual([d["tipo"] for d in self.detalhe()["novo_aceite"]], [Documento.LOCACAO])

        resposta = self.alterar()
        self.assertEqual(resposta.status_code, 409)
        self.assertEqual(resposta.json()["novo_aceite"][0]["versao"], 2)

        resposta = self.alterar({Documento.LOCACAO: 2})
        self.assertEqual(resposta.status_code, 200, resposta.content)
        novo = Aceite.objects.get(origem=Aceite.ALTERACAO)
        self.assertEqual(novo.documento.versao, 2)
        self.assertEqual(novo.reserva, self.reserva)
        self.assertEqual(self.detalhe()["novo_aceite"], [])


class TesteIpDoLimiteDeTentativas(TestCase):
    def test_cabecalho_forjado_nao_muda_o_ip(self):
        """Sem proxy, o X-Forwarded-For do visitante é ignorado."""
        pedido = RequestFactory().get("/", REMOTE_ADDR="200.5.5.5", HTTP_X_FORWARDED_FOR="1.1.1.1")
        self.assertEqual(BaseThrottle().get_ident(pedido), "200.5.5.5")
