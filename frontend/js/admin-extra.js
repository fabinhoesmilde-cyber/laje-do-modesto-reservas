// ======================================
// PAINEL: Horários, Pagamentos, Relatórios e Nova reserva
//
// Usa fetchAdmin e API_URL de admin.js. Todo texto vindo do servidor entra
// com textContent (nunca innerHTML).
// ======================================

function elx(tag, classe, texto, pai) {
    const no = document.createElement(tag);
    if (classe) no.className = classe;
    if (texto !== undefined && texto !== null) no.textContent = texto;
    if (pai) pai.appendChild(no);
    return no;
}

function reaisx(valor) {
    return Number(valor || 0).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
}

function dataBr(iso) {
    return String(iso || "").slice(0, 10).split("-").reverse().join("/");
}

function hojeIso() {
    return new Date().toLocaleDateString("en-CA");
}

function mesAtual() {
    const hoje = new Date();
    const inicio = new Date(hoje.getFullYear(), hoje.getMonth(), 1);
    const fim = new Date(hoje.getFullYear(), hoje.getMonth() + 1, 0);
    return [inicio.toLocaleDateString("en-CA"), fim.toLocaleDateString("en-CA")];
}

async function lerJson(resposta) {
    const dados = await resposta.json().catch(() => ({}));
    if (resposta.status === 401) {
        localStorage.removeItem("adminToken");
        window.location.href = "admin-login.html";
    }
    return dados;
}

function mensagemDeErro(dados, padrao) {
    if (!dados) return padrao;
    if (dados.erro) return dados.erro;
    if (dados.detail) return dados.detail;
    const campos = Object.values(dados).flat().filter((v) => typeof v === "string");
    return campos[0] || padrao;
}

// ---------- janela do painel ----------

function abrirModalPainel(titulo, icone) {
    let modal = document.getElementById("modalPainel");
    const conteudo = document.getElementById("conteudoPainel");
    conteudo.replaceChildren();

    const topo = elx("div", "cabecalho-configuracoes", undefined, conteudo);
    elx("span", "modal-subtitulo", "Painel", topo);
    const h2 = elx("h2", "", undefined, topo);
    elx("i", `fa-solid ${icone}`, undefined, h2);
    h2.appendChild(document.createTextNode(" " + titulo));

    modal.style.display = "flex";
    return conteudo;
}

function fecharModalPainel() {
    const modal = document.getElementById("modalPainel");
    if (modal) modal.style.display = "none";
}

function campoPeriodo(pai, aoMudar) {
    const linha = elx("div", "painel-filtros", undefined, pai);
    const [ini, fim] = mesAtual();

    const rotIni = elx("label", "", "De ", linha);
    const inicio = elx("input", "", undefined, rotIni);
    inicio.type = "date";
    inicio.value = ini;

    const rotFim = elx("label", "", "Até ", linha);
    const final = elx("input", "", undefined, rotFim);
    final.type = "date";
    final.value = fim;

    const atalhos = elx("div", "painel-atalhos", undefined, linha);
    [["Este mês", 0], ["Mês passado", -1], ["Próximos 3 meses", 3], ["Este ano", "ano"]].forEach(([nome, tipo]) => {
        const botao = elx("button", "btn-atalho", nome, atalhos);
        botao.type = "button";
        botao.addEventListener("click", () => {
            const hoje = new Date();
            let a, b;
            if (tipo === "ano") {
                a = new Date(hoje.getFullYear(), 0, 1);
                b = new Date(hoje.getFullYear(), 11, 31);
            } else if (tipo === 3) {
                a = new Date(hoje.getFullYear(), hoje.getMonth(), 1);
                b = new Date(hoje.getFullYear(), hoje.getMonth() + 3, 0);
            } else {
                a = new Date(hoje.getFullYear(), hoje.getMonth() + tipo, 1);
                b = new Date(hoje.getFullYear(), hoje.getMonth() + tipo + 1, 0);
            }
            inicio.value = a.toLocaleDateString("en-CA");
            final.value = b.toLocaleDateString("en-CA");
            aoMudar();
        });
    });

    inicio.addEventListener("change", aoMudar);
    final.addEventListener("change", aoMudar);

    return () => `inicio=${encodeURIComponent(inicio.value)}&fim=${encodeURIComponent(final.value)}`;
}

