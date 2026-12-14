"""
Sessão do painel em cookies seguros, "Confiar neste dispositivo" (30 dias
fixos) e a tela "Sessões e aparelhos" (config/sessao_admin.py e
config/sessoes_views.py).
"""
import hashlib
import re
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils import timezone

from historico.models import Registro
from users.models import AparelhoConfiavel, ReinicioSenha, SessaoAdmin

SENHA = "Senha-Do-Painel-2026!"
SENHA_NOVA = "Outra-Senha-Do-Painel-2026!"


@override_settings(LOGIN_ADMIN_COM_CODIGO=True, TOKEN_VALIDADE_ADMIN_HORAS=12)
class BasePainel(TestCase):
    def setUp(self):
        cache.clear()
        Usuario = get_user_model()
        self.admin = Usuario.objects.create_user(
            username="chefe", password=SENHA, is_staff=True, email="chefe@example.com",
        )
        self.dono = Usuario.objects.create_user(
            username="dono", password=SENHA, is_staff=True, is_superuser=True,
            email="dono@example.com",
        )

    def senha(self, username="chefe", password=SENHA):
        return self.client.post(
            "/api/admin-login/", {"username": username, "password": password},
            content_type="application/json",
        )

    def entrar(self, username="chefe", confiar=False):
        """Senha + código. Devolve a resposta final (cookies no self.client)."""
        primeira = self.senha(username)
        self.assertEqual(primeira.status_code, 200, primeira.content)
        self.assertEqual(primeira.json()["etapa"], "codigo")
        codigo = re.search(r"\b(\d{6})\b", mail.outbox[-1].body).group(1)
        resposta = self.client.post(
            "/api/admin-login/codigo/",
            {"desafio": primeira.json()["desafio"], "codigo": codigo, "confiar": confiar},
            content_type="application/json",
        )
        self.assertEqual(resposta.status_code, 200, resposta.content)
        return resposta

    def csrf(self):
        return self.client.cookies["laje_painel_csrf"].value

    def post(self, url, dados=None, csrf=True):
        extra = {"HTTP_X_CSRFTOKEN": self.csrf()} if csrf else {}
        return self.client.post(url, dados or {}, content_type="application/json", **extra)

    def chave(self):
        return self.client.cookies["laje_painel"].value


class TesteCookies(BasePainel):
    def test_cookies_seguros_e_sem_token_na_resposta(self):
        resposta = self.entrar()

        self.assertNotIn("token", resposta.json())
        sessao = resposta.cookies["laje_painel"]
        self.assertTrue(sessao["httponly"])
        self.assertEqual(sessao["samesite"], "Strict")
        self.assertEqual(sessao["path"], "/api/")
        # O CSRF precisa ser lido pelo JavaScript do painel.
        self.assertFalse(resposta.cookies["laje_painel_csrf"]["httponly"])
        # Sem "confiar", nenhum aparelho fica guardado.
        self.assertNotIn("laje_aparelho", resposta.cookies)
        self.assertFalse(AparelhoConfiavel.objects.exists())

    @override_settings(USAR_HTTPS=True)
    def test_em_https_os_cookies_sao_secure(self):
        resposta = self.entrar(confiar=True)

        for nome in ("laje_painel", "laje_painel_csrf", "laje_aparelho"):
            self.assertTrue(resposta.cookies[nome]["secure"], nome)

    def test_no_banco_so_ficam_hashes(self):
        self.entrar(confiar=True)
        chave = self.chave()
        sessao = SessaoAdmin.objects.get()

        self.assertNotEqual(sessao.chave_hash, chave)
        self.assertEqual(sessao.chave_hash, hashlib.sha256(chave.encode()).hexdigest())
        self.assertNotEqual(sessao.csrf_hash, self.csrf())

    def test_cookie_abre_o_painel_e_quem_sou_eu(self):
        self.entrar()

        self.assertEqual(self.client.get("/api/reservas/").status_code, 200)
        self.assertEqual(self.client.get("/api/admin-sessao/").json()["username"], "chefe")

    def test_sem_cookie_nao_entra(self):
        self.assertEqual(self.client.get("/api/admin-sessao/").status_code, 401)
        self.assertEqual(self.client.get("/api/reservas/").status_code, 401)

    def test_cookie_vencido_nao_atrapalha_pagina_publica(self):
        self.entrar()
        SessaoAdmin.objects.update(expira_em=timezone.now() - timedelta(minutes=1))

        self.assertEqual(self.client.get("/api/configuracao-laje/reserva/").status_code, 200)
        self.assertEqual(self.client.get("/api/reservas/").status_code, 401)

    def test_admin_desativado_perde_o_acesso_na_hora(self):
        self.entrar()
        self.admin.is_active = False
        self.admin.save()

        self.assertEqual(self.client.get("/api/reservas/").status_code, 401)

    def test_cookie_de_admin_nao_vale_nas_rotas_de_cliente(self):
        self.entrar()

        self.assertIn(self.client.get("/api/cliente/minhas-reservas/").status_code, (401, 403))


