// ======================================
// Aplicativo (PWA): registra o service worker (pages/sw.js) e cuida do
// botão "Instalar o aplicativo".
//
// - Só funciona em HTTPS (ou no computador, em localhost/127.0.0.1): é
//   exigência dos navegadores, e o site publicado já usa HTTPS.
// - Android/Chrome/Edge: o navegador avisa que dá para instalar
//   (beforeinstallprompt) e os botões [data-instalar-app] aparecem.
// - iPhone/iPad: não há botão automático; a página instalar.html explica
//   "Compartilhar > Adicionar à Tela de Início".
// ======================================

(function () {
    if ("serviceWorker" in navigator && window.isSecureContext) {
        window.addEventListener("load", function () {
            navigator.serviceWorker.register("sw.js").catch(function (erro) {
                console.warn("Aplicativo: não foi possível ativar o modo offline.", erro);
            });
        });
    }

    var pedidoDeInstalacao = null;

    function botoes() {
        return document.querySelectorAll("[data-instalar-app]");
    }

    function jaInstalado() {
        return window.matchMedia("(display-mode: standalone)").matches
            || window.navigator.standalone === true;
    }

    function ehIphone() {
        return /iphone|ipad|ipod/i.test(navigator.userAgent)
            || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
    }

    window.lajeApp = { jaInstalado: jaInstalado, ehIphone: ehIphone };

    window.addEventListener("beforeinstallprompt", function (evento) {
        evento.preventDefault();
        pedidoDeInstalacao = evento;
        botoes().forEach(function (b) { b.hidden = false; });
    });

    window.addEventListener("appinstalled", function () {
        pedidoDeInstalacao = null;
        botoes().forEach(function (b) { b.hidden = true; });
    });

    document.addEventListener("click", function (evento) {
        var botao = evento.target.closest("[data-instalar-app]");
        if (!botao || !pedidoDeInstalacao) return;
        evento.preventDefault();
        pedidoDeInstalacao.prompt();
        pedidoDeInstalacao.userChoice.finally(function () {
            pedidoDeInstalacao = null;
            botoes().forEach(function (b) { b.hidden = true; });
        });
    });
})();
