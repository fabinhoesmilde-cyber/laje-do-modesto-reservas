// ======================================
// PAINEL: janela de Configurações
//
// Tela inicial com um cartão por seção (com um resumo do que está salvo)
// e as telas: Informações da laje, Valores, Horários, Dias bloqueados,
// Adicionais, Cupons, Acesso ao painel e Notificações no celular (esta em
// js/admin-notificacoes.js).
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
        descricao: "Festa, hora extra, taxa de serviço e materiais", abrir: () => abrirValoresReserva()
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
    },
    {
        chave: "acesso", titulo: "Acesso ao painel", icone: "fa-user-shield",
        descricao: "Sua senha e quem entra no painel", abrir: () => abrirAcessoPainel()
    },
    {
        // Tela em js/admin-notificacoes.js
        chave: "notificacoes", titulo: "Notificações no celular", icone: "fa-bell",
        descricao: "Avisos de reservas no celular ou computador", abrir: () => abrirNotificacoesConfig()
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

    const [config, dias, adicionais, cupons, acesso] = await Promise.all([
        pedirConfig(URL_CONFIG()).catch(() => null),
        pedirConfig(`${API_URL}/dias-bloqueados/`).catch(() => null),
        pedirConfig(`${API_URL}/adicionais/`).catch(() => null),
        pedirConfig(`${API_URL}/cupons/`).catch(() => null),
        pedirConfig(URL_ACESSO()).catch(() => null)
    ]);

    if (typeof resumoNotificacoesConfig === "function") {
        resumoNotificacoesConfig().then((texto) => escrever("notificacoes", texto));
    }

    if (acesso?.ok) {
        const lista = acesso.dados.administradores;
        escrever("acesso", Array.isArray(lista)
            ? `${lista.filter((a) => a.situacao !== "desativado").length} administrador(es) com acesso`
            : `Entrando como ${acesso.dados.eu.username}`);
    } else {
        escrever("acesso", "Não foi possível carregar");
    }

    if (config?.ok) {
        const c = config.dados;
        const contatos = [c.telefone, c.email_contato].filter(Boolean);
        escrever("informacoes", contatos.length ? contatos.join(" · ") : "Contato ainda não preenchido");
        escrever("valores", `${reaisx(c.valor_base)} · hora extra ${reaisx(c.valor_hora_extra)} · taxa ${reaisx(c.taxa_servico)} · materiais ${reaisx(c.valor_materiais)}`);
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
    const taxa = campoCfg(grade, {
        rotulo: "Taxa de serviço (por reserva)", id: "configTaxaServico", tipo: "number",
        min: "0", step: "0.01", inputmode: "decimal", placeholder: "0,00",
        ajuda: "Cobrada à parte e mostrada ao cliente antes de pagar. O cupom não desconta a taxa. Use 0 para não cobrar."
    });

    campoCfg(grade, {
        rotulo: "Materiais de limpeza e higiene", id: "configMateriais", tipo: "number",
        min: "0", step: "0.01", inputmode: "decimal", placeholder: "0,00",
        ajuda: "Já está dentro do valor da festa: não é somado. Na regra de cancelamento v2, essa parte volta sempre inteira ao cliente. Use o custo real dos materiais."
    });

    const regra = elx("p", "cfg-ajuda", "", painel);
    regra.id = "configRegraCancelamento";

    const { salvar } = rodapeCfg(painel, "Salvar valores");
    salvar.addEventListener("click", () => salvarValoresReserva(salvar));

    const simulacao = painelCfg(colunas, "Simulação", "fa-calculator");
    simulacao.classList.add("cfg-previa");
    const tabela = elx("div", "cfg-simulacao", undefined, simulacao);
    elx("p", "cfg-ajuda", "Sem adicionais e sem cupom, já com a taxa de serviço.", simulacao);

    const atualizar = () => {
        tabela.replaceChildren();
        const vb = Number(base.value) || 0;
        const vh = Number(extra.value) || 0;
        const vt = Number(taxa.value) || 0;
        [0, 1, 2, 4].forEach((h) => {
            const linha = elx("div", "cfg-simulacao-linha", undefined, tabela);
            elx("span", "", h ? `${8 + h} horas (${h} extra${h > 1 ? "s" : ""})` : "8 horas", linha);
            elx("strong", "", reaisx(vb + vh * h + vt), linha);
        });
    };
    [base, extra, taxa].forEach((c) => c.addEventListener("input", atualizar));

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
        const taxa = document.getElementById("configTaxaServico");
        if (taxa) taxa.value = Number(dados.taxa_servico || 0).toFixed(2);
        const materiais = document.getElementById("configMateriais");
        if (materiais) materiais.value = Number(dados.valor_materiais || 0).toFixed(2);
        const regra = document.getElementById("configRegraCancelamento");
        if (regra) {
            regra.textContent = dados.politica_cancelamento === "v2"
                ? "Regra de cancelamento das novas reservas: v2, com multa de " +
                  (dados.faixas_cancelamento || []).map((f) => `${f.percentual}%`).join(", ") +
                  " conforme os dias que faltam. Definida no Regulamento vigente."
                : "Regra de cancelamento das novas reservas: v1 (grátis até 7 dias antes; depois, taxa de serviço + 20%). " +
                  "A v2 começa quando você publicar um Regulamento com essa regra, em Documentos e termos.";
        }
    } catch {
        avisar("Não foi possível carregar os valores atuais.", "erro");
    }
}

