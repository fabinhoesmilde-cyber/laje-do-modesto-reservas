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
// - páginas abertas com parâmetros no endereço (?token=..., ?chave=...):
//   são links de uso único vindos por e-mail;
// - nada de outros sites (Mercado Pago, fontes, bibliotecas);
// - vídeos (o do tour 360° tem dezenas de MB).
//
// Notificações do painel (Web Push): mostra o aviso que o servidor mandou
// e, ao tocar, abre o painel na reserva (só endereços deste site).
//
// Para forçar todos a baixarem tudo de novo, aumente a VERSAO.
// ======================================

const VERSAO = "laje-v3";
const BASE = self.registration.scope;
const PAGINA_OFFLINE = new URL("offline.html", BASE).href;

const GUARDAR_NA_INSTALACAO = [
    PAGINA_OFFLINE,
    new URL("../assets/img/logo-laje-v2.png", BASE).href,
    new URL("../assets/icons/v2/icone-192.png", BASE).href,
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

function naoGuardar(url, ehPagina) {
    return url.origin !== self.location.origin
        || (ehPagina && url.search !== "")
        || url.pathname.includes("/api/")
        || /\/admin[^/]*\.html$/.test(url.pathname)
        || url.pathname.endsWith("/sw.js")
        // vídeos (tour 360°): grandes e pedidos em pedaços (Range); o
        // navegador cuida deles sozinho
        || /\.(mp4|webm|mov)$/i.test(url.pathname);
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

    if (naoGuardar(url, ehPagina)) {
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

// ---------- Notificações do painel (Web Push) ----------

function enderecoDoPainel(url) {
    try {
        const destino = new URL(url || "admin.html", BASE);
        if (destino.origin === self.location.origin) return destino.href;
    } catch (erro) {
        // endereço inválido: abre o painel
    }
    return new URL("admin.html", BASE).href;
}

self.addEventListener("push", (evento) => {
    let dados = {};
    try {
        dados = evento.data ? evento.data.json() : {};
    } catch (erro) {
        dados = { texto: evento.data ? evento.data.text() : "" };
    }

    const opcoes = {
        body: dados.texto || "Acesse o painel para conferir.",
        icon: new URL("../assets/icons/v2/icone-192.png", BASE).href,
        badge: new URL("../assets/icons/v2/icone-192.png", BASE).href,
        data: { url: enderecoDoPainel(dados.url) },
    };
    if (dados.tag) {
        opcoes.tag = dados.tag;
        opcoes.renotify = true;
    }

    evento.waitUntil(
        self.registration.showNotification(dados.titulo || "LAJE DO MODESTO", opcoes)
    );
});

self.addEventListener("notificationclick", (evento) => {
    evento.notification.close();
    const url = enderecoDoPainel(evento.notification.data && evento.notification.data.url);

    evento.waitUntil((async () => {
        const janelas = await self.clients.matchAll({ type: "window", includeUncontrolled: true });
        const painel = janelas.find((j) => new URL(j.url).pathname.includes("/admin"));
        if (painel) {
            try {
                await painel.focus();
                await painel.navigate(url);
                return;
            } catch (erro) {
                // janela que não dá para mudar: abre outra
            }
        }
        await self.clients.openWindow(url);
    })());
});

