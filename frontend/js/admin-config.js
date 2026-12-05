// ======================================
// PAINEL: janela de Configurações
//
// Tela inicial com um cartão por seção (com um resumo do que está salvo)
// e as telas: Informações da laje, Valores, Horários, Dias bloqueados,
// Adicionais e Cupons.
//
// Usa fetchAdmin, API_URL (admin.js), avisar/confirmar (avisos.js) e
// elx, lerJson, mensagemDeErro, reaisx, dataBr, hojeIso (admin-extra.js).
// Todo texto vindo do servidor entra com textContent (nunca innerHTML).
// ======================================

const URL_CONFIG = () => `${API_URL}/configuracao-laje/reserva/`;

const SECOES_CONFIG = [
    {
        chave: "informacoes", titulo: "Informações da Laje", icone: "fa-house",
        descricao: "Nome, telefone, e-mail e endereço", abrir: () => abrirInformacoesLaje()
    },
    {
        chave: "valores", titulo: "Valores da Reserva", icone: "fa-money-bill-wave",
        descricao: "Valor da festa e da hora extra", abrir: () => abrirValoresReserva()
    },
    {
        chave: "horarios", titulo: "Horários", icone: "fa-clock",
        descricao: "Quando a festa pode começar e terminar", abrir: () => abrirHorarios()
    },
    {
        chave: "dias", titulo: "Dias Bloqueados", icone: "fa-calendar-xmark",
        descricao: "Datas em que a laje não aluga", abrir: () => abrirDiasBloqueados()
    },
    {
        chave: "adicionais", titulo: "Adicionais", icone: "fa-champagne-glasses",
        descricao: "Serviços extras oferecidos na reserva", abrir: () => abrirAdicionais()
    },
    {
        chave: "cupons", titulo: "Cupons", icone: "fa-ticket",
        descricao: "Códigos de desconto", abrir: () => abrirCupons()
    }
];

function hora5(valor, padrao) {
    return String(valor || padrao || "").slice(0, 5);
}

function icone(classe, pai) {
    const i = elx("i", `fa-solid ${classe}`, undefined, pai);
    i.setAttribute("aria-hidden", "true");
    return i;
}

function botaoCfg(texto, classe, iconeClasse, pai) {
    const b = elx("button", classe, undefined, pai);
    b.type = "button";
    if (iconeClasse) icone(iconeClasse, b);
    if (texto) elx("span", "", texto, b);
    return b;
}

function textoDoBotao(botao, texto) {
    const span = botao.querySelector("span");
    if (span) span.textContent = texto;
}

async function pedirConfig(url, opcoes) {
    const resposta = await fetchAdmin(url, opcoes);
    const dados = await lerJson(resposta);
    return { ok: resposta.ok, status: resposta.status, dados };
}

// Campo com rótulo. Devolve o input/select/textarea.
function campoCfg(pai, { rotulo, id, tipo = "text", tag = "input", ajuda, largo, ...atributos }) {
    const caixa = elx("div", "cfg-campo" + (largo ? " cfg-campo-largo" : ""), undefined, pai);
    const label = elx("label", "", rotulo, caixa);
    label.htmlFor = id;
    const entrada = elx(tag, "", undefined, caixa);
    entrada.id = id;
    if (tag === "input") entrada.type = tipo;
    Object.entries(atributos).forEach(([nome, valor]) => entrada.setAttribute(nome, valor));
    if (ajuda) elx("small", "cfg-ajuda", ajuda, caixa);
    return entrada;
}

// Moldura de uma tela: cabeçalho com voltar, ícone, título e descrição.
function telaConfig(chave, descricao) {
    const secao = SECOES_CONFIG.find((s) => s.chave === chave);
    const conteudo = document.getElementById("conteudoConfiguracoes");
    if (!conteudo) return null;
    conteudo.replaceChildren();
    conteudo.dataset.tela = chave;

    const topo = elx("div", "cfg-topo", undefined, conteudo);
    const voltar = botaoCfg("Configurações", "btn-voltar-config", "fa-arrow-left", topo);
    voltar.setAttribute("aria-label", "Voltar para as configurações");
    voltar.addEventListener("click", voltarConfiguracoes);

    const titulo = elx("div", `cfg-titulo cfg-cor-${chave}`, undefined, topo);
    icone(`${secao.icone} cfg-titulo-icone`, titulo);
    const textos = elx("div", "", undefined, titulo);
    elx("h2", "", secao.titulo, textos);
    elx("p", "", descricao || secao.descricao, textos);

    return conteudo;
}

function painelCfg(pai, titulo, iconeClasse) {
    const painel = elx("section", "cfg-painel", undefined, pai);
    if (titulo) {
        const h = elx("h3", "cfg-painel-titulo", undefined, painel);
        if (iconeClasse) icone(iconeClasse, h);
        elx("span", "", titulo, h);
    }
    return painel;
}

function rodapeCfg(painel, texto, iconeClasse = "fa-floppy-disk") {
    const rodape = elx("div", "cfg-rodape", undefined, painel);
    const salvar = botaoCfg(texto, "btn-salvar-config", iconeClasse, rodape);
    return { rodape, salvar };
}

async function comBotaoOcupado(botao, textoOcupado, acao) {
    const original = botao.querySelector("span")?.textContent;
    botao.disabled = true;
    textoDoBotao(botao, textoOcupado);
    try {
        return await acao();
    } finally {
        botao.disabled = false;
        textoDoBotao(botao, original);
    }
}

function listaVaziaCfg(lista, iconeClasse, texto) {
    lista.replaceChildren();
    const vazio = elx("div", "cfg-vazio", undefined, lista);
    icone(iconeClasse, vazio);
    elx("p", "", texto, vazio);
}

function seloCfg(texto, tipo, pai) {
    return elx("span", `cfg-selo cfg-selo-${tipo}`, texto, pai);
}

// ---------- TELA INICIAL ----------

