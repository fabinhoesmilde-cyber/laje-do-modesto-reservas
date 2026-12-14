// ======================================
// Sessão do painel (admin.html, admin-agenda.html e a tela de entrar)
//
// O login fica em cookies seguros que o navegador manda sozinho para a
// API (credentials: "include"):
// - laje_painel: a sessão. HttpOnly: nenhum JavaScript consegue ler.
// - laje_painel_csrf: proteção contra CSRF. Esta página lê e devolve no
//   cabeçalho X-CSRFToken em todo envio (POST, PUT, PATCH, DELETE).
//
// Nada sensível fica no localStorage: lá só o nome de quem entrou, para o
// "Bem-vindo". O token antigo (versões anteriores) é apagado.
// ======================================

localStorage.removeItem("adminToken");

function csrfDoPainel() {
    const achado = document.cookie.match(/(?:^|;\s*)laje_painel_csrf=([^;]+)/);
    return achado ? decodeURIComponent(achado[1]) : "";
}

// Há sessão aberta neste navegador? (o cookie de CSRF vence junto com ela)
function painelComSessao() {
    return csrfDoPainel() !== "";
}

function fetchPainel(url, options = {}) {
    const headers = new Headers(options.headers || {});
    headers.delete("Authorization");
    const metodo = (options.method || "GET").toUpperCase();
    if (!["GET", "HEAD", "OPTIONS"].includes(metodo)) {
        headers.set("X-CSRFToken", csrfDoPainel());
    }
    return window.fetch(url, { ...options, headers, credentials: "include" });
}

window.csrfDoPainel = csrfDoPainel;
window.painelComSessao = painelComSessao;
window.fetchPainel = fetchPainel;