function blocoNumeros(pai, itens) {
    const grade = elx("div", "painel-numeros", undefined, pai);
    itens.forEach(([rotulo, valor, detalhe]) => {
        const card = elx("div", "painel-numero", undefined, grade);
        elx("span", "painel-numero-rotulo", rotulo, card);
        elx("strong", "painel-numero-valor", valor, card);
        if (detalhe) elx("span", "painel-numero-detalhe", detalhe, card);
    });
    return grade;
}

function tabela(pai, colunas, linhas, vazio) {
    if (!linhas.length) {
        elx("p", "painel-vazio", vazio || "Nada no período.", pai);
        return;
    }
    const caixa = elx("div", "painel-tabela-caixa", undefined, pai);
    const t = elx("table", "painel-tabela", undefined, caixa);
    const cab = elx("tr", "", undefined, elx("thead", "", undefined, t));
    colunas.forEach((c) => elx("th", c.numero ? "num" : "", c.titulo, cab));
    const corpo = elx("tbody", "", undefined, t);
    linhas.forEach((l) => {
        const tr = elx("tr", "", undefined, corpo);
        colunas.forEach((c, i) => elx("td", c.numero ? "num" : "", l[i], tr));
    });
}

// ---------- HORÁRIOS ----------

function abrirHorarios() {
    const conteudo = document.getElementById("conteudoConfiguracoes");
    conteudo.replaceChildren();

    const voltar = elx("button", "btn-voltar-config", " Voltar", conteudo);
    voltar.prepend(elx("i", "fa-solid fa-arrow-left"));
    voltar.addEventListener("click", voltarConfiguracoes);

    const topo = elx("div", "cabecalho-configuracoes", undefined, conteudo);
    elx("span", "modal-subtitulo", "Configurações", topo);
    elx("h2", "", "🕒 Horários", topo);
    elx("p", "", "Defina em que horários a festa pode começar e até que horas pode ir. A festa tem 8 horas, mais as horas extras.", topo);

    const caixa = elx("div", "info-box form-configuracoes", undefined, conteudo);

    function seletor(rotulo, de, ate, id) {
        const r = elx("label", "", rotulo, caixa);
        r.htmlFor = id;
        const s = elx("select", "", undefined, caixa);
        s.id = id;
        for (let h = de; h <= ate; h++) {
            const t = `${String(h).padStart(2, "0")}:00`;
            const o = elx("option", "", t, s);
            o.value = t;
        }
        return s;
    }

    const primeira = seletor("Primeiro horário de início", 0, 23, "cfgHoraPrimeira");
    const ultima = seletor("Último horário de início", 0, 23, "cfgHoraUltima");
    const limite = seletor("A festa termina no máximo às (dia seguinte)", 0, 12, "cfgHoraLimite");

    const exemplo = elx("p", "painel-dica", "", caixa);
    const aviso = elx("p", "painel-aviso", "", caixa);

    function atualizarExemplo() {
        const u = parseInt(ultima.value, 10);
        const fim = (u + 8) % 24;
        const extras = 24 + parseInt(limite.value, 10) - (u + 8);
        exemplo.textContent = extras < 0
            ? "⚠ Começando no último horário, as 8 horas passariam do limite."
            : `Quem começar às ${ultima.value} termina às ${String(fim).padStart(2, "0")}:00 e pode contratar até ${extras} hora(s) extra(s).`;
    }

    [primeira, ultima, limite].forEach((s) => s.addEventListener("change", atualizarExemplo));

    elx("p", "painel-dica", "Reservas já feitas não mudam. A mudança vale para as próximas reservas e pedidos de alteração.", caixa);

    const acoes = elx("div", "acoes-configuracoes", undefined, conteudo);
    const salvar = elx("button", "btn-salvar-config", " Salvar horários", acoes);
    salvar.prepend(elx("i", "fa-solid fa-floppy-disk"));

    salvar.addEventListener("click", async () => {
        salvar.disabled = true;
        aviso.textContent = "Salvando...";
        try {
            const resposta = await fetchAdmin(`${API_URL}/configuracao-laje/reserva/`, {
                method: "PUT",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    hora_inicio_minima: primeira.value,
                    hora_inicio_maxima: ultima.value,
                    hora_limite_fim: limite.value
                })
            });
            const dados = await lerJson(resposta);
            aviso.textContent = resposta.ok
                ? "✅ Horários salvos."
                : "❌ " + mensagemDeErro(dados, "Não foi possível salvar.");
        } catch (erro) {
            aviso.textContent = "❌ Não foi possível salvar.";
        }
        salvar.disabled = false;
    });

    (async () => {
        try {
            const resposta = await fetchAdmin(`${API_URL}/configuracao-laje/reserva/`);
            const dados = await lerJson(resposta);
            primeira.value = String(dados.hora_inicio_minima || "08:00").slice(0, 5);
            ultima.value = String(dados.hora_inicio_maxima || "21:00").slice(0, 5);
            limite.value = String(dados.hora_limite_fim || "05:00").slice(0, 5);
            atualizarExemplo();
        } catch (erro) {
            aviso.textContent = "❌ Não foi possível carregar os horários atuais.";
        }
    })();
}

