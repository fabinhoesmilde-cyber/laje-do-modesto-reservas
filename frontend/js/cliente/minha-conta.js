const listaReservas = document.getElementById("listaReservas");
const mensagemConta = document.getElementById("mensagemConta");
const dadosConta = document.getElementById("dadosConta");
const formDados = document.getElementById("formDados");
const mensagemDados = document.getElementById("mensagemDados");
const saudacao = document.getElementById("saudacao");
const proximaReserva = document.getElementById("proximaReserva");
const abasReservas = document.getElementById("abasReservas");

let todasAsReservas = [];
let abaAtual = "proximas";

const NOMES_STATUS = {
    CONFIRMADA: "Confirmada",
    AGUARDANDO_PAGAMENTO: "Aguardando pagamento",
    EXPIRADA: "Prazo de pagamento encerrado",
    CANCELADA: "Cancelada",
    CANCELAMENTO_SOLICITADO: "Cancelamento aguardando aprovação",
    ALTERACAO_SOLICITADA: "Alteração aguardando aprovação"
};

function classeDoStatus(status) {
    if (status === "CONFIRMADA") return "st-confirmada";
    if (status === "CANCELADA" || status === "EXPIRADA") return "st-cancelada";
    return "st-pendente";
}

// ---------- dados do cliente ----------

function mostrarDados(cliente) {
    const primeiroNome = (cliente.nome || "").trim().split(" ")[0];
    saudacao.textContent = primeiroNome ? `Olá, ${primeiroNome}!` : "Olá!";

    dadosConta.replaceChildren(
        criar("p", `E-mail: ${cliente.email}`),
        criar("p", `CPF: ${cliente.cpf}`)
    );

    document.getElementById("nome").value = cliente.nome;
    document.getElementById("telefone").value = cliente.telefone;
}

formDados.addEventListener("submit", async function (event) {
    event.preventDefault();

    mostrarMensagem(mensagemDados, "Salvando...", "");

    const resultado = await chamarApi("/cliente/meus-dados/", {
        metodo: "PATCH",
        autenticado: true,
        corpo: {
            nome: document.getElementById("nome").value.trim(),
            telefone: document.getElementById("telefone").value.trim()
        }
    });

    if (!resultado.ok) {
        mostrarMensagem(
            mensagemDados,
            resultado.dados.erro || "Não foi possível salvar.",
            "erro"
        );
        return;
    }

    mostrarDados(resultado.dados);
    mostrarMensagem(mensagemDados, "Dados atualizados.", "ok");
});

// ---------- senha ----------

const formSenha = document.getElementById("formSenha");
const mensagemSenha = document.getElementById("mensagemSenha");
const camposSenha = ["senhaAtual", "novaSenha", "confirmaSenha"].map(
    (id) => document.getElementById(id)
);

document.getElementById("mostrarSenhas").addEventListener("change", function () {
    camposSenha.forEach((campo) => {
        campo.type = this.checked ? "text" : "password";
    });
});

formSenha.addEventListener("submit", async function (event) {
    event.preventDefault();

    const [senhaAtual, novaSenha, confirmaSenha] = camposSenha;

    if (novaSenha.value !== confirmaSenha.value) {
        mostrarMensagem(mensagemSenha, "As duas novas senhas não são iguais.", "erro");
        confirmaSenha.focus();
        return;
    }

    const botao = document.getElementById("botaoSenha");
    botao.disabled = true;
    mostrarMensagem(mensagemSenha, "Salvando...", "");

    const resultado = await chamarApi("/cliente/trocar-senha/", {
        metodo: "POST",
        autenticado: true,
        corpo: {
            senha_atual: senhaAtual.value,
            nova_senha: novaSenha.value
        }
    });

    botao.disabled = false;

    if (!resultado.ok) {
        mostrarMensagem(
            mensagemSenha,
            resultado.dados.erro || "Não foi possível trocar a senha.",
            "erro"
        );
        return;
    }

    // O servidor desconecta os outros aparelhos e grava um login novo no
    // cookie deste navegador.

    formSenha.reset();
    camposSenha.forEach((campo) => { campo.type = "password"; });
    mostrarMensagem(
        mensagemSenha,
        resultado.dados.mensagem || "Senha alterada.",
        "ok"
    );
});

// ---------- reservas ----------

