// ======================================
// PÁGINA PÚBLICA "DOCUMENTOS E POLÍTICAS" (documentos.html)
//
// Mostra a versão vigente de cada documento publicado, com o texto
// completo na página, e as versões anteriores (abertas na janela de
// leitura). O endereço documentos.html#privacidade abre direto o
// documento. Usa documentosLeitura (montarTexto, abrir, dataBr).
// ======================================

const ORDEM_DOCUMENTOS = ["locacao", "regulamento", "privacidade", "cookies"];

const abas = document.getElementById("docsAbas");
const area = document.getElementById("docsDocumento");
const anteriores = document.getElementById("docsAnteriores");
const listaAnteriores = document.getElementById("docsListaAnteriores");

let vigentes = [];

function elDoc(tag, classe, texto, pai) {
    const no = document.createElement(tag);
    if (classe) no.className = classe;
    if (texto !== undefined && texto !== null) no.textContent = texto;
    if (pai) pai.appendChild(no);
    return no;
}

function tipoDoEndereco() {
    const tipo = decodeURIComponent(location.hash.replace("#", ""));
    return vigentes.some((d) => d.tipo === tipo) ? tipo : vigentes[0]?.tipo;
}

function desenharAbas(ativo) {
    abas.replaceChildren();
    vigentes.forEach((doc) => {
        const a = elDoc("a", doc.tipo === ativo ? "docs-aba ativa" : "docs-aba", doc.tipo_nome, abas);
        a.href = `#${doc.tipo}`;
        if (doc.tipo === ativo) a.setAttribute("aria-current", "page");
    });
}

async function mostrar(tipo) {
    desenharAbas(tipo);
    area.replaceChildren(elDoc("p", "docs-carregando", "Carregando..."));
    anteriores.hidden = true;

    let doc;
    try {
        doc = await documentosLeitura.documento(tipo);
    } catch (erro) {
        area.replaceChildren(elDoc("p", "docs-erro", "Não foi possível carregar o documento agora. Tente novamente em instantes."));
        return;
    }

    area.replaceChildren();
    const cabecalho = elDoc("header", "docs-cabecalho", undefined, area);
    elDoc("span", "docs-tipo", doc.tipo_nome, cabecalho);
    elDoc("h2", "", doc.titulo, cabecalho);
    elDoc("p", "docs-info", `Versão ${doc.versao} · em vigor desde ${documentosLeitura.dataBr(doc.publicado_em)}`, cabecalho);
    if (doc.resumo_alteracoes && doc.versao > 1) {
        elDoc("p", "docs-mudou", `O que mudou nesta versão: ${doc.resumo_alteracoes}`, cabecalho);
    }

    if (doc.tipo === "cookies") {
        const prefs = elDoc("button", "docs-botao", "Preferências de cookies", cabecalho);
        prefs.type = "button";
        prefs.addEventListener("click", () => consentimento.abrirPreferencias());
    }

    const texto = elDoc("div", "docs-texto", undefined, area);
    documentosLeitura.montarTexto(doc.conteudo, texto);

    carregarAnteriores(doc);
}

async function carregarAnteriores(atual) {
    let versoes;
    try {
        const resposta = await fetch(`${API_URL}/documentos/${encodeURIComponent(atual.tipo)}/versoes/`);
        if (!resposta.ok) return;
        versoes = await resposta.json();
    } catch (erro) {
        return;
    }

    const antigas = (Array.isArray(versoes) ? versoes : []).filter((v) => v.versao !== atual.versao);
    listaAnteriores.replaceChildren();
    antigas.forEach((v) => {
        const li = elDoc("li", "", undefined, listaAnteriores);
        elDoc("span", "", `Versão ${v.versao} · publicada em ${documentosLeitura.dataBr(v.publicado_em)}`, li);
        const ler = elDoc("button", "docs-botao-link", "Ler", li);
        ler.type = "button";
        ler.setAttribute("aria-label", `Ler a versão ${v.versao}`);
        ler.addEventListener("click", () => documentosLeitura.abrir(v.tipo, v.versao));
    });
    anteriores.hidden = antigas.length === 0;
}

async function iniciar() {
    try {
        const todos = await documentosLeitura.vigentes();
        vigentes = (Array.isArray(todos) ? todos : [])
            .sort((a, b) => ORDEM_DOCUMENTOS.indexOf(a.tipo) - ORDEM_DOCUMENTOS.indexOf(b.tipo));
    } catch (erro) {
        area.replaceChildren(elDoc("p", "docs-erro", "Não foi possível carregar os documentos agora. Tente novamente em instantes."));
        return;
    }

    if (!vigentes.length) {
        area.replaceChildren(elDoc("p", "docs-vazio",
            "Os documentos estão sendo preparados e serão publicados aqui em breve."));
        return;
    }

    mostrar(tipoDoEndereco());
}

window.addEventListener("hashchange", () => {
    if (vigentes.length) {
        mostrar(tipoDoEndereco());
        area.scrollIntoView({ behavior: "smooth", block: "start" });
    }
});

iniciar();
