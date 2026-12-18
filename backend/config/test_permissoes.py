"""
Matriz de permissões: cada rota da API contra visitante, cliente e
administrador. Se uma rota nova nascer aberta por engano, ou uma rota
fechada abrir, este teste avisa.

"Negado" é a recusa de acesso do DRF (401/403 com "detail"). Qualquer
outra resposta conta como permitido: 400 por dados faltando, 404 por
código inexistente, 401 por senha errada no login etc.
"""
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from rest_framework.authtoken.models import Token

from clientes.models import Cliente

NEGADO = (401, 403)

# (método, rota, quem pode)
#   publico  -> todos
#   cliente  -> só cliente logado
#   admin    -> só administrador
#   leitura  -> GET para todos; escrita só administrador
#   dono     -> só o dono técnico (superusuário); nem administrador comum
ROTAS = [
    # Públicas
    ("post", "/api/admin-login/", "publico"),
    ("post", "/api/admin-login/codigo/", "publico"),
    ("post", "/api/admin-esqueci-senha/", "publico"),
    ("post", "/api/admin-redefinir-senha/", "publico"),
    ("get", "/api/disponibilidade/", "publico"),
    ("get", "/api/situacao-pagamento/", "publico"),
    ("post", "/api/validar-cupom/", "publico"),
    ("post", "/api/cliente/cadastro/", "publico"),
    ("post", "/api/cliente/confirmar-cadastro/", "publico"),
    ("post", "/api/cliente/login/", "publico"),
    ("post", "/api/cliente/esqueci-senha/", "publico"),
    ("post", "/api/cliente/redefinir-senha/", "publico"),
    ("post", "/api/pagamentos/webhook/", "publico"),
    ("post", "/api/avaliacao/consultar/", "publico"),
    ("post", "/api/avaliacao/responder/", "publico"),
    ("post", "/api/visita/", "publico"),
    # Criar reserva: a rota aceita todos, mas recusa quem não é cliente
    # com 401 (login_necessario). Conferido em reservas/tests.

    # Leitura pública, escrita do administrador
    ("get", "/api/adicionais/", "publico"),
    ("post", "/api/adicionais/", "admin"),
    ("get", "/api/painel/acesso/", "admin"),
    ("get", "/api/painel/avaliacoes/", "admin"),
    ("post", "/api/painel/minha-senha/", "admin"),
    ("post", "/api/painel/administradores/", "dono"),
    ("post", "/api/painel/administradores/1/convite/", "dono"),
    ("post", "/api/painel/administradores/1/desativar/", "dono"),
    ("post", "/api/painel/administradores/1/reativar/", "dono"),
    ("get", "/api/configuracao-laje/reserva/", "publico"),
    ("put", "/api/configuracao-laje/reserva/", "admin"),
    ("get", "/api/dias-bloqueados/", "publico"),
    ("post", "/api/dias-bloqueados/", "admin"),

    # Cliente
    ("get", "/api/cliente/meus-dados/", "cliente"),
    ("post", "/api/cliente/trocar-senha/", "cliente"),
    ("get", "/api/cliente/minhas-reservas/", "cliente"),
    ("get", "/api/cliente/minhas-reservas/LDM-X/", "cliente"),
    ("post", "/api/cliente/minhas-reservas/LDM-X/cancelar/", "cliente"),
    ("post", "/api/cliente/minhas-reservas/LDM-X/alterar/", "cliente"),
    ("post", "/api/cliente/minhas-reservas/LDM-X/alterar/previa/", "cliente"),

    # Administrador
    ("get", "/api/reservas/", "admin"),
    ("get", "/api/clientes/", "admin"),
    ("get", "/api/cupons/", "admin"),
    ("post", "/api/cupons/", "admin"),
    ("get", "/api/pagamentos/", "admin"),
    ("get", "/api/status-reserva/", "admin"),
    ("post", "/api/aprovar-alteracao/", "admin"),
    ("post", "/api/rejeitar-alteracao/", "admin"),
    ("post", "/api/aprovar-cancelamento/", "admin"),
    ("post", "/api/rejeitar-cancelamento/", "admin"),
    ("get", "/api/painel/pagamentos/", "admin"),
    ("get", "/api/painel/relatorio/", "admin"),
    ("post", "/api/painel/nova-reserva/", "admin"),
    ("get", "/api/reservas/1/historico/", "admin"),
    ("post", "/api/painel/reservas/LDM-X/cancelar/", "admin"),
    ("post", "/api/painel/reservas/LDM-X/editar/", "admin"),
    ("post", "/api/painel/reservas/LDM-X/devolucao-manual-feita/", "admin"),
    ("get", "/api/painel/historico/", "admin"),
    ("get", "/api/painel/indicadores/", "admin"),
    ("get", "/api/painel/visitas/", "admin"),
    ("get", "/api/painel/devolucoes-pendentes/", "admin"),
    ("get", "/api/painel/clientes/1/", "admin"),
    ("get", "/api/painel/exportar/reservas/", "admin"),
    # "Sair" apaga o login: fica por último. O do cliente é aberto (limpa
    # os cookies mesmo com o login vencido), mas só apaga login de cliente
    # (users/test_login.py).
    ("post", "/api/cliente/logout/", "publico"),
    ("post", "/api/admin-logout/", "admin"),
]


