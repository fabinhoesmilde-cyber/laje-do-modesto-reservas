// ======================================
// PAINEL: DOCUMENTOS E TERMOS
//
// - Documentos e termos (menu lateral): versão vigente de cada documento,
//   rascunho (criar, editar, prévia, publicar, excluir), versões
//   anteriores e quem aceitou cada versão.
// - Documentos aceitos na janela da reserva e na ficha do cliente.
//
// Versão publicada não muda nem é excluída (o servidor recusa): para
// mudar o texto, cria-se uma nova versão. Os aceites são só leitura.
//
// Usa elx, lerJson, mensagemDeErro, abrirModalPainel e tabela de
// admin-extra.js; botaoPainel de admin-gestao.js; avisar e confirmar de
// avisos.js; documentosLeitura de documentos-leitura.js.
// ======================================

const TIPOS_DOCUMENTO = [
    {
        tipo: "locacao",
        nome: "Termos de Locação do Espaço",
        uso: "Aceito pelo cliente ao reservar."
    },
    {
        tipo: "regulamento",
        nome: "Condições e Regulamento de Reservas",
        uso: "Aceito pelo cliente ao reservar."
    },
    {
        tipo: "privacidade",
        nome: "Política de Privacidade",
        uso: "O cliente declara ciência ao reservar (não é consentimento)."
    },
    {
        tipo: "cookies",
        nome: "Política de Cookies",
        uso: "Fica disponível no site; não é aceita na reserva."
    }
];

const NOMES_NATUREZA_ACEITE = { ACEITE: "Aceite", CIENCIA: "Ciência" };

function dataHoraBr(iso) {
    return iso ? new Date(iso).toLocaleString("pt-BR", {
        day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit"
    }) : "";
}

async function pedirDocumentos(rota, opcoes = {}) {
    const resposta = await fetchAdmin(`${API_URL}/${rota}`, {
        ...opcoes,
        headers: { "Content-Type": "application/json" }
    });
    const dados = resposta.status === 204 ? {} : await lerJson(resposta);
    return { ok: resposta.ok, dados };
}

// ---------- tela principal ----------

async function abrirDocumentos() {
    const conteudo = abrirModalPainel("Documentos e termos", "fa-file-contract");

    const aviso = elx("div", "doc-aviso-juridico", undefined, conteudo);
    elx("strong", "", "Os textos são de responsabilidade da Laje do Modesto.", aviso);
    elx("p", "", "Rascunhos sugeridos pelo sistema não são revisados juridicamente. Revise o texto antes de publicar. " +
        "Uma versão publicada não pode ser alterada nem excluída: para mudar, crie uma nova versão.", aviso);

    const area = elx("div", "doc-lista", undefined, conteudo);
    area.appendChild(elx("p", "painel-vazio", "Carregando..."));

    const { ok, dados } = await pedirDocumentos("painel/documentos/");
    if (!ok || !Array.isArray(dados)) {
        area.replaceChildren(elx("p", "painel-aviso", mensagemDeErro(dados, "Não foi possível carregar os documentos.")));
        return;
    }

    area.replaceChildren();
    TIPOS_DOCUMENTO.forEach((info) => {
        const versoes = dados.filter((d) => d.tipo === info.tipo).sort((a, b) => b.versao - a.versao);
        cartaoDoDocumento(area, info, versoes);
    });
}

