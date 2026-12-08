"""Documentos com versão e aceites imutáveis."""
from datetime import date, time, timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db.models import ProtectedError
from django.test import RequestFactory, TestCase, override_settings

from clientes.models import Cliente
from config.autenticacao import novo_token
from historico.models import Registro
from reservas.models import Reserva, StatusReserva

from .aceites import (
    AceiteInvalido,
    conferir_aceites,
    exigidos_na_reserva,
    ip_do_pedido,
    pendentes_de_novo_aceite,
    registrar_aceites,
)
from .models import Aceite, AceiteImutavel, Documento, liberar_exclusao_de_aceites


def publicar(tipo, conteudo="Texto", exige=True):
    doc = Documento.objects.create(
        tipo=tipo, versao=Documento.proxima_versao(tipo), titulo=f"Doc {tipo}",
        conteudo=conteudo, exige_novo_aceite=exige,
    )
    return doc.publicar()


def publicar_os_tres():
    return {
        t: publicar(t)
        for t in (Documento.LOCACAO, Documento.REGULAMENTO, Documento.PRIVACIDADE)
    }


class Base(TestCase):
    def setUp(self):
        self.cliente = Cliente.objects.create(
            nome="Maria", cpf="12345678901", telefone="21999999999", email="maria@teste.com"
        )
        status, _ = StatusReserva.objects.get_or_create(nome="CONFIRMADA")
        self.reserva = Reserva.objects.create(
            cliente=self.cliente, status=status,
            data_reserva=date.today() + timedelta(days=20),
            hora_inicio=time(14, 0), hora_fim=time(22, 0),
            valor_base=Decimal("700"), valor_total=Decimal("700"),
            codigo_reserva="LDM-DOC001",
        )


class TesteDocumento(Base):
    def test_rascunho_pode_ser_editado(self):
        doc = Documento.objects.create(tipo=Documento.LOCACAO, versao=1, titulo="T", conteudo="a")
        doc.conteudo = "b"
        doc.save()
        doc.refresh_from_db()
        self.assertEqual(doc.conteudo, "b")

    def test_publicar_grava_hash_e_data(self):
        doc = publicar(Documento.LOCACAO, "Cláusula 1")
        self.assertTrue(doc.publicado)
        self.assertEqual(len(doc.hash_conteudo), 64)
        self.assertEqual(doc.hash_conteudo, doc.calcular_hash())
        self.assertIsNotNone(doc.publicado_em)

    def test_publicado_nao_muda_nem_some(self):
        doc = publicar(Documento.LOCACAO)
        doc.conteudo = "outro"
        with self.assertRaises(ValidationError):
            doc.save()
        with self.assertRaises(ValidationError):
            Documento.objects.filter(pk=doc.pk).update(conteudo="outro")
        with self.assertRaises(ValidationError):
            doc.delete()
        with self.assertRaises(ValidationError):
            Documento.objects.filter(pk=doc.pk).delete()
        self.assertEqual(Documento.objects.get(pk=doc.pk).conteudo, "Texto")

    def test_vigente_e_a_publicada_mais_nova(self):
        publicar(Documento.LOCACAO)
        v2 = publicar(Documento.LOCACAO)
        Documento.objects.create(tipo=Documento.LOCACAO, versao=3, titulo="T", conteudo="rascunho")
        self.assertEqual(Documento.vigente(Documento.LOCACAO), v2)

    def test_publicar_duas_vezes(self):
        doc = publicar(Documento.LOCACAO)
        with self.assertRaises(ValidationError):
            doc.publicar()

    def test_nao_publica_vazio(self):
        doc = Documento.objects.create(tipo=Documento.LOCACAO, versao=1, titulo="T", conteudo="  ")
        with self.assertRaises(ValidationError):
            doc.publicar()


