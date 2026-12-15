// Pedido de alteração: o que muda, em linhas de texto (card e modal).
function linhasDaAlteracao(a) {
    const data = (iso) => iso.split("-").reverse().join("/");
    const reais = (v) => "R$ " + Number(v).toFixed(2).replace(".", ",");
    const linhas = [];
    if (a.antes.data !== a.depois.data) linhas.push(`Data: ${data(a.antes.data)} → ${data(a.depois.data)}`);
    if (a.antes.horario_inicio !== a.depois.horario_inicio || a.antes.horario_fim !== a.depois.horario_fim) {
        linhas.push(`Horário: ${a.antes.horario_inicio}–${a.antes.horario_fim} → ${a.depois.horario_inicio}–${a.depois.horario_fim}`);
    }
    if (a.antes.horas_extras !== a.depois.horas_extras) linhas.push(`Horas extras: ${a.antes.horas_extras} → ${a.depois.horas_extras}`);
    (a.adicionais_incluidos || []).forEach((x) => linhas.push(`+ ${x.nome} (${reais(x.valor)})`));
    (a.adicionais_removidos || []).forEach((x) => linhas.push(`− ${x.nome} (${reais(x.valor)})`));
    linhas.push(`Valor: ${reais(a.antes.valor)} → ${reais(a.depois.valor)}`);
    const dif = Number(a.diferenca);
    if (dif > 0) linhas.push(a.diferenca_paga ? `Diferença de ${reais(dif)} JÁ PAGA pelo cliente (devolvida se rejeitar)` : `Diferença de ${reais(dif)} a receber do cliente (não paga online)`);
    else if (dif < 0) linhas.push(`Devolver ${reais(-dif)} ao cliente ao aprovar (automático pelo Mercado Pago se foi pago online; senão, devolver por fora)`);
    else linhas.push("Sem diferença de valor");
    return linhas;
}
window.linhasDaAlteracao = linhasDaAlteracao;


// O login fica em cookies seguros (js/admin-sessao.js), não no localStorage.
const adminUsername = localStorage.getItem("adminUsername");

function sairPorSessaoVencida() {
    localStorage.removeItem("adminUsername");
    alert("Sua sessão expirou. Entre novamente.");
    window.location.href = "admin-login.html";
}

async function fetchAdmin(url, options = {}) {
    const resposta = await fetchPainel(url, options);

    // Login vencido (12 horas) ou encerrado: volta para a tela de entrar.
    if (resposta.status === 401) {
        sairPorSessaoVencida();
        // Não devolve nada: a página já está indo para o login e assim
        // nenhuma tela mostra um segundo aviso de erro.
        return new Promise(() => {});
    }

    return resposta;
}

if (!painelComSessao()) {
    window.location.href = "admin-login.html";
}

const usuarioLogado = document.getElementById("usuarioLogado");

if (usuarioLogado) {
    usuarioLogado.textContent = adminUsername ? `Bem-vindo, ${adminUsername}` : "";
}

const campoBuscaReserva = document.getElementById("campoBuscaReserva");

const listaReservas = document.getElementById("listaReservas");

let todasReservas = [];
let filtroAtual = "TODAS";
let clientesEncontrados = [];

async function carregarReservas() {

    try {

    const resposta = await fetchAdmin(`${API_URL}/reservas/`, {
        method: "GET"
    });

        if (!resposta.ok) {
            throw new Error("Erro ao carregar reservas.");
        }

        todasReservas = await resposta.json();

        carregarIndicadores();

        carregarProximaReserva();

        renderizarReservas();

    } catch (erro) {

        console.error(erro);

        listaReservas.innerHTML = `

            <div class="painel-reserva">

                <h3>Erro ao carregar reservas.</h3>

            </div>

        `;

    }

}

/* ===========================
   LISTA DE RESERVAS EM ABAS
   - Próximas: o que ainda vai acontecer (e pedidos esperando decisão),
     da mais perto para a mais longe.
   - Já realizadas: datas que já passaram, por mês, mais recentes primeiro.
   - Canceladas e expiradas: por mês, mais recentes primeiro.
=========================== */

const NOMES_STATUS = {
    CONFIRMADA: "Confirmada",
    ALTERACAO_SOLICITADA: "Alteração solicitada",
    CANCELAMENTO_SOLICITADO: "Cancelamento solicitado",
    AGUARDANDO_PAGAMENTO: "Aguardando pagamento",
    CANCELADA: "Cancelada",
    EXPIRADA: "Expirada",
    PENDENTE: "Pendente"
};