// ---------- PAGAMENTOS ----------

const NOMES_PAGAMENTO = {
    APROVADO: "Aprovado",
    REEMBOLSADO: "Devolvido",
    REEMBOLSADO_PARCIAL: "Devolvido em parte",
    PAGO_POR_FORA: "Pago por fora"
};

function abrirPagamentos() {
    const conteudo = abrirModalPainel("Pagamentos", "fa-credit-card");

    const filtros = elx("div", "", undefined, conteudo);
    const periodo = campoPeriodo(filtros, carregar);

    const linha = elx("div", "painel-filtros", undefined, filtros);
    const situacao = elx("select", "", undefined, linha);
    situacao.setAttribute("aria-label", "Situação do pagamento");
    [["", "Todas as situações"], ...Object.entries(NOMES_PAGAMENTO)].forEach(([v, t]) => {
        const o = elx("option", "", t, situacao);
        o.value = v;
    });
    const busca = elx("input", "", undefined, linha);
    busca.placeholder = "Código, cliente ou transação";
    busca.setAttribute("aria-label", "Buscar pagamento");

    situacao.addEventListener("change", carregar);
    let espera;
    busca.addEventListener("input", () => { clearTimeout(espera); espera = setTimeout(carregar, 350); });

    const area = elx("div", "", undefined, conteudo);

    async function carregar() {
        area.replaceChildren(elx("p", "painel-vazio", "Carregando..."));
        let url = `${API_URL}/painel/pagamentos/?${periodo()}`;
        if (situacao.value) url += `&status=${encodeURIComponent(situacao.value)}`;
        if (busca.value.trim()) url += `&busca=${encodeURIComponent(busca.value.trim())}`;

        try {
            const resposta = await fetchAdmin(url);
            const dados = await lerJson(resposta);
            area.replaceChildren();

            if (!resposta.ok) {
                elx("p", "painel-aviso", mensagemDeErro(dados, "Erro ao carregar."), area);
                return;
            }

            const t = dados.totais;
            blocoNumeros(area, [
                ["Recebido", reaisx(t.recebido), `${t.quantidade} pagamento(s)`],
                ["Devolvido", reaisx(t.devolvido)],
                ["Líquido", reaisx(t.liquido)],
                ["Mercado Pago", reaisx(t.pelo_mercado_pago), `Por fora: ${reaisx(t.por_fora)}`]
            ]);

            tabela(area, [
                { titulo: "Data" }, { titulo: "Reserva" }, { titulo: "Cliente" },
                { titulo: "Forma" }, { titulo: "Situação" },
                { titulo: "Pago", numero: true }, { titulo: "Devolvido", numero: true }
            ], dados.pagamentos.map((p) => [
                new Date(p.data).toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" }),
                p.codigo_reserva,
                p.cliente,
                p.forma + (p.pelo_mercado_pago ? " (MP)" : ""),
                NOMES_PAGAMENTO[p.status] || p.status,
                reaisx(p.valor_pago),
                Number(p.valor_reembolsado) > 0 ? reaisx(p.valor_reembolsado) : "—"
            ]), "Nenhum pagamento no período.");
        } catch (erro) {
            area.replaceChildren(elx("p", "painel-aviso", "Não foi possível carregar os pagamentos."));
        }
    }

    carregar();
}