function abrirConfiguracoes() {
    const modal = document.getElementById("modalConfiguracoes");
    if (modal) modal.style.display = "flex";
    voltarConfiguracoes();
}

function fecharConfiguracoes() {
    const modal = document.getElementById("modalConfiguracoes");
    if (modal) modal.style.display = "none";
}

function voltarConfiguracoes() {
    const conteudo = document.getElementById("conteudoConfiguracoes");
    if (!conteudo) return;
    conteudo.replaceChildren();
    conteudo.dataset.tela = "inicio";

    const topo = elx("div", "cfg-inicio-topo", undefined, conteudo);
    icone("fa-gear cfg-inicio-icone", topo);
    const textos = elx("div", "", undefined, topo);
    elx("span", "modal-subtitulo", "Administração", textos);
    elx("h2", "", "Configurações", textos);
    elx("p", "", "Escolha o que deseja ajustar. As mudanças valem para as próximas reservas.", textos);

    const grade = elx("div", "grid-configuracoes", undefined, conteudo);
    const resumos = {};

    SECOES_CONFIG.forEach((secao) => {
        const card = elx("button", `card-configuracao cfg-cor-${secao.chave}`, undefined, grade);
        card.type = "button";
        icone(secao.icone, card);
        const texto = elx("div", "card-configuracao-texto", undefined, card);
        elx("strong", "", secao.titulo, texto);
        elx("span", "", secao.descricao, texto);
        resumos[secao.chave] = elx("em", "cfg-resumo cfg-carregando", "Carregando…", texto);
        icone("fa-chevron-right card-configuracao-seta", card);
        card.addEventListener("click", secao.abrir);
    });

    carregarResumosConfig(resumos);
}

async function carregarResumosConfig(resumos) {
    const escrever = (chave, texto) => {
        const alvo = resumos[chave];
        if (!alvo || !alvo.isConnected) return;
        alvo.classList.remove("cfg-carregando");
        alvo.textContent = texto;
    };

    const [config, dias, adicionais, cupons] = await Promise.all([
        pedirConfig(URL_CONFIG()).catch(() => null),
        pedirConfig(`${API_URL}/dias-bloqueados/`).catch(() => null),
        pedirConfig(`${API_URL}/adicionais/`).catch(() => null),
        pedirConfig(`${API_URL}/cupons/`).catch(() => null)
    ]);

    if (config?.ok) {
        const c = config.dados;
        const contatos = [c.telefone, c.email_contato].filter(Boolean);
        escrever("informacoes", contatos.length ? contatos.join(" · ") : "Contato ainda não preenchido");
        escrever("valores", `${reaisx(c.valor_base)} · hora extra ${reaisx(c.valor_hora_extra)}`);
        escrever("horarios", `Início das ${hora5(c.hora_inicio_minima, "08:00")} às ${hora5(c.hora_inicio_maxima, "21:00")}`);
    } else {
        ["informacoes", "valores", "horarios"].forEach((k) => escrever(k, "Não foi possível carregar"));
    }

    if (dias?.ok && Array.isArray(dias.dados)) {
        const futuras = dias.dados.filter((d) => d.data >= hojeIso()).length;
        escrever("dias", futuras ? `${futuras} data(s) bloqueada(s) por vir` : "Nenhuma data bloqueada por vir");
    } else {
        escrever("dias", "Não foi possível carregar");
    }

    if (adicionais?.ok && Array.isArray(adicionais.dados)) {
        const ativos = adicionais.dados.filter((a) => a.ativo).length;
        escrever("adicionais", `${ativos} ativo(s) de ${adicionais.dados.length}`);
    } else {
        escrever("adicionais", "Não foi possível carregar");
    }

    if (cupons?.ok && Array.isArray(cupons.dados)) {
        const ativos = cupons.dados.filter((c) => c.ativo).length;
        escrever("cupons", `${ativos} ativo(s) de ${cupons.dados.length}`);
    } else {
        escrever("cupons", "Não foi possível carregar");
    }
}

// ---------- INFORMAÇÕES DA LAJE ----------

function abrirInformacoesLaje() {
    const conteudo = telaConfig("informacoes", "Esses dados aparecem no rodapé de todos os e-mails enviados aos clientes.");
    if (!conteudo) return;

    const colunas = elx("div", "cfg-colunas", undefined, conteudo);
    const painel = painelCfg(colunas, "Dados de contato", "fa-address-card");
    const grade = elx("div", "cfg-grade", undefined, painel);

    const nome = campoCfg(grade, { rotulo: "Nome", id: "configNomeLaje", maxlength: "100", largo: true });
    const telefone = campoCfg(grade, { rotulo: "Telefone / WhatsApp", id: "configTelefoneLaje", tipo: "tel", maxlength: "20", placeholder: "(21) 99999-0000" });
    const email = campoCfg(grade, { rotulo: "E-mail de contato", id: "configEmailLaje", tipo: "email", maxlength: "254", placeholder: "contato@exemplo.com" });
    const endereco = campoCfg(grade, { rotulo: "Endereço", id: "configEnderecoLaje", maxlength: "255", placeholder: "Rua, número, bairro, cidade", largo: true });

    const { salvar } = rodapeCfg(painel, "Salvar informações");
    salvar.addEventListener("click", () => salvarInformacoesLaje(salvar));

    // Prévia do rodapé do e-mail
    const previa = painelCfg(colunas, "Como aparece no e-mail", "fa-envelope-open-text");
    previa.classList.add("cfg-previa");
    const assinatura = elx("pre", "cfg-assinatura", "", previa);
    elx("p", "cfg-ajuda", "Campos vazios não aparecem.", previa);

    const atualizarPrevia = () => {
        const linhas = ["--", nome.value.trim() || "Laje do Modesto"];
        if (telefone.value.trim()) linhas.push(`Telefone / WhatsApp: ${telefone.value.trim()}`);
        if (email.value.trim()) linhas.push(`E-mail: ${email.value.trim()}`);
        if (endereco.value.trim()) linhas.push(`Endereço: ${endereco.value.trim()}`);
        assinatura.textContent = linhas.join("\n");
    };
    [nome, telefone, email, endereco].forEach((c) => c.addEventListener("input", atualizarPrevia));

    (async () => {
        try {
            const { ok, dados } = await pedirConfig(URL_CONFIG());
            if (!ok) throw new Error();
            nome.value = dados.nome_laje || "Laje do Modesto";
            telefone.value = dados.telefone || "";
            email.value = dados.email_contato || "";
            endereco.value = dados.endereco || "";
        } catch {
            avisar("Não foi possível carregar as informações atuais.", "erro");
        }
        atualizarPrevia();
    })();
}