class TesteCsrf(BasePainel):
    def test_post_sem_o_cabecalho_csrf_e_recusado(self):
        self.entrar()

        resposta = self.post("/api/admin-logout/", csrf=False)

        self.assertEqual(resposta.status_code, 403)
        self.assertTrue(SessaoAdmin.objects.filter(encerrada_em__isnull=True).exists())

    def test_post_com_csrf_errado_e_recusado(self):
        self.entrar()

        resposta = self.client.post("/api/admin-logout/", HTTP_X_CSRFTOKEN="chute")

        self.assertEqual(resposta.status_code, 403)

    def test_post_com_csrf_certo_passa(self):
        self.entrar()

        self.assertEqual(self.post("/api/admin-logout/").status_code, 200)
        self.assertFalse(SessaoAdmin.objects.filter(encerrada_em__isnull=True).exists())


class TesteAparelhoConfiavel(BasePainel):
    def test_confiar_guarda_o_aparelho_por_30_dias_fixos(self):
        resposta = self.entrar(confiar=True)

        aparelho = AparelhoConfiavel.objects.get(user=self.admin)
        sessao = SessaoAdmin.objects.get(user=self.admin)
        dias = (aparelho.expira_em - aparelho.criado_em).total_seconds() / 86400
        self.assertAlmostEqual(dias, 30, delta=0.01)
        self.assertEqual(sessao.expira_em, aparelho.expira_em)
        self.assertTrue(resposta.cookies["laje_aparelho"]["httponly"])
        self.assertEqual(resposta.cookies["laje_aparelho"]["path"], "/api/admin-login/")
        self.assertIn("confiavel_ate", resposta.json())

    def test_aparelho_confiavel_entra_so_com_a_senha(self):
        self.entrar(confiar=True)
        self.post("/api/admin-logout/")
        emails = len(mail.outbox)

        resposta = self.senha()

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.json()["username"], "chefe")
        self.assertNotIn("desafio", resposta.json())
        self.assertEqual(len(mail.outbox), emails)  # nenhum código enviado
        self.assertEqual(self.client.get("/api/reservas/").status_code, 200)

    def test_nao_renova_os_30_dias_ao_usar(self):
        self.entrar(confiar=True)
        antes = AparelhoConfiavel.objects.get().expira_em
        self.post("/api/admin-logout/")

        self.senha()

        self.assertEqual(AparelhoConfiavel.objects.get().expira_em, antes)
        self.assertEqual(SessaoAdmin.objects.filter(encerrada_em__isnull=True).get().expira_em, antes)

    def test_depois_dos_30_dias_pede_o_codigo_de_novo(self):
        self.entrar(confiar=True)
        AparelhoConfiavel.objects.update(expira_em=timezone.now() - timedelta(minutes=1))

        resposta = self.senha()

        self.assertEqual(resposta.json()["etapa"], "codigo")

    def test_senha_errada_continua_recusada_no_aparelho_confiavel(self):
        self.entrar(confiar=True)

        resposta = self.senha(password="errada")

        self.assertEqual(resposta.status_code, 401)

    def test_aparelho_de_um_admin_nao_serve_para_outro(self):
        self.entrar(confiar=True)

        resposta = self.senha(username="dono")

        self.assertEqual(resposta.json()["etapa"], "codigo")

    def test_confiar_precisa_ser_verdadeiro(self):
        self.entrar(confiar="sim")

        self.assertFalse(AparelhoConfiavel.objects.exists())

    def test_entrada_por_aparelho_confiavel_vai_para_o_historico(self):
        self.entrar(confiar=True)
        self.post("/api/admin-logout/")
        self.senha()

        self.assertTrue(Registro.objects.filter(
            acao=Registro.LOGIN_ADMIN, descricao__contains="aparelho confiável"
        ).exists())


