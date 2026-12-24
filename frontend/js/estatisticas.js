// ======================================
// GOOGLE ANALYTICS (só com a permissão da pessoa)
//
// - Nada do Google é baixado, e nenhum dado sai, antes do "Aceitar" no
//   aviso de cookies (js/aviso-cookies.js). Quem recusa navega igual.
// - Se a pessoa mudar de ideia, a medição para e os cookies _ga são
//   apagados.
// - O código da medição (G-...) fica em js/config.js. Vazio = desligado.
//
// O que NUNCA vai para o Google: nome, CPF, telefone, e-mail, código da
// reserva, data da festa e o que vem depois do "?" no endereço (só os utm_
// de campanhas passam). Por isso este arquivo NÃO entra nas páginas da
// conta, de senha, de avaliação (links com ?token=) nem do painel.
//
// Para medir algo novo: window.medirEvento?.("nome_do_evento", { ... })
// ======================================

(function () {
    const ID = typeof GOOGLE_ANALYTICS_ID === "string" ? GOOGLE_ANALYTICS_ID : "";
    const CATEGORIA = "estatisticas";
    const TREZE_MESES = 60 * 60 * 24 * 395;

    let carregado = false;
    let ligado = false;

    function gtag() {
        // O Google exige o objeto "arguments", não uma lista comum.
        window.dataLayer.push(arguments);
    }

    function enderecoLimpo() {
        const limpo = new URL(location.origin + location.pathname);
        new URLSearchParams(location.search).forEach((valor, nome) => {
            if (/^utm_[a-z_]+$/.test(nome)) limpo.searchParams.set(nome, valor);
        });
        return limpo.href;
    }

    // De onde a pessoa veio, sem os parâmetros do endereço.
    function origemLimpa() {
        try {
            const url = new URL(document.referrer);
            return url.origin + url.pathname;
        } catch (erro) {
            return "";
        }
    }

    // Quem volta do pagamento não "veio do Mercado Pago": mantém a origem
    // verdadeira da visita (Instagram, busca...).
    function voltandoDoPagamento() {
        return location.pathname.endsWith("/pagamento-retorno.html");
    }

    function ligar() {
        if (ligado) return;
        ligado = true;
        window[`ga-disable-${ID}`] = false;
        if (carregado) return;
        carregado = true;

        window.dataLayer = window.dataLayer || [];
        gtag("consent", "default", {
            analytics_storage: "granted",
            ad_storage: "denied",
            ad_user_data: "denied",
            ad_personalization: "denied"
        });
        gtag("js", new Date());
        gtag("config", ID, {
            page_location: enderecoLimpo(),
            page_referrer: origemLimpa(),
            ignore_referrer: voltandoDoPagamento(),
            allow_google_signals: false,
            allow_ad_personalization_signals: false,
            cookie_expires: TREZE_MESES,
            cookie_update: false
        });

        const script = document.createElement("script");
        script.async = true;
        script.src = `https://www.googletagmanager.com/gtag/js?id=${encodeURIComponent(ID)}`;
        document.head.appendChild(script);
    }

    function apagarCookies() {
        const partes = location.hostname.split(".");
        const dominios = [""];
        for (let i = 0; i < partes.length - 1; i += 1) {
            dominios.push(`; domain=.${partes.slice(i).join(".")}`);
        }
        document.cookie.split(";").forEach((item) => {
            const nome = item.split("=")[0].trim();
            if (nome !== "_ga" && !nome.startsWith("_ga_")) return;
            dominios.forEach((dominio) => {
                document.cookie = `${nome}=; Max-Age=0; path=/${dominio}`;
            });
        });
    }

    function desligar() {
        ligado = false;
        window[`ga-disable-${ID}`] = true;
        apagarCookies();
    }

    function aplicarEscolha() {
        if (consentimento.permitido(CATEGORIA)) ligar();
        else desligar();
    }

    window.medirEvento = function (nome, dados) {
        if (!ligado) return;
        try {
            gtag("event", nome, dados || {});
        } catch (erro) {
            // medir nunca atrapalha a página
        }
    };

    if (!ID || typeof consentimento === "undefined") return;

    aplicarEscolha();
    consentimento.aoMudar(aplicarEscolha);
    // Escolha mudada em outra aba do site.
    window.addEventListener("storage", (evento) => {
        if (evento.key === "preferenciasCookies" || evento.key === null) aplicarEscolha();
    });

    document.addEventListener("click", (evento) => {
        const link = evento.target.closest?.('a[href^="https://wa.me/"]');
        // Só o clique: o endereço pode levar o código da reserva no texto.
        if (link) window.medirEvento("clique_whatsapp");
    });
})();
