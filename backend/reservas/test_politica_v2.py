"""
Política de cancelamento v2 (RN-206): multa por faixa de dias, materiais
sempre devolvidos, e cada reserva com a regra com que foi vendida.

Exemplos decididos pelo dono, com R$ 700 de festa (R$ 60 de materiais já
incluídos) e taxa de serviço de R$ 20 à parte: total de R$ 720.
"""
from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.test import SimpleTestCase, TestCase
from django.utils import timezone
from rest_framework.authtoken.models import Token

from clientes.models import Cliente
from configuracao_laje.models import ConfiguracaoReserva
from cupons.models import Cupom
from documentos.models import Aceite, Documento
from documentos.models import politica_de_cancelamento_vigente
from historico.models import Registro
from pagamentos.models import Pagamento
from reservas.apoio_testes import contratada_ha, criar_login_do_cliente, postar_reserva
from reservas.comprovante import dados_do_comprovante
from reservas.models import PoliticaImutavel, Reserva, StatusReserva
from reservas.regras import (
    POLITICA_V1,
    POLITICA_V2,
    calcular_cancelamento,
    faixas_para_mostrar,
    materiais_com_desconto,
    percentual_da_multa,
)

D = Decimal


class TesteCalculoV2(SimpleTestCase):
    evento = date(2027, 3, 20)

    def calcular(self, dias, contratado=None, total="720.00", taxa="20.00",
                 materiais="60.00"):
        return calcular_cancelamento(
            self.evento, D(total), hoje=self.evento - timedelta(days=dias),
            contratado_em=contratado or date(2026, 1, 1),
            taxa_servico=D(taxa), politica=POLITICA_V2, materiais=D(materiais),
        )

    def test_exemplos_do_dono(self):
        for dias, percentual, multa, devolve in (
            (30, 20, "128.00", "572.00"),
            (10, 30, "192.00", "508.00"),
            (5, 40, "256.00", "444.00"),
            (2, 50, "320.00", "380.00"),
        ):
            with self.subTest(dias=dias):
                r = self.calcular(dias)
                self.assertEqual(r["percentual"], percentual)
                self.assertEqual(r["multa"], D(multa))
                self.assertEqual(r["taxa_servico_retida"], D("20.00"))
                self.assertEqual(r["materiais"], D("60.00"))
                self.assertEqual(r["reembolso"], D(devolve))
                self.assertEqual(r["taxa"] + r["reembolso"], D("720.00"))
                self.assertFalse(r["dentro_do_prazo"])

    def test_sem_taxa_de_servico(self):
        self.assertEqual(self.calcular(30, total="700", taxa="0")["reembolso"], D("572.00"))
        self.assertEqual(self.calcular(2, total="700", taxa="0")["reembolso"], D("380.00"))

    def test_limites_das_faixas(self):
        for dias, percentual in (
            (365, 20), (16, 20), (15, 20), (14, 30), (7, 30),
            (6, 40), (3, 40), (2, 50), (1, 50), (0, 50),
        ):
            with self.subTest(dias=dias):
                self.assertEqual(percentual_da_multa(dias), percentual)

    def test_reservou_dia_16_para_dia_19_e_cancelou_dia_17(self):
        r = calcular_cancelamento(
            date(2027, 3, 19), D("720"), hoje=date(2027, 3, 17),
            contratado_em=date(2027, 3, 16), taxa_servico=D("20"),
            politica=POLITICA_V2, materiais=D("60"),
        )
        self.assertTrue(r["arrependimento"])
        self.assertTrue(r["dentro_do_prazo"])
        self.assertEqual(r["percentual"], 0)
        self.assertEqual(r["taxa"], D("0"))
        self.assertEqual(r["reembolso"], D("720"))

    def test_arrependimento_vale_ate_o_setimo_dia_mesmo_longe_do_evento(self):
        hoje = self.evento - timedelta(days=60)
        self.assertTrue(self.calcular(60, hoje - timedelta(days=7))["arrependimento"])
        oitavo = self.calcular(60, hoje - timedelta(days=8))
        self.assertFalse(oitavo["arrependimento"])
        self.assertEqual(oitavo["multa"], D("128.00"))

    def test_horas_extras_e_adicionais_entram_na_multa(self):
        # 700 + 60 de hora extra + 100 de adicional + 20 de taxa
        r = self.calcular(30, total="880.00")
        self.assertEqual(r["base_da_multa"], D("800.00"))
        self.assertEqual(r["multa"], D("160.00"))
        self.assertEqual(r["reembolso"], D("700.00"))

    def test_cupom_divide_o_desconto_na_mesma_proporcao(self):
        materiais = materiais_com_desconto(D("60"), D("700"), D("70"))
        self.assertEqual(materiais, D("54.00"))
        r = self.calcular(30, total="650.00", materiais=materiais)
        self.assertEqual(r["base_da_multa"], D("576.00"))
        self.assertEqual(r["multa"], D("115.20"))
        self.assertEqual(r["reembolso"], D("514.80"))

    def test_desconto_total_nao_gera_valor_negativo(self):
        self.assertEqual(materiais_com_desconto(D("60"), D("700"), D("700")), D("0.00"))
        self.assertEqual(materiais_com_desconto(D("60"), D("0"), D("0")), D("0.00"))
        r = self.calcular(2, total="0", taxa="0", materiais="0")
        self.assertEqual((r["taxa"], r["reembolso"]), (D("0.00"), D("0.00")))

    def test_tabela_mostrada_bate_com_o_calculo(self):
        faixas = faixas_para_mostrar()
        self.assertEqual(
            [f["texto"] for f in faixas],
            ["15 dias ou mais antes do evento", "De 14 a 7 dias antes do evento",
             "De 6 a 3 dias antes do evento", "Menos de 3 dias antes do evento"],
        )
        for f in faixas:
            self.assertEqual(percentual_da_multa(f["de_dias"]), f["percentual"])

    def test_v1_nao_mudou(self):
        def v1(dias):
            return calcular_cancelamento(
                self.evento, D("720"), hoje=self.evento - timedelta(days=dias),
                contratado_em=date(2026, 1, 1), taxa_servico=D("20"),
            )
        self.assertEqual(v1(7)["reembolso"], D("720"))
        self.assertTrue(v1(7)["dentro_do_prazo"])
        self.assertEqual(v1(6)["reembolso"], D("560.00"))