async function salvarInformacoesLaje(botao) {
    const valor = (id) => document.getElementById(id)?.value.trim() || "";
    const nome = valor("configNomeLaje");
    const email = valor("configEmailLaje");

    if (!nome) {
        avisar("Informe o nome da laje.", "erro");
        return;
    }
    if (email && !document.getElementById("configEmailLaje").checkValidity()) {
        avisar("Informe um e-mail válido.", "erro");
        return;
    }

    const enviar = async () => {
        try {
            const { ok, dados } = await pedirConfig(URL_CONFIG(), {
                method: "PUT",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    nome_laje: nome,
                    telefone: valor("configTelefoneLaje"),
                    email_contato: email,
                    endereco: valor("configEnderecoLaje")
                })
            });
            if (!ok) {
                avisar(mensagemDeErro(dados, "Não foi possível salvar as informações."), "erro");
                return;
            }
            avisar("Informações da laje salvas!", "sucesso");
        } catch {
            avisar("Não foi possível conectar ao servidor.", "erro");
        }
    };

    if (botao) await comBotaoOcupado(botao, "Salvando…", enviar);
    else await enviar();
}

// ---------- VALORES DA RESERVA ----------

function abrirValoresReserva() {
    const conteudo = telaConfig("valores", "Valores usados no cálculo das próximas reservas. Reservas já feitas não mudam.");
    if (!conteudo) return;

    const colunas = elx("div", "cfg-colunas", undefined, conteudo);
    const painel = painelCfg(colunas, "Valores", "fa-tags");
    const grade = elx("div", "cfg-grade", undefined, painel);

    const base = campoCfg(grade, {
        rotulo: "Valor da festa (8 horas)", id: "configValorBase", tipo: "number",
        min: "0", step: "0.01", inputmode: "decimal", placeholder: "0,00"
    });
    const extra = campoCfg(grade, {
        rotulo: "Valor de cada hora extra", id: "configValorHoraExtra", tipo: "number",
        min: "0", step: "0.01", inputmode: "decimal", placeholder: "0,00"
    });

    const { salvar } = rodapeCfg(painel, "Salvar valores");
    salvar.addEventListener("click", () => salvarValoresReserva(salvar));

    const simulacao = painelCfg(colunas, "Simulação", "fa-calculator");
    simulacao.classList.add("cfg-previa");
    const tabela = elx("div", "cfg-simulacao", undefined, simulacao);
    elx("p", "cfg-ajuda", "Sem adicionais e sem cupom.", simulacao);

    const atualizar = () => {
        tabela.replaceChildren();
        const vb = Number(base.value) || 0;
        const vh = Number(extra.value) || 0;
        [0, 1, 2, 4].forEach((h) => {
            const linha = elx("div", "cfg-simulacao-linha", undefined, tabela);
            elx("span", "", h ? `${8 + h} horas (${h} extra${h > 1 ? "s" : ""})` : "8 horas", linha);
            elx("strong", "", reaisx(vb + vh * h), linha);
        });
    };
    [base, extra].forEach((c) => c.addEventListener("input", atualizar));

    carregarValoresReserva().then(atualizar);
}

async function carregarValoresReserva() {
    try {
        const { ok, dados } = await pedirConfig(URL_CONFIG());
        if (!ok) throw new Error();
        const base = document.getElementById("configValorBase");
        const extra = document.getElementById("configValorHoraExtra");
        if (base) base.value = Number(dados.valor_base).toFixed(2);
        if (extra) extra.value = Number(dados.valor_hora_extra).toFixed(2);
    } catch {
        avisar("Não foi possível carregar os valores atuais.", "erro");
    }
}

async function salvarValoresReserva(botao) {
    const valorBase = parseFloat(document.getElementById("configValorBase").value);
    const valorHoraExtra = parseFloat(document.getElementById("configValorHoraExtra").value);

    if (isNaN(valorBase) || isNaN(valorHoraExtra)) {
        avisar("Preencha todos os valores corretamente.", "erro");
        return;
    }
    if (valorBase < 0 || valorHoraExtra < 0) {
        avisar("Os valores não podem ser negativos.", "erro");
        return;
    }

    const enviar = async () => {
        try {
            const { ok, dados } = await pedirConfig(URL_CONFIG(), {
                method: "PUT",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ valor_base: valorBase, valor_hora_extra: valorHoraExtra })
            });
            if (!ok) {
                avisar(mensagemDeErro(dados, "Não foi possível salvar os valores."), "erro");
                return;
            }
            avisar("Valores da reserva atualizados!", "sucesso");
        } catch {
            avisar("Não foi possível conectar ao servidor.", "erro");
        }
    };

    if (botao) await comBotaoOcupado(botao, "Salvando…", enviar);
    else await enviar();
}

// ---------- HORÁRIOS ----------