function cartaoDoDocumento(pai, info, versoes) {
    const vigente = versoes.find((d) => d.situacao === "PUBLICADO");
    const rascunho = versoes.find((d) => d.situacao === "RASCUNHO");
    const anteriores = versoes.filter((d) => d.situacao === "PUBLICADO" && d !== vigente);

    const cartao = elx("section", "doc-cartao", undefined, pai);
    const topo = elx("div", "doc-cartao-topo", undefined, cartao);
    const textos = elx("div", "", undefined, topo);
    elx("h3", "", info.nome, textos);
    elx("span", "doc-uso", info.uso, textos);

    const selo = vigente
        ? elx("span", "doc-selo doc-selo-vigente", `Versão ${vigente.versao} vigente`, topo)
        : elx("span", "doc-selo doc-selo-ausente", "Não publicado", topo);
    selo.setAttribute("aria-label", selo.textContent);

    // Versão vigente
    if (vigente) {
        const linha = elx("div", "doc-versao", undefined, cartao);
        const dados = elx("div", "", undefined, linha);
        elx("strong", "", vigente.titulo, dados);
        elx("span", "", [
            `Publicada em ${dataHoraBr(vigente.publicado_em)}`,
            vigente.publicado_por_nome && `por ${vigente.publicado_por_nome}`,
            `${vigente.total_aceites} aceite(s)`
        ].filter(Boolean).join(" · "), dados);
        const botoes = elx("div", "doc-botoes", undefined, linha);
        botaoPainel(botoes, "Ler", "fa-book-open")
            .addEventListener("click", () => documentosLeitura.abrir(vigente.tipo, vigente.versao));
        botaoPainel(botoes, "Aceites", "fa-list-check")
            .addEventListener("click", () => abrirAceitesDaVersao(info, vigente));
    } else if (info.tipo !== "cookies") {
        elx("p", "painel-dica", "Enquanto não houver versão publicada, a reserva não pede este documento.", cartao);
    }

    // Rascunho
    if (rascunho) {
        const linha = elx("div", "doc-versao doc-versao-rascunho", undefined, cartao);
        const dados = elx("div", "", undefined, linha);
        elx("strong", "", `Rascunho da versão ${rascunho.versao}`, dados);
        elx("span", "", `Última edição em ${dataHoraBr(rascunho.atualizado_em)}`, dados);
        const botoes = elx("div", "doc-botoes", undefined, linha);
        botaoPainel(botoes, "Editar", "fa-pen-to-square", "btn-painel btn-painel-principal")
            .addEventListener("click", () => abrirEditorDocumento(info, rascunho, vigente));
    } else {
        const botoes = elx("div", "doc-botoes doc-botoes-novo", undefined, cartao);
        const novo = botaoPainel(botoes, vigente ? "Criar nova versão" : "Escrever primeira versão", "fa-plus");
        novo.addEventListener("click", async () => {
            novo.disabled = true;
            const { ok, dados } = await pedirDocumentos("painel/documentos/", {
                method: "POST",
                body: JSON.stringify({ tipo: info.tipo })
            });
            novo.disabled = false;
            if (!ok) {
                avisar(mensagemDeErro(dados, "Não foi possível criar o rascunho."), "erro");
                return;
            }
            abrirEditorDocumento(info, dados, vigente);
        });
        if (vigente) {
            elx("span", "painel-dica", "O rascunho começa com o texto da versão vigente.", botoes);
        }
    }

    // Versões anteriores
    if (anteriores.length) {
        const detalhes = elx("details", "doc-anteriores", undefined, cartao);
        elx("summary", "", `Versões anteriores (${anteriores.length})`, detalhes);
        anteriores.forEach((d) => {
            const linha = elx("div", "doc-versao", undefined, detalhes);
            const dados = elx("div", "", undefined, linha);
            elx("strong", "", `Versão ${d.versao}`, dados);
            elx("span", "", `Publicada em ${dataHoraBr(d.publicado_em)} · ${d.total_aceites} aceite(s)`, dados);
            const botoes = elx("div", "doc-botoes", undefined, linha);
            botaoPainel(botoes, "Ler", "fa-book-open")
                .addEventListener("click", () => documentosLeitura.abrir(d.tipo, d.versao));
            botaoPainel(botoes, "Aceites", "fa-list-check")
                .addEventListener("click", () => abrirAceitesDaVersao(info, d));
        });
    }
}

// ---------- editor do rascunho ----------

