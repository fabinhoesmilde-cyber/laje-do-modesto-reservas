// ======================================
// HOME (index.html)
// - menu do celular;
// - topo transparente sobre a foto, sólido depois de rolar;
// - vídeo de fundo do topo (só quando faz sentido carregar);
// - "a partir de" (valor base das configurações da reserva).
// ======================================

(function () {
    var topo = document.getElementById("homeTopo");
    var btn = document.getElementById("topoMenuBtn");
    var nav = document.getElementById("topoNav");

    function fecharMenu() {
        nav.classList.remove("aberto");
        topo.classList.remove("menu-aberto");
        btn.setAttribute("aria-expanded", "false");
        btn.setAttribute("aria-label", "Abrir menu");
        btn.firstElementChild.className = "fa-solid fa-bars";
    }

    if (btn && nav) {
        btn.addEventListener("click", function () {
            var aberto = nav.classList.toggle("aberto");
            topo.classList.toggle("menu-aberto", aberto);
            btn.setAttribute("aria-expanded", aberto ? "true" : "false");
            btn.setAttribute("aria-label", aberto ? "Fechar menu" : "Abrir menu");
            btn.firstElementChild.className = aberto ? "fa-solid fa-xmark" : "fa-solid fa-bars";
        });
        nav.addEventListener("click", function (e) {
            if (e.target.closest("a")) fecharMenu();
        });
        document.addEventListener("keydown", function (e) {
            if (e.key === "Escape" && nav.classList.contains("aberto")) {
                fecharMenu();
                btn.focus();
            }
        });
    }

    function marcarRolagem() {
        topo.classList.toggle("rolado", window.scrollY > 40);
    }
    window.addEventListener("scroll", marcarRolagem, { passive: true });
    marcarRolagem();

    iniciarVideoTopo();

    var ano = document.getElementById("homeAno");
    if (ano) ano.textContent = String(new Date().getFullYear());

    // Valor base das configurações (se a API não responder, não aparece).
    if (typeof API_URL === "undefined") return;
    fetch(API_URL + "/configuracao-laje/reserva/")
        .then(function (r) { return r.ok ? r.json() : null; })
        .then(function (c) {
            if (!c) return;
            // Preço anunciado = o que o cliente paga: base + taxa de serviço.
            var taxa = Number(c.taxa_servico) || 0;
            var valor = Number(c.valor_base) + taxa;
            if (Number(c.valor_base) > 0) {
                document.getElementById("homePreco").textContent =
                    valor.toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
                // O detalhe (festa + taxa) aparece no resumo da reserva.
                if (taxa > 0) document.getElementById("homePrecoItem").title = "Já inclui a taxa de serviço";
                document.getElementById("homePrecoItem").hidden = false;
            }
        })
        .catch(function () { /* sem preço na home */ });

    // Topo alternando vídeo e foto: o vídeo do drone toca inteiro uma vez,
    // esmaece de volta para a foto do pôr do sol (a do CSS) e, depois de
    // FOTO_ENTRE_VIDEOS, toca de novo. Não carrega com "reduzir movimento"
    // ou "economia de dados" (fica só a foto). Celular/tela estreita: 720p;
    // computador: 1080p. Fora da tela, não toca.
    function iniciarVideoTopo() {
        var FOTO_ENTRE_VIDEOS = 60 * 1000;
        var ESMAECER_ANTES_DO_FIM = 1.2; // segundos (igual ao transition do CSS)

        var video = document.querySelector(".home-hero-video");
        var botao = document.getElementById("heroPausa");
        if (!video || !video.play) return;
        var conexao = navigator.connection || {};
        if (window.matchMedia("(prefers-reduced-motion: reduce)").matches || conexao.saveData) return;

        var grande = window.matchMedia("(min-width: 901px)").matches && (window.devicePixelRatio || 1) * window.innerWidth > 1300;
        video.src = video.getAttribute(grande ? "data-video-computador" : "data-video-celular");
        video.muted = true;

        // fase "video": deve tocar; fase "foto": esperando a próxima vez
        var fase = "video", pausadoPelaPessoa = false, naTela = true, espera = null;

        function marcar() {
            var tocando = !video.paused;
            botao.setAttribute("aria-label", tocando ? "Pausar vídeo de fundo" : "Tocar vídeo de fundo");
            botao.firstElementChild.className = tocando ? "fa-solid fa-pause" : "fa-solid fa-play";
        }

        function tocar() {
            if (fase !== "video" || pausadoPelaPessoa || !naTela) return;
            var p = video.play();
            if (p && p.catch) p.catch(function () { /* o aparelho não deixou: fica a foto */ });
        }

        function voltarParaFoto() {
            video.classList.remove("tocando");
            botao.hidden = true;
        }

        video.addEventListener("playing", function () {
            video.classList.add("tocando");
            botao.hidden = false;
            marcar();
        });
        video.addEventListener("pause", marcar);
        video.addEventListener("timeupdate", function () {
            if (video.duration && video.duration - video.currentTime < ESMAECER_ANTES_DO_FIM) voltarParaFoto();
        });
        video.addEventListener("ended", function () {
            fase = "foto";
            voltarParaFoto();
            clearTimeout(espera);
            espera = setTimeout(function () {
                fase = "video";
                // Voltar ao início precisa de servidor que entregue o vídeo em
                // pedaços (o Nginx entrega); se não der, recarrega (vem do cache).
                if (video.seekable.length && video.seekable.end(0) > 0) video.currentTime = 0;
                else video.load();
                tocar();
            }, FOTO_ENTRE_VIDEOS);
        });
        video.addEventListener("error", function () {
            clearTimeout(espera);
            video.remove();
            botao.hidden = true;
        });

        botao.addEventListener("click", function () {
            pausadoPelaPessoa = !video.paused;
            if (pausadoPelaPessoa) video.pause();
            else tocar();
        });

        if ("IntersectionObserver" in window) {
            new IntersectionObserver(function (entradas) {
                naTela = entradas[0].isIntersecting;
                if (naTela) tocar();
                else video.pause();
            }).observe(video.parentElement);
        }
        tocar();
    }
})();