function abrirHorarios() {
    const conteudo = telaConfig("horarios", "A festa tem 8 horas, mais as horas extras. Reservas já feitas não mudam.");
    if (!conteudo) return;

    const colunas = elx("div", "cfg-colunas", undefined, conteudo);
    const painel = painelCfg(colunas, "Horários de início", "fa-clock");
    const grade = elx("div", "cfg-grade", undefined, painel);

    function seletor(rotulo, de, ate, id, ajuda) {
        const s = campoCfg(grade, { rotulo, id, tag: "select", ajuda });
        for (let h = de; h <= ate; h++) {
            const t = `${String(h).padStart(2, "0")}:00`;
            elx("option", "", t, s).value = t;
        }
        return s;
    }

    const primeira = seletor("Primeiro horário de início", 0, 23, "cfgHoraPrimeira");
    const ultima = seletor("Último horário de início", 0, 23, "cfgHoraUltima");
    const limite = seletor("Hora máxima para terminar", 0, 12, "cfgHoraLimite", "No dia seguinte à festa.");

    const { salvar } = rodapeCfg(painel, "Salvar horários");

    const previa = painelCfg(colunas, "Na prática", "fa-lightbulb");
    previa.classList.add("cfg-previa");
    const exemplo = elx("p", "cfg-exemplo", "", previa);
    const exemploCedo = elx("p", "cfg-exemplo", "", previa);

    function atualizarExemplo() {
        const p = parseInt(primeira.value, 10);
        const u = parseInt(ultima.value, 10);
        const lim = parseInt(limite.value, 10);
        const fim = (u + 8) % 24;
        const extras = 24 + lim - (u + 8);
        exemplo.classList.toggle("cfg-exemplo-alerta", extras < 0 || p > u);
        if (p > u) {
            exemplo.textContent = "O primeiro horário está depois do último.";
            exemploCedo.textContent = "";
            return;
        }
        exemplo.textContent = extras < 0
            ? "Começando no último horário, as 8 horas passariam do limite."
            : `Quem começar às ${ultima.value} termina às ${String(fim).padStart(2, "0")}:00 e ` +
              (extras ? `pode contratar até ${extras} hora(s) extra(s).` : "não pode contratar horas extras.");
        exemploCedo.textContent = `Quem começar às ${primeira.value} termina às ${String((p + 8) % 24).padStart(2, "0")}:00.`;
    }

    [primeira, ultima, limite].forEach((s) => s.addEventListener("change", atualizarExemplo));

    salvar.addEventListener("click", () => comBotaoOcupado(salvar, "Salvando…", async () => {
        try {
            const { ok, dados } = await pedirConfig(URL_CONFIG(), {
                method: "PUT",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    hora_inicio_minima: primeira.value,
                    hora_inicio_maxima: ultima.value,
                    hora_limite_fim: limite.value
                })
            });
            if (ok) avisar("Horários salvos!", "sucesso");
            else avisar(mensagemDeErro(dados, "Não foi possível salvar."), "erro");
        } catch {
            avisar("Não foi possível conectar ao servidor.", "erro");
        }
    }));

    (async () => {
        try {
            const { ok, dados } = await pedirConfig(URL_CONFIG());
            if (!ok) throw new Error();
            primeira.value = hora5(dados.hora_inicio_minima, "08:00");
            ultima.value = hora5(dados.hora_inicio_maxima, "21:00");
            limite.value = hora5(dados.hora_limite_fim, "05:00");
        } catch {
            avisar("Não foi possível carregar os horários atuais.", "erro");
        }
        atualizarExemplo();
    })();
}

// ---------- DIAS BLOQUEADOS ----------

async function abrirDiasBloqueados() {
    const modal = document.getElementById("modalConfiguracoes");
    if (modal) modal.style.display = "flex";

    const conteudo = telaConfig("dias", "Nessas datas o site não aceita reservas.");
    if (!conteudo) return;

    const colunas = elx("div", "cfg-colunas cfg-colunas-lista", undefined, conteudo);
    const painel = painelCfg(colunas, "Bloquear uma data", "fa-lock");
    const grade = elx("div", "cfg-grade cfg-grade-uma", undefined, painel);
    const data = campoCfg(grade, { rotulo: "Data", id: "dataBloqueio", tipo: "date", required: "", min: hojeIso() });
    campoCfg(grade, { rotulo: "Motivo (opcional)", id: "motivoBloqueio", maxlength: "255", placeholder: "Ex.: manutenção ou evento particular" });
    data.addEventListener("keydown", (e) => { if (e.key === "Enter") salvarDiaBloqueado(); });

    const { salvar } = rodapeCfg(painel, "Bloquear data", "fa-lock");
    salvar.addEventListener("click", () => comBotaoOcupado(salvar, "Bloqueando…", salvarDiaBloqueado));

    const listaPainel = painelCfg(colunas, "Datas bloqueadas", "fa-calendar-days");
    const lista = elx("div", "cfg-lista", "Carregando datas…", listaPainel);
    lista.id = "listaDiasBloqueados";

    await carregarDiasBloqueados();
}

async function carregarDiasBloqueados() {
    const lista = document.getElementById("listaDiasBloqueados");
    if (!lista) return;

    try {
        const { ok, dados } = await pedirConfig(`${API_URL}/dias-bloqueados/`);
        if (!ok || !Array.isArray(dados)) throw new Error();

        if (!dados.length) {
            listaVaziaCfg(lista, "fa-calendar-check", "Nenhuma data bloqueada.");
            return;
        }

        const hoje = hojeIso();
        const futuras = dados.filter((d) => d.data >= hoje);
        const passadas = dados.filter((d) => d.data < hoje).reverse();
        lista.replaceChildren();

        const desenhar = (dia, passada) => {
            const item = elx("div", "cfg-item" + (passada ? " cfg-item-apagado" : ""), undefined, lista);
            const quando = new Date(dia.data + "T12:00:00");
            const calendario = elx("div", "cfg-data", undefined, item);
            elx("strong", "", String(quando.getDate()).padStart(2, "0"), calendario);
            elx("span", "", quando.toLocaleDateString("pt-BR", { month: "short" }).replace(".", ""), calendario);

            const info = elx("div", "cfg-item-info", undefined, item);
            const semana = quando.toLocaleDateString("pt-BR", { weekday: "long" });
            elx("strong", "", `${semana.charAt(0).toUpperCase() + semana.slice(1)}, ${dataBr(dia.data)}`, info);
            elx("span", "", dia.motivo || "Sem motivo informado", info);

            const acoes = elx("div", "cfg-item-acoes", undefined, item);
            if (passada) seloCfg("Já passou", "neutro", acoes);
            const remover = botaoCfg("", "cfg-icone-btn cfg-perigo", "fa-trash-can", acoes);
            remover.title = "Remover bloqueio";
            remover.setAttribute("aria-label", `Remover bloqueio de ${dataBr(dia.data)}`);
            remover.addEventListener("click", () => excluirDiaBloqueado(dia.id));
        };

        futuras.forEach((d) => desenhar(d, false));
        if (passadas.length) {
            elx("p", "cfg-lista-separador", "Datas que já passaram", lista);
            passadas.forEach((d) => desenhar(d, true));
        }
    } catch {
        listaVaziaCfg(lista, "fa-triangle-exclamation", "Não foi possível carregar as datas bloqueadas.");
    }
}