const CLASSES_STATUS = {
    CONFIRMADA: "status-confirmada",
    ALTERACAO_SOLICITADA: "status-alteracao",
    CANCELAMENTO_SOLICITADO: "status-cancelamento",
    AGUARDANDO_PAGAMENTO: "status-aguardando",
    CANCELADA: "status-encerrada",
    EXPIRADA: "status-encerrada"
};

// Pedido do cliente esperando decisão fica sempre na frente.
const STATUS_COM_PEDIDO = ["ALTERACAO_SOLICITADA", "CANCELAMENTO_SOLICITADO"];
const STATUS_POR_VIR = ["CONFIRMADA", "AGUARDANDO_PAGAMENTO", ...STATUS_COM_PEDIDO];

let abaAtual = "proximas";

function inicioDaReserva(reserva) {
    const hora = (reserva.hora_inicio || "00:00").slice(0, 5);
    return new Date(`${reserva.data_reserva}T${hora}:00`);
}

function fimDaReserva(reserva) {
    const hora = (reserva.hora_fim || "23:59").slice(0, 5);
    const fim = new Date(`${reserva.data_reserva}T${hora}:00`);
    // Festa que passa da meia-noite termina no dia seguinte.
    if (fim <= inicioDaReserva(reserva)) fim.setDate(fim.getDate() + 1);
    return fim;
}

function abaDaReserva(reserva, agora) {
    if (STATUS_COM_PEDIDO.includes(reserva.status_nome)) return "proximas";
    if (!STATUS_POR_VIR.includes(reserva.status_nome)) return "canceladas";
    if (fimDaReserva(reserva) >= agora) return "proximas";
    // Aguardando pagamento com data passada não aconteceu: vai expirar.
    return reserva.status_nome === "CONFIRMADA" ? "realizadas" : "canceladas";
}

function ordenarPorData(lista, maisRecentesPrimeiro) {
    const sinal = maisRecentesPrimeiro ? -1 : 1;
    return [...lista].sort((a, b) => (inicioDaReserva(a) - inicioDaReserva(b)) * sinal);
}

function dataDaReserva(iso) {
    if (!iso) return "";
    const [ano, mes, dia] = iso.split("-");
    const semana = new Date(Number(ano), Number(mes) - 1, Number(dia))
        .toLocaleDateString("pt-BR", { weekday: "short" })
        .replace(".", "");
    return `${semana}, ${dia}/${mes}/${ano}`;
}

function quandoE(reserva) {
    const hoje = new Date();
    const amanha = new Date();
    amanha.setDate(hoje.getDate() + 1);
    const iso = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
    if (reserva.data_reserva === iso(hoje)) return "Hoje";
    if (reserva.data_reserva === iso(amanha)) return "Amanhã";
    return "";
}

function emReais(valor) {
    return Number(valor || 0).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
}

function nomeDoMes(chave) {
    const [ano, mes] = chave.split("-").map(Number);
    const texto = new Date(ano, mes - 1, 1)
        .toLocaleDateString("pt-BR", { month: "long", year: "numeric" });
    return texto.charAt(0).toUpperCase() + texto.slice(1);
}