def negado(resposta):
    if resposta.status_code not in NEGADO:
        return False
    try:
        return "detail" in resposta.json()
    except ValueError:
        return True


class TesteMatrizDePermissoes(TestCase):
    def setUp(self):
        cache.clear()
        Usuario = get_user_model()

        admin = Usuario.objects.create_user(
            username="chefe", password="Senha-De-Teste-2026!", is_staff=True
        )
        usuario = Usuario.objects.create_user(
            username="maria@teste.com", email="maria@teste.com",
            password="Senha-De-Teste-2026!",
        )
        Cliente.objects.create(
            nome="Maria", cpf="529.982.247-25", telefone="21999999999",
            email="maria@teste.com", user=usuario,
        )

        self.cabecalhos = {
            "visitante": {},
            "cliente": {
                "HTTP_AUTHORIZATION":
                    f"Token {Token.objects.create(user=usuario).key}"
            },
            "admin": {
                "HTTP_AUTHORIZATION":
                    f"Token {Token.objects.create(user=admin).key}"
            },
        }

    def chamar(self, metodo, rota, quem):
        cache.clear()  # limites de tentativa não interferem
        return getattr(self.client, metodo)(
            rota, {}, content_type="application/json",
            **self.cabecalhos[quem],
        )

    def test_cada_rota_so_abre_para_quem_pode(self):
        esperado = {
            "publico": {"visitante": True, "cliente": True, "admin": True},
            "cliente": {"visitante": False, "cliente": True, "admin": False},
            "admin": {"visitante": False, "cliente": False, "admin": True},
            "dono": {"visitante": False, "cliente": False, "admin": False},
        }

        for metodo, rota, regra in ROTAS:
            for quem, pode in esperado[regra].items():
                with self.subTest(rota=rota, metodo=metodo, quem=quem):
                    resposta = self.chamar(metodo, rota, quem)
                    permitido = not negado(resposta)
                    self.assertEqual(
                        permitido, pode,
                        f"{metodo.upper()} {rota} para {quem}: "
                        f"{resposta.status_code}",
                    )

    def test_rotas_antigas_foram_desligadas(self):
        for metodo, rota in (
            ("get", "/api/configuracoes/"),
            ("post", "/api/consultar-reserva/"),
        ):
            with self.subTest(rota=rota):
                resposta = getattr(self.client, metodo)(rota)
                self.assertEqual(resposta.status_code, 404)

    def test_rota_sem_permissao_explicita_fica_fechada(self):
        # A raiz navegável do DRF não declara permissão: vale o padrão.
        resposta = self.client.get("/api/")

        self.assertTrue(negado(resposta))