async function salvarDiaBloqueado() {
    const campoData = document.getElementById("dataBloqueio");
    const campoMotivo = document.getElementById("motivoBloqueio");

    if (!campoData.value) {
        avisar("Selecione a data que deseja bloquear.", "erro");
        return;
    }

    try {
        const { ok, dados } = await pedirConfig(`${API_URL}/dias-bloqueados/`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ data: campoData.value, motivo: campoMotivo.value.trim() })
        });

        if (!ok) {
            avisar(dados?.data
                ? "Não foi possível bloquear essa data. Ela pode já estar cadastrada."
                : mensagemDeErro(dados, "Erro ao cadastrar o bloqueio."), "erro");
            return;
        }

        avisar("Dia bloqueado!", "sucesso");
        campoData.value = "";
        campoMotivo.value = "";
        await carregarDiasBloqueados();
    } catch {
        avisar("Não foi possível conectar ao servidor.", "erro");
    }
}

async function excluirDiaBloqueado(id) {
    const confirmado = await confirmar(
        "Remover este bloqueio? A data volta a aceitar reservas.",
        { ok: "Remover", perigo: true }
    );
    if (!confirmado) return;

    try {
        const resposta = await fetchAdmin(`${API_URL}/dias-bloqueados/${id}/`, { method: "DELETE" });
        if (!resposta.ok) throw new Error();
        avisar("Bloqueio removido!", "sucesso");
        await carregarDiasBloqueados();
    } catch {
        avisar("Não foi possível remover o bloqueio.", "erro");
    }
}

// ---------- ADICIONAIS ----------

let adicionalEmEdicao = null;

function abrirAdicionais() {
    adicionalEmEdicao = null;
    const conteudo = telaConfig("adicionais", "Serviços extras que o cliente pode escolher na reserva.");
    if (!conteudo) return;

    const colunas = elx("div", "cfg-colunas cfg-colunas-lista", undefined, conteudo);
    const painel = painelCfg(colunas, "Novo adicional", "fa-plus");
    painel.id = "painelAdicional";
    const grade = elx("div", "cfg-grade cfg-grade-uma", undefined, painel);
    campoCfg(grade, { rotulo: "Nome", id: "adicionalNome", maxlength: "100", placeholder: "Ex.: Churrasqueira" });
    campoCfg(grade, { rotulo: "Descrição (opcional)", id: "adicionalDescricao", tag: "textarea", rows: "3", placeholder: "O que está incluído" });
    campoCfg(grade, { rotulo: "Valor (R$)", id: "adicionalValor", tipo: "number", min: "0", step: "0.01", inputmode: "decimal", placeholder: "0,00" });

    const { rodape, salvar } = rodapeCfg(painel, "Salvar adicional");
    salvar.id = "btnSalvarAdicional";
    salvar.addEventListener("click", () => comBotaoOcupado(salvar, "Salvando…", salvarAdicional));
    const cancelar = botaoCfg("Cancelar edição", "cfg-btn-secundario", "fa-xmark", rodape);
    cancelar.id = "btnCancelarAdicional";
    cancelar.hidden = true;
    cancelar.addEventListener("click", () => limparFormAdicional());
    rodape.prepend(cancelar);

    const listaPainel = painelCfg(colunas, "Adicionais cadastrados", "fa-list");
    const lista = elx("div", "cfg-lista", "Carregando adicionais…", listaPainel);
    lista.id = "listaAdicionais";

    carregarAdicionais();
}

function limparFormAdicional() {
    adicionalEmEdicao = null;
    ["adicionalNome", "adicionalDescricao", "adicionalValor"].forEach((id) => {
        const c = document.getElementById(id);
        if (c) c.value = "";
    });
    const titulo = document.querySelector("#painelAdicional .cfg-painel-titulo span");
    if (titulo) titulo.textContent = "Novo adicional";
    const salvar = document.getElementById("btnSalvarAdicional");
    if (salvar) textoDoBotao(salvar, "Salvar adicional");
    const cancelar = document.getElementById("btnCancelarAdicional");
    if (cancelar) cancelar.hidden = true;
    document.getElementById("painelAdicional")?.classList.remove("cfg-editando");
}

