// ======================================
// CONTADOR DE VISITANTES (avisa o servidor que uma página foi aberta)
//
// Contagem própria, sem cookie, sem serviço de terceiros e sem guardar nada
// no navegador. O pedido vai vazio: não leva a página, a conta nem a
// reserva. O servidor não guarda o IP (ver backend/visitas/contagem.py) e
// só soma um número por dia, que aparece no Dashboard do painel.
//
// Vai depois que a página terminou de carregar e, se falhar, nada acontece.
// Não entra nas páginas do painel (admin*.html).
// ======================================

(function () {
    function avisar() {
        if (navigator.webdriver) return; // navegador comandado por robô
        try {
            fetch(`${API_URL}/visita/`, {
                method: "POST",
                keepalive: true,
                // Leva o cookie do painel, se houver: administrador não conta.
                credentials: "include"
            }).catch(function () {});
        } catch (erro) {
            // contar visitas nunca atrapalha a página
        }
    }

    function quandoSobrarTempo() {
        if ("requestIdleCallback" in window) {
            window.requestIdleCallback(avisar, { timeout: 3000 });
        } else {
            setTimeout(avisar, 500);
        }
    }

    function aposCarregar() {
        if (document.readyState === "complete") quandoSobrarTempo();
        else window.addEventListener("load", quandoSobrarTempo, { once: true });
    }

    // Página aberta de antemão pelo navegador só conta se a pessoa entrar.
    if (document.prerendering) {
        document.addEventListener("prerenderingchange", aposCarregar, { once: true });
    } else {
        aposCarregar();
    }
})();