def publicar(tipo, politica=POLITICA_V1):
    return Documento.objects.create(
        tipo=tipo, versao=Documento.proxima_versao(tipo), titulo=tipo,
        conteudo="Texto", politica_cancelamento=politica,
    ).publicar()


class BaseV2(TestCase):
    def setUp(self):
        cache.clear()
        self.status = {
            nome: StatusReserva.objects.get_or_create(nome=nome)[0]
            for nome in ("CONFIRMADA", "CANCELADA", "CANCELAMENTO_SOLICITADO",
                         "ALTERACAO_SOLICITADA", "AGUARDANDO_PAGAMENTO", "EXPIRADA")
        }
        ConfiguracaoReserva.objects.update_or_create(pk=1, defaults={
            "valor_base": D("700"), "valor_hora_extra": D("60"),
            "taxa_servico": D("20"), "valor_materiais": D("60"),
        })
        self.cliente = Cliente.objects.create(
            nome="Maria Teste", cpf="529.982.247-25",
            telefone="21999999999", email="maria@teste.com",
        )
        self.login = criar_login_do_cliente(self.cliente)
        admin = get_user_model().objects.create_user(
            "chefe", password="Senha-De-Teste-2026!", is_staff=True
        )
        self.admin = {
            "HTTP_AUTHORIZATION": f"Token {Token.objects.create(user=admin).key}"
        }

    def reservar(self, dias=40, aceites=None, **extra):
        corpo = {
            "data": (timezone.localdate() + timedelta(days=dias)).isoformat(),
            "hora_inicio": "18:00", "horas_extras": 0, "adicionais": [],
            "convidados": 50, "aceites": aceites or {}, **extra,
        }
        return postar_reserva(self.client, corpo, **self.login)

    def vendida_v2(self, dias, ha=30, pago_por_fora=True):
        reserva = Reserva.objects.create(
            cliente=self.cliente, status=self.status["CONFIRMADA"],
            data_reserva=timezone.localdate() + timedelta(days=dias),
            hora_inicio="18:00", hora_fim="02:00", valor_base=D("700"),
            valor_taxa_servico=D("20"), valor_total=D("720"),
            valor_materiais=D("60"), politica_cancelamento=POLITICA_V2,
            politica_aceita_em=timezone.now(),
        )
        if pago_por_fora:
            Pagamento.objects.create(
                reserva=reserva, forma_pagamento="Pix", valor_pago=D("720"),
                status_pagamento="PAGO_POR_FORA", data_pagamento=timezone.now(),
            )
        return contratada_ha(reserva, ha)

    def cancelar(self, reserva, **corpo):
        return self.client.post(
            f"/api/cliente/minhas-reservas/{reserva.codigo_reserva}/cancelar/",
            corpo, content_type="application/json", **self.login,
        )