async function carregarAdicionais() {
    const lista = document.getElementById("listaAdicionais");
    if (!lista) return;

    try {
        const { ok, dados } = await pedirConfig(`${API_URL}/adicionais/`);
        if (!ok || !Array.isArray(dados)) throw new Error();

        if (!dados.length) {
            listaVaziaCfg(lista, "fa-champagne-glasses", "Nenhum adicional cadastrado.");
            return;
        }

        lista.replaceChildren();
        dados.forEach((adicional) => {
            const item = elx("div", "cfg-item" + (adicional.ativo ? "" : " cfg-item-apagado"), undefined, lista);
            const info = elx("div", "cfg-item-info", undefined, item);
            const linha = elx("div", "cfg-item-linha", undefined, info);
            elx("strong", "", adicional.nome, linha);
            seloCfg(adicional.ativo ? "Ativo" : "Inativo", adicional.ativo ? "ativo" : "neutro", linha);
            elx("span", "", adicional.descricao || "Sem descrição", info);

            elx("strong", "cfg-preco", reaisx(adicional.valor), item);

            const acoes = elx("div", "cfg-item-acoes", undefined, item);
            const editar = botaoCfg("", "cfg-icone-btn", "fa-pen", acoes);
            editar.title = "Editar";
            editar.setAttribute("aria-label", `Editar ${adicional.nome}`);
            editar.addEventListener("click", () => editarAdicional(adicional));

            const status = botaoCfg("", "cfg-icone-btn", adicional.ativo ? "fa-eye-slash" : "fa-eye", acoes);
            status.title = adicional.ativo ? "Desativar (some do site)" : "Ativar (volta ao site)";
            status.setAttribute("aria-label", `${adicional.ativo ? "Desativar" : "Ativar"} ${adicional.nome}`);
            status.addEventListener("click", () => alterarStatusAdicional(adicional));

            const excluir = botaoCfg("", "cfg-icone-btn cfg-perigo", "fa-trash-can", acoes);
            excluir.title = "Excluir";
            excluir.setAttribute("aria-label", `Excluir ${adicional.nome}`);
            excluir.addEventListener("click", () => excluirAdicional(adicional));
        });
    } catch {
        listaVaziaCfg(lista, "fa-triangle-exclamation", "Não foi possível carregar os adicionais.");
    }
}

function editarAdicional(adicional) {
    adicionalEmEdicao = Number(adicional.id);
    document.getElementById("adicionalNome").value = adicional.nome || "";
    document.getElementById("adicionalDescricao").value = adicional.descricao || "";
    document.getElementById("adicionalValor").value = Number(adicional.valor).toFixed(2);

    const painel = document.getElementById("painelAdicional");
    painel?.classList.add("cfg-editando");
    const titulo = painel?.querySelector(".cfg-painel-titulo span");
    if (titulo) titulo.textContent = `Editando: ${adicional.nome}`;
    const salvar = document.getElementById("btnSalvarAdicional");
    if (salvar) textoDoBotao(salvar, "Salvar alterações");
    const cancelar = document.getElementById("btnCancelarAdicional");
    if (cancelar) cancelar.hidden = false;

    painel?.scrollIntoView({ behavior: "smooth", block: "start" });
    document.getElementById("adicionalNome").focus({ preventScroll: true });
}

async function salvarAdicional() {
    const nome = document.getElementById("adicionalNome").value.trim();
    const descricao = document.getElementById("adicionalDescricao").value.trim();
    const valor = document.getElementById("adicionalValor").value;

    if (!nome) {
        avisar("Informe o nome do adicional.", "erro");
        return;
    }
    if (valor === "" || !Number.isFinite(Number(valor)) || Number(valor) < 0) {
        avisar("Informe um valor válido para o adicional.", "erro");
        return;
    }

    const editando = adicionalEmEdicao !== null;
    const corpo = { nome, descricao, valor: Number(valor).toFixed(2) };
    if (!editando) corpo.ativo = true;

    try {
        const { ok, dados } = await pedirConfig(
            editando ? `${API_URL}/adicionais/${adicionalEmEdicao}/` : `${API_URL}/adicionais/`,
            {
                method: editando ? "PATCH" : "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(corpo)
            }
        );
        if (!ok) {
            avisar(mensagemDeErro(dados, "Não foi possível salvar o adicional."), "erro");
            return;
        }
        avisar(editando ? "Adicional atualizado!" : "Adicional cadastrado!", "sucesso");
        limparFormAdicional();
        await carregarAdicionais();
    } catch {
        avisar("Não foi possível conectar ao servidor.", "erro");
    }
}

async function alterarStatusAdicional(adicional) {
    const novoStatus = !adicional.ativo;
    const confirmado = await confirmar(novoStatus
        ? `Ativar "${adicional.nome}"? Ele volta a aparecer no site.`
        : `Desativar "${adicional.nome}"? Ele deixa de aparecer no site, mas as reservas que já o têm não mudam.`);
    if (!confirmado) return;

    try {
        const { ok, dados } = await pedirConfig(`${API_URL}/adicionais/${adicional.id}/`, {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ ativo: novoStatus })
        });
        if (!ok) {
            avisar(mensagemDeErro(dados, "Não foi possível alterar o adicional."), "erro");
            return;
        }
        avisar(`Adicional ${novoStatus ? "ativado" : "desativado"}!`, "sucesso");
        await carregarAdicionais();
    } catch {
        avisar("Não foi possível conectar ao servidor.", "erro");
    }
}

async function excluirAdicional(adicional) {
    const confirmado = await confirmar(
        `Excluir o adicional "${adicional.nome}"? Essa ação não pode ser desfeita. ` +
        "Se ele já foi usado em reservas, prefira desativar.",
        { ok: "Excluir", perigo: true }
    );
    if (!confirmado) return;

    try {
        const resposta = await fetchAdmin(`${API_URL}/adicionais/${adicional.id}/`, { method: "DELETE" });
        if (!resposta.ok) {
            const dados = await lerJson(resposta);
            avisar(mensagemDeErro(dados, "Não foi possível excluir. Tente desativar o adicional."), "erro");
            return;
        }
        if (adicionalEmEdicao === Number(adicional.id)) limparFormAdicional();
        avisar("Adicional excluído!", "sucesso");
        await carregarAdicionais();
    } catch {
        avisar("Não foi possível conectar ao servidor.", "erro");
    }
}

// ---------- CUPONS ----------

