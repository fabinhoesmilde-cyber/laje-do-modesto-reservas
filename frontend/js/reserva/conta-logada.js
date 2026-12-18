// ======================================
// CLIENTE LOGADO NA TELA DE RESERVA
// Se o cliente entrou na conta, a reserva usa os dados dela.
// ======================================

const API_CLIENTE = `${API_URL}/cliente`;

// O login do cliente fica num cookie HttpOnly (ver
// backend/config/sessao_cliente.py). Daqui só se lê o cookie de CSRF, que
// também indica se há um login neste navegador.
const COOKIE_CSRF_DO_CLIENTE = "laje_cliente_csrf";

try {
    localStorage.removeItem("clienteToken"); // sobra de versões antigas
} catch (erro) {
    // sem armazenamento: nada a apagar
}

function csrfDoCliente() {
    const nome = `${COOKIE_CSRF_DO_CLIENTE}=`;
    const par = document.cookie.split("; ").find((item) => item.startsWith(nome));
    return par ? decodeURIComponent(par.slice(nome.length)) : "";
}

function esquecerLoginDoCliente() {
    document.cookie = `${COOKIE_CSRF_DO_CLIENTE}=; Max-Age=0; path=/; SameSite=Strict`;
}

// Cabeçalhos dos pedidos que usam o login do cliente.
function cabecalhosDoLogin(metodo = "GET") {
    const cabecalhos = { "X-Laje-Cliente": "1" };
    if (metodo !== "GET") cabecalhos["X-CSRFToken"] = csrfDoCliente();
    return cabecalhos;
}

async function sairDaConta() {

    try {
        await fetch(`${API_CLIENTE}/logout/`, {
            method: "POST",
            headers: cabecalhosDoLogin("POST"),
            credentials: "include"
        });
    } catch (erro) {
        // mesmo sem resposta do servidor, recarrega a página
    }

    window.location.reload();

}

// Sem login a pessoa monta a reserva normalmente; o login (ou a criação
// da conta) acontece no fim, antes do pagamento (ver rascunho.js).
function mostrarComoVisitante() {

    const aviso = document.getElementById("aviso-visitante");

    if (aviso) aviso.hidden = false;

    const bloco = document.getElementById("cliente-logado");

    if (bloco) {

        const titulo = document.createElement("strong");
        titulo.textContent = "Seus dados vêm da sua conta";

        const texto = document.createElement("span");
        texto.textContent =
            "No final, antes do pagamento, você entra na sua conta " +
            "(ou cria uma em um minuto).";

        bloco.replaceChildren(titulo, texto);
        bloco.hidden = false;

    }

}

function mostrarComoLogado(dados) {

    const aviso = document.getElementById("aviso-logado");
    const botao = document.getElementById("link-minhas-reservas");

    if (aviso) {

        const primeiroNome = (dados.nome || "").trim().split(" ")[0];

        const link = document.createElement("a");
        link.href = "minha-conta.html";
        link.textContent = "Minha conta";

        aviso.replaceChildren(
            document.createTextNode(
                primeiroNome ? `Olá, ${primeiroNome}! ` : "Olá! "
            ),
            link
        );

        aviso.hidden = false;

    }

    if (botao) botao.hidden = false;

    const titulo = document.getElementById("cliente-titulo");

    if (titulo) titulo.textContent = "👥 Convidados";

    // título da etapa na barra de progresso
    if (typeof titles !== "undefined") titles[4] = "Convidados";

}

async function iniciarContaLogada() {

    if (!csrfDoCliente()) {
        mostrarComoVisitante();
        return;
    }

    try {

        const resposta = await fetch(`${API_CLIENTE}/meus-dados/`, {
            headers: cabecalhosDoLogin(),
            credentials: "include"
        });

        if (resposta.status === 401) {
            esquecerLoginDoCliente();
            mostrarComoVisitante();
            return;
        }

        if (!resposta.ok) {
            mostrarComoVisitante();
            return;
        }

        const dados = await resposta.json();

        cliente.aplicarConta(dados);
        mostrarComoLogado(dados);

    } catch (erro) {

        console.error(erro);
        mostrarComoVisitante();

    }

}

// rascunho.js espera saber se a pessoa está logada
window.contaPronta = iniciarContaLogada();