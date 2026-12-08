// ======================================
// HORAS EXTRAS
// ======================================

document.addEventListener("DOMContentLoaded", () => {

    reserva.addListener(renderizarHorasExtras);

    renderizarHorasExtras();

});

// ======================================

function valorDaHoraExtra() {

    const configuracoes = reserva.getConfiguracoes() || {};

    return Number(
        configuracoes.valor_hora_extra ??
        configuracoes.valorHoraExtra ?? 0
    );

}

function reaisHoraExtra(valor) {

    return Number(valor || 0).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });

}

function renderizarHorasExtras() {

    const container =
        document.getElementById("horas-extras-container");

    if (!container) return;

    container.replaceChildren();

    const maximo = reserva.getMaxHorasExtras();
    const valorHora = valorDaHoraExtra();
    const configuracoes = reserva.getConfiguracoes() || {};
    const horasInclusas = Number(configuracoes.duracao_reserva ?? configuracoes.duracaoReserva ?? 8);

    // Preço da hora extra, acima das opções.
    const aviso = document.getElementById("horas-extras-preco");
    if (aviso) {
        aviso.textContent = valorHora > 0
            ? `Cada hora extra custa ${reaisHoraExtra(valorHora)}. A reserva já inclui ${horasInclusas} horas.`
            : "";
    }

    const horario = reserva.getHorario();

    for (let i = 0; i <= maximo; i++) {

        const card = document.createElement("button");
        card.type = "button";
        card.className = "hora-extra-card";

        const titulo = document.createElement("strong");
        titulo.className = "hora-extra-titulo";
        titulo.textContent = i === 0
            ? "Sem horas extras"
            : `+${i} hora${i > 1 ? "s" : ""}`;

        const preco = document.createElement("span");
        preco.className = "hora-extra-preco";
        preco.textContent = i === 0
            ? "Incluso no valor"
            : `+ ${reaisHoraExtra(i * valorHora)}`;

        card.append(titulo, preco);

        // Até que horas vai a festa com esta opção.
        if (horario && typeof faixaDeHorario === "function") {
            const fim = document.createElement("small");
            fim.className = "hora-extra-fim";
            fim.textContent = "Termina às " +
                faixaDeHorario(horario, horasInclusas + i).split(" às ")[1];
            card.appendChild(fim);
        }

        const selecionado = i === reserva.getHorasExtras();
        card.classList.toggle("selected", selecionado);
        card.setAttribute("aria-pressed", selecionado ? "true" : "false");

        card.addEventListener("click", () => {

            controller.definirHorasExtras(i);

        });

        container.appendChild(card);

    }

}
