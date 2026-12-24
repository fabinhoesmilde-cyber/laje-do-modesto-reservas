// ======================================
// WIZARD DE RESERVAS
// ======================================

// Etapas
const steps = document.querySelectorAll(".step");

// Botões
const btnNext = document.getElementById("btn-next");
const btnPrev = document.getElementById("btn-prev");

// Barra de progresso
const progressFill = document.querySelector(".progress-fill");

// Informações
const stepNumber = document.getElementById("step-number");
const stepTitle = document.getElementById("step-title");

// Etapa atual
let currentStep = 0;

// Nome das etapas
const titles = [
    "Calendário",
    "Horário",
    "Horas adicionais",
    "Adicionais",
    "Convidados",
    "Termos",
    "Resumo"
];

// ===============================
// Inicialização
// ===============================

document.addEventListener("DOMContentLoaded", () => {

    btnNext.addEventListener("click", avancarEtapa);
    btnPrev.addEventListener("click", voltarEtapa);

    const btnNovaReserva = document.getElementById("btn-nova-reserva");

    if (btnNovaReserva) {

        btnNovaReserva.addEventListener("click", () => {

            fecharSucesso();

            // Volta para o início do wizard
            currentStep = 0;
            updateWizard();

        });

    }

    updateWizard();

});

// ===============================
// Avançar
// ===============================

function avancarEtapa() {

    if (!validarEtapaAtual()) {
        return;
    }

    if (currentStep < steps.length - 1) {

        currentStep++;

        updateWizard();

        // Estatística (só com permissão): em que etapa as pessoas param.
        window.medirEvento?.("etapa_reserva", {
            etapa_numero: currentStep + 1,
            etapa_nome: titles[currentStep]
        });

    } else {

        finalizarReserva();

    }

}

// ===============================
// Voltar
// ===============================

function voltarEtapa() {

    if (currentStep > 0) {

        currentStep--;

        updateWizard();

    }

}

// ===============================
// Validação
// ===============================

function validarEtapaAtual() {

    switch (currentStep) {

        case 0:

            if (!reserva.getData()) {

                alert("Selecione uma data para continuar.");
                return false;

            }

            break;

        case 1:

            if (!reserva.getHorario()) {

                alert("Selecione um horário para continuar.");
                return false;

            }

            break;

        case 2:

            // Horas extras
            break;

        case 3:

            // Adicionais
            break;

        case 4:

            if (!cliente.mostrarErros()) {

                alert("Preencha corretamente os dados do cliente.");
                return false;

            }

            break;

        case 5:

            if (!termosReserva.validar()) {

                alert("Para continuar, marque todos os aceites desta etapa.");
                return false;

            }

            break;

    }

    return true;

}

// ===============================
// Atualiza Interface
// ===============================

function updateWizard() {

    steps.forEach(step => {

        step.classList.remove("active");

    });

    steps[currentStep].classList.add("active");

    if (currentStep === 6 && typeof resumoFinal !== "undefined") {

        resumoFinal.atualizar();

    }

    stepNumber.textContent =
        `Etapa ${currentStep + 1} de ${steps.length}`;

    stepTitle.textContent =
        titles[currentStep];

    const porcentagem =
        ((currentStep + 1) / steps.length) * 100;

    progressFill.style.width =
        porcentagem + "%";

    btnPrev.style.visibility =
        currentStep === 0 ? "hidden" : "visible";

    if (currentStep === steps.length - 1) {

        btnNext.textContent = textoBotaoFinal();

    } else {

        btnNext.textContent = "Próximo →";

    }

}

// ===============================
// Finalizar Reserva
// ===============================

// Evita enviar a mesma reserva duas vezes (duplo clique).
let enviandoReserva = false;

async function finalizarReserva() {

    if (enviandoReserva) {
        return;
    }

    enviandoReserva = true;
    btnNext.disabled = true;
    btnNext.textContent = "Enviando...";

    try {

        await enviarReserva();

    } finally {

        enviandoReserva = false;
        btnNext.disabled = false;
        btnNext.textContent = textoBotaoFinal();

    }

}

// Sem login, o último botão leva para entrar e depois ao pagamento.
function textoBotaoFinal() {

    return reserva.getCliente().logado
        ? "Finalizar Reserva"
        : "Entrar e finalizar";

}