class TesteRotacao(BasePainel):
    def test_chave_muda_depois_de_24_horas_de_uso(self):
        self.entrar()
        antiga = self.chave()
        SessaoAdmin.objects.update(rotacionada_em=timezone.now() - timedelta(hours=25))

        resposta = self.client.get("/api/reservas/")

        self.assertEqual(resposta.status_code, 200)
        nova = resposta.cookies["laje_painel"].value
        self.assertNotEqual(nova, antiga)

        # A antiga ainda vale 2 minutos (pedidos que já estavam a caminho)...
        self.client.cookies["laje_painel"] = antiga
        self.assertEqual(self.client.get("/api/reservas/").status_code, 200)
        # ...e depois não vale mais.
        SessaoAdmin.objects.update(rotacionada_em=timezone.now() - timedelta(minutes=3))
        self.assertEqual(self.client.get("/api/reservas/").status_code, 401)
        self.client.cookies["laje_painel"] = nova
        self.assertEqual(self.client.get("/api/reservas/").status_code, 200)

    def test_sem_24_horas_a_chave_nao_muda(self):
        self.entrar()

        resposta = self.client.get("/api/reservas/")

        self.assertNotIn("laje_painel", resposta.cookies)


class TesteTelaDeSessoes(BasePainel):
    def test_lista_so_as_proprias_e_marca_a_atual(self):
        self.entrar(confiar=True)
        SessaoAdmin.objects.create(
            user=self.dono, chave_hash="x" * 64, csrf_hash="y" * 64,
            rotacionada_em=timezone.now(), ultimo_uso_em=timezone.now(),
            expira_em=timezone.now() + timedelta(hours=1),
        )

        dados = self.client.get("/api/painel/sessoes/").json()

        self.assertEqual(len(dados["sessoes"]), 1)
        self.assertTrue(dados["sessoes"][0]["atual"])
        self.assertTrue(dados["sessoes"][0]["aparelho_confiavel"])
        self.assertEqual(len(dados["aparelhos"]), 1)
        self.assertTrue(dados["aparelhos"][0]["atual"])

    def test_nao_encerra_sessao_de_outro_admin(self):
        self.entrar()
        alheia = SessaoAdmin.objects.create(
            user=self.dono, chave_hash="x" * 64, csrf_hash="y" * 64,
            rotacionada_em=timezone.now(), ultimo_uso_em=timezone.now(),
            expira_em=timezone.now() + timedelta(hours=1),
        )

        resposta = self.post(f"/api/painel/sessoes/{alheia.id}/encerrar/")

        self.assertEqual(resposta.status_code, 404)
        alheia.refresh_from_db()
        self.assertIsNone(alheia.encerrada_em)

    def test_encerrar_uma_sessao(self):
        self.entrar()
        primeira = SessaoAdmin.objects.get()
        primeira_chave = self.chave()
        self.entrar()  # segundo "aparelho" (o cookie agora é o da segunda)

        resposta = self.post(f"/api/painel/sessoes/{primeira.id}/encerrar/")

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(self.client.get("/api/reservas/").status_code, 200)
        self.client.cookies["laje_painel"] = primeira_chave
        self.assertEqual(self.client.get("/api/reservas/").status_code, 401)
        self.assertTrue(Registro.objects.filter(acao=Registro.SESSAO_ADMIN_ENCERRADA).exists())

    def test_sair_dos_outros_aparelhos(self):
        self.entrar(confiar=True)
        outra_chave = self.chave()
        self.client.cookies.pop("laje_aparelho")
        self.entrar(confiar=True)
        atual = self.chave()

        resposta = self.post("/api/painel/sessoes/encerrar-outras/")

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(AparelhoConfiavel.objects.filter(revogado_em__isnull=True).count(), 1)
        self.assertEqual(self.client.get("/api/reservas/").status_code, 200)
        self.client.cookies["laje_painel"] = outra_chave
        self.assertEqual(self.client.get("/api/reservas/").status_code, 401)
        self.client.cookies["laje_painel"] = atual

    def test_deixar_de_confiar_num_aparelho(self):
        self.entrar(confiar=True)
        aparelho = AparelhoConfiavel.objects.get()

        resposta = self.post(f"/api/painel/aparelhos/{aparelho.id}/revogar/")

        self.assertEqual(resposta.status_code, 200)
        aparelho.refresh_from_db()
        self.assertIsNotNone(aparelho.revogado_em)
        # As sessões dele acabam e a próxima entrada pede o código.
        self.assertEqual(self.client.get("/api/reservas/").status_code, 401)
        self.assertEqual(self.senha().json()["etapa"], "codigo")