function abrirEditorDocumento(info, doc, vigente) {
    const conteudo = abrirModalPainel(`${info.nome}: rascunho da versão ${doc.versao}`, "fa-file-pen");

    const voltar = botaoPainel(elx("div", "acoes-modal-reserva", undefined, conteudo), "Voltar aos documentos", "fa-arrow-left");
    voltar.addEventListener("click", abrirDocumentos);

    const form = elx("form", "form-painel doc-form", undefined, conteudo);

    elx("label", "", "Título", form).htmlFor = "docTitulo";
    const titulo = elx("input", "", undefined, form);
    titulo.id = "docTitulo";
    titulo.maxLength = 200;
    titulo.required = true;
    titulo.value = doc.titulo || "";

    elx("label", "", "O que mudou nesta versão", form).htmlFor = "docResumo";
    const resumo = elx("input", "", undefined, form);
    resumo.id = "docResumo";
    resumo.maxLength = 500;
    resumo.placeholder = vigente ? "Ex.: seção de cancelamento reescrita" : "Ex.: primeira versão";
    resumo.value = doc.resumo_alteracoes || "";
    elx("small", "painel-dica", "Aparece para o cliente quando for pedido um novo aceite.", form);

    const exigeRotulo = elx("label", "painel-opcao", undefined, form);
    const exige = elx("input", "", undefined, exigeRotulo);
    exige.type = "checkbox";
    exige.checked = Boolean(doc.exige_novo_aceite);
    const exigeTexto = elx("span", "", undefined, exigeRotulo);
    elx("strong", "", "A mudança é relevante e exige novo aceite", exigeTexto);
    elx("small", "", "Quem já reservou aceita a versão nova se pedir uma alteração da reserva. " +
        "Deixe desmarcado para correções que não mudam direitos nem obrigações (erros de digitação, contato etc.).", exigeTexto);

    // Só o Regulamento define a regra de cancelamento das reservas novas.
    let regra = null;
    if (info.tipo === "regulamento") {
        elx("label", "", "Regra de cancelamento descrita neste texto", form).htmlFor = "docRegra";
        regra = elx("select", "", undefined, form);
        regra.id = "docRegra";
        [
            ["v1", "v1: grátis até 7 dias antes; depois, taxa de serviço + 20%"],
            ["v2", "v2: multa de 20%, 30%, 40% ou 50%, conforme os dias que faltam"]
        ].forEach(([valor, nome]) => { elx("option", "", nome, regra).value = valor; });
        regra.value = doc.politica_cancelamento || "v1";
        elx("small", "painel-dica", "Ao publicar, as novas reservas do site passam a seguir esta regra. " +
            "Ela precisa ser a mesma que está escrita no texto. Reservas já feitas continuam com a regra da época.", form);
    }

    elx("label", "", "Texto", form).htmlFor = "docConteudo";
    const ajuda = elx("details", "doc-ajuda", undefined, form);
    elx("summary", "", "Como formatar o texto", ajuda);
    const lista = elx("ul", "", undefined, ajuda);
    [
        "# Título, ## Seção, ### Subseção (no começo da linha)",
        "- item de lista, ou 1. item numerado",
        "**palavras em negrito**",
        "Uma linha em branco separa os parágrafos."
    ].forEach((t) => elx("li", "", t, lista));

    const texto = elx("textarea", "doc-texto", undefined, form);
    texto.id = "docConteudo";
    texto.rows = 18;
    texto.value = doc.conteudo || "";
    texto.spellcheck = true;

    const situacao = elx("p", "painel-dica doc-situacao", "", form);
    situacao.setAttribute("aria-live", "polite");

    // Pontos "[A CONFIRMAR" dos rascunhos sugeridos: o servidor não
    // publica enquanto houver algum (mesma contagem de Documento.pontos_a_confirmar).
    const pendencias = elx("p", "doc-pendencias", "", form);
    pendencias.setAttribute("aria-live", "polite");

    const botoes = elx("div", "painel-botoes", undefined, form);
    const salvar = botaoPainel(botoes, "Salvar rascunho", "fa-floppy-disk");
    salvar.type = "submit";
    const previa = botaoPainel(botoes, "Pré-visualizar", "fa-eye");
    const publicar = botaoPainel(botoes, "Publicar", "fa-bullhorn", "btn-painel btn-painel-principal");
    const excluir = botaoPainel(botoes, "Excluir rascunho", "fa-trash", "btn-painel btn-painel-perigo");

    let salvo = JSON.stringify(corpo());
    const alterado = () => JSON.stringify(corpo()) !== salvo;

    function corpo() {
        return {
            titulo: titulo.value.trim(),
            resumo_alteracoes: resumo.value.trim(),
            exige_novo_aceite: exige.checked,
            conteudo: texto.value,
            ...(regra ? { politica_cancelamento: regra.value } : {})
        };
    }

    function pontosAConfirmar() {
        const tudo = `${titulo.value}\n${texto.value}`.toUpperCase();
        return tudo.split("[A CONFIRMAR").length - 1;
    }

    function marcarSituacao() {
        situacao.textContent = alterado() ? "Alterações ainda não salvas." : "Rascunho salvo.";
        const n = pontosAConfirmar();
        pendencias.hidden = n === 0;
        pendencias.textContent = n === 1
            ? "Falta resolver 1 ponto marcado com [A CONFIRMAR]. Ele precisa ser resolvido e a marca apagada antes de publicar."
            : `Faltam resolver ${n} pontos marcados com [A CONFIRMAR]. Eles precisam ser resolvidos e as marcas apagadas antes de publicar.`;
    }
    [titulo, resumo, texto].forEach((c) => c.addEventListener("input", marcarSituacao));
    exige.addEventListener("change", marcarSituacao);
    if (regra) regra.addEventListener("change", marcarSituacao);
    marcarSituacao();

    async function gravar() {
        const { ok, dados } = await pedirDocumentos(`painel/documentos/${doc.id}/`, {
            method: "PATCH",
            body: JSON.stringify(corpo())
        });
        if (!ok) {
            avisar(mensagemDeErro(dados, "Não foi possível salvar o rascunho."), "erro");
            return false;
        }
        doc = dados;
        salvo = JSON.stringify(corpo());
        marcarSituacao();
        return true;
    }

    form.addEventListener("submit", async (evento) => {
        evento.preventDefault();
        salvar.disabled = true;
        if (await gravar()) avisar("Rascunho salvo.", "sucesso");
        salvar.disabled = false;
    });

    previa.addEventListener("click", () => {
        documentosLeitura.mostrar({
            titulo: titulo.value.trim(),
            info: `PRÉVIA · rascunho da versão ${doc.versao} · ainda não publicado`,
            conteudo: texto.value
        });
    });

    publicar.addEventListener("click", async () => {
        if (!titulo.value.trim() || !texto.value.trim()) {
            avisar("Preencha o título e o texto antes de publicar.", "erro");
            return;
        }
        if (pontosAConfirmar() > 0) {
            avisar("O texto ainda tem pontos marcados com [A CONFIRMAR]. Resolva e apague as marcas antes de publicar.", "erro");
            pendencias.scrollIntoView({ behavior: "smooth", block: "center" });
            return;
        }

        const partes = [
            `Publicar a versão ${doc.versao} de "${info.nome}"?`,
            "Depois de publicada, ela não pode ser alterada nem excluída."
        ];
        if (info.tipo !== "cookies") {
            partes.push("As novas reservas passam a pedir o aceite desta versão.");
        }
        if (regra) {
            const antes = vigente ? vigente.politica_cancelamento : "v1";
            partes.push(
                regra.value === antes
                    ? `A regra de cancelamento das novas reservas continua a ${regra.value}.`
                    : `ATENÇÃO: a regra de cancelamento das novas reservas muda agora de ${antes} para ${regra.value}. Confira se o texto descreve a regra ${regra.value}.`
            );
        }
        if (exige.checked && vigente) {
            partes.push("Como a mudança está marcada como relevante, quem já reservou terá de aceitar esta versão ao pedir uma alteração.");
        }

        const sim = await confirmar(partes.join("\n\n"), { ok: "Publicar", cancelar: "Voltar" });
        if (!sim) return;

        publicar.disabled = true;
        if (alterado() && !(await gravar())) {
            publicar.disabled = false;
            return;
        }

        const { ok, dados } = await pedirDocumentos(`painel/documentos/${doc.id}/publicar/`, { method: "POST" });
        publicar.disabled = false;
        if (!ok) {
            avisar(mensagemDeErro(dados, "Não foi possível publicar."), "erro");
            return;
        }
        avisar(`Versão ${dados.versao} publicada.`, "sucesso");
        abrirDocumentos();
    });

    excluir.addEventListener("click", async () => {
        const sim = await confirmar(`Excluir o rascunho da versão ${doc.versao}? O texto do rascunho será perdido.`, {
            ok: "Excluir", cancelar: "Voltar", perigo: true
        });
        if (!sim) return;
        const { ok, dados } = await pedirDocumentos(`painel/documentos/${doc.id}/`, { method: "DELETE" });
        if (!ok) {
            avisar(mensagemDeErro(dados, "Não foi possível excluir o rascunho."), "erro");
            return;
        }
        avisar("Rascunho excluído.", "sucesso");
        abrirDocumentos();
    });
}

