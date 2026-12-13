const adminToken = localStorage.getItem("adminToken");

if (!adminToken) {
    window.location.href = "admin-login.html";
}

let reservas = [];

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

async function carregarReservas() {

    try {

        const resposta = await fetch(`${API_URL}/reservas/`, {
            headers: { "Authorization": `Token ${adminToken || ""}` }
        });

        // Login vencido (12 horas) ou encerrado
        if (resposta.status === 401) {
            localStorage.removeItem("adminToken");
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

    await carregarReservas();

    const calendarEl =
        document.getElementById("admin-calendar");

calendar = new FullCalendar.Calendar(calendarEl, {

    locale: "pt-br",

    buttonText: {
    today: "Hoje"
},

    initialView: "dayGridMonth",

    height: "auto",

    events: reservas
        .filter(reserva => !STATUS_FORA_DA_AGENDA.includes(reserva.status_nome))
        .map(eventoDaAgenda),

eventClick: function (info) {

    abrirReserva(
        info.event.extendedProps.codigo
    );

}

});

    calendar.render();

}
function voltarPainel() {
    window.location.href = "admin.html";
}