async function enviarReserva() {

    // Login no fim: guarda as escolhas e vai para "Entrar".
    if (!reserva.getCliente().logado) {
        irParaLoginComRascunho();
        return;
    }

    const resumo = reservaService.calcularResumo();
    const cliente = reserva.getCliente();

    const dados = {

        nome: cliente.nome,
        cpf: cliente.cpf,
        telefone: cliente.telefone,
        email: cliente.email,
        convidados: cliente.convidados,

        data: reserva.getData(),
        hora_inicio: reserva.getHorario(),
        duracao: resumo.duracao,

        horas_extras: reserva.getHorasExtras(),

        valor_reserva: resumo.valorReserva,
        valor_adicionais: resumo.valorAdicionais,
        desconto: resumo.desconto,
        total: resumo.total,

        cupom_codigo:
            reservaService.getCupomAplicado()?.cupom_codigo || null,

        adicionais: reserva.getAdicionaisSelecionados().map(a => ({
            id: a.id
        })),

        // Versões dos documentos aceitos (o servidor confere e registra)
        aceites: termosReserva.aceites(),

        // Tabela de multas aceita (regra v2)
        politica_aceita: politicaCancelamento.versaoAceita()

    };

    const cabecalhos = {
        "Content-Type": "application/json"
    };

    // Cliente logado: o servidor usa a conta, então não mandamos os
    // dados pessoais, só o login.
    if (cliente.logado) {

        delete dados.nome;
        delete dados.cpf;
        delete dados.telefone;
        delete dados.email;

        Object.assign(cabecalhos, cabecalhosDoLogin("POST"));

    }

    try {

        const resposta = await fetch(
            `${API_URL}/criar-reserva/`,
            {
                method: "POST",
                headers: cabecalhos,
                body: JSON.stringify(dados),
                credentials: "include"
            }
        );

        if (resposta.status === 401) {

            esquecerLoginDoCliente();

            alert("Sua sessão expirou. Entre de novo para concluir a reserva.");

            irParaLoginComRascunho();
            return;

        }

        const resultado = await resposta.json();

        if (!resposta.ok) {

            alert(resultado.erro || "Erro ao criar reserva.");

            // Termo mudou ou faltou aceite: volta para a etapa Termos com a
            // versão atual, sem nada marcado.
            if (resultado.aceites_faltando || resultado.aceites_desatualizados) {
                await termosReserva.carregar();
                currentStep = titles.indexOf("Termos");
                updateWizard();
            }

            return;

        }

        // Pagamento online: guarda a chave para a página de retorno e
        // leva o cliente para pagar no Mercado Pago.
        const pagamento = resultado.pagamento || {};
        const linkPagamento = pagamento.necessario
            ? linkDoMercadoPago(pagamento.link)
            : null;

        if (linkPagamento) {

            try {
                localStorage.setItem("pagamentoPendente", JSON.stringify({
                    codigo: resultado.codigo_reserva,
                    chave: pagamento.acompanhamento
                }));
            } catch (erro) {
                // sem armazenamento: a reserva aparece em "Minha conta"
            }

            window.medirEvento?.("begin_checkout", {
                currency: "BRL",
                value: Number(resumo.total) || 0
            });

            window.location.href = linkPagamento;
            return;

        }

        if (pagamento.necessario) {

            alert("Não foi possível abrir o pagamento. Tente novamente em instantes.");
            return;

        }

        mostrarSucesso(resultado.codigo_reserva);

    } catch (erro) {

        console.error(erro);

        alert("Não foi possível conectar ao servidor.");

    }

}


// Só aceita link https do próprio Mercado Pago.
function linkDoMercadoPago(link) {

    try {

        const url = new URL(link);
        const host = url.hostname;
        const doMercadoPago =
            host === "mercadopago.com.br" ||
            host.endsWith(".mercadopago.com.br") ||
            host === "mercadopago.com" ||
            host.endsWith(".mercadopago.com");

        return url.protocol === "https:" && doMercadoPago ? url.href : null;

    } catch (erro) {

        return null;

    }

}


// ===============================
// Modal de Sucesso
// ===============================

function mostrarSucesso(codigo) {

    const modal = document.getElementById("modal-sucesso");

    if (!modal) {

        alert(`Reserva criada com sucesso!\n\nCódigo: ${codigo}`);
        return;

    }

    document.getElementById("codigo-reserva").textContent = codigo;

    modal.style.display = "flex";

}

// ===============================
// Fechar Modal
// ===============================

function fecharSucesso() {

    const modal = document.getElementById("modal-sucesso");

    if (modal) {

        modal.style.display = "none";

    }

}