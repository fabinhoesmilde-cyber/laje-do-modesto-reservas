// Página de avaliação depois da festa (link do e-mail: avaliar.html?token=...).
// O token sai da barra de endereço logo ao abrir e fica só nesta aba.
(function () {
    const CHAVE = "avaliacaoToken";
    const TEXTOS = { 1: "Muito ruim", 2: "Ruim", 3: "Regular", 4: "Boa", 5: "Ótima" };

    function lerToken() {
        const daUrl = new URLSearchParams(window.location.search).get("token");
        try {
            if (daUrl) sessionStorage.setItem(CHAVE, daUrl);
            return daUrl || sessionStorage.getItem(CHAVE);
        } catch (erro) {
            return daUrl;
        }
    }

    const token = lerToken();
    if (window.location.search) {
        history.replaceState(null, "", window.location.pathname);
    }

    const el = (id) => document.getElementById(id);
    const form = el("formAvaliacao");

    function mostrar(id) {
        ["carregando", "invalido", "jaRespondida", "formAvaliacao", "obrigado"].forEach((nome) => {
            el(nome).hidden = nome !== id;
        });
    }

    function invalido(texto) {
        el("textoInvalido").textContent = texto || "Se quiser contar como foi a festa, fale com a gente pelo WhatsApp.";
        mostrar("invalido");
    }

    function notaEscolhida() {
        const marcada = form.querySelector('input[name="nota"]:checked');
        return marcada ? Number(marcada.value) : 0;
    }

    form.querySelectorAll('input[name="nota"]').forEach((radio) => {
        radio.addEventListener("change", () => {
            const nota = notaEscolhida();
            el("textoNota").textContent = TEXTOS[nota] || "";
            el("blocoMotivo").hidden = nota > 3;
            if (nota <= 3) el("naoFoiBom").focus();
        });
    });

    form.addEventListener("submit", async (evento) => {
        evento.preventDefault();
        const nota = notaEscolhida();
        const naoFoiBom = el("naoFoiBom").value.trim();
        const mensagem = el("mensagemAvaliacao");

        if (!nota) {
            mostrarMensagem(mensagem, "Escolha uma nota de 1 a 5 estrelas.", "erro");
            return;
        }
        if (nota <= 3 && !naoFoiBom) {
            mostrarMensagem(mensagem, "Conte o que não foi bom: é isso que nos ajuda a melhorar.", "erro");
            el("naoFoiBom").focus();
            return;
        }

        const botao = el("botaoEnviar");
        botao.disabled = true;
        mostrarMensagem(mensagem, "Enviando…", "");

        const resultado = await chamarApi("/avaliacao/responder/", {
            metodo: "POST",
            corpo: {
                token,
                nota,
                o_que_nao_foi_bom: nota <= 3 ? naoFoiBom : "",
                sugestao: el("sugestao").value.trim()
            }
        });

        botao.disabled = false;

        if (!resultado.ok) {
            if (resultado.status === 404) {
                invalido(resultado.dados.erro);
                return;
            }
            mostrarMensagem(mensagem, resultado.dados.erro || "Não foi possível enviar. Tente de novo.", "erro");
            return;
        }

        try { sessionStorage.removeItem(CHAVE); } catch (erro) { /* nada */ }
        mostrar("obrigado");
    });

    async function iniciar() {
        if (!token) {
            invalido();
            return;
        }

        const resultado = await chamarApi("/avaliacao/consultar/", {
            metodo: "POST",
            corpo: { token }
        });

        if (!resultado.ok) {
            invalido(resultado.dados.erro);
            return;
        }

        const dados = resultado.dados;
        if (dados.respondida) {
            mostrar("jaRespondida");
            return;
        }

        const data = String(dados.data_festa || "").split("-").reverse().join("/");
        el("tituloAvaliacao").textContent = dados.nome ? `${dados.nome}, como foi a sua festa?` : "Como foi a sua festa?";
        el("subtituloAvaliacao").textContent = `Festa do dia ${data} na Laje do Modesto. Leva menos de um minuto.`;
        mostrar("formAvaliacao");
    }

    iniciar();
})();