// ---------- aceites ----------

async function buscarAceites(filtro) {
    const { ok, dados } = await pedirDocumentos(`painel/aceites/?${filtro}`);
    if (!ok) throw new Error(mensagemDeErro(dados, "Não foi possível carregar os aceites."));
    return dados;
}

async function abrirAceitesDaVersao(info, doc) {
    const conteudo = abrirModalPainel(`Aceites: ${info.nome}, versão ${doc.versao}`, "fa-list-check");
    botaoPainel(elx("div", "acoes-modal-reserva", undefined, conteudo), "Voltar aos documentos", "fa-arrow-left")
        .addEventListener("click", abrirDocumentos);

    const area = elx("div", "", undefined, conteudo);
    area.appendChild(elx("p", "painel-vazio", "Carregando..."));

    let dados;
    try {
        dados = await buscarAceites(`documento=${encodeURIComponent(doc.id)}`);
    } catch (erro) {
        area.replaceChildren(elx("p", "painel-aviso", erro.message));
        return;
    }

    area.replaceChildren();
    if (dados.total > dados.aceites.length) {
        elx("p", "painel-dica", `Mostrando os ${dados.aceites.length} mais recentes de ${dados.total}.`, area);
    }
    tabela(area,
        [{ titulo: "Data" }, { titulo: "Cliente" }, { titulo: "Reserva" }, { titulo: "Tipo" }, { titulo: "Como" }, { titulo: "IP" }],
        dados.aceites.map((a) => [
            dataHoraBr(a.aceito_em), a.cliente_nome, a.codigo_reserva || "—",
            a.natureza_nome, a.origem_nome, a.ip || "—"
        ]),
        "Ninguém aceitou esta versão ainda.");
}