// ---------- RELATÓRIOS ----------

const NOMES_STATUS_RESERVA = {
    CONFIRMADA: "Confirmadas",
    ALTERACAO_SOLICITADA: "Alteração pedida",
    CANCELAMENTO_SOLICITADO: "Cancelamento pedido",
    CANCELADA: "Canceladas",
    AGUARDANDO_PAGAMENTO: "Aguardando pagamento",
    EXPIRADA: "Expiradas",
    PENDENTE: "Pendentes (antigas)"
};

const NOMES_MESES_CURTOS = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"];

// Uma série só (faturamento por mês): barras finas de um tom, sem legenda;
// o valor aparece ao passar o mouse e a tabela ao lado traz os números.
function graficoPorMes(pai, meses) {
    if (!meses.length) return;

    const caixa = elx("div", "painel-grafico", undefined, pai);
    elx("h3", "", "Faturamento por mês (data do evento)", caixa);

    const maior = Math.max(...meses.map((m) => Number(m.valor)), 1);
    const barras = elx("div", "grafico-barras", undefined, caixa);
    barras.setAttribute("role", "img");
    barras.setAttribute("aria-label", "Faturamento por mês; os valores estão na tabela abaixo.");

    const dica = elx("div", "grafico-dica", "", caixa);
    dica.hidden = true;

    meses.forEach((m) => {
        const [ano, mes] = m.mes.split("-");
        const coluna = elx("div", "grafico-coluna", undefined, barras);
        const trilho = elx("div", "grafico-trilho", undefined, coluna);
        const barra = elx("div", "grafico-barra", undefined, trilho);
        barra.style.height = `${Math.max((Number(m.valor) / maior) * 100, 1)}%`;
        elx("span", "grafico-rotulo", `${NOMES_MESES_CURTOS[Number(mes) - 1]}/${ano.slice(2)}`, coluna);

        const texto = `${NOMES_MESES_CURTOS[Number(mes) - 1]}/${ano}: ${reaisx(m.valor)} · ${m.reservas} reserva(s)`;
        coluna.tabIndex = 0;
        coluna.setAttribute("aria-label", texto);
        const mostrar = () => {
            dica.textContent = texto;
            dica.hidden = false;
            coluna.classList.add("ativa");
        };
        const esconder = () => {
            dica.hidden = true;
            coluna.classList.remove("ativa");
        };
        coluna.addEventListener("mouseenter", mostrar);
        coluna.addEventListener("focus", mostrar);
        coluna.addEventListener("mouseleave", esconder);
        coluna.addEventListener("blur", esconder);
    });

    tabela(caixa, [{ titulo: "Mês" }, { titulo: "Reservas", numero: true }, { titulo: "Faturamento", numero: true }],
        meses.map((m) => {
            const [ano, mes] = m.mes.split("-");
            return [`${NOMES_MESES_CURTOS[Number(mes) - 1]}/${ano}`, String(m.reservas), reaisx(m.valor)];
        }));
}