function criarCardReserva(reserva) {
    const el = (tag, classe, texto, pai) => {
        const x = document.createElement(tag);
        if (classe) x.className = classe;
        if (texto !== undefined) x.textContent = texto;
        if (pai) pai.appendChild(x);
        return x;
    };

    const card = el("div", `painel-reserva ${CLASSES_STATUS[reserva.status_nome] || ""}`);
    const cabecalho = el("div", "cabecalho-reserva", undefined, card);
    const nome = el("h3", "", undefined, cabecalho);
    iconeCard("fa-user", nome);
    nome.appendChild(document.createTextNode(" " + (reserva.cliente_nome || "")));
    const etiquetas = el("div", "etiquetas-reserva", undefined, cabecalho);
    const quando = quandoE(reserva);
    if (quando && STATUS_POR_VIR.includes(reserva.status_nome)) {
        el("span", "badge-quando", quando, etiquetas);
    }
    el("span", "badge-status", NOMES_STATUS[reserva.status_nome] || reserva.status_nome || "", etiquetas);

    const info = el("div", "info-reserva", undefined, card);
    const linha = (icone, rotulo, valor) => {
        const p = el("p", "", undefined, info);
        iconeCard(icone, p);
        el("strong", "", " " + rotulo, p);
        p.appendChild(document.createTextNode(" " + (valor ?? "")));
    };
    linha("fa-hashtag", "Código:", reserva.codigo_reserva);
    linha("fa-calendar-day", "Data:", dataDaReserva(reserva.data_reserva));
    linha("fa-clock", "Horário:", `${(reserva.hora_inicio || "").slice(0, 5)} às ${(reserva.hora_fim || "").slice(0, 5)}`);
    linha("fa-money-bill-wave", "Total:", emReais(reserva.valor_total));

    const acoes = el("div", "acoes-reserva", undefined, card);
    const ver = el("button", "btn-ver", undefined, acoes);
    iconeCard("fa-eye", ver);
    ver.appendChild(document.createTextNode(" Ver"));
    ver.addEventListener("click", () => abrirReserva(reserva.codigo_reserva));

    if (reserva.alteracao && reserva.alteracao.situacao === "PENDENTE") {
        const caixa = el("div", "alteracao-card");
        const tituloAlteracao = el("strong", "", undefined, caixa);
        iconeCard("fa-arrows-rotate", tituloAlteracao);
        tituloAlteracao.appendChild(document.createTextNode(" Pedido de alteração"));
        const ul = el("ul", "", undefined, caixa);
        linhasDaAlteracao(reserva.alteracao).forEach(t => el("li", "", t, ul));
        card.insertBefore(caixa, acoes);
    }

    const decisoes = {
        ALTERACAO_SOLICITADA: [["aprovarAlteracao", "fa-check", "Aprovar"], ["rejeitarAlteracao", "fa-xmark", "Rejeitar"]],
        CANCELAMENTO_SOLICITADO: [["aprovarCancelamento", "fa-check", "Aprovar"], ["rejeitarCancelamento", "fa-xmark", "Rejeitar"]]
    }[reserva.status_nome] || [];

    decisoes.forEach(([funcao, icone, rotulo]) => {
        const botao = el("button", funcao.startsWith("aprovar") ? "btn-decisao btn-decisao-sim" : "btn-decisao btn-decisao-nao", undefined, acoes);
        iconeCard(icone, botao);
        botao.appendChild(document.createTextNode(" " + rotulo));
        botao.addEventListener("click", () => window[funcao](reserva.codigo_reserva));
    });

    return card;
}

// Ícone padronizado (Font Awesome) dos cards da lista.
function iconeCard(classe, pai) {
    const i = document.createElement("i");
    i.className = `fa-solid ${classe}`;
    i.setAttribute("aria-hidden", "true");
    pai.appendChild(i);
    return i;
}

function mostrarListaVazia(texto) {
    const vazio = document.createElement("div");
    vazio.className = "lista-vazia";
    vazio.textContent = texto;
    listaReservas.appendChild(vazio);
}

function separarPorAba() {
    const agora = new Date();
    const abas = { proximas: [], realizadas: [], canceladas: [] };
    todasReservas.forEach(r => abas[abaDaReserva(r, agora)].push(r));
    return abas;
}

function renderizarPorMes(lista, mostrarTotal) {
    const meses = new Map();
    lista.forEach(r => {
        const chave = (r.data_reserva || "").slice(0, 7);
        if (!meses.has(chave)) meses.set(chave, []);
        meses.get(chave).push(r);
    });

    let primeiro = true;
    meses.forEach((reservas, chave) => {
        const bloco = document.createElement("details");
        bloco.className = "mes-reservas";
        bloco.open = primeiro;  // só o mês mais recente vem aberto
        primeiro = false;

        const titulo = document.createElement("summary");
        const nome = document.createElement("span");
        nome.textContent = nomeDoMes(chave);
        const resumo = document.createElement("small");
        resumo.textContent = `${reservas.length} ${reservas.length === 1 ? "reserva" : "reservas"}`;
        if (mostrarTotal) {
            const total = reservas.reduce((soma, r) => soma + Number(r.valor_total || 0), 0);
            resumo.textContent += ` · ${emReais(total)}`;
        }
        titulo.append(nome, resumo);

        const grade = document.createElement("div");
        grade.className = "mes-reservas-lista";
        reservas.forEach(r => grade.appendChild(criarCardReserva(r)));

        bloco.append(titulo, grade);
        listaReservas.appendChild(bloco);
    });
}

