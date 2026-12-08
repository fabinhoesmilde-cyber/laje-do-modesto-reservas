// ======================================
// LEITURA DOS DOCUMENTOS (políticas, termos e regulamento)
//
// Busca os documentos publicados na API e mostra o texto numa janela de
// leitura. O texto é montado elemento a elemento com textContent (nunca
// innerHTML), aceitando um formato simples:
//   # Título, ## Seção, ### Subseção
//   - item de lista   (ou "1. item")
//   **negrito** dentro do texto
//   linha em branco separa parágrafos
// Usa API_URL de config.js.
// ======================================

const documentosLeitura = (() => {

    const cache = new Map();

    async function buscar(caminho) {
        if (cache.has(caminho)) return cache.get(caminho);
        const resposta = await fetch(`${API_URL}/documentos/${caminho}`);
        if (!resposta.ok) throw new Error(`HTTP ${resposta.status}`);
        const dados = await resposta.json();
        cache.set(caminho, dados);
        return dados;
    }

    function vigentes() {
        return buscar("");
    }

    function documento(tipo, versao) {
        return buscar(versao ? `${tipo}/versoes/${versao}/` : `${tipo}/`);
    }

    function dataBr(iso) {
        return iso ? new Date(iso).toLocaleDateString("pt-BR") : "";
    }

    // Texto com **negrito** -> nós de texto e <strong>.
    function linhaComNegrito(texto, pai) {
        texto.split(/(\*\*[^*]+\*\*)/g).forEach((parte) => {
            if (!parte) return;
            if (parte.startsWith("**") && parte.endsWith("**") && parte.length > 4) {
                const forte = document.createElement("strong");
                forte.textContent = parte.slice(2, -2);
                pai.appendChild(forte);
            } else {
                pai.appendChild(document.createTextNode(parte));
            }
        });
    }

    function montarTexto(conteudo, pai) {
        let paragrafo = null;
        let lista = null;

        const fecharBlocos = () => { paragrafo = null; lista = null; };

        String(conteudo || "").replace(/\r\n/g, "\n").split("\n").forEach((bruta) => {
            const linha = bruta.trim();

            if (!linha) {
                fecharBlocos();
                return;
            }

            const titulo = linha.match(/^(#{1,3})\s+(.*)$/);
            if (titulo) {
                fecharBlocos();
                const nivel = titulo[1].length + 1; // # -> h2
                const h = document.createElement(`h${nivel}`);
                linhaComNegrito(titulo[2], h);
                pai.appendChild(h);
                return;
            }

            const item = linha.match(/^(?:[-*]|\d+[.)])\s+(.*)$/);
            if (item) {
                paragrafo = null;
                const ordenada = /^\d/.test(linha);
                if (!lista || (lista.tagName === "OL") !== ordenada) {
                    lista = document.createElement(ordenada ? "ol" : "ul");
                    pai.appendChild(lista);
                }
                const li = document.createElement("li");
                linhaComNegrito(item[1], li);
                lista.appendChild(li);
                return;
            }

            lista = null;
            if (!paragrafo) {
                paragrafo = document.createElement("p");
                pai.appendChild(paragrafo);
            } else {
                paragrafo.appendChild(document.createElement("br"));
            }
            linhaComNegrito(linha, paragrafo);
        });
    }

    // ---------- janela de leitura ----------

    let janela = null;
    let focoAnterior = null;

    function criarJanela() {
        const fundo = document.createElement("div");
        fundo.className = "doc-leitura-fundo";
        fundo.hidden = true;

        const caixa = document.createElement("div");
        caixa.className = "doc-leitura";
        caixa.setAttribute("role", "dialog");
        caixa.setAttribute("aria-modal", "true");
        caixa.setAttribute("aria-labelledby", "docLeituraTitulo");

        const topo = document.createElement("div");
        topo.className = "doc-leitura-topo";
        const textos = document.createElement("div");
        const titulo = document.createElement("h2");
        titulo.id = "docLeituraTitulo";
        const info = document.createElement("p");
        info.className = "doc-leitura-info";
        textos.append(titulo, info);

        const fechar = document.createElement("button");
        fechar.type = "button";
        fechar.className = "doc-leitura-fechar";
        fechar.setAttribute("aria-label", "Fechar documento");
        fechar.textContent = "×";

        topo.append(textos, fechar);

        const corpo = document.createElement("div");
        corpo.className = "doc-leitura-corpo";
        corpo.tabIndex = 0;

        const rodape = document.createElement("div");
        rodape.className = "doc-leitura-rodape";
        const ok = document.createElement("button");
        ok.type = "button";
        ok.className = "doc-leitura-ok";
        ok.textContent = "Fechar";
        rodape.appendChild(ok);

        caixa.append(topo, corpo, rodape);
        fundo.appendChild(caixa);
        document.body.appendChild(fundo);

        const sair = () => fecharLeitura();
        fechar.addEventListener("click", sair);
        ok.addEventListener("click", sair);
        fundo.addEventListener("click", (e) => { if (e.target === fundo) sair(); });
        document.addEventListener("keydown", (e) => {
            if (e.key === "Escape" && !fundo.hidden) sair();
        });

        return { fundo, titulo, info, corpo, ok };
    }

    function fecharLeitura() {
        if (!janela) return;
        janela.fundo.hidden = true;
        document.body.classList.remove("doc-leitura-aberta");
        focoAnterior?.focus?.();
    }

    function prepararJanela(titulo) {
        janela = janela || criarJanela();
        focoAnterior = document.activeElement;

        janela.titulo.textContent = titulo;
        janela.info.textContent = "";
        janela.corpo.replaceChildren();
        janela.fundo.hidden = false;
        document.body.classList.add("doc-leitura-aberta");
        janela.ok.focus();
    }

    // Texto que ainda não está publicado (prévia do rascunho no painel).
    function mostrar({ titulo, info, conteudo }) {
        prepararJanela(titulo || "(sem título)");
        janela.info.textContent = info || "";
        montarTexto(conteudo, janela.corpo);
        janela.corpo.scrollTop = 0;
    }

    async function abrir(tipo, versao) {
        prepararJanela("Carregando…");

        try {
            const doc = await documento(tipo, versao);
            janela.titulo.textContent = doc.titulo;
            janela.info.textContent =
                `${doc.tipo_nome} · versão ${doc.versao} · publicada em ${dataBr(doc.publicado_em)}`;
            montarTexto(doc.conteudo, janela.corpo);
            janela.corpo.scrollTop = 0;
        } catch (erro) {
            janela.titulo.textContent = "Documento indisponível";
            const p = document.createElement("p");
            p.textContent = "Não foi possível carregar o documento agora. Tente novamente em instantes.";
            janela.corpo.appendChild(p);
        }
    }

    return { vigentes, documento, abrir, mostrar, fechar: fecharLeitura, montarTexto, dataBr };

})();