class TesteAceite(Base):
    def test_aceite_copia_o_hash_e_nao_muda(self):
        doc = publicar(Documento.LOCACAO)
        aceite = Aceite.objects.create(
            documento=doc, cliente=self.cliente, reserva=self.reserva,
            natureza=Aceite.ACEITE, origem=Aceite.RESERVA_ONLINE,
        )
        self.assertEqual(aceite.hash_conteudo, doc.hash_conteudo)

        aceite.ip = "1.2.3.4"
        with self.assertRaises(AceiteImutavel):
            aceite.save()
        with self.assertRaises(AceiteImutavel):
            Aceite.objects.filter(pk=aceite.pk).update(ip="1.2.3.4")
        with self.assertRaises(AceiteImutavel):
            aceite.delete()
        with self.assertRaises(AceiteImutavel):
            Aceite.objects.all().delete()
        self.assertEqual(Aceite.objects.count(), 1)

    def test_aceite_protege_reserva_cliente_e_documento(self):
        doc = publicar(Documento.LOCACAO)
        Aceite.objects.create(
            documento=doc, cliente=self.cliente, reserva=self.reserva,
            natureza=Aceite.ACEITE, origem=Aceite.RESERVA_ONLINE,
        )
        with self.assertRaises(ProtectedError):
            self.reserva.delete()

    def test_rascunho_nao_pode_ser_aceito(self):
        doc = Documento.objects.create(tipo=Documento.LOCACAO, versao=1, titulo="T", conteudo="a")
        with self.assertRaises(ValidationError):
            Aceite.objects.create(
                documento=doc, cliente=self.cliente,
                natureza=Aceite.ACEITE, origem=Aceite.RESERVA_ONLINE,
            )

    def test_exclusao_liberada_so_no_bloco(self):
        doc = publicar(Documento.LOCACAO)
        Aceite.objects.create(
            documento=doc, cliente=self.cliente,
            natureza=Aceite.ACEITE, origem=Aceite.RESERVA_ONLINE,
        )
        with liberar_exclusao_de_aceites():
            Aceite.objects.all().delete()
        self.assertEqual(Aceite.objects.count(), 0)