async function salvarValoresReserva(botao) {
    const valorBase = parseFloat(document.getElementById("configValorBase").value);
    const valorHoraExtra = parseFloat(document.getElementById("configValorHoraExtra").value);
    const taxaServico = parseFloat(document.getElementById("configTaxaServico").value);

    const materiais = parseFloat(document.getElementById("configMateriais").value);

    if (isNaN(valorBase) || isNaN(valorHoraExtra) || isNaN(taxaServico) || isNaN(materiais)) {
        avisar("Preencha todos os valores corretamente.", "erro");
        return;
    }
    if (valorBase < 0 || valorHoraExtra < 0 || taxaServico < 0 || materiais < 0) {
        avisar("Os valores não podem ser negativos.", "erro");
        return;
    }

    const enviar = async () => {
        try {
            const { ok, dados } = await pedirConfig(URL_CONFIG(), {
                method: "PUT",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ valor_base: valorBase, valor_hora_extra: valorHoraExtra, taxa_servico: taxaServico, valor_materiais: materiais })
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
let adicionaisCadastrados = [];

function abrirAdicionais() {
    adicionalEmEdicao = null;
    const conteudo = telaConfig("adicionais", "Serviços extras que o cliente pode escolher na reserva.");
    if (!conteudo) return;

    const colunas = elx("div", "cfg-colunas cfg-colunas-lista", undefined, conteudo);
    const painel = painelCfg(colunas, "Novo adicional", "fa-plus");
    painel.id = "painelAdicional";
    const grade = elx("div", "cfg-grade cfg-grade-uma", undefined, painel);
    campoCfg(grade, { rotulo: "Nome", id: "adicionalNome", maxlength: "100", placeholder: "Ex.: Som Profissional" });
    campoCfg(grade, { rotulo: "Descrição (opcional)", id: "adicionalDescricao", tag: "textarea", rows: "3", placeholder: "O que está incluído" });
    campoCfg(grade, { rotulo: "Valor (R$)", id: "adicionalValor", tipo: "number", min: "0", step: "0.01", inputmode: "decimal", placeholder: "0,00" });

    const inclui = elx("fieldset", "cfg-campo cfg-ja-inclui", undefined, grade);
    elx("legend", "", "Já inclui (opcional)", inclui);
    elx("small", "cfg-ajuda", "Marque os adicionais que já vêm dentro deste. Quem escolher este não consegue contratar os marcados à parte.", inclui);
    elx("div", "cfg-ja-inclui-lista", undefined, inclui).id = "adicionalJaInclui";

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

// Caixinhas "Já inclui": todos os outros adicionais. Quem já inclui o que
// está sendo editado fica bloqueado (um não pode incluir o outro de volta).
function desenharJaInclui(marcados = []) {
    const caixa = document.getElementById("adicionalJaInclui");
    if (!caixa) return;
    caixa.replaceChildren();

    const outros = adicionaisCadastrados.filter((a) => a.id !== adicionalEmEdicao);
    if (!outros.length) {
        elx("small", "cfg-ajuda", "Cadastre outro adicional para usar esta opção.", caixa);
        return;
    }

    outros.forEach((a) => {
        const rotulo = elx("label", "cfg-opcao-inclui", undefined, caixa);
        const marca = elx("input", "", undefined, rotulo);
        marca.type = "checkbox";
        marca.value = String(a.id);
        marca.checked = marcados.includes(a.id);
        const volta = adicionalEmEdicao !== null && idsInclusosEm(a).includes(adicionalEmEdicao);
        marca.disabled = volta;
        elx("span", "", a.nome + (volta ? " (já inclui este)" : a.ativo ? "" : " (inativo)"), rotulo);
    });
}

function limparFormAdicional() {
    adicionalEmEdicao = null;
    desenharJaInclui();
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

function jaIncluiMarcados() {
    return [...document.querySelectorAll("#adicionalJaInclui input:checked")].map((c) => Number(c.value));
}

async function carregarAdicionais() {
    const lista = document.getElementById("listaAdicionais");
    if (!lista) return;

    try {
        const { ok, dados } = await pedirConfig(`${API_URL}/adicionais/`);
        if (!ok || !Array.isArray(dados)) throw new Error();

        // Atualiza as caixinhas sem perder o que já foi marcado no formulário
        const marcados = jaIncluiMarcados();
        adicionaisCadastrados = dados;
        desenharJaInclui(marcados);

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
            const inclusos = dados.filter((a) => idsInclusosEm(adicional).includes(a.id)).map((a) => a.nome);
            if (inclusos.length) elx("span", "cfg-inclui-texto", `Já inclui: ${inclusos.join(", ")}`, info);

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
    desenharJaInclui(adicional.ja_inclui || []);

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
    const corpo = { nome, descricao, valor: Number(valor).toFixed(2), ja_inclui: jaIncluiMarcados() };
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

// ---------- ACESSO AO PAINEL ----------

const URL_ACESSO = () => `${API_URL}/painel/acesso/`;
const URL_ADMINS = () => `${API_URL}/painel/administradores/`;

const SITUACAO_ADMIN = {
    ativo: ["Ativo", "ativo"],
    convite_pendente: ["Aguardando criar a senha", "alerta"],
    desativado: ["Desativado", "neutro"]
};

function dataHoraBr(iso) {
    if (!iso) return "";
    const d = new Date(iso);
    return Number.isNaN(d.getTime()) ? "" : d.toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" });
}

function postJson(url, corpo) {
    return pedirConfig(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(corpo || {})
    });
}

function abrirAcessoPainel() {
    const conteudo = telaConfig("acesso", "Troque a sua senha e veja quem tem acesso ao painel.");
    if (!conteudo) return;

    const colunas = elx("div", "cfg-colunas cfg-colunas-lista", undefined, conteudo);
    const esquerda = elx("div", "cfg-acesso-direita", undefined, colunas);
    montarMinhaSenha(esquerda);
    const autenticador = elx("div", "cfg-acesso-direita", undefined, esquerda);
    autenticador.id = "acessoAutenticador";
    carregarAutenticador();
    const sessoes = elx("div", "cfg-acesso-direita", undefined, esquerda);
    sessoes.id = "acessoSessoes";
    carregarSessoesPainel();

    const direita = elx("div", "cfg-acesso-direita", undefined, colunas);
    direita.id = "acessoDireita";
    elx("div", "cfg-lista", "Carregando…", direita);

    carregarAcessoPainel();
}

function montarMinhaSenha(pai) {
    const painel = painelCfg(pai, "Minha senha", "fa-key");
    const grade = elx("div", "cfg-grade cfg-grade-uma", undefined, painel);

    const atual = campoCfg(grade, { rotulo: "Senha atual", id: "admSenhaAtual", tipo: "password", autocomplete: "current-password" });
    const nova = campoCfg(grade, {
        rotulo: "Nova senha", id: "admNovaSenha", tipo: "password", autocomplete: "new-password", minlength: "8",
        ajuda: "Pelo menos 8 caracteres, sem ser só números nem uma senha comum."
    });
    const repetir = campoCfg(grade, { rotulo: "Repita a nova senha", id: "admRepetirSenha", tipo: "password", autocomplete: "new-password", minlength: "8" });
    const campos = [atual, nova, repetir];

    const mostrar = elx("label", "cfg-mostrar-senhas", undefined, painel);
    const caixa = elx("input", "", undefined, mostrar);
    caixa.type = "checkbox";
    elx("span", "", "Mostrar senhas", mostrar);
    caixa.addEventListener("change", () => campos.forEach((c) => { c.type = caixa.checked ? "text" : "password"; }));

    elx("p", "cfg-ajuda", "Você continua conectado neste aparelho; os outros saem do painel. Enviamos um e-mail avisando da troca.", painel);

    const { salvar } = rodapeCfg(painel, "Trocar senha", "fa-key");
    salvar.addEventListener("click", () => comBotaoOcupado(salvar, "Salvando…", async () => {
        if (!atual.value || !nova.value) {
            avisar("Informe a senha atual e a nova senha.", "erro");
            return;
        }
        if (nova.value !== repetir.value) {
            avisar("As duas novas senhas não são iguais.", "erro");
            repetir.focus();
            return;
        }
        try {
            const { ok, dados } = await postJson(`${API_URL}/painel/minha-senha/`, {
                senha_atual: atual.value,
                nova_senha: nova.value
            });
            if (!ok) {
                avisar(mensagemDeErro(dados, "Não foi possível trocar a senha."), "erro");
                return;
            }
            campos.forEach((c) => { c.value = ""; c.type = "password"; });
            caixa.checked = false;
            avisar(dados.mensagem || "Senha alterada.", "sucesso");
        } catch {
            avisar("Não foi possível conectar ao servidor.", "erro");
        }
    }));
}

// ---------- Aplicativo autenticador (cada um cuida só do próprio) ----------
const URL_AUTENTICADOR = () => `${API_URL}/painel/autenticador/`;

async function carregarAutenticador() {
    const caixa = document.getElementById("acessoAutenticador");
    if (!caixa) return;
    try {
        const { ok, dados } = await pedirConfig(URL_AUTENTICADOR());
        if (!ok) throw new Error();
        caixa.replaceChildren();
        montarAutenticador(caixa, dados);
    } catch {
        caixa.replaceChildren();
        listaVaziaCfg(elx("div", "cfg-lista", undefined, caixa), "fa-triangle-exclamation", "Não foi possível carregar o aplicativo autenticador.");
    }
}

function campoCodigoApp(grade, id, rotulo = "Código do aplicativo") {
    const campo = campoCfg(grade, { rotulo, id, autocomplete: "one-time-code", inputmode: "numeric", maxlength: "11", placeholder: "000000" });
    return campo;
}

function montarAutenticador(pai, dados) {
    const painel = painelCfg(pai, "Aplicativo autenticador", "fa-mobile-screen");

    if (!dados.ativo) {
        elx("p", "cfg-ajuda", "Hoje o código de entrada vai para o seu e-mail, o mesmo do \"Esqueci a senha\". Com um aplicativo autenticador no celular (Google Authenticator, Microsoft Authenticator ou outro), quem tomar o seu e-mail não entra no painel.", painel);
        const grade = elx("div", "cfg-grade cfg-grade-uma", undefined, painel);
        const senha = campoCfg(grade, { rotulo: "Sua senha", id: "autSenha", tipo: "password", autocomplete: "current-password" });
        const { salvar } = rodapeCfg(painel, "Ativar aplicativo", "fa-qrcode");
        salvar.addEventListener("click", () => comBotaoOcupado(salvar, "Gerando…", async () => {
            if (!senha.value) { avisar("Informe a sua senha.", "erro"); senha.focus(); return; }
            try {
                const { ok, dados: r } = await postJson(`${URL_AUTENTICADOR()}iniciar/`, { senha: senha.value });
                if (!ok) { avisar(mensagemDeErro(r, "Não foi possível começar."), "erro"); return; }
                senha.value = "";
                mostrarQrDoAutenticador(pai, r);
            } catch {
                avisar("Não foi possível conectar ao servidor.", "erro");
            }
        }));
        return;
    }

    const linha = elx("div", "cfg-item-linha", undefined, painel);
    seloCfg("Ativo", "ativo", linha);
    elx("span", "", `desde ${dataHoraBr(dados.ativado_em)}`, linha);
    elx("p", "cfg-ajuda", `A entrada pede a senha e o código do aplicativo. Códigos de recuperação sem uso: ${dados.codigos_restantes}.`, painel);
    if (dados.codigos_restantes <= 3) {
        elx("p", "cfg-ajuda cfg-aut-alerta", "Restam poucos códigos de recuperação. Gere novos e guarde em lugar seguro.", painel);
    }

    const grade = elx("div", "cfg-grade cfg-grade-uma", undefined, painel);
    const codigo = campoCodigoApp(grade, "autCodigo");
    const senha = campoCfg(grade, { rotulo: "Sua senha (só para desativar)", id: "autSenhaDesativar", tipo: "password", autocomplete: "current-password" });

    const { rodape, salvar: novos } = rodapeCfg(painel, "Gerar novos códigos de recuperação", "fa-rotate");
    novos.addEventListener("click", () => comBotaoOcupado(novos, "Gerando…", async () => {
        if (!codigo.value) { avisar("Digite o código que aparece agora no aplicativo.", "erro"); codigo.focus(); return; }
        try {
            const { ok, dados: r } = await postJson(`${URL_AUTENTICADOR()}novos-codigos/`, { codigo: codigo.value });
            if (!ok) { avisar(mensagemDeErro(r, "Não foi possível gerar."), "erro"); return; }
            pai.replaceChildren();
            mostrarCodigosDeRecuperacao(pai, r.codigos_de_recuperacao, r.mensagem);
        } catch {
            avisar("Não foi possível conectar ao servidor.", "erro");
        }
    }));

    const desativar = botaoCfg("Desativar", "cfg-btn-secundario", "fa-power-off", rodape);
    rodape.insertBefore(desativar, novos);
    desativar.addEventListener("click", async () => {
        if (!codigo.value || !senha.value) {
            avisar("Para desativar, informe a sua senha e o código do aplicativo (ou um de recuperação).", "erro");
            return;
        }
        if (!(await confirmar("Desativar o aplicativo autenticador? O código de entrada volta a ir por e-mail.", { ok: "Desativar", perigo: true }))) return;
        await comBotaoOcupado(desativar, "Desativando…", async () => {
            try {
                const { ok, dados: r } = await postJson(`${URL_AUTENTICADOR()}desativar/`, { codigo: codigo.value, senha: senha.value });
                avisar(r.mensagem || mensagemDeErro(r, "Não foi possível desativar."), ok ? "sucesso" : "erro");
                if (ok) carregarAutenticador();
            } catch {
                avisar("Não foi possível conectar ao servidor.", "erro");
            }
        });
    });
}

function mostrarQrDoAutenticador(pai, dados) {
    pai.replaceChildren();
    const painel = painelCfg(pai, "Aplicativo autenticador", "fa-mobile-screen");
    elx("p", "cfg-ajuda", "1. No celular, abra o aplicativo autenticador e leia este QR Code.", painel);
    const qr = elx("img", "cfg-aut-qr", undefined, painel);
    qr.src = dados.qr_code;
    qr.alt = "QR Code para o aplicativo autenticador";
    elx("p", "cfg-ajuda", "Não consegue ler? Digite esta chave no aplicativo:", painel);
    elx("code", "cfg-aut-chave", dados.segredo.replace(/(.{4})/g, "$1 ").trim(), painel);
    elx("p", "cfg-ajuda", "2. Digite o código de 6 números que aparece no aplicativo.", painel);
    const grade = elx("div", "cfg-grade cfg-grade-uma", undefined, painel);
    const codigo = campoCodigoApp(grade, "autConfirmar");
    const { rodape, salvar } = rodapeCfg(painel, "Confirmar e ativar", "fa-check");
    const cancelar = botaoCfg("Cancelar", "cfg-btn-secundario", "fa-xmark", rodape);
    rodape.insertBefore(cancelar, salvar);
    cancelar.addEventListener("click", carregarAutenticador);
    salvar.addEventListener("click", () => comBotaoOcupado(salvar, "Conferindo…", async () => {
        try {
            const { ok, dados: r } = await postJson(`${URL_AUTENTICADOR()}confirmar/`, { codigo: codigo.value });
            if (!ok) { avisar(mensagemDeErro(r, "Código incorreto."), "erro"); codigo.select(); return; }
            pai.replaceChildren();
            mostrarCodigosDeRecuperacao(pai, r.codigos_de_recuperacao, r.mensagem);
        } catch {
            avisar("Não foi possível conectar ao servidor.", "erro");
        }
    }));
    codigo.focus();
}

function mostrarCodigosDeRecuperacao(pai, codigos, mensagem) {
    avisar(mensagem, "sucesso");
    const painel = painelCfg(pai, "Códigos de recuperação", "fa-life-ring");
    elx("p", "cfg-ajuda", "Guarde estes códigos agora (imprima ou anote em papel). Cada um entra no painel uma vez, se você estiver sem o celular. Eles não aparecem de novo.", painel);
    const lista = elx("ol", "cfg-aut-codigos", undefined, painel);
    codigos.forEach((c) => elx("li", "", c, lista));
    const { rodape, salvar: pronto } = rodapeCfg(painel, "Já guardei", "fa-check");
    const copiar = botaoCfg("Copiar", "cfg-btn-secundario", "fa-copy", rodape);
    rodape.insertBefore(copiar, pronto);
    copiar.addEventListener("click", async () => {
        try {
            await navigator.clipboard.writeText(codigos.join("\n"));
            avisar("Códigos copiados.", "sucesso");
        } catch {
            avisar("Não foi possível copiar. Anote os códigos.", "erro");
        }
    });
    pronto.addEventListener("click", carregarAutenticador);
}

// ---------- Sessões e aparelhos (cada um vê só os próprios) ----------
const URL_SESSOES = () => `${API_URL}/painel/sessoes/`;

async function carregarSessoesPainel() {
    const caixa = document.getElementById("acessoSessoes");
    if (!caixa) return;
    try {
        const { ok, dados } = await pedirConfig(URL_SESSOES());
        if (!ok) throw new Error();
        caixa.replaceChildren();
        montarSessoesPainel(caixa, dados);
    } catch {
        caixa.replaceChildren();
        listaVaziaCfg(elx("div", "cfg-lista", undefined, caixa), "fa-triangle-exclamation", "Não foi possível carregar as sessões.");
    }
}

function montarSessoesPainel(pai, dados) {
    const painel = painelCfg(pai, "Sessões e aparelhos", "fa-laptop");
    elx("p", "cfg-ajuda", "Onde o painel está aberto com o seu usuário. Se não reconhecer algum, encerre e troque a senha.", painel);

    const lista = elx("div", "cfg-lista", undefined, painel);
    dados.sessoes.forEach((s) => {
        const item = elx("div", "cfg-item", undefined, lista);
        const info = elx("div", "cfg-item-info", undefined, item);
        const linha = elx("div", "cfg-item-linha", undefined, info);
        elx("strong", "", s.nome, linha);
        if (s.atual) seloCfg("Este aparelho", "info", linha);
        if (s.aparelho_confiavel) seloCfg("Confiável", "neutro", linha);
        elx("span", "", `Último uso: ${dataHoraBr(s.ultimo_uso_em)}${s.ip ? ` · IP ${s.ip}` : ""}`, info);
        elx("span", "", `Sai sozinho em: ${dataHoraBr(s.expira_em)}`, info);
        if (s.atual) return;
        const acoes = elx("div", "cfg-item-acoes", undefined, item);
        const encerrar = botaoCfg("", "cfg-icone-btn", "fa-right-from-bracket", acoes);
        encerrar.title = "Encerrar esta sessão";
        encerrar.setAttribute("aria-label", `Encerrar a sessão em ${s.nome}`);
        encerrar.addEventListener("click", () => acaoSessao(
            `${URL_SESSOES()}${s.id}/encerrar/`, `Encerrar a sessão em ${s.nome}?`));
    });

    if (dados.aparelhos.length) {
        elx("p", "cfg-lista-separador", "Aparelhos confiáveis (entram só com a senha até a data)", lista);
        dados.aparelhos.forEach((a) => {
            const item = elx("div", "cfg-item", undefined, lista);
            const info = elx("div", "cfg-item-info", undefined, item);
            const linha = elx("div", "cfg-item-linha", undefined, info);
            elx("strong", "", a.nome, linha);
            if (a.atual) seloCfg("Este aparelho", "info", linha);
            elx("span", "", `Confiável até ${dataHoraBr(a.expira_em)}${a.ip ? ` · IP ${a.ip}` : ""}`, info);
            const acoes = elx("div", "cfg-item-acoes", undefined, item);
            const revogar = botaoCfg("", "cfg-icone-btn", "fa-shield-halved", acoes);
            revogar.title = "Deixar de confiar";
            revogar.setAttribute("aria-label", `Deixar de confiar em ${a.nome}`);
            revogar.addEventListener("click", () => acaoSessao(
                `${API_URL}/painel/aparelhos/${a.id}/revogar/`,
                a.atual
                    ? "Deixar de confiar neste aparelho? Você sai do painel agora e a próxima entrada pede o código."
                    : `Deixar de confiar em ${a.nome}? Ele sai do painel e a próxima entrada pede o código.`));
        });
    }

    if (dados.sessoes.length > 1 || dados.aparelhos.some((a) => !a.atual)) {
        const { salvar } = rodapeCfg(painel, "Sair de todos os outros aparelhos", "fa-right-from-bracket");
        salvar.addEventListener("click", () => acaoSessao(
            `${URL_SESSOES()}encerrar-outras/`,
            "Sair do painel em todos os outros aparelhos? Eles também deixam de ser confiáveis."));
    }
}

async function acaoSessao(url, pergunta) {
    if (!(await confirmar(pergunta, { ok: "Encerrar", perigo: true }))) return;
    try {
        const { ok, dados } = await postJson(url);
        avisar(dados.mensagem || mensagemDeErro(dados, "Não foi possível encerrar."), ok ? "sucesso" : "erro");
        carregarSessoesPainel();
    } catch {
        avisar("Não foi possível conectar ao servidor.", "erro");
    }
}

async function carregarAcessoPainel() {
    const direita = document.getElementById("acessoDireita");
    if (!direita) return;

    try {
        const { ok, dados } = await pedirConfig(URL_ACESSO());
        if (!ok) throw new Error();
        direita.replaceChildren();

        if (!Array.isArray(dados.administradores)) {
            const painel = painelCfg(direita, "Administradores", "fa-users");
            elx("p", "cfg-ajuda", `Você entra como "${dados.eu.username}". Para adicionar ou desativar administradores, fale com o dono técnico do sistema.`, painel);
            return;
        }

        montarListaAdmins(direita, dados);
        montarNovoAdmin(direita);
    } catch {
        direita.replaceChildren();
        listaVaziaCfg(elx("div", "cfg-lista", undefined, direita), "fa-triangle-exclamation", "Não foi possível carregar os administradores.");
    }
}

function montarListaAdmins(pai, dados) {
    const painel = painelCfg(pai, "Administradores", "fa-users");
    const lista = elx("div", "cfg-lista", undefined, painel);

    dados.administradores.forEach((adm) => {
        const [situacao, tipoSelo] = SITUACAO_ADMIN[adm.situacao] || [adm.situacao, "neutro"];
        const item = elx("div", "cfg-item" + (adm.situacao === "desativado" ? " cfg-item-apagado" : ""), undefined, lista);

        const info = elx("div", "cfg-item-info", undefined, item);
        const linha = elx("div", "cfg-item-linha", undefined, info);
        elx("strong", "", adm.nome || adm.username, linha);
        seloCfg(situacao, tipoSelo, linha);
        if (adm.dono_tecnico) seloCfg("Dono técnico", "info", linha);
        if (adm.id === dados.eu.id) seloCfg("Você", "neutro", linha);

        elx("span", "", `Usuário: ${adm.username} · ${adm.email || "sem e-mail"}`, info);
        elx("span", "", adm.ultimo_acesso ? `Último acesso: ${dataHoraBr(adm.ultimo_acesso)}` : "Ainda não entrou no painel", info);

        if (adm.id === dados.eu.id) return;
        const acoes = elx("div", "cfg-item-acoes", undefined, item);

        if (adm.situacao === "convite_pendente") {
            const reenviar = botaoCfg("", "cfg-icone-btn", "fa-paper-plane", acoes);
            reenviar.title = "Reenviar convite";
            reenviar.setAttribute("aria-label", `Reenviar convite para ${adm.username}`);
            reenviar.addEventListener("click", () => reenviarConviteAdmin(adm));
        }

        const ativo = adm.situacao !== "desativado";
        const status = botaoCfg("", "cfg-icone-btn", ativo ? "fa-user-slash" : "fa-user-check", acoes);
        status.title = ativo ? "Desativar" : "Reativar";
        status.setAttribute("aria-label", `${ativo ? "Desativar" : "Reativar"} ${adm.username}`);
        status.addEventListener("click", () => alterarSituacaoAdmin(adm, !ativo));
    });
}

function montarNovoAdmin(pai) {
    const painel = painelCfg(pai, "Adicionar administrador", "fa-user-plus");
    const grade = elx("div", "cfg-grade", undefined, painel);

    const nome = campoCfg(grade, { rotulo: "Nome", id: "novoAdmNome", maxlength: "150", placeholder: "Ex.: José Modesto", largo: true });
    const usuario = campoCfg(grade, { rotulo: "Usuário (para entrar)", id: "novoAdmUsuario", maxlength: "150", placeholder: "Ex.: modesto", autocapitalize: "none", autocomplete: "off", largo: true,
        ajuda: "Sem espaços nem acentos. É o que ele digita para entrar." });
    const email = campoCfg(grade, { rotulo: "E-mail", id: "novoAdmEmail", tipo: "email", maxlength: "254", placeholder: "Ex.: nome@gmail.com", autocomplete: "off", largo: true });

    elx("p", "cfg-ajuda", "Ele recebe um convite neste e-mail para criar a própria senha (o link vale 48 horas). Ele terá as mesmas permissões que você no dia a dia, mas não poderá adicionar nem desativar administradores. O código de acesso de cada entrada também vai para este e-mail.", painel);

    const { salvar } = rodapeCfg(painel, "Adicionar e enviar convite", "fa-paper-plane");
    salvar.addEventListener("click", () => comBotaoOcupado(salvar, "Enviando…", async () => {
        if (!nome.value.trim() || !usuario.value.trim() || !email.value.trim()) {
            avisar("Preencha o nome, o usuário e o e-mail.", "erro");
            return;
        }
        try {
            const { ok, dados } = await postJson(URL_ADMINS(), {
                nome: nome.value.trim(),
                username: usuario.value.trim(),
                email: email.value.trim()
            });
            if (!ok) {
                avisar(mensagemDeErro(dados, "Não foi possível adicionar o administrador."), "erro");
                return;
            }
            avisar(dados.mensagem || "Administrador adicionado.", "sucesso");
            await carregarAcessoPainel();
        } catch {
            avisar("Não foi possível conectar ao servidor.", "erro");
        }
    }));
}

async function reenviarConviteAdmin(adm) {
    const ok = await confirmar(`Reenviar o convite para ${adm.email}? O link anterior deixa de valer.`, { ok: "Reenviar" });
    if (!ok) return;
    try {
        const resposta = await postJson(`${URL_ADMINS()}${adm.id}/convite/`);
        avisar(resposta.ok ? resposta.dados.mensagem : mensagemDeErro(resposta.dados, "Não foi possível reenviar o convite."), resposta.ok ? "sucesso" : "erro");
    } catch {
        avisar("Não foi possível conectar ao servidor.", "erro");
    }
}

async function alterarSituacaoAdmin(adm, ativar) {
    const nome = adm.nome || adm.username;
    const ok = await confirmar(ativar
        ? `Reativar o acesso de ${nome} ao painel?`
        : `Desativar ${nome}? Ele sai do painel na hora e não consegue mais entrar. O que ele fez continua no Histórico.`,
        { ok: ativar ? "Reativar" : "Desativar", perigo: !ativar });
    if (!ok) return;
    try {
        const resposta = await postJson(`${URL_ADMINS()}${adm.id}/${ativar ? "reativar" : "desativar"}/`);
        if (!resposta.ok) {
            avisar(mensagemDeErro(resposta.dados, "Não foi possível alterar o administrador."), "erro");
            return;
        }
        avisar(ativar ? `${nome} foi reativado.` : `${nome} foi desativado.`, "sucesso");
        await carregarAcessoPainel();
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
    abrirCupons, carregarCupons, salvarCupom, editarCupom, alterarStatusCupom,
    abrirAcessoPainel, carregarAcessoPainel
});