function linha(rotulo, valor) {
    const div = criar("div", null, "linha-info");
    div.append(criar("span", rotulo), criar("strong", valor));
    return div;
}

function fecharCaixas(cartao) {
    cartao.querySelectorAll(".caixa-acao").forEach((c) => c.remove());
}

function montarCartao(reserva) {
    const cartao = criar(
        "article", null, `cartao-reserva ${classeDoStatus(reserva.status)}`
    );

    cartao.append(criar("h3", `Reserva ${reserva.codigo_reserva}`));
    cartao.append(linha("Data", formatarData(reserva.data_reserva)));
    cartao.append(linha(
        "Horário",
        `${formatarHora(reserva.hora_inicio)} às ${formatarHora(reserva.hora_fim)}`
    ));
    cartao.append(linha("Valor total", formatarReais(reserva.valor_total)));

    const linhaStatus = criar("div", null, "linha-info");
    linhaStatus.append(
        criar("span", "Situação"),
        criar("span", NOMES_STATUS[reserva.status] || reserva.status, "selo-status")
    );
    cartao.append(linhaStatus);

    // Pedido de alteração (alteracao.js)
    mostrarPedidoDeAlteracao(cartao, reserva);

    if (reserva.taxa_cancelamento !== undefined) {
        if (reserva.politica_cancelamento === "v2" && reserva.percentual_multa) {
            cartao.append(linha("Multa", `${reserva.percentual_multa}%`));
        }
        cartao.append(linha(
            "Valor retido",
            formatarReais(reserva.taxa_cancelamento)
        ));
        cartao.append(linha(
            "Valor a devolver",
            formatarReais(reserva.valor_reembolso)
        ));
    }

    // Documentos aceitos nesta reserva (aceites-cliente.js)
    cartao.append(detalhesDosAceites(reserva));

    if (reserva.pode_cancelar || reserva.pode_alterar) {
        const acoes = criar("div", null, "acoes-reserva");

        if (reserva.pode_alterar) {
            const botao = criar("button", "Alterar reserva", "btn-alterar");
            botao.type = "button";
            botao.addEventListener("click", () => abrirAlteracao(cartao, reserva));
            acoes.append(botao);
        }

        if (reserva.pode_cancelar) {
            const botao = criar("button", "Cancelar reserva", "btn-cancelar");
            botao.type = "button";
            botao.addEventListener("click", () => abrirCancelamento(cartao, reserva));
            acoes.append(botao);
        }

        cartao.append(acoes);
    }

    return cartao;
}

