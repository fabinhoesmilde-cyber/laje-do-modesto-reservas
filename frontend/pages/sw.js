// ======================================
// Service worker do aplicativo (PWA) da Laje do Modesto.
//
// O que guarda no aparelho:
// - páginas públicas, CSS e JS: sempre tenta a internet primeiro e só usa
//   a cópia guardada sem conexão (assim, depois de publicar uma versão
//   nova, ninguém fica preso à antiga);
// - imagens e ícones: usa a cópia guardada (mudam pouco).
//
// O que NUNCA guarda:
// - nada da API (/api/): reservas, clientes, pagamentos, logins;
// - as páginas do painel (admin*.html);
// - nada de outros sites (Mercado Pago, fontes, bibliotecas).
//
// Para forçar todos a baixarem tudo de novo, aumente a VERSAO.
// ======================================

const VERSAO = "laje-v1";
const BASE = self.registration.scope;
const PAGINA_OFFLINE = new URL("offline.html", BASE).href;

const GUARDAR_NA_INSTALACAO = [
    PAGINA_OFFLINE,
    new URL("../assets/img/logo-laje.png", BASE).href,
    new URL("../assets/icons/icone-192.png", BASE).href,
];

self.addEventListener("install", (evento) => {
    evento.waitUntil(
        caches.open(VERSAO)
            .then((cache) => cache.addAll(GUARDAR_NA_INSTALACAO))
            .then(() => self.skipWaiting())
    );
});

self.addEventListener("activate", (evento) => {
    evento.waitUntil(
        caches.keys()
            .then((nomes) => Promise.all(
                nomes.filter((nome) => nome !== VERSAO).map((nome) => caches.delete(nome))
            ))
            .then(() => self.clients.claim())
    );
});

function naoGuardar(url) {
    return url.origin !== self.location.origin
        || url.pathname.includes("/api/")
        || /\/admin[^/]*\.html$/.test(url.pathname)
        || url.pathname.endsWith("/sw.js");
}

function ehImagem(url) {
    return /\.(png|jpe?g|webp|svg|ico)$/i.test(url.pathname);
}

async function internetPrimeiro(pedido, ehPagina) {
    try {
        const resposta = await fetch(pedido);
        if (resposta.ok && resposta.type === "basic") {
            const copia = resposta.clone();
            caches.open(VERSAO).then((cache) => cache.put(pedido, copia));
        }
        return resposta;
    } catch (erro) {
        const guardada = await caches.match(pedido, { ignoreSearch: ehPagina });
        if (guardada) return guardada;
        if (ehPagina) return caches.match(PAGINA_OFFLINE);
        throw erro;
    }
}

async function guardadaPrimeiro(pedido) {
    const guardada = await caches.match(pedido);
    if (guardada) return guardada;
    const resposta = await fetch(pedido);
    if (resposta.ok && resposta.type === "basic") {
        const copia = resposta.clone();
        caches.open(VERSAO).then((cache) => cache.put(pedido, copia));
    }
    return resposta;
}

self.addEventListener("fetch", (evento) => {
    const pedido = evento.request;
    if (pedido.method !== "GET") return;

    const url = new URL(pedido.url);
    const ehPagina = pedido.mode === "navigate";

    if (naoGuardar(url)) {
        // Painel sem internet: mostra o aviso, sem guardar nada do painel.
        if (ehPagina && url.origin === self.location.origin && !url.pathname.includes("/api/")) {
            evento.respondWith(fetch(pedido).catch(() => caches.match(PAGINA_OFFLINE)));
        }
        return;
    }

    if (ehPagina) {
        evento.respondWith(internetPrimeiro(pedido, true));
    } else if (ehImagem(url)) {
        evento.respondWith(guardadaPrimeiro(pedido));
    } else {
        evento.respondWith(internetPrimeiro(pedido, false));
    }
});
