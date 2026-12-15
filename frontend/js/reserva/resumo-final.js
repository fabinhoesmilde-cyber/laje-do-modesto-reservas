
 // ======================================
 // RESUMO FINAL
 // ======================================

class ResumoFinal {

    constructor() {
        this.inicializado = false;
        this.validacaoEmAndamento = false;
        this.cupomValidado = false;
        this.ultimaValidacao = 0;
        this.timerValidacao = null;
    }

    inicializarCupom() {

        if (this.inicializado) return;

        const botao = document.getElementById("btn-aplicar-cupom");

        if (botao) {
            botao.addEventListener("click", () => {
                this.validarCupom();
            });
        }

        // Detecta alterações no estado da reserva.
        reserva.addListener(() => {
            if (this.cupomValidado) {
                this.agendarRevalidacao();
            }
        });

        this.inicializado = true;
    }

    agendarRevalidacao() {

        clearTimeout(this.timerValidacao);

        this.timerValidacao = setTimeout(() => {
            this.validarCupom(true);
        }, 400);
    }

    async validarCupom(silencioso = false) {

        const campo = document.getElementById("cupom-codigo");
        const mensagem = document.getElementById("cupom-mensagem");
        const botao = document.getElementById("btn-aplicar-cupom");

        if (!campo || !mensagem || !botao) return;

        const codigo = campo.value.trim().toUpperCase();

        if (!codigo) {
            reservaService.removerCupom();
            this.cupomValidado = false;

            mensagem.textContent = "Digite o código do cupom.";
            this.mostrarResumo();
            return;
        }

        if (this.validacaoEmAndamento) return;

        const resumo = reservaService.calcularResumo();
        const subtotalEnviado = resumo.subtotal.toFixed(2);
        const codigoRequisicao = ++this.ultimaValidacao;

        this.validacaoEmAndamento = true;

        if (!silencioso) {
            botao.disabled = true;
            mensagem.textContent = "Validando cupom...";
        }

        try {

            const resposta = await fetch(
                `${API_URL}/validar-cupom/`,
                {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json"
                    },
                    body: JSON.stringify({
                        cupom_codigo: codigo,
                        subtotal: subtotalEnviado
                    })
                }
            );

            const dados = await resposta.json();

            // Ignora respostas antigas.
            if (codigoRequisicao !== this.ultimaValidacao) return;

            if (!resposta.ok || !dados.valido) {

                reservaService.removerCupom();
                this.cupomValidado = false;

                mensagem.textContent =
                    dados.erro || "Não foi possível validar o cupom.";

                this.mostrarResumo();
                return;
            }

            // Só aplica a resposta se o subtotal ainda for o mesmo.
            const subtotalAtual =
                reservaService.calcularResumo().subtotal.toFixed(2);

            if (subtotalAtual !== subtotalEnviado) {
                this.agendarRevalidacao();
                return;
            }

            reservaService.aplicarCupom(dados);
            this.cupomValidado = true;
            campo.value = dados.cupom_codigo;

            mensagem.textContent =
                `Cupom ${dados.cupom_codigo} aplicado com sucesso!`;

            this.mostrarResumo();

        } catch (erro) {

            if (!silencioso) {
                mensagem.textContent =
                    "Não foi possível conectar ao servidor. Tente novamente.";
            }

            console.error("Erro ao validar cupom:", erro);

        } finally {

            this.validacaoEmAndamento = false;
            botao.disabled = false;

        }
    }

    mostrarResumo() {

        const resumo = reservaService.calcularResumo();
        const horasExtras = Number(reserva.getHorasExtras()) || 0;
        const horasBase = (resumo.duracao || 0) - horasExtras;

        const texto = (id, valor) => {
            const elemento = document.getElementById(id);
            if (elemento) elemento.textContent = valor;
        };
        const mostrarLinha = (id, visivel) => {
            const linha = document.getElementById(id);
            if (linha) linha.hidden = !visivel;
        };

        // Regra v2: o valor da reserva aparece dividido em data + materiais.
        const nome = resumo.valorMateriais > 0 ? "Data da festa" : "Reserva";
        texto("final-reserva-rotulo", horasBase > 0 ? `${nome} (${horasBase} horas)` : nome);
        texto("final-reserva", reaisResumo(resumo.valorReserva - resumo.valorMateriais));
        texto("final-materiais", reaisResumo(resumo.valorMateriais));
        mostrarLinha("final-linha-materiais", resumo.valorMateriais > 0);
        politicaCancelamento.atualizar();

        texto("final-horas", reaisResumo(resumo.valorHorasExtras));
        mostrarLinha("final-linha-horas", resumo.valorHorasExtras > 0);

        texto("final-valor-adicionais", reaisResumo(resumo.valorAdicionais));
        mostrarLinha("final-linha-adicionais", resumo.valorAdicionais > 0);

        texto("final-desconto", `− ${reaisResumo(resumo.desconto)}`);
        mostrarLinha("final-linha-desconto", resumo.desconto > 0);

        texto("final-taxa", reaisResumo(resumo.taxaServico));
        mostrarLinha("final-linha-taxa", resumo.taxaServico > 0);

        texto("final-total", reaisResumo(resumo.total));

        const nota = document.querySelector(".resumo-nota");
        if (nota) nota.hidden = !(resumo.total > 0);

        // Cupom aplicado (ou digitado): a área do cupom fica aberta.
        const cupom = document.getElementById("resumo-cupom");
        const campo = document.getElementById("cupom-codigo");
        if (cupom && (resumo.desconto > 0 || (campo && campo.value.trim()))) {
            cupom.open = true;
        }
    }

    atualizar() {

        this.inicializarCupom();

        const cliente = reserva.getCliente() || {};
        const resumo = reservaService.calcularResumo();
        const horario = reserva.getHorario();

        document.getElementById("final-data").textContent =
            dataPorExtenso(reserva.getData()) || "Data não escolhida";

        document.getElementById("final-horario").textContent =
            horario ? faixaDeHorario(horario, resumo.duracao) : "-";

        document.getElementById("final-duracao").textContent =
            `${resumo.duracao || 0} horas`;

        // Convidados: do estado ou, se ainda não salvo, do próprio campo.
        const convidados = Number(cliente.convidados) ||
            Number(document.getElementById("cliente-convidados")?.value) || 0;
        document.getElementById("final-convidados").textContent =
            convidados ? `${convidados} ${convidados === 1 ? "pessoa" : "pessoas"}` : "-";

        // Dados do cliente: só existem depois do login.
        const logado = Boolean(cliente.logado);
        document.getElementById("final-cliente-dados").hidden = !logado;
        document.getElementById("final-cliente-login").hidden = logado;

        if (logado) {
            document.getElementById("final-nome").textContent = cliente.nome || "-";
            document.getElementById("final-cpf").textContent = cliente.cpf || "-";
            document.getElementById("final-telefone").textContent = cliente.telefone || "-";
            document.getElementById("final-email").textContent = cliente.email || "-";
        }

        const lista = document.getElementById("final-adicionais");
        lista.replaceChildren();

        const adicionais = reserva.getAdicionaisSelecionados();

        if (adicionais.length === 0) {
            const vazio = document.createElement("li");
            vazio.className = "resumo-vazio";
            vazio.textContent = "Nenhum adicional escolhido.";
            lista.appendChild(vazio);
        } else {
            adicionais.forEach(adicional => {
                const item = document.createElement("li");
                const nome = document.createElement("span");
                nome.textContent = adicional.nome;
                const valor = document.createElement("strong");
                valor.textContent = reaisResumo(adicional.valor);
                item.append(nome, valor);
                lista.appendChild(item);
            });
        }

        this.mostrarResumo();
    }
}