class TesteRegrasDoAceite(Base):
    def test_sem_documento_publicado_nada_e_exigido(self):
        self.assertEqual(conferir_aceites({}), [])

    def test_exige_os_tres_com_natureza_certa(self):
        docs = publicar_os_tres()
        naturezas = {d.tipo: n for d, n in exigidos_na_reserva()}
        self.assertEqual(naturezas[Documento.LOCACAO], Aceite.ACEITE)
        self.assertEqual(naturezas[Documento.REGULAMENTO], Aceite.ACEITE)
        self.assertEqual(naturezas[Documento.PRIVACIDADE], Aceite.CIENCIA)
        itens = conferir_aceites({t: d.versao for t, d in docs.items()})
        self.assertEqual(len(itens), 3)

    def test_cookies_nao_e_exigido_na_reserva(self):
        publicar(Documento.COOKIES)
        self.assertEqual(conferir_aceites({}), [])

    def test_faltando(self):
        docs = publicar_os_tres()
        with self.assertRaises(AceiteInvalido) as erro:
            conferir_aceites({Documento.LOCACAO: docs[Documento.LOCACAO].versao})
        self.assertCountEqual(erro.exception.faltando, [Documento.REGULAMENTO, Documento.PRIVACIDADE])

    def test_versao_antiga_e_recusada(self):
        publicar_os_tres()
        publicar(Documento.LOCACAO)  # agora a vigente é a 2
        with self.assertRaises(AceiteInvalido) as erro:
            conferir_aceites({Documento.LOCACAO: 1, Documento.REGULAMENTO: 1, Documento.PRIVACIDADE: 1})
        self.assertEqual(erro.exception.desatualizados, [Documento.LOCACAO])

    def test_formato_invalido(self):
        publicar_os_tres()
        for enviado in (["locacao"], "x", {Documento.LOCACAO: "abc"}):
            with self.assertRaises(AceiteInvalido):
                conferir_aceites(enviado)

    def test_registrar_grava_ip_navegador_e_reserva(self):
        docs = publicar_os_tres()
        pedido = RequestFactory().post("/", REMOTE_ADDR="200.10.20.30", HTTP_USER_AGENT="Navegador X")
        itens = conferir_aceites({t: d.versao for t, d in docs.items()})
        registrar_aceites(itens, cliente=self.cliente, reserva=self.reserva, request=pedido)
        self.assertEqual(Aceite.objects.filter(reserva=self.reserva).count(), 3)
        aceite = Aceite.objects.get(documento=docs[Documento.PRIVACIDADE])
        self.assertEqual(aceite.natureza, Aceite.CIENCIA)
        self.assertEqual(aceite.ip, "200.10.20.30")
        self.assertEqual(aceite.navegador, "Navegador X")

    @override_settings(ATRAS_DE_PROXY=True)
    def test_ip_atras_do_proxy_usa_o_ultimo_encaminhado(self):
        pedido = RequestFactory().get(
            "/", REMOTE_ADDR="127.0.0.1", HTTP_X_FORWARDED_FOR="9.9.9.9, 200.1.1.1"
        )
        self.assertEqual(ip_do_pedido(pedido), "200.1.1.1")

    def test_ip_sem_proxy_ignora_o_cabecalho(self):
        pedido = RequestFactory().get("/", REMOTE_ADDR="200.2.2.2", HTTP_X_FORWARDED_FOR="9.9.9.9")
        self.assertEqual(ip_do_pedido(pedido), "200.2.2.2")

    def _aceitar_tudo(self):
        itens = conferir_aceites({d.tipo: d.versao for d, _ in exigidos_na_reserva()})
        registrar_aceites(itens, cliente=self.cliente, reserva=self.reserva)

    def test_novo_aceite_so_quando_a_mudanca_e_relevante(self):
        publicar_os_tres()
        self._aceitar_tudo()
        self.assertEqual(pendentes_de_novo_aceite(self.cliente), [])

        publicar(Documento.PRIVACIDADE, exige=False)
        self.assertEqual(pendentes_de_novo_aceite(self.cliente), [])

        nova = publicar(Documento.LOCACAO, exige=True)
        pendentes = pendentes_de_novo_aceite(self.cliente)
        self.assertEqual([d for d, _ in pendentes], [nova])