function renderizarReservas() {
    listaReservas.replaceChildren();
    const abas = separarPorAba();

    document.querySelectorAll(".aba-reservas").forEach(aba => {
        const ativa = aba.dataset.aba === abaAtual;
        aba.classList.toggle("ativo", ativa);
        aba.setAttribute("aria-selected", ativa ? "true" : "false");
        const conta = aba.querySelector(".aba-conta");
        if (conta) conta.textContent = abas[aba.dataset.aba].length;
    });

    // Mesmo número da aba, para o card e a aba nunca discordarem.
    const cardProximas = document.getElementById("indProximas");
    if (cardProximas) cardProximas.textContent = abas.proximas.length;

    const filtros = document.getElementById("filtrosProximas");
    if (filtros) filtros.hidden = abaAtual !== "proximas";

    if (abaAtual === "proximas") {
        let lista = ordenarPorData(abas.proximas, false);
        if (filtroAtual !== "TODAS") {
            lista = lista.filter(r => r.status_nome === filtroAtual);
        }
        if (!lista.length) {
            mostrarListaVazia(filtroAtual === "TODAS"
                ? "Nenhuma reserva por vir."
                : "Nenhuma reserva por vir com esta situação.");
            return;
        }
        lista.forEach(r => listaReservas.appendChild(criarCardReserva(r)));
        return;
    }

    const lista = ordenarPorData(abas[abaAtual], true);
    if (!lista.length) {
        mostrarListaVazia(abaAtual === "realizadas"
            ? "Nenhuma reserva realizada ainda."
            : "Nenhuma reserva cancelada ou expirada.");
        return;
    }
    renderizarPorMes(lista, abaAtual === "realizadas");
}

/* ===========================
   INDICADORES DO TOPO
=========================== */

async function carregarIndicadores() {
    try {
        const resposta = await fetchAdmin(`${API_URL}/painel/indicadores/`);
        if (!resposta.ok) return;
        const dados = await resposta.json();
        const pendencias = dados.pendencias || {};
        const fins = dados.fins_de_semana || {};
        const escrever = (id, texto) => {
            const alvo = document.getElementById(id);
            if (alvo) alvo.textContent = texto;
        };

        escrever("indReceita", emReais(dados.receita));
        escrever("indReceitaMes", `Mês ${dados.mes || ""} · ${fins.ocupados ?? 0} de ${fins.total ?? 0} fins de semana ocupados`);
        escrever("indAlteracoes", pendencias.alteracoes ?? 0);
        escrever("indCancelamentos", pendencias.cancelamentos ?? 0);
        escrever("indAguardando", pendencias.aguardando_pagamento ?? 0);
        escrever("indDevolucoes", pendencias.devolucoes_manuais ?? 0);
        escrever("indDevolucoesValor", Number(pendencias.devolucoes_manuais_valor || 0) > 0
            ? `${emReais(pendencias.devolucoes_manuais_valor)} a devolver`
            : "Nada a devolver");

        // Destaca o que precisa de atenção.
        document.querySelectorAll(".dashboard-card[data-contador]").forEach(card => {
            const valor = Number(document.getElementById(card.dataset.contador)?.textContent || 0);
            card.classList.toggle("tem-pendencia", valor > 0);
        });
    } catch (erro) {
        // Os indicadores são extras: a lista continua funcionando sem eles.
    }
}

async function executarAcaoReserva(codigo, rota, acao) {
    if (!(await confirmar(`Confirma ${acao} da reserva ${codigo}?`))) return;
    try {
        const resposta = await fetchAdmin(`${API_URL}/${rota}/`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ codigo_reserva: codigo })
        });
        const dados = await resposta.json().catch(() => ({}));
        if (resposta.status === 401) {
            localStorage.removeItem("adminUsername");
            window.location.href = "admin-login.html";
            return;
        }
        const mensagem = dados.erro || dados.detail || dados.mensagem || "Operação concluída.";
        if (!resposta.ok) {
            avisar(mensagem);
            return;
        }
        avisar(mensagem);
        await carregarReservas();
    } catch (erro) {
        avisar(erro.message || "Não foi possível concluir a operação.");
    }
}

function aprovarAlteracao(codigo) { return executarAcaoReserva(codigo, "aprovar-alteracao", "a aprovação"); }
function rejeitarAlteracao(codigo) { return executarAcaoReserva(codigo, "rejeitar-alteracao", "a rejeição"); }
function aprovarCancelamento(codigo) { return executarAcaoReserva(codigo, "aprovar-cancelamento", "a aprovação"); }
function rejeitarCancelamento(codigo) { return executarAcaoReserva(codigo, "rejeitar-cancelamento", "a rejeição"); }
window.aprovarAlteracao = aprovarAlteracao;
window.rejeitarAlteracao = rejeitarAlteracao;
window.aprovarCancelamento = aprovarCancelamento;
window.rejeitarCancelamento = rejeitarCancelamento;

const modal = document.getElementById("modalReserva");
const botaoFecharModal = document.getElementById("fecharModal");

botaoFecharModal.onclick = function () {

    modal.style.display = "none";

}

window.onclick = function (event) {

    if (event.target === modal) {

        modal.style.display = "none";

    }

}

document.addEventListener("keydown", function (event) {

    // Com o documento aberto por cima, o Esc fecha só o documento.
    if (event.key === "Escape" && !document.body.classList.contains("doc-leitura-aberta")) {

        modal.style.display = "none";

    }

});

