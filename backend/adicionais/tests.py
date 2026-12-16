"""
Adicional que já inclui outro: configuração no painel e bloqueio da
contratação em dobro nos três caminhos (site, alteração e painel).
"""
from datetime import timedelta
from decimal import Decimal

from django.core.cache import cache

from adicionais.inclusoes import erro_de_inclusao, mapa_de_inclusoes
from adicionais.models import Adicional
from django.test import TestCase
from historico.models import Registro
from reservas.apoio_testes import postar_reserva
from reservas.models import Reserva, ReservaAdicional
from reservas.test_alteracao_completa import BaseAlteracao
from reservas.test_painel import BasePainel


def criar_par():
    """(completo, simples): o completo já inclui o simples."""
    simples = Adicional.objects.create(nome="Caixa simples", valor=Decimal("200"))
    completo = Adicional.objects.create(nome="Som completo", valor=Decimal("800"))
    completo.ja_inclui.add(simples)
    return completo, simples


class TesteRegraDeInclusao(TestCase):
    def test_sem_relacao_nada_muda(self):
        a = Adicional.objects.create(nome="A", valor=1)
        b = Adicional.objects.create(nome="B", valor=1)
        self.assertEqual(mapa_de_inclusoes(), {})
        self.assertIsNone(erro_de_inclusao([a.id, b.id]))

    def test_bloqueia_o_par_e_aceita_cada_um_sozinho(self):
        completo, simples = criar_par()
        self.assertIsNone(erro_de_inclusao([completo.id]))
        self.assertIsNone(erro_de_inclusao([simples.id]))
        self.assertEqual(
            erro_de_inclusao([simples.id, completo.id]),
            '"Caixa simples" já está incluso em "Som completo". '
            'Retire "Caixa simples" para continuar.',
        )

    def test_vale_em_cadeia_e_nao_trava_se_houver_volta(self):
        completo, simples = criar_par()
        cabo = Adicional.objects.create(nome="Cabo", valor=1)
        simples.ja_inclui.add(cabo)
        self.assertEqual(
            mapa_de_inclusoes()[completo.id], {simples.id, cabo.id}
        )
        self.assertIsNotNone(erro_de_inclusao([completo.id, cabo.id]))

        # Volta gravada por fora do painel: calcula sem laço infinito.
        cabo.ja_inclui.add(completo)
        self.assertEqual(
            mapa_de_inclusoes()[completo.id], {simples.id, cabo.id}
        )

    def test_par_que_a_reserva_ja_tinha_continua(self):
        completo, simples = criar_par()
        par = [completo.id, simples.id]
        self.assertIsNone(erro_de_inclusao(par, ja_contratados=par))
        self.assertIsNotNone(
            erro_de_inclusao(par, ja_contratados=[simples.id])
        )


class TesteConfiguracaoNoPainel(BasePainel):
    def setUp(self):
        super().setUp()
        self.caixa = Adicional.objects.create(nome="Caixa", valor=Decimal("50"))

    def mudar(self, adicional, dados, cabecalho=None):
        return self.client.patch(
            f"/api/adicionais/{adicional.id}/", dados,
            content_type="application/json", **(cabecalho or self.admin),
        )

    def test_salva_mostra_na_lista_publica_e_grava_no_historico(self):
        resposta = self.mudar(self.som, {"ja_inclui": [self.caixa.id]})

        self.assertEqual(resposta.status_code, 200, resposta.content)
        self.assertEqual(resposta.json()["inclui_todos"], [self.caixa.id])

        lista = {a["id"]: a for a in self.client.get("/api/adicionais/").json()}
        self.assertEqual(lista[self.som.id]["ja_inclui"], [self.caixa.id])
        self.assertEqual(lista[self.som.id]["inclui_todos"], [self.caixa.id])
        self.assertEqual(lista[self.caixa.id]["inclui_todos"], [])

        registro = Registro.objects.get(acao=Registro.ALTERADO)
        self.assertIn("vazio → Caixa", registro.descricao)

    def test_pode_desfazer_e_outros_campos_nao_mexem_na_relacao(self):
        self.som.ja_inclui.add(self.caixa)
        self.mudar(self.som, {"valor": "300.00"})
        self.assertEqual(list(self.som.ja_inclui.all()), [self.caixa])
        self.mudar(self.som, {"ja_inclui": []})
        self.assertFalse(self.som.ja_inclui.exists())

    def test_recusa_incluir_a_si_mesmo_e_inclusao_dos_dois_lados(self):
        self.assertEqual(
            self.mudar(self.som, {"ja_inclui": [self.som.id]}).status_code, 400
        )
        self.som.ja_inclui.add(self.caixa)
        resposta = self.mudar(self.caixa, {"ja_inclui": [self.som.id]})
        self.assertEqual(resposta.status_code, 400)
        self.assertFalse(self.caixa.ja_inclui.exists())

    def test_so_administrador_configura(self):
        resposta = self.mudar(
            self.som, {"ja_inclui": [self.caixa.id]}, self.comum
        )
        self.assertEqual(resposta.status_code, 403)

    def test_a_lista_nao_faz_uma_consulta_por_adicional(self):
        for n in range(5):
            novo = Adicional.objects.create(nome=f"Extra {n}", valor=1)
            novo.ja_inclui.add(self.caixa)

        # adicionais, relação direta e relação em cadeia
        with self.assertNumQueries(3):
            self.client.get("/api/adicionais/")