function abrirRelatorios() {
    const conteudo = abrirModalPainel("Relatórios", "fa-chart-column");
    elx("p", "painel-dica", "Considera as reservas com data de evento dentro do período. Reservas confirmadas, com alteração ou cancelamento pedido contam no faturamento.", conteudo);

    const periodo = campoPeriodo(conteudo, carregar);
    if (typeof botoesExportar === "function") botoesExportar(conteudo, periodo);
    const area = elx("div", "", undefined, conteudo);

    async function carregar() {
        area.replaceChildren(elx("p", "painel-vazio", "Carregando..."));
        try {
            const resposta = await fetchAdmin(`${API_URL}/painel/relatorio/?${periodo()}`);
            const d = await lerJson(resposta);
            area.replaceChildren();

            if (!resposta.ok) {
                elx("p", "painel-aviso", mensagemDeErro(d, "Erro ao carregar."), area);
                return;
            }

            const r = d.resumo;
            blocoNumeros(area, [
                ["Reservas", String(r.reservas), `${r.canceladas} cancelada(s)`],
                ["Faturamento", reaisx(r.faturamento)],
                ["Ticket médio", reaisx(r.ticket_medio)],
                ["Taxas de cancelamento", reaisx(r.taxas_de_cancelamento)],
                ["Descontos de cupom", reaisx(r.descontos)],
                ["Horas extras vendidas", String(r.horas_extras), `${r.convidados} convidados`]
            ]);

            graficoPorMes(area, d.por_mes);

            const grade = elx("div", "painel-grade-2", undefined, area);

            let bloco = elx("div", "painel-bloco", undefined, grade);
            elx("h3", "", "Reservas por situação", bloco);
            tabela(bloco, [{ titulo: "Situação" }, { titulo: "Quantidade", numero: true }],
                Object.entries(d.por_status).sort((a, b) => b[1] - a[1])
                    .map(([s, n]) => [NOMES_STATUS_RESERVA[s] || s, String(n)]));

            bloco = elx("div", "painel-bloco", undefined, grade);
            elx("h3", "", "Adicionais mais vendidos", bloco);
            tabela(bloco, [{ titulo: "Adicional" }, { titulo: "Vendas", numero: true }, { titulo: "Valor", numero: true }],
                d.adicionais.map((a) => [a.nome, String(a.quantidade), reaisx(a.valor)]), "Nenhum adicional no período.");

            bloco = elx("div", "painel-bloco", undefined, grade);
            elx("h3", "", "Horários mais pedidos", bloco);
            tabela(bloco, [{ titulo: "Início" }, { titulo: "Reservas", numero: true }],
                d.horarios.slice().sort((a, b) => b.reservas - a.reservas).map((h) => [h.horario, String(h.reservas)]));

            bloco = elx("div", "painel-bloco", undefined, grade);
            elx("h3", "", "Dias da semana", bloco);
            const dias = ["Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado", "Domingo"];
            tabela(bloco, [{ titulo: "Dia" }, { titulo: "Reservas", numero: true }],
                d.por_dia_semana.map((n, i) => [dias[i], String(n)]).filter((l) => l[1] !== "0"));

            bloco = elx("div", "painel-bloco", undefined, grade);
            elx("h3", "", "Cupons usados", bloco);
            tabela(bloco, [{ titulo: "Cupom" }, { titulo: "Usos", numero: true }, { titulo: "Desconto", numero: true }],
                d.cupons.map((c) => [c.codigo, String(c.usos), reaisx(c.desconto)]), "Nenhum cupom no período.");
        } catch (erro) {
            area.replaceChildren(elx("p", "painel-aviso", "Não foi possível carregar o relatório."));
        }
    }

    carregar();
}

// ---------- NOVA RESERVA (administrador) ----------