class TestePoliticaNaVenda(BaseV2):
    def test_sem_regulamento_ou_com_o_antigo_vende_pela_v1(self):
        self.assertEqual(politica_de_cancelamento_vigente(), POLITICA_V1)
        self.assertEqual(self.reservar(40).status_code, 201)
        publicar(Documento.REGULAMENTO)
        self.assertEqual(self.reservar(41, {"regulamento": 1}).status_code, 201)
        for reserva in Reserva.objects.all():
            self.assertEqual(reserva.politica_cancelamento, POLITICA_V1)
            self.assertEqual(reserva.valor_materiais, D("0"))
            self.assertIsNone(reserva.politica_aceita_em)

    def test_publicar_o_regulamento_v2_liga_a_regra_so_nas_novas(self):
        publicar(Documento.REGULAMENTO)
        self.reservar(40, {"regulamento": 1})
        antiga = Reserva.objects.get()
        publicar(Documento.REGULAMENTO, POLITICA_V2)

        resposta = self.reservar(41, {"regulamento": 2}, politica_aceita="v2")

        self.assertEqual(resposta.status_code, 201, resposta.content)
        self.assertEqual(resposta.json()["valores"]["valor_total"], "720.00")
        self.assertEqual(resposta.json()["valores"]["valor_materiais"], "60.00")
        nova = Reserva.objects.exclude(pk=antiga.pk).get()
        self.assertEqual(nova.politica_cancelamento, POLITICA_V2)
        self.assertEqual(nova.valor_base, D("700"))
        self.assertEqual(nova.valor_materiais, D("60"))
        self.assertIsNotNone(nova.politica_aceita_em)
        aceite = Aceite.objects.get(reserva=nova)
        self.assertEqual(aceite.documento.versao, 2)
        antiga.refresh_from_db()
        self.assertEqual(antiga.politica_cancelamento, POLITICA_V1)

    def test_sem_aceitar_a_tabela_nao_reserva(self):
        publicar(Documento.REGULAMENTO, POLITICA_V2)
        for valor in (None, "v1", True, ""):
            with self.subTest(valor=valor):
                r = self.reservar(40, {"regulamento": 1}, politica_aceita=valor)
                self.assertEqual(r.status_code, 400)
                self.assertEqual(r.json()["aceites_faltando"], ["politica_cancelamento"])
        self.assertFalse(Reserva.objects.exists())
        self.assertFalse(Aceite.objects.exists())

    def test_pagina_aberta_com_o_regulamento_antigo_e_recusada(self):
        publicar(Documento.REGULAMENTO)
        publicar(Documento.REGULAMENTO, POLITICA_V2)
        r = self.reservar(40, {"regulamento": 1})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()["aceites_desatualizados"], ["regulamento"])
        self.assertFalse(Reserva.objects.exists())

    def test_cupom_nao_desconta_a_taxa_e_reparte_os_materiais(self):
        publicar(Documento.REGULAMENTO, POLITICA_V2)
        Cupom.objects.create(
            codigo="DEZ", tipo_desconto="percentual", valor=D("10"),
            data_inicio=timezone.localdate(), data_fim=timezone.localdate(),
            validade=timezone.localdate() + timedelta(days=5),
            uso_maximo=5, ativo=True,
        )
        r = self.reservar(40, {"regulamento": 1}, politica_aceita="v2", cupom_codigo="DEZ")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.json()["valores"]["valor_total"], "650.00")
        reserva = contratada_ha(Reserva.objects.get(), 30)
        corpo = self.cancelar(reserva).json()
        self.assertEqual(corpo["multa"], "115.20")
        self.assertEqual(corpo["valor_reembolso"], "514.80")

    def test_reserva_do_painel_fica_na_v1(self):
        publicar(Documento.REGULAMENTO, POLITICA_V2)
        r = self.client.post("/api/painel/nova-reserva/", {
            "cliente": {"cpf": self.cliente.cpf, "nome": "Maria Teste",
                        "telefone": "21999999999", "email": "maria@teste.com"},
            "data": (timezone.localdate() + timedelta(days=40)).isoformat(),
            "hora_inicio": "18:00", "horas_extras": 0, "adicionais": [],
            "convidados": 10, "desconto": "0", "cobranca": "SEM_COBRANCA",
        }, content_type="application/json", **self.admin)
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(Reserva.objects.get().politica_cancelamento, POLITICA_V1)

    def test_politica_vendida_nao_muda(self):
        reserva = self.vendida_v2(30)
        for campo, valor in (("politica_cancelamento", POLITICA_V1),
                             ("politica_aceita_em", None), ("valor_materiais", D("0"))):
            with self.subTest(campo=campo):
                copia = Reserva.objects.get(pk=reserva.pk)
                setattr(copia, campo, valor)
                with self.assertRaises(PoliticaImutavel):
                    copia.save()
                with self.assertRaises(PoliticaImutavel):
                    Reserva.objects.filter(pk=reserva.pk).update(**{campo: valor})
        reserva.refresh_from_db()
        reserva.observacao = "outra mudança continua possível"
        reserva.save()
        self.assertEqual(reserva.politica_cancelamento, POLITICA_V2)