async function logoutAdmin() {

    // Este aparelho deixa de receber as notificações (js/admin-notificacoes.js).
    if (typeof window.desligarPushDesteAparelho === "function") {
        await window.desligarPushDesteAparelho();
    }

    // Encerra a sessão no servidor (os cookies saem do navegador).
    try {
        await fetchPainel(`${API_URL}/admin-logout/`, { method: "POST" });
    } catch (erro) {
        // sem conexão: a sessão vence sozinha no prazo dela
    }

    localStorage.removeItem("adminUsername");

    window.location.href = "admin-login.html";

}

// A busca procura em todas as reservas (qualquer aba), por código ou nome.
function buscarReservaPorCodigo() {

    const termo = campoBuscaReserva.value.trim().toLowerCase();

    if (!termo) {
        renderizarReservas();
        return;
    }

    const achadas = ordenarPorData(
        todasReservas.filter(r =>
            (r.codigo_reserva || "").toLowerCase().includes(termo) ||
            (r.cliente_nome || "").toLowerCase().includes(termo)
        ),
        true
    );

    listaReservas.replaceChildren();

    const resumo = document.createElement("p");
    resumo.className = "resumo-busca";
    resumo.textContent = achadas.length
        ? `${achadas.length} ${achadas.length === 1 ? "reserva encontrada" : "reservas encontradas"} em todas as abas.`
        : "Nenhuma reserva encontrada com esse código ou nome.";
    listaReservas.appendChild(resumo);

    achadas.forEach(r => listaReservas.appendChild(criarCardReserva(r)));

}

function limparBuscaReserva() {

    campoBuscaReserva.value = "";

    renderizarReservas();

}

/* ===========================
   ABAS E FILTROS
=========================== */

const botoesFiltro = document.querySelectorAll(".filtro");

function escolherFiltro(status) {
    filtroAtual = status;
    botoesFiltro.forEach(btn =>
        btn.classList.toggle("ativo", btn.dataset.status === status)
    );
}

botoesFiltro.forEach(botao => {
    botao.addEventListener("click", () => {
        escolherFiltro(botao.dataset.status);
        renderizarReservas();
    });
});

document.querySelectorAll(".aba-reservas").forEach(aba => {
    aba.addEventListener("click", () => {
        abaAtual = aba.dataset.aba;
        campoBuscaReserva.value = "";
        renderizarReservas();
    });
});

function irParaLista(aba, status = "TODAS") {
    abaAtual = aba;
    escolherFiltro(status);
    campoBuscaReserva.value = "";
    renderizarReservas();
    document.getElementById("reservas").scrollIntoView({ behavior: "smooth" });
}

window.irParaLista = irParaLista;

/* ===========================
   DASHBOARD (cards clicáveis)
=========================== */

document.querySelectorAll(".dashboard-card[data-ir]").forEach(card => {

    const abrir = () => {
        const [destino, status] = card.dataset.ir.split(":");
        if (destino === "devolucoes") {
            if (typeof window.abrirDevolucoesPendentes === "function") {
                window.abrirDevolucoesPendentes();
            }
            return;
        }
        irParaLista(destino, status || "TODAS");
    };

    card.addEventListener("click", abrir);
    card.addEventListener("keydown", (evento) => {
        if (evento.key === "Enter" || evento.key === " ") {
            evento.preventDefault();
            abrir();
        }
    });

});


/* ===========================
   BUSCA COM ENTER
=========================== */

campoBuscaReserva.addEventListener("keypress", (e) => {

    if (e.key === "Enter") {

        buscarReservaPorCodigo();

    }

});
/* ===========================
   INICIALIZAÇÃO
=========================== */

document.addEventListener("DOMContentLoaded", () => {

    carregarReservas();

});

/* ===========================
   Area de pesquisa do cliente
=========================== */

async function abrirModalClientes() {

    const modal = document.getElementById("modalClientes");
    const resultado = document.getElementById("resultadoClientes");
    const campo = document.getElementById("campoBuscaCliente");

    if (!modal || !resultado) {
        return;
    }

    modal.style.display = "flex";

    if (campo) {
        campo.value = "";
    }

    resultado.innerHTML = `
        <p class="mensagem-clientes">
            Carregando clientes...
        </p>
    `;

    try {

    const resposta = await fetchAdmin(`${API_URL}/clientes/`, {
        method: "GET"
    });

        if (!resposta.ok) {
            throw new Error("Erro ao carregar clientes.");
        }

        clientesEncontrados = await resposta.json();

        mostrarClientes(clientesEncontrados);

    } catch (erro) {

        console.error(erro);

        resultado.innerHTML = `
            <p class="mensagem-clientes">
                Não foi possível carregar os clientes.
            </p>
        `;

    }

}

