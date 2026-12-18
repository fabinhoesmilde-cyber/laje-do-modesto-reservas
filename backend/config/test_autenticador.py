"""
Aplicativo autenticador na entrada do painel (config/autenticador.py e
config/totp.py): ativar, entrar, códigos de recuperação, desativar e o
comando da VPS para quem perdeu o celular.
"""
import base64
import re
from io import StringIO
from unittest import mock

from django.core import mail
from django.core.management import call_command
from django.test import SimpleTestCase

from config import totp
from historico.models import Registro
from users.models import AutenticadorAdmin, CodigoAcessoAdmin, CodigoRecuperacaoAdmin

from .test_sessao_painel import SENHA, BasePainel

INICIO = 1_900_000_000  # um instante qualquer, múltiplo de 30 s


class Relogio:
    """Controla o relógio que o TOTP enxerga."""

    def __init__(self, agora=INICIO):
        self.agora = agora

    def __call__(self):
        return self.agora

    def andar(self, segundos=30):
        self.agora += segundos


class TesteCalculo(SimpleTestCase):
    def test_vetores_oficiais_da_rfc_6238(self):
        segredo = base64.b32encode(b"12345678901234567890").decode()
        with mock.patch.object(totp, "DIGITOS", 8):
            self.assertEqual(totp.codigo(segredo, 59 // 30), "94287082")
            self.assertEqual(totp.codigo(segredo, 1111111109 // 30), "07081804")
            self.assertEqual(totp.codigo(segredo, 2000000000 // 30), "69279037")

    def test_aceita_um_passo_de_atraso_ou_adianto_e_nada_alem(self):
        segredo = totp.novo_segredo()
        passo = totp.passo_atual(INICIO)
        for desvio, aceita in ((-2, False), (-1, True), (0, True), (1, True), (2, False)):
            digitado = totp.codigo(segredo, passo + desvio)
            achado = totp.passo_do_codigo(segredo, digitado, agora=INICIO)
            self.assertEqual(achado is not None, aceita, desvio)

    def test_recusa_formato_errado(self):
        segredo = totp.novo_segredo()
        for digitado in ("", "12345", "1234567", "abcdef", "12 456"):
            self.assertIsNone(totp.passo_do_codigo(segredo, digitado))

    def test_endereco_do_qr_code(self):
        endereco = totp.endereco_para_o_aplicativo("ABC", "chefe")
        self.assertTrue(endereco.startswith("otpauth://totp/Laje%20do%20Modesto%3Achefe?"))
        self.assertIn("secret=ABC", endereco)


class BaseAutenticador(BasePainel):
    URL = "/api/painel/autenticador/"

    def setUp(self):
        super().setUp()
        self.relogio = Relogio()
        patcher = mock.patch("config.totp.time.time", self.relogio)
        patcher.start()
        self.addCleanup(patcher.stop)

    def codigo_agora(self, usuario=None):
        segredo = AutenticadorAdmin.objects.get(user=usuario or self.admin).segredo
        return totp.codigo(segredo, totp.passo_atual())

    def ativar(self):
        """Entra (código por e-mail) e ativa o aplicativo. Devolve os códigos."""
        self.entrar()
        resposta = self.post(f"{self.URL}iniciar/", {"senha": SENHA})
        self.assertEqual(resposta.status_code, 200, resposta.content)
        resposta = self.post(f"{self.URL}confirmar/", {"codigo": self.codigo_agora()})
        self.assertEqual(resposta.status_code, 200, resposta.content)
        self.relogio.andar()
        return resposta.json()["codigos_de_recuperacao"]

    def sair(self):
        self.post("/api/admin-logout/")
        self.client.cookies.clear()

    def entrar_com(self, codigo, confiar=False):
        primeira = self.senha()
        self.assertEqual(primeira.status_code, 200, primeira.content)
        return primeira, self.client.post(
            "/api/admin-login/codigo/",
            {"desafio": primeira.json()["desafio"], "codigo": codigo, "confiar": confiar},
            content_type="application/json",
        )


class TesteAtivar(BaseAutenticador):
    def test_ativa_com_qr_code_e_gera_dez_codigos_de_recuperacao(self):
        self.entrar()
        self.assertEqual(self.client.get(self.URL).json()["ativo"], False)

        inicio = self.post(f"{self.URL}iniciar/", {"senha": SENHA}).json()
        self.assertTrue(inicio["qr_code"].startswith("data:image/svg+xml"))
        self.assertIn(inicio["segredo"], inicio["endereco"])

        mail.outbox.clear()
        with self.captureOnCommitCallbacks(execute=True):
            resposta = self.post(f"{self.URL}confirmar/", {"codigo": self.codigo_agora()})
        dados = resposta.json()

        self.assertEqual(resposta.status_code, 200)
        self.assertTrue(dados["ativo"])
        self.assertEqual(len(dados["codigos_de_recuperacao"]), 10)
        self.assertEqual(dados["codigos_restantes"], 10)
        for codigo in dados["codigos_de_recuperacao"]:
            self.assertRegex(codigo, r"^[A-Z2-9]{5}-[A-Z2-9]{5}$")
        # Só o hash fica no banco.
        hashes = CodigoRecuperacaoAdmin.objects.values_list("codigo_hash", flat=True)
        self.assertFalse(set(hashes) & {c.replace("-", "") for c in dados["codigos_de_recuperacao"]})

        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("ativado", mail.outbox[0].subject)
        self.assertTrue(Registro.objects.filter(acao=Registro.AUTENTICADOR_ATIVADO).exists())

    def test_iniciar_pede_a_senha(self):
        self.entrar()
        resposta = self.post(f"{self.URL}iniciar/", {"senha": "errada"})
        self.assertEqual(resposta.status_code, 400)
        self.assertFalse(AutenticadorAdmin.objects.exists())

    def test_codigo_errado_nao_ativa(self):
        self.entrar()
        self.post(f"{self.URL}iniciar/", {"senha": SENHA})
        resposta = self.post(f"{self.URL}confirmar/", {"codigo": "000000"})
        self.assertEqual(resposta.status_code, 400)
        self.assertIsNone(AutenticadorAdmin.objects.get().ativado_em)

    def test_enquanto_nao_confirma_a_entrada_continua_por_email(self):
        self.entrar()
        self.post(f"{self.URL}iniciar/", {"senha": SENHA})
        self.sair()
        self.assertEqual(self.senha().json()["etapa"], "codigo")

    def test_nao_inicia_de_novo_se_ja_esta_ativo(self):
        self.ativar()
        resposta = self.post(f"{self.URL}iniciar/", {"senha": SENHA})
        self.assertEqual(resposta.status_code, 400)

    def test_rotas_exigem_sessao_de_administrador_e_csrf(self):
        self.assertEqual(self.client.get(self.URL).status_code, 401)
        self.entrar()
        resposta = self.post(f"{self.URL}iniciar/", {"senha": SENHA}, csrf=False)
        self.assertEqual(resposta.status_code, 403)


class TesteEntrar(BaseAutenticador):
    def test_entrada_pede_o_codigo_do_aplicativo_e_nao_manda_e_mail(self):
        self.ativar()
        self.sair()
        mail.outbox.clear()

        primeira = self.senha()
        self.assertEqual(primeira.json()["etapa"], "aplicativo")
        self.assertNotIn("email", primeira.json())
        self.assertEqual(len(mail.outbox), 0)
        self.assertTrue(CodigoAcessoAdmin.objects.filter(por_aplicativo=True, usado_em__isnull=True).exists())

        resposta = self.client.post(
            "/api/admin-login/codigo/",
            {"desafio": primeira.json()["desafio"], "codigo": self.codigo_agora()},
            content_type="application/json",
        )
        self.assertEqual(resposta.status_code, 200, resposta.content)
        self.assertTrue(Registro.objects.filter(
            acao=Registro.LOGIN_ADMIN, descricao__contains="aplicativo autenticador").exists())

    def test_quem_tem_so_o_email_nao_entra(self):
        self.ativar()
        self.sair()
        _, resposta = self.entrar_com("123456")
        self.assertEqual(resposta.status_code, 400)

    def test_o_mesmo_codigo_nao_entra_duas_vezes(self):
        self.ativar()
        self.sair()
        codigo = self.codigo_agora()
        self.assertEqual(self.entrar_com(codigo)[1].status_code, 200)
        self.sair()
        self.assertEqual(self.entrar_com(codigo)[1].status_code, 400)
        self.relogio.andar()
        self.assertEqual(self.entrar_com(self.codigo_agora())[1].status_code, 200)

    def test_codigo_de_recuperacao_entra_uma_vez_e_avisa_por_email(self):
        codigos = self.ativar()
        self.sair()
        mail.outbox.clear()

        # Aceita minúsculas e sem o traço.
        digitado = codigos[0].replace("-", "").lower()
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self.entrar_com(digitado)[1].status_code, 200)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("recuperação", mail.outbox[0].subject)
        self.assertIn("Restam 9", mail.outbox[0].body)

        self.sair()
        self.assertEqual(self.entrar_com(codigos[0])[1].status_code, 400)
        self.assertEqual(self.entrar_com(codigos[1])[1].status_code, 200)

    def test_tentativas_erradas_acabam_com_o_desafio(self):
        self.ativar()
        self.sair()
        primeira = self.senha()
        desafio = primeira.json()["desafio"]
        for _ in range(5):
            self.client.post("/api/admin-login/codigo/", {"desafio": desafio, "codigo": "000000"},
                             content_type="application/json")
        resposta = self.client.post("/api/admin-login/codigo/",
                                    {"desafio": desafio, "codigo": self.codigo_agora()},
                                    content_type="application/json")
        self.assertEqual(resposta.status_code, 400)

    def test_aparelho_confiavel_continua_entrando_so_com_a_senha(self):
        self.ativar()
        self.sair()
        self.assertEqual(self.entrar_com(self.codigo_agora(), confiar=True)[1].status_code, 200)
        self.post("/api/admin-logout/")
        resposta = self.senha()
        self.assertEqual(resposta.status_code, 200)
        self.assertIn("username", resposta.json())

    def test_outro_administrador_continua_com_codigo_por_email(self):
        self.ativar()
        self.sair()
        self.assertEqual(self.senha("dono").json()["etapa"], "codigo")


class TesteGerenciar(BaseAutenticador):
    def test_novos_codigos_de_recuperacao_invalidam_os_antigos(self):
        antigos = self.ativar()
        resposta = self.post(f"{self.URL}novos-codigos/", {"codigo": self.codigo_agora()})
        self.assertEqual(resposta.status_code, 200)
        novos = resposta.json()["codigos_de_recuperacao"]
        self.assertEqual(len(novos), 10)
        self.relogio.andar()

        self.sair()
        self.assertEqual(self.entrar_com(antigos[0])[1].status_code, 400)
        self.assertEqual(self.entrar_com(novos[0])[1].status_code, 200)

    def test_novos_codigos_exigem_o_codigo_do_aplicativo(self):
        codigos = self.ativar()
        for codigo in ("000000", codigos[0]):
            resposta = self.post(f"{self.URL}novos-codigos/", {"codigo": codigo})
            self.assertEqual(resposta.status_code, 400)

    def test_desativar_pede_senha_e_codigo(self):
        self.ativar()
        resposta = self.post(f"{self.URL}desativar/", {"senha": "errada", "codigo": self.codigo_agora()})
        self.assertEqual(resposta.status_code, 400)
        resposta = self.post(f"{self.URL}desativar/", {"senha": SENHA, "codigo": "000000"})
        self.assertEqual(resposta.status_code, 400)
        self.assertTrue(AutenticadorAdmin.objects.exists())

        mail.outbox.clear()
        with self.captureOnCommitCallbacks(execute=True):
            resposta = self.post(f"{self.URL}desativar/", {"senha": SENHA, "codigo": self.codigo_agora()})
        self.assertEqual(resposta.status_code, 200)
        self.assertFalse(AutenticadorAdmin.objects.exists())
        self.assertFalse(CodigoRecuperacaoAdmin.objects.exists())
        self.assertIn("desativado", mail.outbox[0].subject)
        self.assertTrue(Registro.objects.filter(acao=Registro.AUTENTICADOR_DESATIVADO).exists())

        self.sair()
        self.assertEqual(self.senha().json()["etapa"], "codigo")

    def test_um_administrador_nao_mexe_no_autenticador_do_outro(self):
        self.ativar()
        self.sair()
        self.entrar("dono")
        self.assertFalse(self.client.get(self.URL).json()["ativo"])
        resposta = self.post(f"{self.URL}desativar/", {"senha": SENHA, "codigo": self.codigo_agora()})
        self.assertEqual(resposta.status_code, 400)
        self.assertTrue(AutenticadorAdmin.objects.filter(user=self.admin).exists())


class TesteComandoDaVps(BaseAutenticador):
    def test_desliga_o_autenticador_de_quem_perdeu_o_celular(self):
        self.ativar()
        mail.outbox.clear()
        saida = StringIO()
        call_command("desligar_autenticador", "CHEFE", stdout=saida)

        self.assertIn("desligado", saida.getvalue())
        self.assertFalse(AutenticadorAdmin.objects.exists())
        self.assertFalse(CodigoRecuperacaoAdmin.objects.exists())
        self.assertEqual(len(mail.outbox), 1)
        self.sair()
        self.assertEqual(self.senha().json()["etapa"], "codigo")

    def test_usuario_que_nao_e_administrador(self):
        from django.core.management.base import CommandError
        with self.assertRaises(CommandError):
            call_command("desligar_autenticador", "ninguem", stdout=StringIO())