async function abrirNovaReserva() {
    const conteudo = abrirModalPainel("Nova reserva", "fa-plus");
    elx("p", "painel-dica", "Reserva feita por você (telefone, balcão). Já nasce confirmada e não passa pelo Mercado Pago. O cliente recebe o e-mail de confirmação.", conteudo);
    const carregando = elx("p", "painel-vazio", "Carregando...", conteudo);

    let agenda, catalogo, config;
    try {
        [agenda, catalogo, config] = await Promise.all([
            fetchAdmin(`${API_URL}/disponibilidade/`).then(lerJson),
            fetchAdmin(`${API_URL}/adicionais/`).then(lerJson),
            fetchAdmin(`${API_URL}/configuracao-laje/reserva/`).then(lerJson)
        ]);
    } catch (erro) {
        carregando.textContent = "Não foi possível carregar os dados.";
        return;
    }
    carregando.remove();

    const ocupadas = new Set(agenda.datas_indisponiveis || []);
    const horaNum = (t, p) => { const h = parseInt(String(t || "").split(":")[0], 10); return Number.isNaN(h) ? p : h; };
    const primeira = horaNum(config.hora_inicio_minima, 8);
    const ultima = horaNum(config.hora_inicio_maxima, 21);
    const limite = horaNum(config.hora_limite_fim, 5);

    const estado = { data: "", horario: `${String(Math.min(Math.max(18, primeira), ultima)).padStart(2, "0")}:00`, horas: 0, adicionais: new Set() };

    const form = elx("form", "form-nova-reserva", undefined, conteudo);
    const grade = elx("div", "painel-grade-2", undefined, form);

    // Cliente
    const blocoCliente = elx("div", "info-box", undefined, grade);
    elx("h3", "", "👤 Cliente", blocoCliente);
    elx("p", "painel-dica", "Se o CPF já tiver cadastro, a reserva fica nesse cadastro.", blocoCliente);

    function campo(pai, rotulo, tipo, id, extra = {}) {
        const r = elx("label", "", rotulo, pai);
        r.htmlFor = id;
        const c = elx("input", "", undefined, pai);
        c.type = tipo;
        c.id = id;
        Object.assign(c, extra);
        return c;
    }

    const cpf = campo(blocoCliente, "CPF", "text", "nrCpf", { required: true, inputMode: "numeric", maxLength: 14 });
    const nome = campo(blocoCliente, "Nome", "text", "nrNome", { maxLength: 150 });
    const telefone = campo(blocoCliente, "Telefone", "tel", "nrTelefone", { maxLength: 20 });
    const email = campo(blocoCliente, "E-mail", "email", "nrEmail", { maxLength: 254 });

    // Data e horário
    const blocoData = elx("div", "info-box", undefined, grade);
    elx("h3", "", "📅 Data e horário", blocoData);

    const calendario = elx("div", "mini-cal-admin", undefined, blocoData);
    let [ano, mes] = hojeIso().split("-").map(Number);
    mes -= 1;
    const nomesMeses = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro"];

    function desenharCalendario() {
        calendario.replaceChildren();
        const topo = elx("div", "mini-cal-topo", undefined, calendario);
        const ant = elx("button", "mini-cal-nav", "‹", topo);
        ant.type = "button";
        ant.setAttribute("aria-label", "Mês anterior");
        elx("span", "", `${nomesMeses[mes]} ${ano}`, topo);
        const prox = elx("button", "mini-cal-nav", "›", topo);
        prox.type = "button";
        prox.setAttribute("aria-label", "Próximo mês");
        const [aH, mH] = hojeIso().split("-").map(Number);
        ant.disabled = ano < aH || (ano === aH && mes <= mH - 1);
        ant.addEventListener("click", () => { mes -= 1; if (mes < 0) { mes = 11; ano -= 1; } desenharCalendario(); });
        prox.addEventListener("click", () => { mes += 1; if (mes > 11) { mes = 0; ano += 1; } desenharCalendario(); });

        const g = elx("div", "mini-cal-grade", undefined, calendario);
        ["D", "S", "T", "Q", "Q", "S", "S"].forEach((l) => elx("span", "mini-cal-semana", l, g));
        for (let i = 0; i < new Date(ano, mes, 1).getDay(); i++) elx("span", "", undefined, g);
        const dias = new Date(ano, mes + 1, 0).getDate();
        const hoje = hojeIso();
        for (let d = 1; d <= dias; d++) {
            const iso = `${ano}-${String(mes + 1).padStart(2, "0")}-${String(d).padStart(2, "0")}`;
            const b = elx("button", "mini-cal-dia", String(d), g);
            b.type = "button";
            const ocupada = ocupadas.has(iso);
            if (ocupada) { b.classList.add("dia-ocupado"); b.title = "Data indisponível"; }
            if (iso === estado.data) b.classList.add("dia-escolhido");
            if (ocupada || iso < hoje) b.disabled = true;
            else b.addEventListener("click", () => { estado.data = iso; desenharCalendario(); atualizarPrevia(); });
        }
        const leg = elx("div", "mini-cal-legenda", undefined, calendario);
        elx("span", "leg leg-escolhido", "Escolhida", leg);
        elx("span", "leg leg-ocupado", "Indisponível", leg);
    }
    desenharCalendario();

    const rotHora = elx("label", "", "Horário de início", blocoData);
    rotHora.htmlFor = "nrHora";
    const hora = elx("select", "", undefined, blocoData);
    hora.id = "nrHora";
    for (let h = primeira; h <= ultima; h++) {
        const t = `${String(h).padStart(2, "0")}:00`;
        elx("option", "", t, hora).value = t;
    }
    hora.value = estado.horario;

    const rotHoras = elx("label", "", "Horas extras", blocoData);
    rotHoras.htmlFor = "nrHoras";
    const horas = elx("select", "", undefined, blocoData);
    horas.id = "nrHoras";

    function preencherHoras() {
        const maximo = Math.max(24 + limite - (parseInt(estado.horario, 10) + 8), 0);
        estado.horas = Math.min(estado.horas, maximo);
        horas.replaceChildren();
        for (let h = 0; h <= maximo; h++) elx("option", "", h === 0 ? "Nenhuma" : `${h} hora(s)`, horas).value = String(h);
        horas.value = String(estado.horas);
    }
    preencherHoras();

    hora.addEventListener("change", () => { estado.horario = hora.value; preencherHoras(); atualizarPrevia(); });
    horas.addEventListener("change", () => { estado.horas = Number(horas.value); atualizarPrevia(); });

    const convidados = campo(blocoData, "Convidados", "number", "nrConvidados", { min: 1, max: 100, value: "30" });
    convidados.addEventListener("change", atualizarPrevia);

    // Adicionais
    const blocoAd = elx("div", "info-box", undefined, grade);
    elx("h3", "", "🎉 Adicionais", blocoAd);
    const ativos = (Array.isArray(catalogo) ? catalogo : []).filter((a) => a.ativo);
    if (!ativos.length) elx("p", "painel-dica", "Nenhum adicional ativo.", blocoAd);
    ativos.forEach((a) => {
        const r = elx("label", "opcao-adicional", undefined, blocoAd);
        const c = elx("input", "", undefined, r);
        c.type = "checkbox";
        c.addEventListener("change", () => { c.checked ? estado.adicionais.add(a.id) : estado.adicionais.delete(a.id); atualizarPrevia(); });
        elx("span", "", `${a.nome} — ${reaisx(a.valor)}`, r);
    });

    // Cobrança
    const blocoPag = elx("div", "info-box", undefined, grade);
    elx("h3", "", "💰 Valor e pagamento", blocoPag);
    const desconto = campo(blocoPag, "Desconto (R$)", "number", "nrDesconto", { min: 0, step: "0.01", value: "0" });
    desconto.addEventListener("change", atualizarPrevia);

    const rotCob = elx("label", "", "Pagamento", blocoPag);
    rotCob.htmlFor = "nrCobranca";
    const cobranca = elx("select", "", undefined, blocoPag);
    cobranca.id = "nrCobranca";
    [["SEM_COBRANCA", "Sem cobrança registrada"], ["PAGO_POR_FORA", "Cliente já pagou por fora"]].forEach(([v, t]) => { elx("option", "", t, cobranca).value = v; });

    const rotForma = elx("label", "", "Como pagou", blocoPag);
    rotForma.htmlFor = "nrForma";
    const forma = elx("select", "", undefined, blocoPag);
    forma.id = "nrForma";
    [["PIX", "Pix direto"], ["DINHEIRO", "Dinheiro"], ["CARTAO", "Cartão (maquininha)"], ["TRANSFERENCIA", "Transferência"]].forEach(([v, t]) => { elx("option", "", t, forma).value = v; });

    function mostrarForma() {
        const mostrar = cobranca.value === "PAGO_POR_FORA";
        rotForma.hidden = !mostrar;
        forma.hidden = !mostrar;
    }
    cobranca.addEventListener("change", mostrarForma);
    mostrarForma();

    const rotObs = elx("label", "", "Observação (opcional)", blocoPag);
    rotObs.htmlFor = "nrObs";
    const obs = elx("textarea", "", undefined, blocoPag);
    obs.id = "nrObs";
    obs.maxLength = 1000;
    obs.rows = 3;

    const previa = elx("div", "painel-previa", undefined, form);
    previa.textContent = "Escolha a data para ver o valor.";
    const aviso = elx("p", "painel-aviso", "", form);
    const acoes = elx("div", "acoes-configuracoes", undefined, form);
    const criarBotao = elx("button", "btn-salvar-config", " Criar reserva", acoes);
    criarBotao.prepend(elx("i", "fa-solid fa-check"));
    criarBotao.type = "submit";
    criarBotao.disabled = true;

    function corpo(simular) {
        return {
            simular,
            cliente: { cpf: cpf.value, nome: nome.value, telefone: telefone.value, email: email.value },
            data: estado.data,
            hora_inicio: estado.horario,
            horas_extras: estado.horas,
            adicionais: [...estado.adicionais],
            convidados: Number(convidados.value),
            desconto: desconto.value || "0",
            cobranca: cobranca.value,
            forma_pagamento: forma.value,
            observacao: obs.value
        };
    }

    let espera, numero = 0;
    function atualizarPrevia() {
        criarBotao.disabled = true;
        clearTimeout(espera);
        if (!estado.data) return;
        espera = setTimeout(async () => {
            const meu = ++numero;
            previa.textContent = "Calculando...";
            try {
                const resposta = await fetchAdmin(`${API_URL}/painel/nova-reserva/`, {
                    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(corpo(true))
                });
                const d = await lerJson(resposta);
                if (meu !== numero) return;
                previa.replaceChildren();
                if (!resposta.ok) {
                    elx("span", "painel-aviso", mensagemDeErro(d, "Não foi possível calcular."), previa);
                    return;
                }
                elx("span", "", `${dataBr(estado.data)}, ${estado.horario} às ${d.horario_fim} · `, previa);
                elx("span", "", `Base ${reaisx(d.valor_base)} + horas ${reaisx(d.valor_horas_extras)} + adicionais ${reaisx(d.valor_adicionais)} − desconto ${reaisx(d.desconto)} = `, previa);
                elx("strong", "", reaisx(d.valor_total), previa);
                criarBotao.disabled = false;
            } catch (erro) {
                previa.textContent = "Não foi possível calcular.";
            }
        }, 300);
    }

    form.addEventListener("submit", async (evento) => {
        evento.preventDefault();
        if (!(await confirmar(`Criar a reserva de ${dataBr(estado.data)} às ${estado.horario}?`, { ok: "Criar reserva" }))) return;
        criarBotao.disabled = true;
        aviso.textContent = "Criando...";
        try {
            const resposta = await fetchAdmin(`${API_URL}/painel/nova-reserva/`, {
                method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(corpo(false))
            });
            const d = await lerJson(resposta);
            if (!resposta.ok) {
                aviso.textContent = "❌ " + mensagemDeErro(d, "Não foi possível criar.");
                criarBotao.disabled = false;
                return;
            }
            fecharModalPainel();
            avisar(d.mensagem);
            if (typeof carregarReservas === "function") await carregarReservas();
        } catch (erro) {
            aviso.textContent = "❌ Não foi possível criar a reserva.";
            criarBotao.disabled = false;
        }
    });
}

window.abrirHorarios = abrirHorarios;
window.abrirPagamentos = abrirPagamentos;
window.abrirRelatorios = abrirRelatorios;
window.abrirNovaReserva = abrirNovaReserva;
window.fecharModalPainel = fecharModalPainel;
