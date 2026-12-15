// ======================================
// PAINEL: blocos do Dashboard (visual novo)
//
// - Faturamento por mês e reservas por situação dos últimos 6 meses
//   (mesmos números do Relatório: /painel/relatorio/).
// - Visitantes do site (contagem própria: /painel/visitas/).
// - Notificações recentes (mesma lista do sino: /painel/notificacoes/).
// - Menu lateral recolhível no celular.
//
// Só lê dados. Todo texto vindo do servidor entra com textContent.
// Usa elx, reaisx, lerJson (admin-extra.js), fetchAdmin (admin.js) e
// abrirNotificacoes, itemNotificacao, quandoNotif (admin-notificacoes.js).
// ======================================

const MESES_DO_GRAFICO = 6;

const ORDEM_SITUACOES = [
    "CONFIRMADA",
    "AGUARDANDO_PAGAMENTO",
    "ALTERACAO_SOLICITADA",
    "CANCELAMENTO_SOLICITADO",
    "CANCELADA",
    "EXPIRADA",
    "PENDENTE"
];

function periodoDoGrafico() {
    const hoje = new Date();
    const inicio = new Date(hoje.getFullYear(), hoje.getMonth() - (MESES_DO_GRAFICO - 1), 1);
    const fim = new Date(hoje.getFullYear(), hoje.getMonth() + 1, 0);
    const meses = [];
    for (let i = 0; i < MESES_DO_GRAFICO; i++) {
        const d = new Date(inicio.getFullYear(), inicio.getMonth() + i, 1);
        meses.push(`${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`);
    }
    return {
        consulta: `inicio=${inicio.toLocaleDateString("en-CA")}&fim=${fim.toLocaleDateString("en-CA")}`,
        meses
    };
}

function valorCurto(valor) {
    const n = Number(valor) || 0;
    if (n >= 1000) {
        return "R$ " + (n / 1000).toLocaleString("pt-BR", { maximumFractionDigits: 1 }) + " mil";
    }
    return reaisx(n);
}

function desenharFaturamento(caixa, dica, meses, porMes) {
    caixa.replaceChildren();
    const valores = new Map(porMes.map((m) => [m.mes, m]));
    const dados = meses.map((mes) => valores.get(mes) || { mes, reservas: 0, valor: "0" });
    const maior = Math.max(...dados.map((m) => Number(m.valor)), 0);

    if (maior === 0) {
        elx("p", "painel-vazio", "Nenhum faturamento nos últimos 6 meses.", caixa);
        return;
    }

    const textoPadrao = dica.textContent;
    const grafico = elx("div", "dash-barras", undefined, caixa);
    grafico.setAttribute("role", "list");
    grafico.setAttribute("aria-label", "Faturamento por mês");
    let maiorIndice = 0;
    dados.forEach((m, i) => { if (Number(m.valor) > Number(dados[maiorIndice].valor)) maiorIndice = i; });

    dados.forEach((m, i) => {
        const [ano, mes] = m.mes.split("-");
        const nomeMes = NOMES_MESES_CURTOS[Number(mes) - 1];
        const texto = `${nomeMes}/${ano}: ${reaisx(m.valor)} · ${m.reservas} reserva(s)`;

        const coluna = elx("div", "dash-coluna", undefined, grafico);
        coluna.setAttribute("role", "listitem");
        coluna.tabIndex = 0;
        coluna.setAttribute("aria-label", texto);

        const rotulo = elx("span", "dash-valor", i === maiorIndice ? valorCurto(m.valor) : "", coluna);
        const trilho = elx("div", "dash-trilho", undefined, coluna);
        const barra = elx("div", "dash-barra", undefined, trilho);
        barra.style.height = `${Number(m.valor) > 0 ? Math.max((Number(m.valor) / maior) * 100, 2) : 0}%`;
        elx("span", "dash-mes", nomeMes, coluna);

        const mostrar = () => {
            dica.textContent = texto;
            coluna.classList.add("ativa");
            rotulo.textContent = valorCurto(m.valor);
        };
        const esconder = () => {
            dica.textContent = textoPadrao;
            coluna.classList.remove("ativa");
            rotulo.textContent = i === maiorIndice ? valorCurto(m.valor) : "";
        };
        coluna.addEventListener("mouseenter", mostrar);
        coluna.addEventListener("focus", mostrar);
        coluna.addEventListener("mouseleave", esconder);
        coluna.addEventListener("blur", esconder);
    });

    const total = dados.reduce((soma, m) => soma + Number(m.valor), 0);
    const reservas = dados.reduce((soma, m) => soma + m.reservas, 0);
    elx("p", "dash-rodape", `Total no período: ${reaisx(total)} em ${reservas} reserva(s). Detalhes em Relatórios.`, caixa);
}

function desenharSituacoes(caixa, porStatus) {
    caixa.replaceChildren();
    const linhas = ORDEM_SITUACOES
        .filter((s) => porStatus[s])
        .map((s) => [NOMES_STATUS_RESERVA[s] || s, porStatus[s]]);

    if (!linhas.length) {
        elx("p", "painel-vazio", "Nenhuma reserva nos últimos 6 meses.", caixa);
        return;
    }

    const maior = Math.max(...linhas.map((l) => l[1]));
    const lista = elx("ul", "dash-situacoes", undefined, caixa);
    linhas.forEach(([nome, n]) => {
        const item = elx("li", "", undefined, lista);
        const topo = elx("div", "dash-situacao-topo", undefined, item);
        elx("span", "", nome, topo);
        elx("strong", "", String(n), topo);
        const trilho = elx("div", "dash-situacao-trilho", undefined, item);
        trilho.setAttribute("aria-hidden", "true");
        elx("div", "dash-situacao-barra", undefined, trilho).style.width = `${Math.max((n / maior) * 100, 3)}%`;
    });
}

