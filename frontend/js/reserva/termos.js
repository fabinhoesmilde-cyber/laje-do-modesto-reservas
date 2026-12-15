// ======================================
// ETAPA "TERMOS" DA RESERVA
//
// Mostra os documentos exigidos na reserva (versão vigente), com leitura
// completa e um aceite explícito para cada um:
//   - Termos de Locação e Regulamento de Reservas: "Li e aceito";
//   - Política de Privacidade: "Li e estou ciente".
// Nada vem marcado. As versões aceitas vão junto com a reserva e o
// servidor confere se ainda são as vigentes.
//
// Se nenhum documento estiver publicado, fica a caixa antiga da página.
// ======================================

const termosReserva = (() => {

    let documentos = [];   // só os exigidos na reserva
    let carregado = false;

    const TEXTO_ACEITE = {
        ACEITE: "Li e aceito",
        CIENCIA: "Li e estou ciente da",
    };

    function usaDocumentos() {
        return documentos.length > 0;
    }

    function caixaDeAceite(doc, lista) {
        const cartao = document.createElement("div");
        cartao.className = "termo-cartao";

        const topo = document.createElement("div");
        topo.className = "termo-cartao-topo";
        const textos = document.createElement("div");
        const nome = document.createElement("strong");
        nome.textContent = doc.titulo;
        const info = document.createElement("span");
        info.textContent = `Versão ${doc.versao} · publicada em ${documentosLeitura.dataBr(doc.publicado_em)}`;
        textos.append(nome, info);

        const ler = document.createElement("button");
        ler.type = "button";
        ler.className = "termo-ler";
        ler.textContent = "Ler documento";
        ler.setAttribute("aria-label", `Ler ${doc.titulo}`);
        ler.addEventListener("click", () => documentosLeitura.abrir(doc.tipo, doc.versao));
        topo.append(textos, ler);

        const rotulo = document.createElement("label");
        rotulo.className = "termo-aceite";
        const caixa = document.createElement("input");
        caixa.type = "checkbox";
        caixa.dataset.tipo = doc.tipo;
        caixa.dataset.versao = doc.versao;
        caixa.addEventListener("change", () => {
            cartao.classList.toggle("termo-aceito", caixa.checked);
            cartao.classList.remove("termo-pendente");
        });
        const texto = document.createElement("span");
        texto.textContent = `${TEXTO_ACEITE[doc.natureza_na_reserva] || "Li e aceito"} ${doc.titulo} (versão ${doc.versao}).`;
        rotulo.append(caixa, texto);

        cartao.append(topo, rotulo);
        lista.appendChild(cartao);
    }

    function desenhar() {
        const secao = document.getElementById("step-termos");
        if (!secao || !usaDocumentos()) return;

        // O cartão "Regras da Laje" fica; só a caixa de aceite antiga sai.
        const titulo = secao.querySelector("h2");
        const regras = document.getElementById("regrasLaje");
        secao.replaceChildren(...[titulo, regras].filter(Boolean));

        const intro = document.createElement("p");
        intro.className = "termos-intro";
        intro.textContent =
            "As regras acima são um resumo. Leia também os documentos completos abaixo: eles fazem parte da contratação e valem para esta reserva.";

        const lista = document.createElement("div");
        lista.className = "termos-lista";
        lista.id = "termosLista";
        // Regra v2: a tabela de multas vem primeiro, com aceite próprio.
        if (politicaCancelamento.regraNova()) {
            lista.appendChild(politicaCancelamento.cartaoDeAceite());
        }
        documentos.forEach((doc) => caixaDeAceite(doc, lista));

        const aviso = document.createElement("p");
        aviso.className = "termos-direitos";
        aviso.textContent =
            "Aceitar estes documentos não afasta direitos garantidos por lei, como os do Código de Defesa do Consumidor.";

        const erro = document.createElement("p");
        erro.className = "termos-erro";
        erro.id = "termosErro";
        erro.setAttribute("role", "alert");

        secao.append(intro, lista, aviso, erro);
        politicaCancelamento.atualizar();
    }

    // Horário limite de término vem da configuração (o padrão é 05:00).
    async function horarioLimite() {
        try {
            const config = await configuracaoService.carregarConfiguracoes();
            const limite = String(config.hora_limite_fim || "").slice(0, 5);
            if (!limite) return;
            document.querySelectorAll('#regrasLaje [data-regra="limite"]').forEach((el) => {
                el.textContent = limite;
            });
        } catch (erro) {
            // Fica o padrão escrito na página.
        }
    }

    async function carregar() {
        horarioLimite();
        try {
            const todos = await documentosLeitura.vigentes();
            const ordem = ["locacao", "regulamento", "privacidade"];
            documentos = (Array.isArray(todos) ? todos : [])
                .filter((d) => d.natureza_na_reserva)
                .sort((x, y) => ordem.indexOf(x.tipo) - ordem.indexOf(y.tipo));
        } catch (erro) {
            console.error("Não foi possível carregar os termos:", erro);
            documentos = [];
        }
        carregado = true;
        // A regra de cancelamento é a do Regulamento que vai ser aceito.
        politicaCancelamento.definir(
            documentos.find((d) => d.tipo === "regulamento")?.politica_cancelamento
        );
        desenhar();
    }

    function caixas() {
        return [...document.querySelectorAll("#termosLista input[type=checkbox]")];
    }

    function validar() {
        if (!usaDocumentos()) {
            return Boolean(document.getElementById("aceitar-termos")?.checked);
        }
        const faltando = caixas().filter((c) => !c.checked);
        faltando.forEach((c) => c.closest(".termo-cartao")?.classList.add("termo-pendente"));
        const erro = document.getElementById("termosErro");
        if (erro) {
            erro.textContent = faltando.length
                ? (politicaCancelamento.regraNova()
                    ? "Para continuar, marque o aceite da tabela de multas e de todos os documentos."
                    : "Para continuar, marque o aceite de todos os documentos.")
                : "";
        }
        faltando[0]?.focus();
        return faltando.length === 0;
    }

    // {tipo: versão} dos documentos marcados.
    function aceites() {
        const resultado = {};
        caixas().filter((c) => c.checked && c.dataset.tipo).forEach((c) => {
            resultado[c.dataset.tipo] = Number(c.dataset.versao);
        });
        return resultado;
    }

    // Rascunho (login no fim): marca de novo só o que ainda é a versão vigente.
    function restaurar(salvos, politicaSalva) {
        if (!usaDocumentos()) {
            const antiga = document.getElementById("aceitar-termos");
            if (antiga) antiga.checked = true;
            return;
        }
        politicaCancelamento.marcar(
            politicaCancelamento.regraNova() && politicaSalva === "v2"
        );
        caixas().filter((c) => c.dataset.tipo).forEach((c) => {
            const marcado = salvos && Number(salvos[c.dataset.tipo]) === Number(c.dataset.versao);
            c.checked = Boolean(marcado);
            c.closest(".termo-cartao")?.classList.toggle("termo-aceito", c.checked);
        });
    }

    function completo() {
        return !usaDocumentos() || caixas().every((c) => c.checked);
    }

    return {
        carregar,
        validar,
        aceites,
        restaurar,
        completo,
        get carregado() { return carregado; },
    };

})();

document.addEventListener("DOMContentLoaded", () => {
    window.termosPronto = termosReserva.carregar();
});
