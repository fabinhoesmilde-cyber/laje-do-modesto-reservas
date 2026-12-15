// Login em cookies seguros (js/admin-sessao.js).
if (!painelComSessao()) {
    window.location.href = "admin-login.html";
}

let reservas = [];
let diasBloqueados = [];

// Reservas canceladas ou expiradas (o cliente não pagou a tempo) não
// seguram o dia: ficam fora da agenda, como no calendário do site.
const STATUS_FORA_DA_AGENDA = ["CANCELADA", "EXPIRADA"];

// Situações que ainda seguram o dia, mas pedem atenção: aparecem na agenda
// com outra cor e o aviso ao lado do código.
const AVISO_NA_AGENDA = {
    AGUARDANDO_PAGAMENTO: { texto: "aguardando pagamento", classe: "agenda-aguardando" },
    CANCELAMENTO_SOLICITADO: { texto: "pediu cancelamento", classe: "agenda-pedido" },
    ALTERACAO_SOLICITADA: { texto: "pediu alteração", classe: "agenda-pedido" },
};

function eventoDaAgenda(reserva) {
    const aviso = AVISO_NA_AGENDA[reserva.status_nome];
    return {
        title: aviso ? `${reserva.codigo_reserva} · ${aviso.texto}` : reserva.codigo_reserva,
        start: reserva.data_reserva,
        classNames: aviso ? [aviso.classe] : [],
        extendedProps: { codigo: reserva.codigo_reserva },
    };
}

// Data bloqueada pelo administrador (Configurações > Dias Bloqueados):
// faixa vermelha só informativa, sem "codigo", por isso o clique não abre nada.
function eventoDeBloqueio(dia) {
    const motivo = (dia.motivo || "").trim();
    return {
        title: motivo ? `Bloqueado: ${motivo}` : "Bloqueado",
        start: dia.data,
        allDay: true,
        classNames: ["agenda-bloqueio"],
    };
}

// Se esta busca falhar, as reservas continuam aparecendo e o administrador
// é avisado: uma agenda sem bloqueios não pode parecer completa.
async function carregarDiasBloqueados() {

    try {

        const resposta = await fetchPainel(`${API_URL}/dias-bloqueados/`);
        if (!resposta.ok) throw new Error(`HTTP ${resposta.status}`);
        diasBloqueados = await resposta.json();

    } catch (erro) {

        console.error(erro);
        document.getElementById("agenda-aviso-bloqueios").hidden = false;

    }

}

async function carregarReservas() {

    try {

        const resposta = await fetchPainel(`${API_URL}/reservas/`);

        // Login vencido (12 horas) ou encerrado
        if (resposta.status === 401) {
            localStorage.removeItem("adminUsername");
            alert("Sua sessão expirou. Entre novamente.");
            window.location.href = "admin-login.html";
            return;
        }

        reservas = await resposta.json();

    } catch (erro) {

        console.error(erro);

    }

}

document.addEventListener(
    "DOMContentLoaded",
    iniciarAgenda
);

let calendar;

async function iniciarAgenda() {

    await Promise.all([carregarReservas(), carregarDiasBloqueados()]);

    const calendarEl =
        document.getElementById("admin-calendar");

calendar = new FullCalendar.Calendar(calendarEl, {

    locale: "pt-br",

    buttonText: {
    today: "Hoje"
},

    initialView: "dayGridMonth",

    height: "auto",

    events: [
        ...diasBloqueados.map(eventoDeBloqueio),
        ...reservas
            .filter(reserva => !STATUS_FORA_DA_AGENDA.includes(reserva.status_nome))
            .map(eventoDaAgenda),
    ],

    // Texto completo também ao passar o mouse.
    eventDidMount: function (info) {
        info.el.title = info.event.title;
    },

eventClick: function (info) {

    const codigo = info.event.extendedProps.codigo;
    if (!codigo) return; // data bloqueada
    abrirReserva(codigo);

}

});

    calendar.render();

}
function voltarPainel() {
    window.location.href = "admin.html";
}
