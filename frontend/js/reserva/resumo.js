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

    // Data curta ("sáb., 26/12/2026") e horário com o fim da festa.
    const data = reserva.getData();
    let dataTexto = data || "—";
    if (data) {
        const [ano, mes, dia] = data.split("-").map(Number);
        dataTexto = new Date(ano, mes - 1, dia).toLocaleDateString("pt-BR", {
            weekday: "short", day: "2-digit", month: "2-digit", year: "numeric"
        });
    }
    document.getElementById("summary-data").textContent = dataTexto;

    const horario = reserva.getHorario();
    document.getElementById("summary-horario").textContent =
        horario && typeof faixaDeHorario === "function"
            ? faixaDeHorario(horario, resumo.duracao).replace(" (do dia seguinte)", "")
            : (horario || "—");

    document.getElementById("summary-duracao").textContent =
        `${configuracoes.duracaoReserva + reserva.getHorasExtras()} horas`;

    document.getElementById("summary-reserva").textContent =
        reaisDoResumo(resumo.valorReserva);

    // Regra v2: quanto do valor da reserva é data e quanto é material.
    const divisao = document.getElementById("summary-divisao");
    if (divisao) {
        divisao.hidden = !(resumo.valorMateriais > 0);
        divisao.textContent =
            `Data ${reaisDoResumo(resumo.valorReserva - resumo.valorMateriais)} + ` +
            `materiais de limpeza e higiene ${reaisDoResumo(resumo.valorMateriais)}`;
    }

    document.getElementById("summary-horas").textContent =
        reaisDoResumo(resumo.valorHorasExtras);

    document.getElementById("summary-adicionais").textContent =
        reaisDoResumo(resumo.valorAdicionais);

    document.getElementById("summary-desconto").textContent =
        reaisDoResumo(resumo.desconto);

    const taxa = document.getElementById("summary-taxa");
    if (taxa) {
        taxa.textContent = reaisDoResumo(resumo.taxaServico);
        const linhaTaxa = document.getElementById("summary-linha-taxa");
        if (linhaTaxa) linhaTaxa.hidden = !(resumo.taxaServico > 0);
    }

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