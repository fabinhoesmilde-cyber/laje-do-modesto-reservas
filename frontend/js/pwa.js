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
// - Aberto como aplicativo não existe o botão de recarregar do navegador:
//   uma barra no topo (css/barra-app.css) mostra "Atualizar".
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

    // ---------- barra "Atualizar" (só no aplicativo instalado) ----------

    // Páginas abertas por link secreto do e-mail ou com código de entrada:
    // recarregar no meio perderia o link ou a etapa.
    var SEM_BARRA = /\/(admin-login|admin-redefinir-senha|redefinir-senha|confirmar-cadastro|avaliar)\.html$/;
    var painel = /\/admin[^/]*\.html$/.test(window.location.pathname);
    var digitou = false;

    // Há algo preenchido que se perderia ao recarregar? No painel os
    // formulários abrem por cima da barra, então não precisa perguntar.
    function temAlgoPreenchido() {
        if (painel) return false;
        if (digitou) return true;
        try {
            // Reserva em andamento (js/reserva/estado.js)
            return typeof reserva !== "undefined" && Boolean(reserva.getData && reserva.getData());
        } catch (erro) {
            return false;
        }
    }

    function montarBarra() {
        var barra = document.createElement("div");
        barra.className = "barra-app";

        var texto = document.createElement("span");
        texto.textContent = "Atualizado às " + new Date().toLocaleTimeString("pt-BR", {
            hour: "2-digit", minute: "2-digit"
        });

        var botao = document.createElement("button");
        botao.type = "button";
        botao.textContent = "↻ Atualizar";
        botao.setAttribute("aria-label", "Atualizar a página");
        botao.addEventListener("click", function () {
            if (temAlgoPreenchido()
                && !window.confirm("Atualizar a página? O que você preencheu e ainda não enviou será perdido.")) {
                return;
            }
            botao.disabled = true;
            botao.textContent = "Atualizando...";
            window.location.reload();
        });

        barra.append(texto, botao);
        document.body.prepend(barra);

        document.addEventListener("input", function () { digitou = true; });
    }

    if (jaInstalado() && !SEM_BARRA.test(window.location.pathname)) {
        document.documentElement.classList.add("com-barra-app");
        var estilo = document.createElement("link");
        estilo.rel = "stylesheet";
        estilo.href = "../css/barra-app.css";
        document.head.appendChild(estilo);
        document.addEventListener("DOMContentLoaded", montarBarra);
    }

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