function reaisResumo(valor) {
    return Number(valor || 0).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
}

// "2026-12-26" -> "sábado, 26 de dezembro de 2026"
function dataPorExtenso(iso) {
    if (!iso) return "";
    const [ano, mes, dia] = String(iso).split("-").map(Number);
    if (!ano || !mes || !dia) return iso;
    const texto = new Date(ano, mes - 1, dia).toLocaleDateString("pt-BR", {
        weekday: "long", day: "numeric", month: "long", year: "numeric"
    });
    return texto.charAt(0).toUpperCase() + texto.slice(1);
}

// "21:00" + 8 horas -> "21:00 às 05:00 (do dia seguinte)"
function faixaDeHorario(inicio, duracao) {
    const [hora, minuto] = String(inicio).split(":").map(Number);
    if (Number.isNaN(hora)) return inicio;
    const fimTotal = hora + (Number(duracao) || 0);
    const fim = `${String(fimTotal % 24).padStart(2, "0")}:${String(minuto || 0).padStart(2, "0")}`;
    const comeco = `${String(hora).padStart(2, "0")}:${String(minuto || 0).padStart(2, "0")}`;
    return fimTotal >= 24 ? `${comeco} às ${fim} (do dia seguinte)` : `${comeco} às ${fim}`;
}

const resumoFinal = new ResumoFinal();
