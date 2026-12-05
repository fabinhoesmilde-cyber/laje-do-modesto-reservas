const API_URL = "http://127.0.0.1:8000/api";
const adminToken = localStorage.getItem("adminToken");

if (!adminToken) {
    window.location.href = "admin-login.html";
}

let reservas = [];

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

    events: reservas.map(reserva => ({

        title: reserva.codigo_reserva,

        start: reserva.data_reserva,

        extendedProps: {

            codigo: reserva.codigo_reserva

        }

    })),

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
