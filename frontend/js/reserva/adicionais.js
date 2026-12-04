// ======================================
// ETAPA DE ADICIONAIS
// Cartões clicáveis: o cartão inteiro marca/desmarca o adicional.
// ======================================

const NOME_SOM_PROFISSIONAL = "Som Profissional para Eventos";
const NOME_SOM_AMBIENTE = "Som Ambiente";

class Adicionais {

    constructor() {

        this.container =
            document.getElementById("adicionais-container");

        this.container.classList.add("adicionais-grid");

        // Faixa com o total dos adicionais escolhidos (fica logo abaixo)
        this.resumo = document.createElement("p");
        this.resumo.className = "adicionais-resumo";
        this.container.insertAdjacentElement("afterend", this.resumo);

        reserva.addListener(() => {

            this.renderizar();

        });

    }

    formatarValor(valor) {

        return Number(valor).toLocaleString("pt-BR", {
            style: "currency",
            currency: "BRL"
        });

    }

    renderizar() {

        const disponiveis =
            reserva.getAdicionaisDisponiveis();

        const selecionados =
            reserva.getAdicionaisSelecionados();

        const somProfissionalSelecionado =
            selecionados.some(
                item => item.nome === NOME_SOM_PROFISSIONAL
            );

        // Guarda qual cartão estava com o foco do teclado
        const focoAtual = document.activeElement;
        const idComFoco =
            focoAtual && focoAtual.dataset
                ? focoAtual.dataset.adicionalId
                : null;

        if (disponiveis.length === 0) {

            const vazio = document.createElement("p");
            vazio.className = "adicionais-vazio";
            vazio.textContent = "Nenhum adicional disponível no momento.";

            this.container.replaceChildren(vazio);
            this.atualizarResumo(selecionados);
            return;

        }

        const cartoes = disponiveis.map(adicional => {

            const selecionado =
                selecionados.some(item => item.id === adicional.id);

            const desabilitado =
                somProfissionalSelecionado &&
                adicional.nome === NOME_SOM_AMBIENTE;

            const card = document.createElement("label");
            card.className = "adicional-card";

            if (selecionado) card.classList.add("selecionado");
            if (desabilitado) card.classList.add("bloqueado");

            const checkbox = document.createElement("input");
            checkbox.type = "checkbox";
            checkbox.checked = selecionado;
            checkbox.disabled = desabilitado;
            checkbox.dataset.adicionalId = adicional.id;

            const marca = document.createElement("span");
            marca.className = "adicional-check";
            marca.setAttribute("aria-hidden", "true");
            marca.textContent = selecionado ? "✓" : "";

            const nome = document.createElement("strong");
            nome.className = "adicional-nome";
            nome.textContent = adicional.nome;

            card.append(checkbox, marca, nome);

            if (adicional.descricao) {

                const descricao = document.createElement("span");
                descricao.className = "adicional-descricao";
                descricao.textContent = adicional.descricao;
                card.appendChild(descricao);

            }

            if (desabilitado) {

                const info = document.createElement("small");
                info.className = "adicional-info";
                info.textContent =
                    "✓ Incluso no Som Profissional para Eventos";
                card.appendChild(info);

            }

            const preco = document.createElement("span");
            preco.className = "adicional-preco";
            preco.textContent = `+ ${this.formatarValor(adicional.valor)}`;
            card.appendChild(preco);

            checkbox.addEventListener("change", () => {

                if (checkbox.checked) {

                    // O Som Profissional já inclui o Som Ambiente:
                    // ao escolher um, o outro sai.
                    if (adicional.nome === NOME_SOM_PROFISSIONAL) {

                        const ambiente =
                            reserva.getAdicionaisSelecionados()
                                .find(item => item.nome === NOME_SOM_AMBIENTE);

                        if (ambiente) {

                            reserva.removerAdicional(ambiente.id);

                        }

                    }

                    reserva.adicionarAdicional(adicional);

                } else {

                    reserva.removerAdicional(adicional.id);

                }

            });

            return card;

        });

        this.container.replaceChildren(...cartoes);

        // Devolve o foco ao cartão em que o teclado estava
        if (idComFoco) {

            const volta = this.container.querySelector(
                `input[data-adicional-id="${CSS.escape(String(idComFoco))}"]`
            );

            if (volta) volta.focus();

        }

        this.atualizarResumo(selecionados);

    }

    atualizarResumo(selecionados) {

        if (selecionados.length === 0) {

            this.resumo.textContent = "Nenhum adicional selecionado.";
            return;

        }

        const total = selecionados.reduce(
            (soma, item) => soma + Number(item.valor),
            0
        );

        const quantidade = selecionados.length === 1
            ? "1 adicional selecionado"
            : `${selecionados.length} adicionais selecionados`;

        this.resumo.textContent =
            `${quantidade} · + ${this.formatarValor(total)}`;

    }

}

const adicionais = new Adicionais();