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
//   puxar a tela para baixo, no topo da página, atualiza
//   (css/puxar-atualizar.css).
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

    // ---------- puxar para atualizar (só no aplicativo instalado) ----------

    // Páginas abertas por link secreto do e-mail ou com código de entrada:
    // recarregar no meio perderia o link ou a etapa.
    var SEM_GESTO = /\/(admin-login|admin-redefinir-senha|redefinir-senha|confirmar-cadastro|avaliar)\.html$/;
    var DISTANCIA_PARA_ATUALIZAR = 64; // px que o círculo desce
    var painel = /\/admin[^/]*\.html$/.test(window.location.pathname);
    var digitou = false;

    // Há algo preenchido que se perderia ao recarregar? No painel os
    // formulários ficam em janelas, onde o gesto não funciona.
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

    // O toque começou numa janela, numa lista já rolada ou com zoom? Então
    // arrastar ali é outra coisa, e não "atualizar".
    function podePuxar(alvo) {
        if (window.scrollY > 0) return false;
        if (window.visualViewport && window.visualViewport.scale > 1.01) return false;
        for (var no = alvo; no && no !== document.body && no.nodeType === 1; no = no.parentElement) {
            if (no.scrollTop > 0) return false;
            if (getComputedStyle(no).position === "fixed" && !no.classList.contains("home-topo")) return false;
        }
        return true;
    }

    function prepararGesto() {
        var circulo = document.createElement("div");
        circulo.className = "puxar-atualizar";
        circulo.setAttribute("role", "status");
        circulo.innerHTML = '<svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" '
            + 'stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
            + '<path d="M20 12a8 8 0 1 1-2.6-5.9"/><path d="M20 3v4.5h-4.5"/></svg><span></span>';
        document.body.appendChild(circulo);

        var inicio = null;   // onde o dedo encostou
        var desceu = 0;
        var atualizando = false;

        function mover(distancia) {
            desceu = distancia;
            circulo.style.setProperty("--desceu", distancia + "px");
            circulo.style.setProperty("--giro", distancia * 3 + "deg");
            circulo.classList.toggle("visivel", distancia > 0);
            circulo.classList.toggle("pronto", distancia >= DISTANCIA_PARA_ATUALIZAR);
        }

        function soltar() {
            inicio = null;
            circulo.classList.remove("puxando");
            mover(0);
        }

        document.addEventListener("input", function () { digitou = true; });

        document.addEventListener("touchstart", function (evento) {
            if (atualizando) return;
            if (evento.touches.length !== 1) {
                soltar();
                return;
            }
            inicio = podePuxar(evento.target)
                ? { x: evento.touches[0].clientX, y: evento.touches[0].clientY }
                : null;
        }, { passive: true });

        // passive: false para segurar a rolagem enquanto puxa.
        document.addEventListener("touchmove", function (evento) {
            if (!inicio || atualizando) return;
            var x = evento.touches[0].clientX - inicio.x;
            var y = evento.touches[0].clientY - inicio.y;
            if (desceu === 0) {
                if (x === 0 && y === 0) return;
                // Rolando a página ou arrastando para o lado.
                if (y <= 0 || Math.abs(x) > y || !evento.cancelable) {
                    soltar();
                    return;
                }
            }
            if (evento.cancelable) evento.preventDefault();
            circulo.classList.add("puxando");
            mover(Math.max(0, Math.min(y * 0.5, 96)));
        }, { passive: false });

        document.addEventListener("touchend", function () {
            if (!inicio || atualizando) return;
            if (desceu < DISTANCIA_PARA_ATUALIZAR) {
                soltar();
                return;
            }
            if (temAlgoPreenchido()
                && !window.confirm("Atualizar a página? O que você preencheu e ainda não enviou será perdido.")) {
                soltar();
                return;
            }
            atualizando = true;
            circulo.classList.remove("puxando");
            mover(DISTANCIA_PARA_ATUALIZAR);
            circulo.classList.add("atualizando");
            circulo.lastElementChild.textContent = "Atualizando a página";
            window.location.reload();
        });

        document.addEventListener("touchcancel", function () {
            if (!atualizando) soltar();
        });
    }

    if (jaInstalado() && !SEM_GESTO.test(window.location.pathname)) {
        document.documentElement.classList.add("app-instalado");
        var estilo = document.createElement("link");
        estilo.rel = "stylesheet";
        estilo.href = "../css/puxar-atualizar.css";
        // Só depois do estilo pronto, para o círculo não piscar na tela.
        estilo.addEventListener("load", function () {
            if (document.readyState === "loading") {
                document.addEventListener("DOMContentLoaded", prepararGesto);
            } else {
                prepararGesto();
            }
        });
        document.head.appendChild(estilo);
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
