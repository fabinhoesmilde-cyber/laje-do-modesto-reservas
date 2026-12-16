from datetime import date, timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.management import call_command
from django.db import DatabaseError
from django.test import SimpleTestCase, TestCase
from django.utils import timezone
from rest_framework.authtoken.models import Token

from visitas import contagem
from visitas.models import MarcaDoDia, SegredoDoDia, VisitantesDoDia
from visitas.views import VisitaThrottle

CHROME = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36"
)
IPHONE = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1"
)


class TesteRobos(SimpleTestCase):
    def test_robos_conhecidos(self):
        for navegador in (
            "", "   ",
            "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)",
            "Mozilla/5.0 (compatible; bingbot/2.0)",
            "Mozilla/5.0 (compatible; AhrefsBot/7.0)",
            "facebookexternalhit/1.1", "WhatsApp/2.23.20",
            "curl/8.4.0", "python-requests/2.31", "UptimeRobot/2.0",
            "Mozilla/5.0 (X11; Linux x86_64) HeadlessChrome/130.0",
        ):
            with self.subTest(navegador=navegador):
                self.assertTrue(contagem.eh_robo(navegador))

    def test_pessoas(self):
        for navegador in (
            CHROME, IPHONE, IPHONE + " Instagram 350.0",
            "Mozilla/5.0 (Linux; Android 12; CUBOT KINGKONG) Chrome/120.0 Mobile",
            CHROME + " [FBAN/FBIOS;FBAV/480.0]",
        ):
            with self.subTest(navegador=navegador):
                self.assertFalse(contagem.eh_robo(navegador))


class BaseVisitas(TestCase):
    def setUp(self):
        cache.clear()
        self.hoje = timezone.localdate()

    def visitar(self, ip="203.0.113.7", navegador=CHROME, **extra):
        resposta = self.client.post(
            "/api/visita/", REMOTE_ADDR=ip, HTTP_USER_AGENT=navegador, **extra
        )
        self.assertEqual(resposta.status_code, 204, resposta.content)
        self.assertEqual(resposta.content, b"")
        return resposta

    def total(self):
        linha = VisitantesDoDia.objects.filter(dia=self.hoje).first()
        return linha.quantidade if linha else 0


class TesteContar(BaseVisitas):
    def test_a_mesma_pessoa_conta_uma_vez_por_dia(self):
        for _ in range(4):
            self.visitar()
        self.assertEqual(self.total(), 1)

    def test_outro_ip_ou_outro_aparelho_conta_outra_pessoa(self):
        self.visitar()
        self.visitar(ip="203.0.113.8")
        self.visitar(navegador=IPHONE)
        self.assertEqual(self.total(), 3)

    def test_ipv6_que_troca_o_final_e_a_mesma_pessoa(self):
        self.visitar(ip="2001:db8:1:2::aaaa")
        self.visitar(ip="2001:db8:1:2:9:8:7:6")
        self.visitar(ip="2001:db8:1:3::aaaa")
        self.assertEqual(self.total(), 2)

    def test_robo_administrador_e_nao_rastrear_ficam_de_fora(self):
        self.visitar(navegador="Googlebot/2.1")
        self.visitar(HTTP_DNT="1")
        self.visitar(HTTP_SEC_GPC="1")
        self.client.cookies["laje_painel"] = "qualquer"
        self.visitar()
        self.assertEqual(self.total(), 0)
        self.assertFalse(MarcaDoDia.objects.exists())

    def test_cliente_logado_conta_e_nada_o_identifica(self):
        usuario = get_user_model().objects.create_user("maria", password="x")
        token = Token.objects.create(user=usuario)
        self.visitar(HTTP_AUTHORIZATION=f"Token {token.key}")
        self.assertEqual(self.total(), 1)

    def test_nao_aceita_get(self):
        self.assertEqual(self.client.get("/api/visita/").status_code, 405)

    def test_erro_no_banco_nao_aparece_para_quem_visita(self):
        with patch("visitas.views.contar", side_effect=DatabaseError("fora")):
            with self.assertLogs("visitas.views", "ERROR"):
                self.visitar()


