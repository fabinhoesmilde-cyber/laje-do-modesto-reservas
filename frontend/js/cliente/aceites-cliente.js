// ======================================
// MINHA CONTA: documentos aceitos e novo aceite
//
// - "Documentos aceitos" em cada reserva: versão, data e hora do aceite,
//   com link para ler a versão exata que foi aceita.
// - No pedido de alteração: se um documento mudou de forma relevante
//   desde o aceite, o cliente lê e aceita a versão nova antes de enviar.
// Usa criar() e chamarApi() de api.js e documentosLeitura.
// ======================================

const NOMES_NATUREZA = { ACEITE: "Aceito", CIENCIA: "Ciência" };

function dataEHora(iso) {
    const data = new Date(iso);
    return `${data.toLocaleDateString("pt-BR")} às ${data.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" })}`;
}

function botaoLer(tipo, versao, rotulo) {
    const botao = criar("button", rotulo || "Ler", "btn-ler-documento");
    botao.type = "button";
    botao.addEventListener("click", () => documentosLeitura.abrir(tipo, versao));
    return botao;
}

// <details> que carrega os aceites só quando o cliente abre.
function detalhesDosAceites(reserva) {
    const detalhes = criar("details", null, "aceites-reserva");
    detalhes.append(criar("summary", "Documentos aceitos"));
    const conteudo = criar("div", "Carregando...", "aceites-lista");
    detalhes.append(conteudo);

    let carregado = false;
    detalhes.addEventListener("toggle", async () => {
        if (!detalhes.open || carregado) return;
        carregado = true;

        const codigo = encodeURIComponent(reserva.codigo_reserva);
        const resultado = await chamarApi(`/cliente/minhas-reservas/${codigo}/`, { autenticado: true });

        if (!resultado.ok) {
            carregado = false;
            conteudo.textContent = "Não foi possível carregar agora.";
            return;
        }

        const aceites = resultado.dados.aceites || [];
        conteudo.replaceChildren();

        if (!aceites.length) {
            conteudo.append(criar(
                "p",
                "Esta reserva foi feita antes do registro eletrônico dos documentos.",
                "dica"
            ));
            return;
        }

        aceites.forEach((a) => {
            const item = criar("div", null, "aceite-item");
            const textos = criar("div");
            textos.append(
                criar("strong", `${a.documento} (versão ${a.versao})`),
                criar("span", `${NOMES_NATUREZA[a.natureza] || a.natureza} em ${dataEHora(a.aceito_em)} · ${a.origem}`)
            );
            item.append(textos, botaoLer(a.tipo, a.versao));
            conteudo.append(item);
        });
    });

    return detalhes;
}

// Bloco de novo aceite para o formulário de alteração.
function blocoNovoAceite(documentos) {
    const bloco = criar("div", null, "novo-aceite");
    let caixas = [];

    function desenhar(lista) {
        bloco.replaceChildren();
        caixas = [];
        bloco.hidden = !lista.length;
        if (!lista.length) return;

        bloco.append(criar(
            "p",
            "Alguns documentos foram atualizados desde a sua reserva. Para enviar o pedido, leia e aceite a versão atual:",
            "novo-aceite-intro"
        ));

        lista.forEach((doc) => {
            const linhaDoc = criar("div", null, "novo-aceite-item");
            const rotulo = document.createElement("label");
            const caixa = document.createElement("input");
            caixa.type = "checkbox";
            caixa.dataset.tipo = doc.tipo;
            caixa.dataset.versao = doc.versao;
            const verbo = doc.natureza === "CIENCIA" ? "Li e estou ciente da" : "Li e aceito";
            rotulo.append(caixa, criar("span", `${verbo} ${doc.titulo} (versão ${doc.versao}).`));
            linhaDoc.append(rotulo, botaoLer(doc.tipo, doc.versao, "Ler"));
            if (doc.resumo_alteracoes) {
                linhaDoc.append(criar("small", `O que mudou: ${doc.resumo_alteracoes}`, "dica"));
            }
            caixas.push(caixa);
            bloco.append(linhaDoc);
        });
    }

    desenhar(documentos || []);

    return {
        elemento: bloco,
        desenhar,
        completo: () => caixas.every((c) => c.checked),
        aceites: () => Object.fromEntries(
            caixas.filter((c) => c.checked).map((c) => [c.dataset.tipo, Number(c.dataset.versao)])
        ),
    };
}