function renderizarClientes(resultado, clientes, classe='cliente-resultado') {
    resultado.replaceChildren();
    clientes.forEach(cliente => {
        const row=document.createElement('div'); row.className=classe;
        const details=document.createElement('div'); const nome=document.createElement('strong'); nome.textContent=cliente.nome||''; details.appendChild(nome);
        [['CPF',cliente.cpf],['Telefone',cliente.telefone],['E-mail',cliente.email]].forEach(([label,value])=>{const p=document.createElement('p');p.textContent=label+': '+(value||'');details.appendChild(p);});
        const button=document.createElement('button');button.className='btn-ver-cliente';button.textContent='Ver cliente';button.addEventListener('click',()=>verCliente(cliente.id));row.append(details,button);resultado.appendChild(row);
    });
}
function mostrarClientes(clientes) {
    const resultado=document.getElementById('resultadoClientes'); if(!resultado)return;
    if(!clientes.length){const p=document.createElement('p');p.className='mensagem-clientes';p.textContent='Nenhum cliente cadastrado.';resultado.replaceChildren(p);return;}
    renderizarClientes(resultado,clientes);
}

function fecharModalClientes() {

    const modal = document.getElementById("modalClientes");

    if (modal) {
        modal.style.display = "none";
    }

}

async function buscarClientes() {


    const campo = document.getElementById("campoBuscaCliente");
    const resultado = document.getElementById("resultadoClientes");

    const busca = campo.value.trim().toLowerCase();

    if (!busca) {

        resultado.innerHTML = `
            <p class="mensagem-clientes">
                Digite o nome, CPF ou telefone do cliente.
            </p>
        `;

        return;
    }

    try {

        const resposta = await fetchAdmin(`${API_URL}/clientes/`, {
            method: "GET"
        });

        if (!resposta.ok) {
            throw new Error("Erro ao buscar clientes.");
        }

        const clientes = await resposta.json();

        clientesEncontrados = clientes.filter(cliente => {

            return (
                cliente.nome.toLowerCase().includes(busca) ||
                cliente.cpf.includes(busca) ||
                cliente.telefone.includes(busca)
            );

        });

        if (clientesEncontrados.length === 0) {

            resultado.innerHTML = `
                <p class="mensagem-clientes">
                    Nenhum cliente encontrado.
                </p>
            `;

            return;
        }

renderizarClientes(resultado, clientesEncontrados, "cliente-encontrado");

    } catch (erro) {

        console.error(erro);

        resultado.innerHTML = `
            <p class="mensagem-clientes">
                Não foi possível carregar os clientes.
            </p>
        `;

    }

}

function verCliente(id) {
    const cliente=clientesEncontrados.find(item=>item.id===id);
    if(!cliente){avisar('Cliente não encontrado.');return;}
    const resultado=document.getElementById('resultadoClientes');
    const el=(tag,cls,text,parent)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined)n.textContent=text;parent?.appendChild(n);return n;};
    const detalhes=el('div','detalhes-cliente',undefined,resultado);const cab=el('div','cabecalho-cliente',undefined,detalhes);const inner=el('div','',undefined,cab);
    el('span','modal-subtitulo','Cliente selecionado',inner);el('h2','','👤 '+(cliente.nome||''),inner);
    const grid=el('div','grid-modal',undefined,detalhes);let box=el('div','info-box',undefined,grid);el('h3','','👤 Informações pessoais',box);
    const field=(parent,label,value)=>{const p=el('p','',undefined,parent);el('strong','',label,p);p.appendChild(document.createTextNode(' '+(value||'')));};
    field(box,'Nome',cliente.nome);field(box,'CPF',cliente.cpf);box=el('div','info-box',undefined,grid);el('h3','','📞 Contato',box);field(box,'Telefone',cliente.telefone);field(box,'E-mail',cliente.email);
    box=el('div','info-box info-box-full',undefined,grid);el('h3','','📅 Cadastro',box);field(box,'Cadastrado em',new Date(cliente.criado_em).toLocaleDateString('pt-BR'));
    const actions=el('div','acoes-cliente',undefined,detalhes);const back=el('button','btn-voltar-cliente','Voltar',actions);back.addEventListener('click',voltarBuscaClientes);const edit=el('button','btn-editar-cliente','Editar cliente',actions);edit.addEventListener('click',()=>editarCliente(cliente.id));
    const ficha=el('button','btn-editar-cliente','Ficha completa',actions);ficha.addEventListener('click',()=>{fecharModalClientes();abrirFichaCliente(cliente.id);});
}

