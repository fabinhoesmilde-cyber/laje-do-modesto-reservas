// ======================================
// RESUMO DA RESERVA
// ======================================

// 900 -> "R$ 900,00"
function reaisDoResumo(valor) {
    return Number(valor || 0).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
}

function atualizarResumo() {

    const resumo = reservaService.calcularResumo();

    const configuracoes = reserva.getConfiguracoes();

    document.getElementById("summary-data").textContent =
        reserva.getData() || "—";

    document.getElementById("summary-horario").textContent =
        reserva.getHorario() || "—";

    document.getElementById("summary-duracao").textContent =
        `${configuracoes.duracaoReserva + reserva.getHorasExtras()} horas`;

    document.getElementById("summary-reserva").textContent =
        reaisDoResumo(resumo.valorReserva);

    document.getElementById("summary-horas").textContent =
        reaisDoResumo(resumo.valorHorasExtras);

    document.getElementById("summary-adicionais").textContent =
        reaisDoResumo(resumo.valorAdicionais);

    document.getElementById("summary-desconto").textContent =
        reaisDoResumo(resumo.desconto);

    document.getElementById("summary-total").textContent =
        reaisDoResumo(resumo.total);

    const totalRodape = document.getElementById("footer-total");

    if (totalRodape) {
        totalRodape.textContent = reaisDoResumo(resumo.total);
    }

}

reserva.addListener(() => {

    atualizarResumo();

});