function abrirCupons() {
    const conteudo = telaConfig("cupons", "Códigos que o cliente digita na reserva para ganhar desconto.");
    if (!conteudo) return;

    const colunas = elx("div", "cfg-colunas cfg-colunas-lista", undefined, conteudo);
    const painel = painelCfg(colunas, "Novo cupom", "fa-plus");
    painel.id = "painelCupom";
    const grade = elx("div", "cfg-grade", undefined, painel);

    const codigo = campoCfg(grade, { rotulo: "Código", id: "cupomCodigo", maxlength: "50", placeholder: "Ex.: LAJE10", autocapitalize: "characters", largo: true });
    codigo.addEventListener("input", () => { codigo.value = codigo.value.toUpperCase(); });

    const tipo = campoCfg(grade, { rotulo: "Tipo de desconto", id: "cupomTipo", tag: "select" });
    elx("option", "", "Percentual (%)", tipo).value = "percentual";
    elx("option", "", "Valor fixo (R$)", tipo).value = "fixo";

    campoCfg(grade, { rotulo: "Desconto", id: "cupomValor", tipo: "number", min: "0.01", step: "0.01", inputmode: "decimal", placeholder: "Ex.: 10" });
    campoCfg(grade, { rotulo: "Limite de usos", id: "cupomUsoMaximo", tipo: "number", min: "1", step: "1", inputmode: "numeric", placeholder: "Ex.: 50", largo: true });
    campoCfg(grade, { rotulo: "Válido de", id: "cupomInicio", tipo: "date" });
    campoCfg(grade, { rotulo: "Válido até", id: "cupomFim", tipo: "date" });

    const idEdicao = elx("input", "", undefined, painel);
    idEdicao.type = "hidden";
    idEdicao.id = "cupomIdEdicao";

    elx("p", "cfg-ajuda", "O cupom vale para compras feitas entre essas datas (a data da compra, não a da festa).", painel);

    const { rodape, salvar } = rodapeCfg(painel, "Salvar cupom");
    salvar.id = "btnSalvarCupom";
    salvar.addEventListener("click", () => comBotaoOcupado(salvar, "Salvando…", salvarCupom));
    const cancelar = botaoCfg("Cancelar edição", "cfg-btn-secundario", "fa-xmark", rodape);
    cancelar.id = "btnCancelarCupom";
    cancelar.hidden = true;
    cancelar.addEventListener("click", () => limparFormCupom());
    rodape.prepend(cancelar);

    const listaPainel = painelCfg(colunas, "Cupons cadastrados", "fa-list");
    const lista = elx("div", "cfg-lista", "Carregando cupons…", listaPainel);
    lista.id = "listaCupons";

    carregarCupons();
}

function limparFormCupom() {
    ["cupomCodigo", "cupomValor", "cupomUsoMaximo", "cupomInicio", "cupomFim", "cupomIdEdicao"].forEach((id) => {
        const c = document.getElementById(id);
        if (c) c.value = "";
    });
    const tipo = document.getElementById("cupomTipo");
    if (tipo) tipo.value = "percentual";
    const painel = document.getElementById("painelCupom");
    painel?.classList.remove("cfg-editando");
    const titulo = painel?.querySelector(".cfg-painel-titulo span");
    if (titulo) titulo.textContent = "Novo cupom";
    const salvar = document.getElementById("btnSalvarCupom");
    if (salvar) textoDoBotao(salvar, "Salvar cupom");
    const cancelar = document.getElementById("btnCancelarCupom");
    if (cancelar) cancelar.hidden = true;
}

// Mostra a primeira mensagem do servidor, sem o JSON cru.
function mensagemDeErroCupom(dados) {
    return "Não foi possível salvar o cupom: " + mensagemDeErro(dados, "verifique os campos.");
}

async function salvarCupom() {
    const valorDe = (id) => document.getElementById(id).value;
    const codigo = valorDe("cupomCodigo").trim().toUpperCase();
    const tipo = valorDe("cupomTipo");
    const valor = valorDe("cupomValor");
    const usoMaximo = valorDe("cupomUsoMaximo");
    const inicio = valorDe("cupomInicio");
    const fim = valorDe("cupomFim");
    const idEdicao = valorDe("cupomIdEdicao");
    const editando = Boolean(idEdicao);

    if (!codigo || !valor || !usoMaximo || !inicio || !fim) {
        avisar("Preencha todos os campos do cupom.", "erro");
        return;
    }
    if (inicio > fim) {
        avisar("A data final do cupom não pode ser antes da data inicial.", "erro");
        return;
    }
    if (Number(valor) <= 0 || Number(usoMaximo) < 1) {
        avisar("O desconto e o limite de usos devem ser maiores que zero.", "erro");
        return;
    }
    if (!Number.isInteger(Number(usoMaximo))) {
        avisar("O limite de usos deve ser um número inteiro.", "erro");
        return;
    }
    if (tipo === "percentual" && Number(valor) > 100) {
        avisar("O desconto percentual não pode passar de 100%.", "erro");
        return;
    }

    const cupom = {
        codigo,
        tipo_desconto: tipo,
        valor: Number(valor).toFixed(2),
        uso_maximo: Number(usoMaximo),
        data_inicio: inicio,
        data_fim: fim,
        validade: fim
    };
    if (!editando) cupom.ativo = true;

    try {
        const { ok, dados } = await pedirConfig(
            editando ? `${API_URL}/cupons/${idEdicao}/` : `${API_URL}/cupons/`,
            {
                method: editando ? "PATCH" : "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(cupom)
            }
        );
        if (!ok) {
            avisar(mensagemDeErroCupom(dados), "erro");
            return;
        }
        avisar(editando ? "Cupom atualizado!" : "Cupom cadastrado!", "sucesso");
        limparFormCupom();
        await carregarCupons();
    } catch {
        avisar("Não foi possível conectar ao servidor.", "erro");
    }
}

function situacaoCupom(cupom) {
    const hoje = hojeIso();
    const fim = cupom.data_fim || cupom.validade;
    if (!cupom.ativo) return ["Inativo", "neutro"];
    if (fim && fim < hoje) return ["Vencido", "alerta"];
    if (cupom.data_inicio && cupom.data_inicio > hoje) return ["Agendado", "info"];
    if (Number(cupom.uso_atual) >= Number(cupom.uso_maximo)) return ["Esgotado", "alerta"];
    return ["Ativo", "ativo"];
}

