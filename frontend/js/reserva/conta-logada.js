// ======================================
// CLIENTE LOGADO NA TELA DE RESERVA
// Se o cliente entrou na conta, a reserva usa os dados dela.
// ======================================

const CHAVE_TOKEN_CLIENTE = "clienteToken";
const API_CLIENTE = "http://127.0.0.1:8000/api/cliente";

function lerTokenCliente() {
    try {
        return localStorage.getItem(CHAVE_TOKEN_CLIENTE);
    } catch (erro) {
        return null;
    }
}

function limparTokenCliente() {
    try {
        localStorage.removeItem(CHAVE_TOKEN_CLIENTE);
    } catch (erro) {
        // sem armazenamento: nada a limpar
    }
}

async function sairDaConta() {

    const token = lerTokenCliente();

    if (token) {
        try {
            await fetch(`${API_CLIENTE}/logout/`, {
                method: "POST",
                headers: { Authorization: `Token ${token}` }
            });
        } catch (erro) {
            // mesmo sem resposta do servidor, saímos neste aparelho
        }
    }

    limparTokenCliente();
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

    const token = lerTokenCliente();

    if (!token) {
        mostrarComoVisitante();
        return;
    }

    try {

        const resposta = await fetch(`${API_CLIENTE}/meus-dados/`, {
            headers: { Authorization: `Token ${token}` }
        });

        if (resposta.status === 401) {
            limparTokenCliente();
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