class TesteReservaPeloSite(BasePainel):
    def setUp(self):
        super().setUp()
        cache.clear()
        self.completo, self.simples = criar_par()

    def reservar(self, *adicionais):
        return postar_reserva(self.client, {
            "nome": "Ana Teste", "cpf": "529.982.247-25",
            "telefone": "21999999999", "email": "ana@teste.com",
            "data": (self.hoje + timedelta(days=30)).isoformat(),
            "hora_inicio": "18:00", "horas_extras": 0, "convidados": 30,
            "adicionais": [{"id": a.id} for a in adicionais],
        })

    def test_os_dois_juntos_sao_recusados_sem_criar_nada(self):
        resposta = self.reservar(self.completo, self.simples)
        self.assertEqual(resposta.status_code, 400)
        self.assertIn("já está incluso em", resposta.json()["erro"])
        self.assertFalse(Reserva.objects.exists())

    def test_so_o_completo_cobra_so_o_completo(self):
        resposta = self.reservar(self.completo)
        self.assertEqual(resposta.status_code, 201, resposta.content)
        self.assertEqual(
            Reserva.objects.get().valor_adicionais, Decimal("800.00")
        )

    def test_o_simples_sozinho_continua_a_venda(self):
        resposta = self.reservar(self.simples, self.som)
        self.assertEqual(resposta.status_code, 201, resposta.content)


class TesteNovaReservaPeloPainel(BasePainel):
    def criar(self, adicionais, simular=False):
        return self.client.post("/api/painel/nova-reserva/", {
            "simular": simular,
            "cliente": {
                "nome": "João Balcão", "cpf": "111.444.777-35",
                "telefone": "21988887777", "email": "joao@teste.com",
            },
            "data": (self.hoje + timedelta(days=20)).isoformat(),
            "hora_inicio": "18:00", "horas_extras": 0, "convidados": 40,
            "adicionais": [a.id for a in adicionais],
        }, content_type="application/json", **self.admin)

    def test_recusa_na_previa_e_na_criacao(self):
        par = criar_par()
        for simular in (True, False):
            resposta = self.criar(par, simular)
            self.assertEqual(resposta.status_code, 400)
            self.assertIn("já está incluso em", resposta.json()["erro"])
        self.assertFalse(Reserva.objects.exists())
        self.assertEqual(self.criar(par[:1]).status_code, 201)


class TesteAlteracaoPeloCliente(BaseAlteracao):
    """A reserva da base já tem `som`, pago a R$ 180,00."""

    def test_trocar_o_simples_pelo_completo_cobra_so_a_diferenca(self):
        completo = Adicional.objects.create(nome="Completo", valor=Decimal("800"))
        completo.ja_inclui.add(self.som)

        juntos = self.previa({"adicionais": [self.som.id, completo.id]})
        self.assertEqual(juntos.status_code, 400)
        self.assertIn("já está incluso em", juntos.json()["erro"])

        troca = self.previa({"adicionais": [completo.id]})
        self.assertEqual(troca.status_code, 200, troca.content)
        self.assertEqual(troca.json()["diferenca"], "620.00")

    def test_nao_acrescenta_o_que_o_contratado_ja_inclui(self):
        self.som.ja_inclui.add(self.bolo)
        resposta = self.pedir({"adicionais": [self.som.id, self.bolo.id]})
        self.assertEqual(resposta.status_code, 400)

    def test_reserva_antiga_com_os_dois_nao_muda_de_valor(self):
        ReservaAdicional.objects.create(
            reserva=self.reserva, adicional=self.bolo, quantidade=1,
            valor_unitario_momento=Decimal("150"), valor_total=Decimal("150"),
        )
        self.som.ja_inclui.add(self.bolo)
        outro = Adicional.objects.create(nome="Drone", valor=Decimal("300"))

        nova_data = (self.hoje + timedelta(days=40)).isoformat()
        so_data = self.previa({
            "nova_data": nova_data, "adicionais": [self.som.id, self.bolo.id],
        })
        self.assertEqual(so_data.status_code, 200, so_data.content)
        self.assertEqual(so_data.json()["diferenca"], "0.00")

        com_outro = self.previa({
            "adicionais": [self.som.id, self.bolo.id, outro.id],
        })
        self.assertEqual(com_outro.json()["diferenca"], "300.00")
