// ======================================
// RASCUNHO DA RESERVA (login no fim)
//
// Qualquer pessoa monta a reserva (data, horário, extras, adicionais,
// convidados, cupom). Ao clicar em "Finalizar" sem estar logada, as
// escolhas ficam guardadas neste navegador e ela vai para "Entrar" (ou
// cria a conta). Depois do login ela volta para cá: a reserva é refeita a
// partir do rascunho e segue direto para o pagamento.
//
// O rascunho só guarda escolhas, nunca valores: o servidor recalcula tudo.
// ======================================

const CHAVE_RASCUNHO = "reservaRascunho";
const VALIDADE_RASCUNHO_MS = 3 * 60 * 60 * 1000; // 3 horas

function guardarRascunho() {

    const rascunho = {
        data: reserva.getData(),
        horario: reserva.getHorario(),
        horasExtras: reserva.getHorasExtras(),
        adicionais: reserva.getAdicionaisSelecionados().map(a => a.id),
        convidados: Number(document.getElementById("cliente-convidados")?.value) || null,
        cupom: reservaService.getCupomAplicado()?.cupom_codigo || "",
        // Versões aceitas na etapa Termos, antes de ir entrar na conta
        aceites: termosReserva.aceites(),
        politicaAceita: politicaCancelamento.versaoAceita(),
        salvoEm: Date.now()
    };

    try {
        localStorage.setItem(CHAVE_RASCUNHO, JSON.stringify(rascunho));
        return true;
    } catch (erro) {
        return false;
    }

}

function lerRascunho() {

    try {

        const rascunho = JSON.parse(localStorage.getItem(CHAVE_RASCUNHO));

        if (!rascunho || !rascunho.data || !rascunho.horario) {
            return null;
        }

        if (Date.now() - Number(rascunho.salvoEm || 0) > VALIDADE_RASCUNHO_MS) {
            apagarRascunho();
            return null;
        }

        return rascunho;

    } catch (erro) {
        return null;
    }

}

function apagarRascunho() {

    try {
        localStorage.removeItem(CHAVE_RASCUNHO);
    } catch (erro) {
        // nada a fazer
    }

}

// Chamado pelo "Finalizar" quando a pessoa não está logada.
function irParaLoginComRascunho() {

    if (!guardarRascunho()) {
        alert("Não foi possível guardar sua reserva neste navegador. Entre na sua conta e monte a reserva de novo.");
    }

    window.location.href = "entrar.html?voltar=reservas.html&continuar=1";

}

function marcarHorarioNaTela(horario) {

    document.querySelectorAll(".horario-card").forEach(card => {
        card.classList.toggle("selected", card.textContent.trim() === horario);
    });

}

async function retomarRascunho() {

    const rascunho = lerRascunho();

    if (!rascunho || !cliente.conta) {
        return;
    }

    // Data e horário
    controller.selecionarData(rascunho.data);

    if (typeof destacarDataSelecionada === "function") {
        destacarDataSelecionada(rascunho.data);
    }

    controller.selecionarHorario(rascunho.horario);
    marcarHorarioNaTela(rascunho.horario);

    // Horas extras (nunca acima do que cabe no horário)
    const extras = Math.min(
        Number(rascunho.horasExtras) || 0,
        reserva.getMaxHorasExtras()
    );
    controller.definirHorasExtras(Math.max(extras, 0));

    // Adicionais que ainda existem e estão disponíveis
    const disponiveis = reserva.getAdicionaisDisponiveis();

    (rascunho.adicionais || []).forEach(id => {
        const adicional = disponiveis.find(a => a.id === id);
        if (adicional) reserva.adicionarAdicional(adicional);
    });

    // Convidados
    const campoConvidados = document.getElementById("cliente-convidados");

    if (campoConvidados && rascunho.convidados) {
        campoConvidados.value = rascunho.convidados;
        cliente.salvar();
    }

    // Termos aceitos antes de entrar na conta. Se um documento mudou nesse
    // meio-tempo, ele fica desmarcado e o cliente aceita a versão nova.
    await window.termosPronto;
    termosReserva.restaurar(rascunho.aceites, rascunho.politicaAceita);

    // Cupom (validado de novo pelo servidor)
    if (rascunho.cupom) {

        const campoCupom = document.getElementById("cupom-codigo");

        if (campoCupom && typeof resumoFinal !== "undefined") {
            campoCupom.value = rascunho.cupom;
            await resumoFinal.validarCupom(true);
        }

    }

    apagarRascunho();

    if (!termosReserva.completo()) {
        currentStep = titles.indexOf("Termos");
        updateWizard();
        alert("Um documento foi atualizado. Leia a versão atual e aceite para concluir.");
        return;
    }

    // Vai para o resumo e segue para o pagamento.
    currentStep = steps.length - 1;
    updateWizard();

    await finalizarReserva();

}

document.addEventListener("DOMContentLoaded", async () => {

    try {

        await Promise.all([window.appPronto, window.contaPronta]);

        const continuar =
            new URLSearchParams(window.location.search).get("continuar");

        if (continuar && lerRascunho() && cliente.conta) {
            await retomarRascunho();
        }

    } catch (erro) {

        console.error(erro);

    }

});