class TesteCancelarV2(BaseV2):
    def test_previa_mostra_percentual_multa_e_devolucao(self):
        reserva = self.vendida_v2(30)
        lista = self.client.get("/api/cliente/minhas-reservas/", **self.login).json()
        previa = lista[0]["previa_cancelamento"]
        self.assertEqual(previa["politica"], POLITICA_V2)
        self.assertEqual(previa["percentual"], 20)
        self.assertEqual(previa["multa"], "128.00")
        self.assertEqual(previa["taxa_servico_retida"], "20.00")
        self.assertEqual(previa["materiais"], "60.00")
        self.assertEqual(previa["reembolso"], "572.00")
        self.assertEqual(lista[0]["codigo_reserva"], reserva.codigo_reserva)

    def test_com_multa_espera_aprovacao_mesmo_com_30_dias(self):
        reserva = self.vendida_v2(30)
        r = self.cancelar(reserva, taxa_vista="148.00")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["status"], "CANCELAMENTO_SOLICITADO")
        self.assertIn("Multa de 20%", r.json()["mensagem"])
        reserva.refresh_from_db()
        self.assertEqual(reserva.taxa_cancelamento, D("148.00"))
        self.assertEqual(reserva.valor_reembolso, D("572.00"))
        self.assertEqual(reserva.percentual_multa, 20)
        self.assertEqual(reserva.devolucao_manual_pendente, D("0"))
        self.assertIn("multa de 20%", Registro.objects.get(
            acao=Registro.CANCELAMENTO_PEDIDO).descricao)

    def test_arrependimento_e_automatico_e_devolve_tudo(self):
        reserva = self.vendida_v2(2, ha=1)
        with self.captureOnCommitCallbacks(execute=True):
            r = self.cancelar(reserva, taxa_vista="0.00")
        self.assertEqual(r.json()["status"], "CANCELADA")
        self.assertEqual(r.json()["valor_reembolso"], "720.00")
        self.assertEqual(r.json()["percentual_multa"], 0)
        self.assertIn("arrependimento", mail.outbox[-1].body)

    def test_valor_mudou_desde_que_o_cliente_viu(self):
        reserva = self.vendida_v2(14)
        for visto in ("148.00", "abc", "NaN", "Infinity", []):
            with self.subTest(visto=visto):
                self.assertEqual(self.cancelar(reserva, taxa_vista=visto).status_code, 409)
        reserva.refresh_from_db()
        self.assertEqual(reserva.status.nome, "CONFIRMADA")
        self.assertIsNone(reserva.taxa_cancelamento)

    def _mudar_hoje(self, dias):
        """Aproxima o evento, como se os dias tivessem passado."""
        reserva = Reserva.objects.get()
        reserva.data_reserva = timezone.localdate() + timedelta(days=dias)
        reserva.save()
        return reserva

    def test_aprovar_usa_o_valor_do_dia_do_pedido(self):
        reserva = self.vendida_v2(15)
        self.cancelar(reserva)
        self._mudar_hoje(2)
        with self.captureOnCommitCallbacks(execute=True):
            r = self.client.post(
                "/api/aprovar-cancelamento/", {"codigo_reserva": reserva.codigo_reserva},
                content_type="application/json", **self.admin,
            )
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["valor_reembolso"], "572.00")
        corpo = mail.outbox[-1].body
        self.assertIn("a multa foi de 20% (R$ 128,00)", corpo)
        self.assertIn("taxa de serviço (R$ 20,00) ficou retida", corpo)
        self.assertNotIn("7 dias para o evento", corpo)

    def test_cancelar_pelo_painel_respeita_o_pedido_do_cliente(self):
        reserva = self.vendida_v2(15)
        self.cancelar(reserva)
        self._mudar_hoje(2)
        r = self.client.post(
            f"/api/painel/reservas/{reserva.codigo_reserva}/cancelar/",
            {"devolucao": "REGRA", "simular": True},
            content_type="application/json", **self.admin,
        ).json()
        self.assertEqual((r["taxa"], r["devolver"], r["percentual"]), ("148.00", "572.00", 20))

    def test_cancelar_pelo_painel_pela_regra_e_integral(self):
        reserva = self.vendida_v2(5)
        url = f"/api/painel/reservas/{reserva.codigo_reserva}/cancelar/"
        for modo, devolver, percentual in (("REGRA", "444.00", 40), ("INTEGRAL", "720.00", 0)):
            r = self.client.post(url, {"devolucao": modo, "simular": True},
                                 content_type="application/json", **self.admin).json()
            self.assertEqual((r["devolver"], r["percentual"]), (devolver, percentual))

    def test_rejeitar_limpa_o_calculo(self):
        reserva = self.vendida_v2(30)
        self.cancelar(reserva)
        self.client.post(
            "/api/rejeitar-cancelamento/", {"codigo_reserva": reserva.codigo_reserva},
            content_type="application/json", **self.admin,
        )
        reserva.refresh_from_db()
        self.assertEqual(reserva.status.nome, "CONFIRMADA")
        self.assertIsNone(reserva.percentual_multa)
        self.assertIsNone(reserva.taxa_cancelamento)


