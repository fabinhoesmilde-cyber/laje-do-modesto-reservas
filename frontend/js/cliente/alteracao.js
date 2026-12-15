// ======================================
// ALTERAÇÃO DA RESERVA (Minha conta)
//
// O cliente escolhe nova data (num calendário que mostra os dias já
// ocupados), horário, horas extras e adicionais. O valor novo e a
// diferença vêm SEMPRE do servidor (prévia); a tela só mostra.
//
// Diferença a pagar: o cliente paga no Mercado Pago e só então o pedido
// vai ao administrador. Diferença a receber: devolvida quando o
// administrador aprovar.
// ======================================

const NOMES_MESES = [
    "Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho",
    "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro"
];

const SITUACOES_PEDIDO = {
    AGUARDANDO_PAGAMENTO: "Aguardando o pagamento da diferença",
    PENDENTE: "Aguardando aprovação da Laje do Modesto",
    APROVADO: "Alteração aprovada",
    REJEITADO: "Alteração não aprovada"
};

function linkSeguroDoMercadoPago(link) {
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

function guardarPagamentoDaAlteracao(codigo, chave, pedidoId) {
    try {
        localStorage.setItem("pagamentoPendente", JSON.stringify({
            codigo,
            chave,
            alteracao: pedidoId
        }));
    } catch (erro) {
        // sem armazenamento: o pedido aparece em "Minha conta"
    }
}

function textoDiferenca(diferenca) {
    const valor = Number(diferenca);

    if (valor > 0) return `Você paga ${formatarReais(valor)} a mais`;
    if (valor < 0) return `Você recebe ${formatarReais(-valor)} de volta`;
    return "Sem diferença de valor";
}

function textoHoras(horas) {
    return horas === 1 ? "1 hora extra" : `${horas} horas extras`;
}

// ---------- pedido já feito (mostrado no cartão) ----------

function mostrarPedidoDeAlteracao(cartao, reserva) {
    const pedido = reserva.alteracao;

    if (!pedido) return;

    const decidido = pedido.situacao === "APROVADO" || pedido.situacao === "REJEITADO";

    // Pedido já decidido só aparece enquanto a reserva não mudou de novo.
    if (decidido && reserva.status !== "CONFIRMADA") return;

    const bloco = criar("div", null, `pedido-alteracao pedido-${pedido.situacao.toLowerCase()}`);
    bloco.append(criar("strong", SITUACOES_PEDIDO[pedido.situacao] || pedido.situacao));

    if (!decidido) {
        const lista = criar("ul");
        const antes = pedido.antes;
        const depois = pedido.depois;

        if (antes.data !== depois.data) {
            lista.append(criar("li", `Data: ${formatarData(antes.data)} → ${formatarData(depois.data)}`));
        }

        if (antes.horario_inicio !== depois.horario_inicio || antes.horario_fim !== depois.horario_fim) {
            lista.append(criar(
                "li",
                `Horário: ${antes.horario_inicio}–${antes.horario_fim} → ` +
                `${depois.horario_inicio}–${depois.horario_fim}`
            ));
        }

        if (antes.horas_extras !== depois.horas_extras) {
            lista.append(criar("li", `Horas extras: ${antes.horas_extras} → ${depois.horas_extras}`));
        }

        pedido.adicionais_incluidos.forEach((a) => {
            lista.append(criar("li", `+ ${a.nome} (${formatarReais(a.valor)})`));
        });

        pedido.adicionais_removidos.forEach((a) => {
            lista.append(criar("li", `− ${a.nome} (${formatarReais(a.valor)})`));
        });

        lista.append(criar("li", textoDiferenca(pedido.diferenca)));
        bloco.append(lista);
    }

    if (pedido.situacao === "AGUARDANDO_PAGAMENTO" && pedido.pagamento) {
        const link = linkSeguroDoMercadoPago(pedido.pagamento.link);

        if (link) {
            if (pedido.pagamento.expira_em) {
                const limite = new Date(pedido.pagamento.expira_em);
                bloco.append(criar(
                    "p",
                    "Pague até " + limite.toLocaleTimeString("pt-BR", {
                        hour: "2-digit", minute: "2-digit"
                    }) + ". Depois disso o pedido é cancelado e nada muda na reserva."
                ));
            }

            const pagar = criar("a", "Pagar a diferença", "btn-link btn-destaque");
            pagar.href = link;
            pagar.rel = "noopener noreferrer";
            pagar.addEventListener("click", () => {
                guardarPagamentoDaAlteracao(
                    reserva.codigo_reserva, pedido.pagamento.acompanhamento, pedido.id
                );
            });
            bloco.append(pagar);
        }
    }

    cartao.append(bloco);
}

// ---------- formulário de alteração ----------

function criarCalendario(estado, indisponiveis, dataDaReserva, aoEscolher) {
    const caixa = criar("div", null, "mini-calendario");
    const hoje = dataDeHoje();

    let [ano, mes] = estado.data.split("-").map(Number);
    mes -= 1;

    function desenhar() {
        caixa.replaceChildren();

        const topo = criar("div", null, "mini-cal-topo");
        const anterior = criar("button", "‹", "mini-cal-nav");
        const proximo = criar("button", "›", "mini-cal-nav");
        anterior.type = "button";
        proximo.type = "button";
        anterior.setAttribute("aria-label", "Mês anterior");
        proximo.setAttribute("aria-label", "Próximo mês");

        const [anoHoje, mesHoje] = hoje.split("-").map(Number);
        anterior.disabled = ano < anoHoje || (ano === anoHoje && mes <= mesHoje - 1);

        anterior.addEventListener("click", () => {
            mes -= 1;
            if (mes < 0) { mes = 11; ano -= 1; }
            desenhar();
        });

        proximo.addEventListener("click", () => {
            mes += 1;
            if (mes > 11) { mes = 0; ano += 1; }
            desenhar();
        });

        topo.append(anterior, criar("span", `${NOMES_MESES[mes]} ${ano}`), proximo);
        caixa.append(topo);

        const grade = criar("div", null, "mini-cal-grade");
        ["D", "S", "T", "Q", "Q", "S", "S"].forEach((letra) => {
            grade.append(criar("span", letra, "mini-cal-semana"));
        });

        const primeiroDia = new Date(ano, mes, 1).getDay();
        const diasNoMes = new Date(ano, mes + 1, 0).getDate();

        for (let i = 0; i < primeiroDia; i++) {
            grade.append(criar("span"));
        }

        for (let dia = 1; dia <= diasNoMes; dia++) {
            const iso = `${ano}-${String(mes + 1).padStart(2, "0")}-${String(dia).padStart(2, "0")}`;
            const botao = criar("button", String(dia), "mini-cal-dia");
            botao.type = "button";

            const propria = iso === dataDaReserva;
            const ocupada = !propria && indisponiveis.has(iso);
            const passada = iso < hoje;

            if (propria) botao.classList.add("dia-reserva");
            if (ocupada) botao.classList.add("dia-ocupado");
            if (iso === estado.data) botao.classList.add("dia-escolhido");

            if (ocupada || passada) {
                botao.disabled = true;
                botao.title = ocupada ? "Data indisponível" : "Data passada";
            } else {
                botao.addEventListener("click", () => {
                    estado.data = iso;
                    desenhar();
                    aoEscolher();
                });
            }

            grade.append(botao);
        }

        caixa.append(grade);

        const legenda = criar("div", null, "mini-cal-legenda");
        legenda.append(
            criar("span", "Sua data atual", "leg leg-reserva"),
            criar("span", "Escolhida", "leg leg-escolhido"),
            criar("span", "Indisponível", "leg leg-ocupado")
        );
        caixa.append(legenda);
    }

    desenhar();
    return caixa;
}

// Horários configurados no painel (lidos ao abrir a alteração).
let horariosDaLaje = { primeira: 8, ultima: 21, limite: 5 };

function horaDoTexto(texto, padrao) {
    const hora = parseInt(String(texto || "").split(":")[0], 10);
    return Number.isNaN(hora) ? padrao : hora;
}

function maximoDeHorasExtras(horario) {
    // A festa (8 horas + extras) tem de acabar até o horário limite.
    const fim = Number(horario.split(":")[0]) + 8;
    return Math.max(24 + horariosDaLaje.limite - fim, 0);
}

async function abrirAlteracao(cartao, reserva) {
    fecharCaixas(cartao);

    const caixa = criar("div", null, "caixa-acao caixa-alteracao");
    caixa.append(criar("p", "Carregando..."));
    cartao.append(caixa);

    const codigo = encodeURIComponent(reserva.codigo_reserva);

    const [detalhe, agenda, catalogo, configuracao] = await Promise.all([
        chamarApi(`/cliente/minhas-reservas/${codigo}/`, { autenticado: true }),
        chamarApi("/disponibilidade/"),
        chamarApi("/adicionais/"),
        chamarApi("/configuracao-laje/reserva/")
    ]);

    if (configuracao.ok) {
        horariosDaLaje = {
            primeira: horaDoTexto(configuracao.dados.hora_inicio_minima, 8),
            ultima: horaDoTexto(configuracao.dados.hora_inicio_maxima, 21),
            limite: horaDoTexto(configuracao.dados.hora_limite_fim, 5)
        };
    }

    if (!detalhe.ok || !agenda.ok || !catalogo.ok) {
        caixa.replaceChildren(criar(
            "p", "Não foi possível carregar os dados agora. Tente novamente.", "msg msg-erro"
        ));
        return;
    }

    const dados = detalhe.dados;
    const indisponiveis = new Set(agenda.dados.datas_indisponiveis || []);
    const contratados = new Map((dados.adicionais || []).map((a) => [a.id, a]));

    const estado = {
        data: dados.data_reserva,
        horario: dados.hora_inicio,
        horas: dados.horas_extras || 0,
        adicionais: new Set(contratados.keys())
    };

    caixa.replaceChildren();
    caixa.append(criar(
        "p",
        "Mude o que quiser: data, horário, horas extras ou adicionais. " +
        "O pedido depende de aprovação, e a sua reserva atual continua " +
        "valendo até lá."
    ));

    const form = document.createElement("form");

    // Data
    form.append(criar("label", "Data"));
    const calendario = criarCalendario(estado, indisponiveis, dados.data_reserva, atualizarPrevia);
    form.append(calendario);

    // Horário
    const rotuloHora = criar("label", "Horário de início");
    const campoHora = document.createElement("select");
    campoHora.className = "campo-select";
    campoHora.id = `alt-hora-${reserva.codigo_reserva}`;
    rotuloHora.htmlFor = campoHora.id;

    const horas = new Set();
    for (let hora = horariosDaLaje.primeira; hora <= horariosDaLaje.ultima; hora++) {
        horas.add(`${String(hora).padStart(2, "0")}:00`);
    }
    // O horário atual da reserva sempre aparece, mesmo fora da faixa nova.
    horas.add(estado.horario);

    [...horas].sort().forEach((texto) => {
        const opcao = criar("option", texto);
        opcao.value = texto;
        campoHora.append(opcao);
    });

    campoHora.value = estado.horario;

    // Horas extras
    const rotuloHoras = criar("label", "Horas extras");
    const campoHoras = document.createElement("select");
    campoHoras.className = "campo-select";
    campoHoras.id = `alt-horas-${reserva.codigo_reserva}`;
    rotuloHoras.htmlFor = campoHoras.id;

    function preencherHoras() {
        const maximo = maximoDeHorasExtras(estado.horario);
        estado.horas = Math.min(estado.horas, maximo);
        campoHoras.replaceChildren();

        for (let h = 0; h <= maximo; h++) {
            const opcao = criar("option", h === 0 ? "Nenhuma" : textoHoras(h));
            opcao.value = String(h);
            campoHoras.append(opcao);
        }

        campoHoras.value = String(estado.horas);
    }

    preencherHoras();

    campoHora.addEventListener("change", () => {
        estado.horario = campoHora.value;
        preencherHoras();
        atualizarPrevia();
    });

    campoHoras.addEventListener("change", () => {
        estado.horas = Number(campoHoras.value);
        atualizarPrevia();
    });

    form.append(rotuloHora, campoHora, rotuloHoras, campoHoras);

    // Adicionais (os disponíveis e os que a reserva já tem)
    const opcoes = new Map();
    (catalogo.dados || []).filter((a) => a.ativo !== false).forEach((a) => {
        opcoes.set(a.id, {
            id: a.id, nome: a.nome, valor: a.valor, inclui_todos: a.inclui_todos
        });
    });
    contratados.forEach((a, id) => {
        opcoes.set(id, {
            id, nome: a.nome, valor: a.valor_total, contratado: true,
            inclui_todos: opcoes.get(id)?.inclui_todos
        });
    });

    if (opcoes.size) {
        const grupo = criar("fieldset", null, "lista-adicionais");
        grupo.append(criar("legend", "Adicionais"));

        const linhas = [];
        // Contratados que saíram só porque o cliente marcou outro que já os
        // inclui: voltam se ele desistir.
        const sairamSozinhos = new Set();

        // Quem, entre os marcados, já inclui este. Se a reserva já tinha os
        // dois (contratados antes desta regra), eles continuam como estão.
        const incluidorDe = (a) => quemJaInclui(
            a.id,
            [...opcoes.values()].filter((o) =>
                estado.adicionais.has(o.id) && !(o.contratado && a.contratado))
        );

        const aplicarInclusoes = () => {
            opcoes.forEach((a) => {
                if (incluidorDe(a)) {
                    if (estado.adicionais.delete(a.id) && a.contratado) {
                        sairamSozinhos.add(a.id);
                    }
                } else if (sairamSozinhos.delete(a.id)) {
                    estado.adicionais.add(a.id);
                }
            });

            linhas.forEach(({ a, rotulo, marca, aviso }) => {
                const incluidor = incluidorDe(a);
                marca.checked = estado.adicionais.has(a.id);
                marca.disabled = Boolean(incluidor);
                rotulo.classList.toggle("opcao-bloqueada", Boolean(incluidor));
                aviso.textContent = incluidor ? `Já incluso em ${incluidor.nome}` : "";
            });
        };

        [...opcoes.values()]
            .sort((a, b) => a.nome.localeCompare(b.nome))
            .forEach((a) => {
                const rotulo = criar("label", null, "opcao-adicional");
                const marca = document.createElement("input");
                marca.type = "checkbox";
                marca.addEventListener("change", () => {
                    if (marca.checked) estado.adicionais.add(a.id);
                    else estado.adicionais.delete(a.id);
                    aplicarInclusoes();
                    atualizarPrevia();
                });

                const texto = `${a.nome} — ${formatarReais(a.valor)}` +
                    (a.contratado ? " (já contratado)" : "");
                const aviso = criar("small", null, "aviso-incluso");
                rotulo.append(marca, criar("span", texto), aviso);
                linhas.push({ a, rotulo, marca, aviso });
                grupo.append(rotulo);
            });

        aplicarInclusoes();

        form.append(grupo);
    }

    // Resumo do valor
    const resumo = criar("div", null, "resumo-alteracao");
    resumo.append(criar("p", "Escolha o que quer mudar."));

    // Documentos atualizados desde a reserva (aceites-cliente.js)
    const novoAceite = blocoNovoAceite(dados.novo_aceite);

    const aviso = criar("p", null, "msg");
    const acoes = criar("div", null, "acoes-reserva");

    const enviar = criar("button", "Enviar pedido", "btn-alterar");
    enviar.type = "submit";
    enviar.disabled = true;

    const voltar = criar("button", "Voltar", "btn-secundario");
    voltar.type = "button";
    voltar.addEventListener("click", () => caixa.remove());

    acoes.append(enviar, voltar);
    form.append(resumo, novoAceite.elemento, aviso, acoes);
    caixa.append(form);

    function corpoDoPedido() {
        return {
            nova_data: estado.data,
            novo_horario_inicio: estado.horario,
            horas_extras: estado.horas,
            adicionais: [...estado.adicionais],
            aceites: novoAceite.aceites()
        };
    }

    let espera = null;
    let pedidoDaPrevia = 0;
    let previaAtual = null;

    function atualizarPrevia() {
        enviar.disabled = true;
        previaAtual = null;
        clearTimeout(espera);
        espera = setTimeout(buscarPrevia, 300);
    }

    async function buscarPrevia() {
        const numero = ++pedidoDaPrevia;
        resumo.replaceChildren(criar("p", "Calculando..."));

        const resultado = await chamarApi(
            `/cliente/minhas-reservas/${codigo}/alterar/previa/`,
            { metodo: "POST", autenticado: true, corpo: corpoDoPedido() }
        );

        // Uma escolha mais nova já pediu outra prévia.
        if (numero !== pedidoDaPrevia) return;

        if (!resultado.ok) {
            const erro = resultado.dados.erro || "Não foi possível calcular.";
            const semMudanca = erro.startsWith("Nenhuma mudança");
            resumo.replaceChildren(criar(
                "p", semMudanca ? "Escolha o que quer mudar." : erro,
                semMudanca ? "" : "msg msg-erro"
            ));
            return;
        }

        previaAtual = resultado.dados;
        const p = previaAtual;

        resumo.replaceChildren(
            linha("Nova data", formatarData(p.nova_data)),
            linha("Novo horário", `${p.novo_horario_inicio} às ${p.novo_horario_fim}`),
            linha("Valor atual", formatarReais(p.valor_atual)),
            linha("Novo valor", formatarReais(p.valor_novo))
        );

        const diferenca = Number(p.diferenca);
        const destaque = criar("p", textoDiferenca(p.diferenca), "diferenca-alteracao");
        resumo.append(destaque);

        if (diferenca > 0 && p.paga_diferenca_agora) {
            resumo.append(criar(
                "p",
                "Ao enviar, você vai para o Mercado Pago pagar a diferença. " +
                "O pedido só chega à Laje do Modesto depois do pagamento. " +
                "Se não for aprovado, a diferença é devolvida.",
                "dica"
            ));
            enviar.textContent = "Pagar diferença e enviar";
        } else if (diferenca < 0) {
            resumo.append(criar(
                "p",
                "A devolução é feita pelo mesmo meio de pagamento quando a alteração for aprovada.",
                "dica"
            ));
            enviar.textContent = "Enviar pedido";
        } else {
            enviar.textContent = "Enviar pedido";
        }

        enviar.disabled = false;
    }

    form.addEventListener("submit", async (event) => {
        event.preventDefault();

        if (!previaAtual) return;

        if (!novoAceite.completo()) {
            mostrarMensagem(aviso, "Marque o aceite dos documentos atualizados para enviar.", "erro");
            return;
        }

        enviar.disabled = true;
        mostrarMensagem(aviso, "Enviando...", "");

        const resultado = await chamarApi(
            `/cliente/minhas-reservas/${codigo}/alterar/`,
            { metodo: "POST", autenticado: true, corpo: corpoDoPedido() }
        );

        if (!resultado.ok) {
            enviar.disabled = false;
            // Um documento mudou enquanto o formulário estava aberto.
            if (Array.isArray(resultado.dados.novo_aceite)) {
                novoAceite.desenhar(resultado.dados.novo_aceite);
            }
            mostrarMensagem(
                aviso,
                resultado.dados.erro || "Não foi possível enviar o pedido.",
                "erro"
            );
            return;
        }

        const resposta = resultado.dados;
        const pagamento = resposta.alteracao && resposta.alteracao.pagamento;
        const link = pagamento ? linkSeguroDoMercadoPago(pagamento.link) : null;

        if (link) {
            guardarPagamentoDaAlteracao(
                resposta.codigo_reserva, resposta.acompanhamento, resposta.alteracao.id
            );
            window.location.href = link;
            return;
        }

        await carregarReservas();
        mostrarMensagem(mensagemConta, resposta.mensagem, "ok");
    });

    atualizarPrevia();
}