function voltarBuscaClientes() {

    const resultado = document.getElementById("resultadoClientes");

    if (!resultado) {
        return;
    }

    if (clientesEncontrados.length === 0) {

        resultado.innerHTML = `
            <p class="nenhum-cliente">
                Nenhum cliente encontrado.
            </p>
        `;

        return;

    }

    renderizarClientes(resultado, clientesEncontrados, "cliente-encontrado");

}

function editarCliente(id) {
    const cliente=clientesEncontrados.find(item=>item.id===id);if(!cliente){avisar('Cliente não encontrado.');return;}
    const resultado=document.getElementById('resultadoClientes');const el=(tag,cls,text,parent)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined)n.textContent=text;parent?.appendChild(n);return n;};
    const detalhes=el('div','detalhes-cliente',undefined,resultado);const cab=el('div','cabecalho-cliente',undefined,detalhes);const inner=el('div','',undefined,cab);el('span','modal-subtitulo','Editando cliente',inner);el('h2','','👤 '+(cliente.nome||''),inner);
    const grid=el('div','grid-modal',undefined,detalhes);let box=el('div','info-box',undefined,grid);el('h3','','👤 Informações pessoais',box);
    const input=(parent,label,id,type,value)=>{el('label','',label,parent);const field=el('input','',undefined,parent);field.type=type;field.id=id;field.value=value||'';};
    input(box,'Nome','editarNome','text',cliente.nome);input(box,'CPF','editarCpf','text',cliente.cpf);box=el('div','info-box',undefined,grid);el('h3','','📞 Contato',box);input(box,'Telefone','editarTelefone','text',cliente.telefone);input(box,'E-mail','editarEmail','email',cliente.email);
    const actions=el('div','acoes-cliente',undefined,detalhes);const cancel=el('button','btn-voltar-cliente','Cancelar',actions);cancel.addEventListener('click',()=>verCliente(cliente.id));const save=el('button','btn-editar-cliente','Salvar alterações',actions);save.addEventListener('click',()=>salvarCliente(cliente.id));
}

async function salvarCliente(id) {

    const nome = document.getElementById("editarNome").value.trim();
    const cpf = document.getElementById("editarCpf").value.trim();
    const telefone = document.getElementById("editarTelefone").value.trim();
    const email = document.getElementById("editarEmail").value.trim();

    if (!nome || !cpf || !telefone || !email) {

        avisar("Preencha todos os campos.");
        return;

    }

    try {

        const resposta = await fetchAdmin(
            `${API_URL}/clientes/${id}/`,
            {
                method: "PATCH",

                headers: {
                    "Content-Type": "application/json"
                },

                body: JSON.stringify({
                    nome: nome,
                    cpf: cpf,
                    telefone: telefone,
                    email: email
                })
            }
        );

        const clienteAtualizado = await resposta.json();

        if (!resposta.ok) {

            console.error(clienteAtualizado);

            avisar(
                "Não foi possível atualizar o cliente."
            );

            return;

        }

        // Atualiza o cliente na lista que já carregamos
        const indice = clientesEncontrados.findIndex(
            cliente => cliente.id === id
        );

        if (indice !== -1) {

            clientesEncontrados[indice] = clienteAtualizado;

        }

        avisar("Cliente atualizado com sucesso!");

        // Volta para a tela de detalhes
        verCliente(id);

    } catch (erro) {

        console.error(erro);

        avisar(
            "Erro ao conectar com o servidor."
        );

    }

}