class TesteApi(Base):
    def setUp(self):
        super().setUp()
        self.admin = User.objects.create_user("admin", password="x", is_staff=True)
        self.token = novo_token(self.admin).key
        self.cab = {"HTTP_AUTHORIZATION": f"Token {self.token}"}

    # público

    def test_publico_ve_so_publicados(self):
        publicar(Documento.LOCACAO, "Versão 1")
        Documento.objects.create(tipo=Documento.LOCACAO, versao=2, titulo="T", conteudo="rascunho secreto")

        lista = self.client.get("/api/documentos/").json()
        self.assertEqual([d["tipo"] for d in lista], [Documento.LOCACAO])
        self.assertNotIn("conteudo", lista[0])

        doc = self.client.get("/api/documentos/locacao/").json()
        self.assertEqual(doc["versao"], 1)
        self.assertEqual(doc["conteudo"], "Versão 1")
        self.assertEqual(doc["natureza_na_reserva"], Aceite.ACEITE)

        self.assertEqual(self.client.get("/api/documentos/locacao/versoes/2/").status_code, 404)
        self.assertEqual(len(self.client.get("/api/documentos/locacao/versoes/").json()), 1)

    def test_versao_antiga_continua_disponivel(self):
        publicar(Documento.LOCACAO, "Antiga")
        publicar(Documento.LOCACAO, "Nova")
        self.assertEqual(self.client.get("/api/documentos/locacao/versoes/1/").json()["conteudo"], "Antiga")
        self.assertEqual(self.client.get("/api/documentos/locacao/").json()["conteudo"], "Nova")

    def test_tipo_inexistente_ou_nao_publicado(self):
        self.assertEqual(self.client.get("/api/documentos/qualquer/").status_code, 404)
        self.assertEqual(self.client.get("/api/documentos/cookies/").status_code, 404)

    def test_publico_nao_escreve(self):
        self.assertIn(self.client.post("/api/documentos/", {}).status_code, (403, 405))
        resposta = self.client.post("/api/painel/documentos/", {"tipo": "locacao"})
        self.assertIn(resposta.status_code, (401, 403))

    # administrador

    def criar(self, **dados):
        return self.client.post("/api/painel/documentos/", dados, content_type="application/json", **self.cab)

    def test_admin_cria_edita_e_publica(self):
        resposta = self.criar(tipo="locacao", titulo="Termos", conteudo="Cláusula 1")
        self.assertEqual(resposta.status_code, 201)
        doc_id = resposta.json()["id"]
        self.assertEqual(resposta.json()["versao"], 1)
        self.assertEqual(resposta.json()["situacao"], "RASCUNHO")

        resposta = self.client.patch(
            f"/api/painel/documentos/{doc_id}/", {"conteudo": "Cláusula 1 revisada"},
            content_type="application/json", **self.cab,
        )
        self.assertEqual(resposta.status_code, 200)

        resposta = self.client.post(f"/api/painel/documentos/{doc_id}/publicar/", **self.cab)
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.json()["situacao"], "PUBLICADO")
        self.assertEqual(resposta.json()["publicado_por_nome"], "admin")
        self.assertTrue(Registro.objects.filter(descricao__contains="publicado").exists())

    def test_novo_rascunho_copia_a_vigente(self):
        publicar(Documento.LOCACAO, "Texto vigente")
        resposta = self.criar(tipo="locacao")
        self.assertEqual(resposta.json()["versao"], 2)
        self.assertEqual(resposta.json()["conteudo"], "Texto vigente")

    def test_um_rascunho_por_tipo(self):
        self.criar(tipo="locacao", conteudo="a")
        self.assertEqual(self.criar(tipo="locacao", conteudo="b").status_code, 409)

    def test_publicado_nao_e_editado_nem_excluido_pela_api(self):
        doc = publicar(Documento.LOCACAO)
        url = f"/api/painel/documentos/{doc.pk}/"
        self.assertEqual(self.client.patch(url, {"conteudo": "x"}, content_type="application/json", **self.cab).status_code, 409)
        self.assertEqual(self.client.delete(url, **self.cab).status_code, 409)
        self.assertEqual(self.client.post(url + "publicar/", **self.cab).status_code, 409)

    def test_tipo_nao_muda_no_rascunho(self):
        doc_id = self.criar(tipo="locacao", conteudo="a").json()["id"]
        resposta = self.client.patch(
            f"/api/painel/documentos/{doc_id}/", {"tipo": "cookies"},
            content_type="application/json", **self.cab,
        )
        self.assertEqual(resposta.status_code, 400)

    def test_exclui_rascunho(self):
        doc_id = self.criar(tipo="locacao", conteudo="a").json()["id"]
        self.assertEqual(self.client.delete(f"/api/painel/documentos/{doc_id}/", **self.cab).status_code, 204)

    def test_lista_aceites_com_filtros(self):
        docs = publicar_os_tres()
        registrar_aceites(
            conferir_aceites({t: d.versao for t, d in docs.items()}),
            cliente=self.cliente, reserva=self.reserva,
        )
        dados = self.client.get("/api/painel/aceites/?reserva=ldm-doc001", **self.cab).json()
        self.assertEqual(dados["total"], 3)
        self.assertEqual(dados["aceites"][0]["codigo_reserva"], "LDM-DOC001")

        dados = self.client.get(f"/api/painel/aceites/?cliente={self.cliente.pk}&tipo=privacidade", **self.cab).json()
        self.assertEqual(dados["total"], 1)
        self.assertEqual(dados["aceites"][0]["natureza"], "CIENCIA")

        dados = self.client.get(f"/api/painel/aceites/?documento={docs['locacao'].pk}", **self.cab).json()
        self.assertEqual(dados["total"], 1)
        self.assertEqual(dados["aceites"][0]["documento_tipo"], "locacao")

    def test_aceites_so_para_admin(self):
        self.assertIn(self.client.get("/api/painel/aceites/").status_code, (401, 403))


