// ======================================
// Avisos do painel: mensagens que somem sozinhas (no lugar de alert) e
// uma janela de confirmação (no lugar de confirm).
//
//   avisar("Reserva cancelada.");                 // sucesso/informação
//   avisar("Não foi possível salvar.", "erro");   // erro
//   if (!(await confirmar("Excluir o cupom?", { perigo: true }))) return;
//
// Texto sempre por textContent.
// ======================================

const PALAVRAS_DE_ERRO = /erro|não foi possível|inválid|informe|preencha|selecione|escolha|não encontrad|recusad|falh/i;

function areaDeAvisos() {
    let area = document.getElementById("areaAvisos");
    if (!area) {
        area = document.createElement("div");
        area.id = "areaAvisos";
        area.className = "area-avisos";
        area.setAttribute("aria-live", "polite");
        document.body.appendChild(area);
    }
    return area;
}

function avisar(mensagem, tipo) {
    const texto = String(mensagem ?? "");
    const classe = tipo || (PALAVRAS_DE_ERRO.test(texto) ? "erro" : "sucesso");

    const aviso = document.createElement("div");
    aviso.className = `aviso aviso-${classe}`;
    aviso.setAttribute("role", classe === "erro" ? "alert" : "status");

    const corpo = document.createElement("span");
    corpo.textContent = texto;
    const fechar = document.createElement("button");
    fechar.type = "button";
    fechar.className = "aviso-fechar";
    fechar.setAttribute("aria-label", "Fechar aviso");
    fechar.textContent = "×";
    fechar.addEventListener("click", () => aviso.remove());

    aviso.append(corpo, fechar);
    areaDeAvisos().appendChild(aviso);

    // Erro fica mais tempo na tela.
    setTimeout(() => aviso.remove(), classe === "erro" ? 9000 : 5000);
}

function confirmar(mensagem, opcoes = {}) {
    const { ok = "Confirmar", cancelar = "Voltar", perigo = false } = opcoes;

    return new Promise((resolver) => {
        const fundo = document.createElement("div");
        fundo.className = "confirmacao-fundo";

        const caixa = document.createElement("div");
        caixa.className = "confirmacao";
        caixa.setAttribute("role", "dialog");
        caixa.setAttribute("aria-modal", "true");

        const texto = document.createElement("p");
        texto.textContent = mensagem;

        const botoes = document.createElement("div");
        botoes.className = "confirmacao-botoes";
        const nao = document.createElement("button");
        nao.type = "button";
        nao.className = "confirmacao-nao";
        nao.textContent = cancelar;
        const sim = document.createElement("button");
        sim.type = "button";
        sim.className = perigo ? "confirmacao-sim perigo" : "confirmacao-sim";
        sim.textContent = ok;
        botoes.append(nao, sim);

        caixa.append(texto, botoes);
        fundo.appendChild(caixa);
        document.body.appendChild(fundo);

        function terminar(resposta) {
            document.removeEventListener("keydown", teclas);
            fundo.remove();
            resolver(resposta);
        }
        function teclas(evento) {
            if (evento.key === "Escape") terminar(false);
        }

        nao.addEventListener("click", () => terminar(false));
        sim.addEventListener("click", () => terminar(true));
        fundo.addEventListener("click", (evento) => {
            if (evento.target === fundo) terminar(false);
        });
        document.addEventListener("keydown", teclas);
        sim.focus();
    });
}

window.avisar = avisar;
window.confirmar = confirmar;