class TestePrivacidade(BaseVisitas):
    def test_ip_e_navegador_nao_ficam_em_lugar_nenhum(self):
        self.visitar(ip="203.0.113.77")

        for modelo in (MarcaDoDia, SegredoDoDia, VisitantesDoDia):
            for linha in modelo.objects.values():
                self.assertNotIn("203.0.113.77", str(linha))
                self.assertNotIn("Mozilla", str(linha))

        # Nem no contador do limite de tentativas.
        chaves = " ".join(cache._cache)
        self.assertIn("throttle_visita", chaves)
        self.assertNotIn("203.0.113.77", chaves)

    def test_a_marca_muda_com_o_dia(self):
        self.visitar()
        hoje = MarcaDoDia.objects.get().marca
        amanha = self.hoje + timedelta(days=1)

        with patch("visitas.contagem.timezone.localdate", return_value=amanha):
            contagem.contar("203.0.113.7", CHROME)

        # A de ontem já foi apagada, junto com o segredo; o total ficou.
        marca = MarcaDoDia.objects.get()
        self.assertEqual(marca.dia, amanha)
        self.assertNotEqual(marca.marca, hoje)
        self.assertEqual(SegredoDoDia.objects.get().dia, amanha)
        self.assertEqual(VisitantesDoDia.objects.count(), 2)

    def test_tarefa_periodica_apaga_os_dias_anteriores(self):
        ontem = self.hoje - timedelta(days=1)
        MarcaDoDia.objects.create(dia=ontem, marca="a")
        SegredoDoDia.objects.create(dia=ontem, segredo="s")
        VisitantesDoDia.objects.create(dia=ontem, quantidade=9)
        self.visitar()

        MarcaDoDia.objects.create(dia=ontem, marca="b")
        call_command("tarefas_periodicas", verbosity=0)

        self.assertEqual(
            set(MarcaDoDia.objects.values_list("dia", flat=True)), {self.hoje}
        )
        self.assertFalse(SegredoDoDia.objects.filter(dia=ontem).exists())
        self.assertEqual(VisitantesDoDia.objects.get(dia=ontem).quantidade, 9)


class TesteLimite(BaseVisitas):
    def test_limite_por_ip(self):
        with patch.object(VisitaThrottle, "rate", "2/hour"):
            self.visitar()
            self.visitar()
            resposta = self.client.post(
                "/api/visita/", REMOTE_ADDR="203.0.113.7",
                HTTP_USER_AGENT=CHROME,
            )
            self.assertEqual(resposta.status_code, 429)
            self.visitar(ip="203.0.113.8")


class TestePainel(BaseVisitas):
    def test_numeros_do_painel(self):
        dia_fixo = date(2026, 12, 15)
        for dia, quantidade in (
            (date(2026, 12, 15), 3),
            (date(2026, 12, 9), 5),    # sétimo dia, contando hoje
            (date(2026, 12, 8), 7),    # fora dos 7 dias, dentro do mês
            (date(2026, 11, 30), 11),  # só no total
        ):
            VisitantesDoDia.objects.create(dia=dia, quantidade=quantidade)

        with patch("visitas.contagem.timezone.localdate", return_value=dia_fixo):
            self.assertEqual(contagem.resumo(), {
                "hoje": 3, "ultimos_7_dias": 8, "mes": 15, "total": 26,
                "desde": date(2026, 11, 30),
            })

    def test_so_administrador_ve(self):
        admin = get_user_model().objects.create_user(
            "chefe", password="x", is_staff=True
        )
        cliente = get_user_model().objects.create_user("maria", password="x")

        def ver(usuario=None):
            extra = {}
            if usuario:
                token = Token.objects.create(user=usuario)
                extra["HTTP_AUTHORIZATION"] = f"Token {token.key}"
            return self.client.get("/api/painel/visitas/", **extra)

        self.assertEqual(ver().status_code, 401)
        self.assertEqual(ver(cliente).status_code, 403)

        resposta = ver(admin)
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.json(), {
            "hoje": 0, "ultimos_7_dias": 0, "mes": 0, "total": 0, "desde": None,
        })
