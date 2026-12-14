// ======================================
// O QUE ESTÁ INCLUSO NA LOCAÇÃO
// Lista única, usada na página inicial e na reserva. Para incluir ou tirar
// um item, mude só ITENS_INCLUSOS.
//
// O valor da locação vem de Configurações > Valores (valor_base); a taxa
// de serviço é informada à parte, para o cliente não confundir os valores.
// Tudo entra com textContent (nunca innerHTML).
// ======================================

var ITENS_INCLUSOS = [
    { icone: "fa-solid fa-wifi", emoji: "📶", nome: "Wi-Fi liberado",
      texto: "Internet liberada para você e seus convidados." },
    { icone: "fa-solid fa-fire-flame-curved", emoji: "🔥", nome: "Churrasqueira",
      texto: "Disponível para o seu churrasco." },
    { icone: "fa-regular fa-snowflake", emoji: "❄️", nome: "Freezer",
      texto: "Para manter bebidas e alimentos gelados." },
];

function nomesInclusos() {
    var nomes = ITENS_INCLUSOS.map(function (item) {
        // "Churrasqueira" -> "churrasqueira" no meio da frase; "Wi-Fi" fica.
        var nome = item.nome.replace(" liberado", "");
        return nome === "Wi-Fi" ? nome : nome.charAt(0).toLowerCase() + nome.slice(1);
    });
    if (nomes.length < 2) return nomes.join("");
    return nomes.slice(0, -1).join(", ") + " e " + nomes[nomes.length - 1];
}

function reaisIncluso(valor) {
    return Number(valor).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
}

// Página inicial: cartões com ícone (Font Awesome).
function desenharInclusosHome(lista) {
    if (!lista) return;
    ITENS_INCLUSOS.forEach(function (item) {
        var cartao = document.createElement("li");
        cartao.className = "home-cartao incluso-cartao";

        var icone = document.createElement("span");
        icone.className = "home-icone incluso-icone";
        var i = document.createElement("i");
        i.className = item.icone;
        i.setAttribute("aria-hidden", "true");
        icone.appendChild(i);

        var titulo = document.createElement("h3");
        titulo.textContent = item.nome;
        var texto = document.createElement("p");
        texto.textContent = item.texto;

        var selo = document.createElement("span");
        selo.className = "incluso-selo";
        selo.textContent = "Incluso";

        cartao.append(icone, selo, titulo, texto);
        lista.appendChild(cartao);
    });
}

// Textos com o valor da locação e a taxa (vindos das configurações).
function preencherValoresInclusos(config) {
    var base = Number(config && config.valor_base);
    var taxa = Number(config && config.taxa_servico) || 0;

    document.querySelectorAll("[data-incluso-valor]").forEach(function (el) {
        if (base > 0) {
            el.textContent = "Tudo isso já está no valor da locação de " +
                reaisIncluso(base) + ", sem cobrança adicional.";
        }
    });

    document.querySelectorAll("[data-incluso-taxa]").forEach(function (el) {
        if (taxa > 0) {
            el.textContent = "A taxa de serviço de " + reaisIncluso(taxa) +
                " é cobrada à parte e aparece no resumo da reserva.";
            el.hidden = false;
        }
    });
}

// Reserva: frase curta com os itens (a página da reserva usa emojis).
function textoInclusoReserva() {
    return ITENS_INCLUSOS.map(function (item) {
        return item.emoji + " " + item.nome;
    }).join("   ");
}

(function () {
    desenharInclusosHome(document.getElementById("inclusoLista"));

    document.querySelectorAll("[data-incluso-itens]").forEach(function (el) {
        el.textContent = textoInclusoReserva();
    });
    document.querySelectorAll("[data-incluso-nomes]").forEach(function (el) {
        el.textContent = "Inclui " + nomesInclusos();
    });

    if (typeof API_URL === "undefined") return;
    fetch(API_URL + "/configuracao-laje/reserva/")
        .then(function (r) { return r.ok ? r.json() : null; })
        .then(function (c) { if (c) preencherValoresInclusos(c); })
        .catch(function () { /* sem valores: fica o texto padrão */ });
})();