class TesteTextosEConfiguracao(BaseV2):
    def test_comprovante_separa_data_e_materiais(self):
        itens = dict(dados_do_comprovante(self.vendida_v2(30))["itens"])
        self.assertEqual(itens["Locação do espaço (8 horas)"], D("640"))
        self.assertEqual(itens["Materiais de limpeza e higiene"], D("60"))
        self.assertEqual(sum(itens.values()), D("720"))

    def test_email_de_confirmacao_so_traz_a_tabela_na_v2(self):
        from reservas.emails import enviar_reserva_confirmada

        enviar_reserva_confirmada(self.vendida_v2(30))
        self.assertIn("De 14 a 7 dias antes do evento: multa de 30%", mail.outbox[-1].body)
        antiga = Reserva.objects.create(
            cliente=self.cliente, status=self.status["CONFIRMADA"],
            data_reserva=timezone.localdate() + timedelta(days=50),
            hora_inicio="18:00", hora_fim="02:00",
            valor_base=D("700"), valor_total=D("700"),
        )
        antiga.refresh_from_db()
        enviar_reserva_confirmada(antiga)
        self.assertNotIn("multa", mail.outbox[-1].body)

    def test_configuracao_mostra_a_regra_vigente_e_a_tabela(self):
        url = "/api/configuracao-laje/reserva/"
        self.assertEqual(self.client.get(url).json()["politica_cancelamento"], "v1")
        publicar(Documento.REGULAMENTO, POLITICA_V2)
        dados = self.client.get(url).json()
        self.assertEqual(dados["politica_cancelamento"], "v2")
        self.assertEqual(dados["valor_materiais"], "60.00")
        self.assertEqual([f["percentual"] for f in dados["faixas_cancelamento"]], [20, 30, 40, 50])

    def test_valor_dos_materiais_no_painel(self):
        url = "/api/configuracao-laje/reserva/"

        def salvar(**corpo):
            return self.client.put(url, corpo, content_type="application/json", **self.admin)

        self.assertEqual(salvar(valor_materiais="80.00").status_code, 200)
        self.assertEqual(ConfiguracaoReserva.objects.get().valor_materiais, D("80"))
        self.assertEqual(salvar(valor_materiais="-1").status_code, 400)
        self.assertEqual(salvar(valor_materiais="700.01").status_code, 400)
        self.assertEqual(salvar(valor_base="79.00").status_code, 400)
        # A regra não se troca por aqui: só publicando o Regulamento.
        salvar(politica_cancelamento="v2")
        self.assertEqual(self.client.get(url).json()["politica_cancelamento"], "v1")

    def test_regra_so_no_regulamento_e_nova_versao_herda(self):
        url = "/api/painel/documentos/"

        def criar(**corpo):
            return self.client.post(url, corpo, content_type="application/json", **self.admin)

        self.assertEqual(criar(tipo="locacao", politica_cancelamento="v2").status_code, 400)
        publicado = publicar(Documento.REGULAMENTO, POLITICA_V2)
        novo = criar(tipo="regulamento")
        self.assertEqual(novo.status_code, 201, novo.content)
        self.assertEqual(novo.json()["politica_cancelamento"], "v2")
        r = self.client.patch(
            f"{url}{publicado.pk}/", {"politica_cancelamento": "v1"},
            content_type="application/json", **self.admin,
        )
        self.assertEqual(r.status_code, 409)

    def test_rascunho_sugerido_do_regulamento_descreve_a_v2(self):
        from io import StringIO

        from django.core.management import call_command

        call_command("criar_rascunhos_documentos", stdout=StringIO())
        regulamento = Documento.objects.get(tipo=Documento.REGULAMENTO)
        self.assertEqual(regulamento.politica_cancelamento, POLITICA_V2)
        for faixa in faixas_para_mostrar():
            self.assertIn(f"multa de {faixa['percentual']}%", regulamento.conteudo)
        self.assertFalse(
            Documento.objects.exclude(pk=regulamento.pk)
            .filter(politica_cancelamento=POLITICA_V2).exists()
        )