class TesteSenhaEncerraSessoes(BasePainel):
    def test_trocar_a_senha_derruba_os_outros_e_troca_a_chave_deste(self):
        self.entrar(confiar=True)
        outra = self.chave()
        self.client.cookies.pop("laje_aparelho")
        self.entrar(confiar=True)
        antiga = self.chave()

        resposta = self.post(
            "/api/painel/minha-senha/", {"senha_atual": SENHA, "nova_senha": SENHA_NOVA},
        )

        self.assertEqual(resposta.status_code, 200, resposta.content)
        self.assertNotIn("token", resposta.json())
        nova = resposta.cookies["laje_painel"].value
        self.assertNotEqual(nova, antiga)
        self.assertEqual(self.client.get("/api/reservas/").status_code, 200)
        for chave in (antiga, outra):
            self.client.cookies["laje_painel"] = chave
            self.assertEqual(self.client.get("/api/reservas/").status_code, 401)
        # O aparelho atual continua confiável; o outro, não.
        self.assertEqual(AparelhoConfiavel.objects.filter(revogado_em__isnull=True).count(), 1)

    def test_redefinir_pelo_link_derruba_tudo(self):
        self.entrar(confiar=True)
        token = "link-de-teste-123"
        ReinicioSenha.objects.create(
            user=self.admin,
            token_hash=hashlib.sha256(token.encode()).hexdigest(),
            expira_em=timezone.now() + timedelta(hours=1),
        )

        resposta = self.client.post(
            "/api/admin-redefinir-senha/", {"token": token, "senha": SENHA_NOVA},
            content_type="application/json",
        )

        self.assertEqual(resposta.status_code, 200, resposta.content)
        self.assertEqual(self.client.get("/api/reservas/").status_code, 401)
        self.assertFalse(AparelhoConfiavel.objects.filter(revogado_em__isnull=True).exists())

    def test_desativar_o_admin_derruba_as_sessoes_dele(self):
        self.entrar(confiar=True)
        self.client.cookies.pop("laje_aparelho")
        self.entrar(username="dono")

        resposta = self.post(f"/api/painel/administradores/{self.admin.id}/desativar/")

        self.assertEqual(resposta.status_code, 200, resposta.content)
        self.assertFalse(SessaoAdmin.objects.filter(
            user=self.admin, encerrada_em__isnull=True
        ).exists())
        self.assertFalse(AparelhoConfiavel.objects.filter(
            user=self.admin, revogado_em__isnull=True
        ).exists())