async function carregarCupons() {
    const lista = document.getElementById("listaCupons");
    if (!lista) return;

    try {
        const { ok, dados } = await pedirConfig(`${API_URL}/cupons/`);
        if (!ok || !Array.isArray(dados)) throw new Error();

        if (!dados.length) {
            listaVaziaCfg(lista, "fa-ticket", "Nenhum cupom cadastrado.");
            return;
        }

        lista.replaceChildren();
        dados.forEach((cupom) => {
            const [situacao, tipoSelo] = situacaoCupom(cupom);
            const item = elx("div", "cfg-item cfg-item-cupom" + (tipoSelo === "ativo" ? "" : " cfg-item-apagado"), undefined, lista);

            const info = elx("div", "cfg-item-info", undefined, item);
            const linha = elx("div", "cfg-item-linha", undefined, info);
            elx("strong", "cfg-codigo", cupom.codigo, linha);
            seloCfg(situacao, tipoSelo, linha);

            const desconto = cupom.tipo_desconto === "percentual"
                ? `${Number(cupom.valor).toLocaleString("pt-BR")}% de desconto`
                : `${reaisx(cupom.valor)} de desconto`;
            elx("span", "", `${desconto} · de ${dataBr(cupom.data_inicio) || "?"} até ${dataBr(cupom.data_fim || cupom.validade) || "?"}`, info);

            const usos = elx("div", "cfg-usos", undefined, info);
            const barra = elx("div", "cfg-usos-barra", undefined, usos);
            const total = Math.max(Number(cupom.uso_maximo) || 1, 1);
            const usado = Math.min(Number(cupom.uso_atual) || 0, total);
            const preenchido = elx("div", "", undefined, barra);
            preenchido.style.width = `${Math.round((usado / total) * 100)}%`;
            elx("small", "", `${cupom.uso_atual} de ${cupom.uso_maximo} usos`, usos);

            const acoes = elx("div", "cfg-item-acoes", undefined, item);
            const editar = botaoCfg("", "cfg-icone-btn", "fa-pen", acoes);
            editar.title = "Editar";
            editar.setAttribute("aria-label", `Editar cupom ${cupom.codigo}`);
            editar.addEventListener("click", () => editarCupom(cupom));

            const status = botaoCfg("", "cfg-icone-btn", cupom.ativo ? "fa-eye-slash" : "fa-eye", acoes);
            status.title = cupom.ativo ? "Desativar" : "Ativar";
            status.setAttribute("aria-label", `${cupom.ativo ? "Desativar" : "Ativar"} cupom ${cupom.codigo}`);
            status.addEventListener("click", () => alterarStatusCupom(cupom.id, !cupom.ativo, cupom.codigo));
        });
    } catch {
        listaVaziaCfg(lista, "fa-triangle-exclamation", "Não foi possível carregar os cupons.");
    }
}

function editarCupom(cupom) {
    document.getElementById("cupomCodigo").value = cupom.codigo;
    document.getElementById("cupomTipo").value = cupom.tipo_desconto;
    document.getElementById("cupomValor").value = cupom.valor;
    document.getElementById("cupomUsoMaximo").value = cupom.uso_maximo;
    document.getElementById("cupomInicio").value = cupom.data_inicio || "";
    document.getElementById("cupomFim").value = cupom.data_fim || cupom.validade || "";
    document.getElementById("cupomIdEdicao").value = cupom.id;

    const painel = document.getElementById("painelCupom");
    painel?.classList.add("cfg-editando");
    const titulo = painel?.querySelector(".cfg-painel-titulo span");
    if (titulo) titulo.textContent = `Editando: ${cupom.codigo}`;
    const salvar = document.getElementById("btnSalvarCupom");
    if (salvar) textoDoBotao(salvar, "Salvar alterações");
    const cancelar = document.getElementById("btnCancelarCupom");
    if (cancelar) cancelar.hidden = false;

    painel?.scrollIntoView({ behavior: "smooth", block: "start" });
}

async function alterarStatusCupom(id, ativo, codigo) {
    const confirmado = await confirmar(ativo
        ? `Ativar o cupom ${codigo || ""}?`
        : `Desativar o cupom ${codigo || ""}? Ele deixa de ser aceito nas próximas reservas.`);
    if (!confirmado) return;

    try {
        const { ok, dados } = await pedirConfig(`${API_URL}/cupons/${id}/`, {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ ativo })
        });
        if (!ok) {
            avisar(mensagemDeErro(dados, "Não foi possível alterar o cupom."), "erro");
            return;
        }
        avisar(`Cupom ${ativo ? "ativado" : "desativado"}!`, "sucesso");
        await carregarCupons();
    } catch {
        avisar("Não foi possível conectar ao servidor.", "erro");
    }
}

// Fecha com Esc e clicando fora da janela.
document.addEventListener("keydown", (e) => {
    const modal = document.getElementById("modalConfiguracoes");
    if (e.key === "Escape" && modal && modal.style.display === "flex" && !document.querySelector(".confirmacao-fundo")) {
        fecharConfiguracoes();
    }
});
document.getElementById("modalConfiguracoes")?.addEventListener("click", (e) => {
    if (e.target.id === "modalConfiguracoes") fecharConfiguracoes();
});

Object.assign(window, {
    abrirConfiguracoes, fecharConfiguracoes, voltarConfiguracoes,
    abrirInformacoesLaje, salvarInformacoesLaje,
    abrirValoresReserva, carregarValoresReserva, salvarValoresReserva,
    abrirHorarios,
    abrirDiasBloqueados, carregarDiasBloqueados, salvarDiaBloqueado, excluirDiaBloqueado,
    abrirAdicionais, carregarAdicionais, salvarAdicional, editarAdicional,
    alterarStatusAdicional, excluirAdicional,
    abrirCupons, carregarCupons, salvarCupom, editarCupom, alterarStatusCupom
});