class TesteRascunhosSugeridos(Base):
    """Textos sugeridos (documentos/rascunhos) e a trava "[A CONFIRMAR"."""

    def comando(self):
        from io import StringIO

        from django.core.management import call_command

        saida = StringIO()
        call_command("criar_rascunhos_documentos", stdout=saida)
        return saida.getvalue()

    def test_nao_publica_com_ponto_a_confirmar(self):
        doc = Documento.objects.create(
            tipo=Documento.LOCACAO, versao=1, titulo="T",
            conteudo="Locador: [A CONFIRMAR: nome].\nOutro [a confirmar: prazo].",
        )
        self.assertEqual(doc.pontos_a_confirmar(), 2)
        with self.assertRaises(ValidationError):
            doc.publicar()
        doc.refresh_from_db()
        self.assertFalse(doc.publicado)

        doc.conteudo = "Locador: Fulano."
        doc.save()
        self.assertTrue(doc.publicar().publicado)

    def test_marca_no_titulo_tambem_trava(self):
        doc = Documento.objects.create(
            tipo=Documento.LOCACAO, versao=1, titulo="[A CONFIRMAR] Termos", conteudo="Texto",
        )
        with self.assertRaises(ValidationError):
            doc.publicar()

    def test_api_recusa_publicar_com_marca(self):
        admin = User.objects.create_user("admin", password="x", is_staff=True)
        cab = {"HTTP_AUTHORIZATION": f"Token {novo_token(admin).key}"}
        doc = Documento.objects.create(
            tipo=Documento.LOCACAO, versao=1, titulo="T", conteudo="[A CONFIRMAR: nome]",
        )
        resposta = self.client.post(f"/api/painel/documentos/{doc.pk}/publicar/", **cab)
        self.assertEqual(resposta.status_code, 409)
        self.assertIn("A CONFIRMAR", resposta.json()["erro"])
        self.assertEqual(Documento.objects.get(pk=doc.pk).situacao, Documento.RASCUNHO)

    def test_comando_cria_os_quatro_rascunhos(self):
        self.comando()
        docs = Documento.objects.order_by("tipo")
        self.assertEqual(
            sorted(d.tipo for d in docs), sorted(t for t, _ in Documento.TIPOS)
        )
        for doc in docs:
            self.assertEqual(doc.situacao, Documento.RASCUNHO)
            self.assertEqual(doc.versao, 1)
            self.assertTrue(doc.titulo)
            self.assertFalse(doc.conteudo.startswith("# "))
            # Todo rascunho sugerido traz o aviso e não pode ser publicado assim.
            self.assertGreater(doc.pontos_a_confirmar(), 0)
            with self.assertRaises(ValidationError):
                doc.publicar()
        self.assertEqual(Aceite.objects.count(), 0)

    def test_comando_nao_mexe_no_que_existe(self):
        vigente = publicar(Documento.PRIVACIDADE, "Texto do dono")
        rascunho = Documento.objects.create(
            tipo=Documento.LOCACAO, versao=1, titulo="Meu", conteudo="meu rascunho",
        )
        saida = self.comando()

        self.assertIn("já existe versão", saida)
        self.assertEqual(Documento.objects.filter(tipo=Documento.PRIVACIDADE).count(), 1)
        self.assertEqual(Documento.objects.get(pk=vigente.pk).conteudo, "Texto do dono")
        self.assertEqual(Documento.objects.filter(tipo=Documento.LOCACAO).count(), 1)
        self.assertEqual(Documento.objects.get(pk=rascunho.pk).conteudo, "meu rascunho")
        self.assertTrue(Documento.objects.filter(tipo=Documento.COOKIES).exists())

        # Rodar de novo não duplica.
        total = Documento.objects.count()
        self.comando()
        self.assertEqual(Documento.objects.count(), total)
