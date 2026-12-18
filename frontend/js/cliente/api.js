// Funções compartilhadas pelas páginas da área do cliente.

// O login do cliente fica num cookie HttpOnly (nenhum script da página lê;
// ver backend/config/sessao_cliente.py). O JavaScript só lê o cookie de
// CSRF, que devolve no cabeçalho X-CSRFToken, e que também serve de sinal
// de que há um login neste navegador.
const COOKIE_CSRF_CLIENTE = "laje_cliente_csrf";

// Versões antigas guardavam o token no localStorage: apaga o que sobrou.
try {
    localStorage.removeItem("clienteToken");
} catch (erro) {
    // sem armazenamento: nada a apagar
}

function lerCookie(nome) {
    const par = document.cookie.split("; ").find((item) => item.startsWith(`${nome}=`));
    return par ? decodeURIComponent(par.slice(nome.length + 1)) : "";
}

// true se este navegador tem um login de cliente (pode estar vencido: a
// API responde 401 e a tela manda para "Entrar").
function clienteLogado() {
    return Boolean(lerCookie(COOKIE_CSRF_CLIENTE));
}

// Login vencido: esquece o sinal (o cookie do login o servidor limpa ou
// ele vence sozinho).
function esquecerLoginDoCliente() {
    document.cookie = `${COOKIE_CSRF_CLIENTE}=; Max-Age=0; path=/; SameSite=Strict`;
}

// Cabeçalhos dos pedidos que usam o login do cliente.
function cabecalhosDoCliente(metodo = "GET") {
    const cabecalhos = { "X-Laje-Cliente": "1" };
    if (!["GET", "HEAD", "OPTIONS"].includes(metodo.toUpperCase())) {
        cabecalhos["X-CSRFToken"] = lerCookie(COOKIE_CSRF_CLIENTE);
    }
    return cabecalhos;
}

/**
 * Chama a API e sempre devolve { ok, status, dados }, sem estourar erro.
 * Com autenticado: true, usa o login do cliente (cookie + CSRF); se o
 * servidor disser que o login não vale mais (401), manda para "Entrar".
 */
async function chamarApi(caminho, opcoes = {}) {
    const { metodo = "GET", corpo = null, autenticado = false } = opcoes;

    const cabecalhos = {};

    if (corpo !== null) {
        cabecalhos["Content-Type"] = "application/json";
    }

    if (autenticado) {
        Object.assign(cabecalhos, cabecalhosDoCliente(metodo));
    }

    let resposta;

    try {
        resposta = await fetch(`${API_URL}${caminho}`, {
            method: metodo,
            headers: cabecalhos,
            body: corpo !== null ? JSON.stringify(corpo) : undefined,
            // manda e recebe o cookie do login (também com a API em outra
            // porta, no computador)
            credentials: "include"
        });
    } catch (erro) {
        console.error(erro);
        return {
            ok: false,
            status: 0,
            dados: { erro: "Erro de conexão com o servidor. Tente novamente." }
        };
    }

    let dados = {};

    try {
        dados = await resposta.json();
    } catch (erro) {
        dados = {};
    }

    if (resposta.status === 429) {
        dados = {
            erro: "Muitas tentativas. Aguarde um pouco e tente de novo."
        };
    }

    if (autenticado && resposta.status === 401) {
        esquecerLoginDoCliente();
        window.location.href = "entrar.html";
    }

    return { ok: resposta.ok, status: resposta.status, dados: dados };
}

// textContent (e não innerHTML) em tudo que vem do servidor: evita XSS.
function mostrarMensagem(elemento, texto, tipo) {
    elemento.textContent = texto;
    elemento.className = tipo ? `msg msg-${tipo}` : "msg";
}

function criar(tag, texto, classe) {
    const elemento = document.createElement(tag);

    if (texto !== undefined && texto !== null) {
        elemento.textContent = texto;
    }

    if (classe) {
        elemento.className = classe;
    }

    return elemento;
}

function formatarData(dataIso) {
    const [ano, mes, dia] = dataIso.split("-");
    return `${dia}/${mes}/${ano}`;
}

function formatarHora(hora) {
    return hora.substring(0, 5);
}

function formatarReais(valor) {
    return Number(valor).toLocaleString("pt-BR", {
        style: "currency",
        currency: "BRL"
    });
}

function dataDeHoje() {
    // AAAA-MM-DD no fuso do navegador
    return new Date().toLocaleDateString("en-CA");
}