function carregarProximaReserva() {
    const conteudo = document.getElementById('conteudoProximaReserva');
    if (!conteudo) return;

    // Sempre limpa: tira o "Carregando..." e não duplica ao recarregar.
    conteudo.replaceChildren();

    const el = (tag, cls, text, parent) => {
        const n = document.createElement(tag);
        if (cls) n.className = cls;
        if (text !== undefined) n.textContent = text;
        parent?.appendChild(n);
        return n;
    };

    // Reservas que vão acontecer (inclusive com pedido em análise).
    const vaiAcontecer = ['CONFIRMADA', 'ALTERACAO_SOLICITADA', 'CANCELAMENTO_SOLICITADO'];
    const hoje = new Date();
    hoje.setHours(0, 0, 0, 0);
    const dataDe = (r) => new Date(r.data_reserva + 'T00:00:00');

    const futuras = todasReservas
        .filter(r => vaiAcontecer.includes(r.status_nome) && dataDe(r) >= hoje)
        .sort((a, b) => dataDe(a) - dataDe(b) || (a.hora_inicio || '').localeCompare(b.hora_inicio || ''));

    if (!futuras.length) {
        const vazio = el('div', 'sem-proxima-reserva', undefined, conteudo);
        el('i', 'fa-solid fa-calendar-xmark', undefined, vazio);
        el('p', '', 'Nenhuma reserva marcada para os próximos dias.', vazio);
        return;
    }

    const r = futuras[0];
    const data = dataDe(r);
    const dias = Math.round((data - hoje) / 86400000);
    const contagem = dias === 0 ? 'É hoje!' : dias === 1 ? 'Amanhã' : `Faltam ${dias} dias`;

    const card = el('div', 'pr-card' + (dias <= 1 ? ' pr-card-urgente' : ''), undefined, conteudo);

    // Data em destaque
    const quando = el('div', 'pr-quando', undefined, card);
    const inicial = (t) => t.charAt(0).toUpperCase() + t.slice(1);
    el('span', 'pr-semana', inicial(data.toLocaleDateString('pt-BR', { weekday: 'long' })), quando);
    el('strong', 'pr-dia', String(data.getDate()).padStart(2, '0'), quando);
    el('span', 'pr-mes', inicial(data.toLocaleDateString('pt-BR', { month: 'long' })) + ' ' + data.getFullYear(), quando);
    el('span', 'pr-contagem', contagem, quando);

    // Detalhes
    const detalhes = el('div', 'pr-detalhes', undefined, card);
    const nome = el('h3', 'pr-cliente', undefined, detalhes);
    el('i', 'fa-solid fa-user', undefined, nome);
    nome.appendChild(document.createTextNode(' ' + (r.cliente_nome || 'Cliente')));
    el('span', 'pr-codigo', 'Reserva ' + (r.codigo_reserva || ''), detalhes);

    const lista = el('div', 'pr-itens', undefined, detalhes);
    const item = (icone, rotulo, valor) => {
        const caixa = el('div', 'pr-item', undefined, lista);
        el('i', icone, undefined, caixa);
        const texto = el('div', '', undefined, caixa);
        el('span', 'pr-rotulo', rotulo, texto);
        el('strong', '', valor, texto);
        return caixa;
    };

    const extras = Number(r.horas_extras) || 0;
    item('fa-solid fa-clock', 'Horário',
        `${(r.hora_inicio || '').slice(0, 5)} às ${(r.hora_fim || '').slice(0, 5)} (${8 + extras}h)`);
    item('fa-solid fa-users', 'Convidados', r.quantidade_convidados ? String(r.quantidade_convidados) : '—');
    item('fa-solid fa-money-bill-wave', 'Valor', Number(r.valor_total || 0).toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' }));

    if (r.telefone) {
        const tel = item('fa-solid fa-phone', 'Telefone', '');
        const numero = String(r.telefone).replace(/\D/g, '');
        const link = el('a', 'pr-telefone', r.telefone, tel.querySelector('strong'));
        link.href = 'https://wa.me/55' + numero;
        link.target = '_blank';
        link.rel = 'noopener noreferrer';
        link.title = 'Abrir conversa no WhatsApp';
    }

    // Aviso se há pedido pendente nessa reserva
    if (r.status_nome !== 'CONFIRMADA') {
        const texto = r.status_nome === 'ALTERACAO_SOLICITADA'
            ? 'O cliente pediu uma alteração nesta reserva. Veja e decida.'
            : 'O cliente pediu o cancelamento desta reserva. Veja e decida.';
        const aviso = el('p', 'pr-aviso', undefined, detalhes);
        el('i', 'fa-solid fa-triangle-exclamation', undefined, aviso);
        aviso.appendChild(document.createTextNode(' ' + texto));
    }

    // Ação
    const acoes = el('div', 'pr-acoes', undefined, card);
    const botao = el('button', 'btn-ver-proxima-reserva', 'Ver reserva', acoes);
    botao.type = 'button';
    botao.addEventListener('click', () => abrirReserva(r.codigo_reserva));

    // As seguintes
    const seguintes = futuras.slice(1, 4);
    if (seguintes.length) {
        const depois = el('div', 'pr-seguintes', undefined, conteudo);
        el('span', 'pr-seguintes-titulo', 'Depois dela', depois);
        seguintes.forEach(s => {
            const linha = el('button', 'pr-seguinte', undefined, depois);
            linha.type = 'button';
            el('strong', '', dataDe(s).toLocaleDateString('pt-BR', { weekday: 'short', day: '2-digit', month: '2-digit' }).replace('.', ''), linha);
            el('span', '', `${(s.hora_inicio || '').slice(0, 5)} · ${s.cliente_nome || ''}`, linha);
            linha.addEventListener('click', () => abrirReserva(s.codigo_reserva));
        });
        const total = futuras.length - 1;
        if (total > seguintes.length) {
            el('span', 'pr-mais', `+ ${total - seguintes.length} reserva(s) depois`, depois);
        }
    }
}

// As telas de Configurações ficam em admin-config.js.