async function carregarGraficosDashboard() {
    const faturamento = document.getElementById("graficoFaturamento");
    const situacoes = document.getElementById("graficoSituacoes");
    const dica = document.getElementById("dicaFaturamento");
    if (!faturamento || !situacoes) return;

    const periodo = periodoDoGrafico();
    try {
        const resposta = await fetchAdmin(`${API_URL}/painel/relatorio/?${periodo.consulta}`);
        const dados = await lerJson(resposta);
        if (!resposta.ok) throw new Error();
        desenharFaturamento(faturamento, dica, periodo.meses, dados.por_mes || []);
        desenharSituacoes(situacoes, dados.por_status || {});
    } catch {
        faturamento.replaceChildren(elx("p", "painel-vazio", "Não foi possível carregar o gráfico."));
        situacoes.replaceChildren(elx("p", "painel-vazio", "Não foi possível carregar."));
    }
}

async function carregarVisitas() {
    const caixa = document.getElementById("visitasDoSite");
    if (!caixa) return;
    try {
        const resposta = await fetchAdmin(`${API_URL}/painel/visitas/`);
        const dados = await lerJson(resposta);
        if (!resposta.ok) throw new Error();

        caixa.replaceChildren();
        const lista = elx("dl", "visitas-numeros", undefined, caixa);
        [
            ["Hoje", dados.hoje],
            ["Últimos 7 dias", dados.ultimos_7_dias],
            ["Este mês", dados.mes],
            ["Total", dados.total]
        ].forEach(([rotulo, numero]) => {
            const item = elx("div", "", undefined, lista);
            elx("dt", "", rotulo, item);
            elx("dd", "", Number(numero || 0).toLocaleString("pt-BR"), item);
        });

        const desde = document.getElementById("dicaVisitas");
        if (desde && dados.desde) desde.textContent = `Estimativa, contando desde ${dataBr(dados.desde)}`;

        elx("p", "dash-rodape",
            "Número aproximado de pessoas por dia. Quem volta em outro dia, ou usa outro aparelho, conta de novo. " +
            "Robôs conhecidos e administradores com o painel aberto não contam.", caixa);
    } catch {
        caixa.replaceChildren(elx("p", "painel-vazio", "Não foi possível carregar os visitantes."));
    }
}

async function carregarAvisosRecentes() {
    const caixa = document.getElementById("avisosRecentes");
    if (!caixa) return;
    try {
        const resposta = await fetchAdmin(URL_NOTIFICACOES());
        const dados = await lerJson(resposta);
        if (!resposta.ok) throw new Error();
        caixa.replaceChildren();
        const itens = (dados.itens || []).slice(0, 4);
        if (!itens.length) {
            elx("p", "painel-vazio", "Nenhuma notificação por enquanto.", caixa);
            return;
        }
        itens.forEach((n) => {
            const linha = elx("button", "dash-aviso" + (n.lida ? "" : " dash-aviso-nova"), undefined, caixa);
            linha.type = "button";
            const icone = elx("span", `dash-aviso-icone notif-tipo-${String(n.tipo).toLowerCase()}`, undefined, linha);
            iconeNotif(ICONES_NOTIFICACAO[n.tipo] || "fa-bell", icone);
            const corpo = elx("span", "dash-aviso-corpo", undefined, linha);
            elx("strong", "", n.titulo, corpo);
            if (n.texto) elx("span", "", n.texto, corpo);
            elx("time", "dash-aviso-quando", quandoNotif(n.criada_em), linha).dateTime = n.criada_em;
            linha.addEventListener("click", (evento) => {
                evento.stopPropagation();
                if (n.codigo_reserva) {
                    abrirReservaPelaNotificacao(n.codigo_reserva);
                } else {
                    abrirNotificacoes(true);
                }
            });
        });
    } catch {
        caixa.replaceChildren(elx("p", "painel-vazio", "Não foi possível carregar as notificações."));
    }
}

// Item "Notificações" do menu: abre o mesmo painel do sino.
function abrirNotificacoesPeloMenu(evento) {
    if (evento) evento.stopPropagation();
    fecharMenuPainel();
    window.scrollTo({ top: 0, behavior: "smooth" });
    abrirNotificacoes(true);
}

// ---------- menu no celular ----------

function fecharMenuPainel() {
    const menu = document.getElementById("menuPainel");
    const botao = document.getElementById("btnMenuPainel");
    if (!menu || !botao) return;
    menu.classList.remove("menu-aberto");
    botao.setAttribute("aria-expanded", "false");
    botao.setAttribute("aria-label", "Abrir menu");
}

function prepararMenuPainel() {
    const menu = document.getElementById("menuPainel");
    const botao = document.getElementById("btnMenuPainel");
    if (!menu || !botao) return;
    botao.addEventListener("click", () => {
        const abrir = !menu.classList.contains("menu-aberto");
        menu.classList.toggle("menu-aberto", abrir);
        botao.setAttribute("aria-expanded", String(abrir));
        botao.setAttribute("aria-label", abrir ? "Fechar menu" : "Abrir menu");
    });
    // Escolher um item fecha o menu (no computador não muda nada).
    menu.querySelectorAll("nav a").forEach((link) => link.addEventListener("click", fecharMenuPainel));
}

document.addEventListener("DOMContentLoaded", () => {
    prepararMenuPainel();
    carregarGraficosDashboard();
    carregarVisitas();
    carregarAvisosRecentes();
});