function abrirCancelamento(cartao, reserva) {
    fecharCaixas(cartao);

    const previa = reserva.previa_cancelamento;
    const caixa = criar("div", null, "caixa-acao");

    if (previa.politica === "v2" && !previa.arrependimento) {
        caixa.append(criar(
            "p",
            `O prazo de arrependimento (7 dias da contratação) já passou e ` +
            (previa.dias_restantes === 0
                ? "o evento é hoje"
                : previa.dias_restantes === 1
                    ? "falta 1 dia para o evento"
                    : `faltam ${previa.dias_restantes} dias para o evento`) +
            `: há multa de ${previa.percentual}%. Confira antes de confirmar:`
        ));
        caixa.append(linha("Valor pago na reserva", formatarReais(reserva.valor_total)));
        caixa.append(linha(
            `Multa (${previa.percentual}% de ${formatarReais(previa.base_da_multa)})`,
            `− ${formatarReais(previa.multa)}`
        ));
        if (Number(previa.taxa_servico_retida) > 0) {
            caixa.append(linha(
                "Taxa de serviço (não devolvida)",
                `− ${formatarReais(previa.taxa_servico_retida)}`
            ));
        }
        caixa.append(linha("Você recebe de volta", formatarReais(previa.reembolso)));
        caixa.append(criar(
            "p",
            (Number(previa.materiais) > 0
                ? `Os materiais de limpeza e higiene (${formatarReais(previa.materiais)}) não têm multa e já estão no valor devolvido. `
                : "") +
            `O pedido depende de aprovação da Laje do Modesto.`,
            "detalhe-cancelamento"
        ));
    } else if (previa.arrependimento) {
        caixa.append(criar(
            "p",
            `Você está no prazo de arrependimento (até 7 dias da contratação): ` +
            `cancelamento sem taxa. Valor a devolver: ${formatarReais(previa.reembolso)}.`
        ));
    } else if (previa.dentro_do_prazo) {
        caixa.append(criar(
            "p",
            `Cancelamento sem taxa. Valor a devolver: ${formatarReais(previa.reembolso)}.`
        ));
    } else {
        caixa.append(criar(
            "p",
            `Faltam menos de 7 dias para o evento e já passaram 7 dias da ` +
            `contratação: ficam retidos ${formatarReais(previa.taxa)}` +
            (Number(previa.taxa_servico_retida) > 0
                ? ` (taxa de serviço de ${formatarReais(previa.taxa_servico_retida)} + ` +
                  `${formatarReais(previa.multa)} de taxa de cancelamento)`
                : "") +
            ` e o valor a devolver é ` +
            `${formatarReais(previa.reembolso)}. O pedido depende de ` +
            `aprovação da Laje do Modesto.`
        ));
    }

    const aviso = criar("p", null, "msg");
    const acoes = criar("div", null, "acoes-reserva");

    const confirmar = criar("button", "Confirmar cancelamento", "btn-cancelar");
    confirmar.type = "button";
    confirmar.addEventListener("click", async () => {
        confirmar.disabled = true;
        mostrarMensagem(aviso, "Enviando...", "");

        const resultado = await chamarApi(
            `/cliente/minhas-reservas/${encodeURIComponent(reserva.codigo_reserva)}/cancelar/`,
            {
                metodo: "POST",
                autenticado: true,
                // O valor retido que está na tela: se mudou (virou o dia), o
                // servidor não cancela e mostramos a conta nova.
                corpo: { taxa_vista: previa.taxa }
            }
        );

        if (resultado.status === 409) {
            await carregarReservas();
            mostrarMensagem(mensagemConta, resultado.dados.erro, "erro");
            mensagemConta.scrollIntoView({ block: "center" });
            return;
        }

        if (!resultado.ok) {
            confirmar.disabled = false;
            mostrarMensagem(
                aviso,
                resultado.dados.erro || "Não foi possível cancelar.",
                "erro"
            );
            return;
        }

        await carregarReservas();
        mostrarMensagem(mensagemConta, resultado.dados.mensagem, "ok");
    });

    const voltar = criar("button", "Voltar", "btn-secundario");
    voltar.type = "button";
    voltar.addEventListener("click", () => caixa.remove());

    acoes.append(confirmar, voltar);
    caixa.append(aviso, acoes);
    cartao.append(caixa);
}

// ---------- abas e próxima reserva ----------

function diasAte(dataIso) {
    const [a, m, d] = dataIso.split("-").map(Number);
    const [ha, hm, hd] = dataDeHoje().split("-").map(Number);
    const msPorDia = 24 * 60 * 60 * 1000;
    return Math.round((Date.UTC(a, m - 1, d) - Date.UTC(ha, hm - 1, hd)) / msPorDia);
}

function textoDeContagem(dias) {
    if (dias === 0) return "É hoje!";
    if (dias === 1) return "Falta 1 dia";
    return `Faltam ${dias} dias`;
}

// Festa de hoje que já terminou também sai das próximas.
function jaAconteceu(reserva) {
    const hoje = dataDeHoje();
    if (reserva.data_reserva !== hoje) return reserva.data_reserva < hoje;

    // Termina de madrugada: o fim é amanhã.
    if (reserva.hora_fim <= reserva.hora_inicio) return false;
    return new Date(`${hoje}T${formatarHora(reserva.hora_fim)}:00`) <= new Date();
}

function separarReservas(reservas) {
    // Canceladas e expiradas (não pagas a tempo) nunca contam como próximas.
    const encerradas = ["CANCELADA", "EXPIRADA"];
    const ativas = reservas.filter((r) => !encerradas.includes(r.status));

    return {
        proximas: ativas
            .filter((r) => !jaAconteceu(r))
            .sort((x, y) => x.data_reserva.localeCompare(y.data_reserva)),
        passadas: ativas
            .filter(jaAconteceu)
            .sort((x, y) => y.data_reserva.localeCompare(x.data_reserva)),
        expiradas: reservas
            .filter((r) => r.status === "EXPIRADA")
            .sort((x, y) => y.data_reserva.localeCompare(x.data_reserva)),
        canceladas: reservas
            .filter((r) => r.status === "CANCELADA")
            .sort((x, y) => y.data_reserva.localeCompare(x.data_reserva))
    };
}