// Lista de aceites com a prova de cada um (janela da reserva e ficha).
function listaDeAceites(pai, aceites, { mostrarReserva = false } = {}) {
    const lista = elx("div", "doc-aceites", undefined, pai);
    aceites.forEach((a) => {
        const item = elx("div", "doc-aceite", undefined, lista);
        const linha = elx("div", "doc-aceite-linha", undefined, item);
        const textos = elx("div", "", undefined, linha);
        elx("strong", "", `${a.documento_nome} · versão ${a.documento_versao}`, textos);
        elx("span", "", [
            `${a.natureza_nome} em ${dataHoraBr(a.aceito_em)}`,
            a.origem_nome,
            mostrarReserva && (a.codigo_reserva ? `reserva ${a.codigo_reserva}` : "sem reserva")
        ].filter(Boolean).join(" · "), textos);
        const ler = botaoPainel(linha, "Ler", "fa-book-open");
        ler.addEventListener("click", () => documentosLeitura.abrir(a.documento_tipo, a.documento_versao));

        const prova = elx("details", "doc-prova", undefined, item);
        elx("summary", "", "Registro do aceite", prova);
        const dl = elx("dl", "", undefined, prova);
        [
            ["IP", a.ip || "não registrado"],
            ["Navegador", a.navegador || "não registrado"],
            ["Registrado por", a.registrado_por_nome || "—"],
            ["Código do texto (SHA-256)", a.hash_conteudo]
        ].forEach(([rotulo, valor]) => {
            elx("dt", "", rotulo, dl);
            elx("dd", "", valor, dl);
        });
    });
    return lista;
}

async function carregarAceitesDaReserva(codigo, box) {
    const aviso = elx("div", "sem-adicionais", "Carregando...", box);
    try {
        const dados = await buscarAceites(`reserva=${encodeURIComponent(codigo)}`);
        aviso.remove();
        if (!dados.aceites.length) {
            elx("div", "sem-adicionais",
                "Nenhum aceite eletrônico registrado nesta reserva (feita antes deste registro, ou pelo painel).", box);
            return;
        }
        listaDeAceites(box, dados.aceites);
    } catch (erro) {
        aviso.textContent = erro.message;
    }
}

async function blocoAceitesDoCliente(pai, clienteId) {
    const bloco = elx("div", "painel-bloco", undefined, pai);
    elx("h3", "", "Documentos aceitos", bloco);
    const aviso = elx("p", "painel-vazio", "Carregando...", bloco);
    try {
        const dados = await buscarAceites(`cliente=${encodeURIComponent(clienteId)}`);
        aviso.remove();
        if (!dados.aceites.length) {
            elx("p", "painel-vazio", "Nenhum aceite eletrônico registrado.", bloco);
            return;
        }
        listaDeAceites(bloco, dados.aceites, { mostrarReserva: true });
    } catch (erro) {
        aviso.textContent = erro.message;
    }
}

window.abrirDocumentos = abrirDocumentos;
window.carregarAceitesDaReserva = carregarAceitesDaReserva;
window.blocoAceitesDoCliente = blocoAceitesDoCliente;
