// ======================================
// REGRA DE CANCELAMENTO DAS RESERVAS NOVAS
//
// A regra (v1 ou v2) é a do Regulamento vigente, que o cliente aceita na
// etapa Termos. Na v2, este arquivo:
//   - troca os textos de cancelamento da página (data-politica="v1|v2");
//   - mostra a tabela de multas, com os valores desta reserva, e o
//     checkbox próprio de aceite (etapa Termos);
//   - repete a tabela no resumo final, antes do pagamento.
//
// Os valores são só para mostrar: quem calcula e cobra é o servidor.
// ======================================

const politicaCancelamento = (() => {

    let politica = "v1";

    const reais = (valor) => Number(valor || 0)
        .toLocaleString("pt-BR", { style: "currency", currency: "BRL" });

    function regraNova() {
        return politica === "v2";
    }

    function definir(nova) {
        politica = nova === "v2" ? "v2" : "v1";
        document.querySelectorAll("[data-politica]").forEach((el) => {
            el.hidden = el.dataset.politica !== politica;
        });
        // Redesenha o resumo lateral (linha dos materiais).
        reserva.notify();
    }

    // [{texto, percentual, multa, devolve}] com os valores desta reserva.
    function linhas() {
        const r = reservaService.calcularResumo();
        const centavos = (v) => Math.round(v * 100) / 100;
        const base = centavos(Math.max(0, r.total - r.taxaServico - r.materiaisPagos));
        return (reserva.getConfiguracoes().faixasCancelamento || []).map((f) => {
            const multa = centavos(base * f.percentual / 100);
            return {
                texto: f.texto,
                percentual: f.percentual,
                multa,
                devolve: centavos(r.total - r.taxaServico - multa),
            };
        });
    }

    function criar(tag, classe, texto) {
        const el = document.createElement(tag);
        if (classe) el.className = classe;
        if (texto !== undefined) el.textContent = texto;
        return el;
    }

    function preencherTabela(tabela) {
        const r = reservaService.calcularResumo();

        const cabeca = criar("thead");
        const titulos = criar("tr");
        ["Quando você cancela", "Multa", "Você recebe"].forEach((t) => {
            const th = criar("th", "", t);
            th.scope = "col";
            titulos.append(th);
        });
        cabeca.append(titulos);

        const corpo = criar("tbody");
        const linha = (texto, multa, devolve, classe) => {
            const tr = criar("tr", classe);
            const th = criar("th", "", texto);
            th.scope = "row";
            tr.append(th, criar("td", "", multa), criar("td", "", devolve));
            corpo.append(tr);
        };

        linha(
            "Até 7 dias depois da contratação (arrependimento), qualquer que seja a data do evento",
            "Sem multa", reais(r.total), "multa-sem"
        );
        linhas().forEach((l) => linha(
            l.texto, `${l.percentual}% (${reais(l.multa)})`, reais(l.devolve)
        ));

        tabela.replaceChildren(cabeca, corpo);
    }

    function textoDaConta() {
        const r = reservaService.calcularResumo();
        const partes = [
            "Passados os 7 dias de arrependimento, vale a linha dos dias que faltam para o evento.",
            "A multa é calculada sobre o valor da data, as horas extras e os adicionais, já com o desconto do cupom."
        ];
        if (r.materiaisPagos > 0) {
            partes.push(`Os materiais de limpeza e higiene (${reais(r.materiaisPagos)}) voltam sempre para você.`);
        }
        if (r.taxaServico > 0) {
            partes.push(`A taxa de serviço (${reais(r.taxaServico)}) não entra na conta da multa, mas só é devolvida no arrependimento.`);
        }
        partes.push("Cancelamento com multa passa pela aprovação da Laje do Modesto.");
        return partes.join(" ");
    }

    // Cartão com a tabela e o checkbox (etapa Termos).
    function cartaoDeAceite() {
        const cartao = criar("div", "termo-cartao multa-cartao");
        cartao.id = "multaCartao";
        cartao.append(criar("strong", "multa-titulo", "Multa de cancelamento"));

        const tabela = criar("table", "multa-tabela");
        tabela.dataset.multaTabela = "";
        const conta = criar("p", "multa-conta");
        conta.dataset.multaConta = "";

        const rotulo = criar("label", "termo-aceite");
        const caixa = criar("input");
        caixa.type = "checkbox";
        caixa.id = "aceitar-multas";
        caixa.addEventListener("change", () => {
            cartao.classList.toggle("termo-aceito", caixa.checked);
            cartao.classList.remove("termo-pendente");
        });
        rotulo.append(caixa, criar(
            "span", "", "Li a tabela e aceito as multas de cancelamento acima."
        ));

        cartao.append(tabela, conta, rotulo);
        return cartao;
    }

    // Tabelas da página com os valores de agora (data, extras, cupom...).
    function atualizar() {
        if (!regraNova()) return;
        document.querySelectorAll("[data-multa-tabela]").forEach(preencherTabela);
        document.querySelectorAll("[data-multa-conta]").forEach((el) => {
            el.textContent = textoDaConta();
        });
    }

    function caixa() {
        return document.getElementById("aceitar-multas");
    }

    function aceita() {
        return !regraNova() || Boolean(caixa()?.checked);
    }

    function marcar(valor) {
        const c = caixa();
        if (!c) return;
        c.checked = Boolean(valor);
        c.closest(".termo-cartao")?.classList.toggle("termo-aceito", c.checked);
    }

    return {
        definir,
        regraNova,
        cartaoDeAceite,
        atualizar,
        aceita,
        marcar,
        // O que vai com a reserva: a versão da regra aceita, ou null.
        versaoAceita: () => (regraNova() && aceita() ? politica : null),
    };

})();

reserva.addListener(() => politicaCancelamento.atualizar());