function mostrarProximaReserva(reserva) {
    if (!reserva) {
        proximaReserva.hidden = true;
        proximaReserva.replaceChildren();
        return;
    }

    const contagem = criar("div", null, "proxima-contagem");
    contagem.append(
        criar("span", "Sua próxima reserva", "proxima-rotulo"),
        criar("strong", textoDeContagem(diasAte(reserva.data_reserva)))
    );

    const detalhes = criar("div", null, "proxima-detalhes");
    detalhes.append(
        criar("strong", formatarData(reserva.data_reserva), "proxima-data"),
        criar(
            "span",
            `${formatarHora(reserva.hora_inicio)} às ${formatarHora(reserva.hora_fim)}`
        ),
        criar("span", NOMES_STATUS[reserva.status] || reserva.status, "selo-status"),
        criar("span", `Código ${reserva.codigo_reserva}`, "proxima-codigo")
    );

    proximaReserva.replaceChildren(contagem, detalhes);
    proximaReserva.hidden = false;
}

const ABAS = [
    { chave: "proximas", rotulo: "Próximas", vazio: "Você não tem reservas futuras." },
    { chave: "passadas", rotulo: "Passadas", vazio: "Nenhuma reserva passada." },
    { chave: "expiradas", rotulo: "Expiradas", vazio: "Nenhuma reserva expirada." },
    { chave: "canceladas", rotulo: "Canceladas", vazio: "Nenhuma reserva cancelada." }
];

function desenharReservas() {
    const grupos = separarReservas(todasAsReservas);

    abasReservas.replaceChildren(...ABAS.map((aba) => {
        const botao = criar(
            "button",
            `${aba.rotulo} (${grupos[aba.chave].length})`,
            aba.chave === abaAtual ? "aba aba-ativa" : "aba"
        );
        botao.type = "button";
        botao.setAttribute("role", "tab");
        botao.setAttribute("aria-selected", String(aba.chave === abaAtual));
        botao.addEventListener("click", () => {
            abaAtual = aba.chave;
            desenharReservas();
        });
        return botao;
    }));

    const lista = grupos[abaAtual];
    const explicacao = [];

    if (abaAtual === "expiradas" && lista.length > 0) {
        explicacao.push(criar(
            "p",
            "Estas reservas não foram pagas dentro do prazo e não estão valendo. " +
            "Para usar a data, faça uma nova reserva.",
            "explicacao-aba"
        ));
    }

    if (lista.length === 0) {
        const aba = ABAS.find((a) => a.chave === abaAtual);
        const vazio = criar("div", null, "vazio");
        vazio.append(criar("p", aba.vazio));

        if (abaAtual === "proximas") {
            const link = criar("a", "Fazer uma reserva", "btn-link btn-destaque");
            link.href = "reservas.html";
            vazio.append(link);
        }

        listaReservas.replaceChildren(vazio);
        return;
    }

    listaReservas.replaceChildren(...explicacao, ...lista.map(montarCartao));
}

async function carregarReservas() {
    const resultado = await chamarApi("/cliente/minhas-reservas/", {
        autenticado: true
    });

    if (!resultado.ok) {
        listaReservas.replaceChildren(criar(
            "p", resultado.dados.erro || "Não foi possível carregar as reservas.",
            "vazio"
        ));
        return;
    }

    todasAsReservas = resultado.dados;

    mostrarProximaReserva(separarReservas(todasAsReservas).proximas[0]);
    desenharReservas();
}

// ---------- sair e início ----------

document.getElementById("botaoSair").addEventListener("click", async () => {
    // Sem "autenticado": o logout limpa os cookies mesmo com o login vencido
    // (e não redireciona no 401).
    await fetch(`${API_URL}/cliente/logout/`, {
        method: "POST",
        headers: cabecalhosDoCliente("POST"),
        credentials: "include"
    }).catch(() => { /* sem conexão: sai mesmo assim */ });
    window.location.href = "entrar.html";
});

async function iniciar() {
    if (!clienteLogado()) {
        window.location.href = "entrar.html";
        return;
    }

    const dados = await chamarApi("/cliente/meus-dados/", { autenticado: true });

    if (!dados.ok) {
        mostrarMensagem(
            mensagemConta,
            dados.dados.erro || "Não foi possível carregar sua conta.",
            "erro"
        );
        return;
    }

    mostrarDados(dados.dados);
    await carregarReservas();
}

iniciar();