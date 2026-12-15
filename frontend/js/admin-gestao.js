// ======================================
// PAINEL: gestão da reserva e telas de acompanhamento
//
// - na janela da reserva: editar data/horário, cancelar (devolução
//   integral ou pela regra do prazo), ficha do cliente e devolução manual;
// - Histórico geral (menu lateral);
// - Devoluções pendentes (card do topo);
// - Ficha do cliente (também pela busca de clientes);
// - Exportar CSV (dentro de Relatórios).
//
// Usa elx, reaisx, dataBr, lerJson, mensagemDeErro, abrirModalPainel,
// campoPeriodo, blocoNumeros e tabela de admin-extra.js.
// Texto vindo do servidor entra sempre com textContent.
// ======================================

const STATUS_CANCELAVEIS_PAINEL = ["CONFIRMADA", "ALTERACAO_SOLICITADA", "CANCELAMENTO_SOLICITADO"];

const NOMES_ORIGEM = { ADMIN: "Administrador", CLIENTE: "Cliente", SISTEMA: "Sistema" };

function dataJaPassou(iso) {
    return String(iso || "") < hojeIso();
}

function botaoPainel(pai, texto, icone, classe = "btn-painel") {
    const botao = elx("button", classe, undefined, pai);
    botao.type = "button";
    if (icone) elx("i", `fa-solid ${icone}`, undefined, botao);
    botao.appendChild(document.createTextNode(` ${texto}`));
    return botao;
}

async function postarPainel(rota, corpo) {
    const resposta = await fetchAdmin(`${API_URL}/${rota}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(corpo)
    });
    const dados = await lerJson(resposta);
    return { ok: resposta.ok, dados };
}

function depoisDeMudarReserva() {
    if (typeof carregarReservas === "function") carregarReservas();
}

// ---------- botões na janela da reserva ----------

function acoesDaReservaNoModal(reserva, conteudo) {
    const barra = elx("div", "acoes-modal-reserva");
    const status = reserva.status_nome;
    const futura = !dataJaPassou(reserva.data_reserva);

    if (reserva.cliente) {
        botaoPainel(barra, "Ficha do cliente", "fa-id-card")
            .addEventListener("click", () => { fecharModal(); abrirFichaCliente(reserva.cliente); });
    }

    if (status === "CONFIRMADA" && futura) {
        botaoPainel(barra, "Editar data/horário", "fa-pen-to-square")
            .addEventListener("click", () => { fecharModal(); abrirEditarReserva(reserva); });
    }

    if (STATUS_CANCELAVEIS_PAINEL.includes(status) && futura) {
        botaoPainel(barra, "Cancelar reserva", "fa-ban", "btn-painel btn-painel-perigo")
            .addEventListener("click", () => { fecharModal(); abrirCancelarReserva(reserva); });
    }

    if (Number(reserva.devolucao_manual_pendente) > 0) {
        botaoPainel(barra, `Devolução manual de ${reaisx(reserva.devolucao_manual_pendente)} pendente`, "fa-hand-holding-dollar", "btn-painel btn-painel-alerta")
            .addEventListener("click", () => { fecharModal(); abrirDevolucoesPendentes(); });
    }

    if (!barra.childElementCount) return;

    const cabecalho = conteudo.querySelector(".cabecalho-modal");
    if (cabecalho) cabecalho.after(barra);
    else conteudo.prepend(barra);
}

// ---------- editar data e horário ----------

async function abrirEditarReserva(reserva) {
    const conteudo = abrirModalPainel(`Editar reserva ${reserva.codigo_reserva}`, "fa-pen-to-square");
    elx("p", "painel-dica", "Aqui muda só a data e o horário, sem mudar o valor. Mudanças que alteram o valor (horas extras, adicionais) continuam pelo pedido do cliente. O cliente recebe um e-mail avisando.", conteudo);

    const atual = elx("p", "painel-atual", undefined, conteudo);
    elx("strong", "", "Hoje está: ", atual);
    atual.appendChild(document.createTextNode(
        `${dataBr(reserva.data_reserva)}, ${(reserva.hora_inicio || "").slice(0, 5)} às ${(reserva.hora_fim || "").slice(0, 5)}`
    ));

    let config = {};
    try {
        config = await fetchAdmin(`${API_URL}/configuracao-laje/reserva/`).then(lerJson);
    } catch (erro) {
        // usa os horários padrão abaixo
    }
    const horaNum = (t, p) => { const h = parseInt(String(t || "").split(":")[0], 10); return Number.isNaN(h) ? p : h; };
    const primeira = horaNum(config.hora_inicio_minima, 8);
    const ultima = horaNum(config.hora_inicio_maxima, 21);

    const form = elx("form", "form-painel", undefined, conteudo);

    elx("label", "", "Nova data", form).htmlFor = "edData";
    const data = elx("input", "", undefined, form);
    data.type = "date";
    data.id = "edData";
    data.min = hojeIso();
    data.value = reserva.data_reserva;
    data.required = true;

    elx("label", "", "Novo horário de início", form).htmlFor = "edHora";
    const hora = elx("select", "", undefined, form);
    hora.id = "edHora";
    for (let h = primeira; h <= ultima; h++) {
        const t = `${String(h).padStart(2, "0")}:00`;
        elx("option", "", t, hora).value = t;
    }
    const horaAtual = (reserva.hora_inicio || "").slice(0, 5);
    if (![...hora.options].some((o) => o.value === horaAtual)) {
        elx("option", "", horaAtual, hora).value = horaAtual;
    }
    hora.value = horaAtual;

    elx("label", "", "Motivo (opcional, fica só no histórico)", form).htmlFor = "edMotivo";
    const motivo = elx("input", "", undefined, form);
    motivo.id = "edMotivo";
    motivo.maxLength = 300;
    motivo.placeholder = "Ex.: pedido do cliente por telefone";

    const previa = elx("div", "painel-previa", undefined, form);
    const botoes = elx("div", "painel-botoes", undefined, form);
    const verPrevia = botaoPainel(botoes, "Conferir", "fa-magnifying-glass");
    const salvar = botaoPainel(botoes, "Salvar alteração", "fa-check", "btn-painel btn-painel-principal");
    salvar.type = "submit";
    salvar.disabled = true;

    const corpo = () => ({
        nova_data: data.value,
        novo_horario_inicio: hora.value,
        motivo: motivo.value.trim()
    });

    function invalidar() {
        salvar.disabled = true;
        previa.replaceChildren();
    }
    data.addEventListener("change", invalidar);
    hora.addEventListener("change", invalidar);

    verPrevia.addEventListener("click", async () => {
        previa.replaceChildren(elx("p", "painel-vazio", "Conferindo a agenda..."));
        try {
            const { ok, dados } = await postarPainel(
                `painel/reservas/${encodeURIComponent(reserva.codigo_reserva)}/editar/`,
                { ...corpo(), simular: true }
            );
            previa.replaceChildren();
            if (!ok) {
                elx("p", "painel-aviso", mensagemDeErro(dados, "Não foi possível conferir."), previa);
                return;
            }
            const caixa = elx("div", "painel-ok", undefined, previa);
            elx("strong", "", "Data livre. ", caixa);
            caixa.appendChild(document.createTextNode(
                `Fica ${dataBr(dados.nova_data)}, ${dados.novo_horario_inicio} às ${dados.novo_horario_fim}. O valor não muda (${reaisx(dados.valor_atual)}).`
            ));
            salvar.disabled = false;
        } catch (erro) {
            previa.replaceChildren(elx("p", "painel-aviso", "Não foi possível conferir."));
        }
    });

    form.addEventListener("submit", async (evento) => {
        evento.preventDefault();
        if (salvar.disabled) return;
        if (!(await confirmar(`Mudar a reserva ${reserva.codigo_reserva} para ${dataBr(data.value)} às ${hora.value}? O cliente recebe um e-mail.`, { ok: "Salvar alteração" }))) return;

        salvar.disabled = true;
        try {
            const { ok, dados } = await postarPainel(
                `painel/reservas/${encodeURIComponent(reserva.codigo_reserva)}/editar/`, corpo()
            );
            if (!ok) {
                avisar(mensagemDeErro(dados, "Não foi possível alterar a reserva."), "erro");
                salvar.disabled = false;
                return;
            }
            avisar(dados.mensagem || "Reserva alterada.", "sucesso");
            fecharModalPainel();
            depoisDeMudarReserva();
        } catch (erro) {
            avisar("Não foi possível alterar a reserva.", "erro");
            salvar.disabled = false;
        }
    });
}

// ---------- cancelar pelo painel ----------

async function abrirCancelarReserva(reserva) {
    const conteudo = abrirModalPainel(`Cancelar reserva ${reserva.codigo_reserva}`, "fa-ban");
    elx("p", "painel-dica", "Escolha quanto devolver. O que foi pago pelo Mercado Pago volta sozinho; o que foi pago por fora (dinheiro, Pix direto) vai para Devoluções pendentes para você devolver à mão. O cliente recebe um e-mail.", conteudo);

    const carregando = elx("p", "painel-vazio", "Calculando...", conteudo);
    const rota = `painel/reservas/${encodeURIComponent(reserva.codigo_reserva)}/cancelar/`;

    let integral, regra;
    try {
        [integral, regra] = await Promise.all([
            postarPainel(rota, { devolucao: "INTEGRAL", simular: true }),
            postarPainel(rota, { devolucao: "REGRA", simular: true })
        ]);
    } catch (erro) {
        carregando.textContent = "Não foi possível calcular o cancelamento.";
        return;
    }
    carregando.remove();

    if (!integral.ok) {
        elx("p", "painel-aviso", mensagemDeErro(integral.dados, "Esta reserva não pode ser cancelada pelo painel."), conteudo);
        return;
    }

    const form = elx("form", "form-painel", undefined, conteudo);
    const opcoes = elx("fieldset", "painel-opcoes", undefined, form);
    elx("legend", "", "Devolução ao cliente", opcoes);

    function opcao(valor, titulo, detalhe, marcada) {
        const rotulo = elx("label", "painel-opcao", undefined, opcoes);
        const radio = elx("input", "", undefined, rotulo);
        radio.type = "radio";
        radio.name = "devolucao";
        radio.value = valor;
        radio.checked = marcada;
        const texto = elx("span", "", undefined, rotulo);
        elx("strong", "", titulo, texto);
        elx("small", "", detalhe, texto);
    }

    const d = integral.dados;
    opcao("INTEGRAL", "Devolver tudo", `Devolve ${reaisx(d.devolver)} de ${reaisx(d.pago)} pagos. Use quando o cancelamento é por motivo da casa.`, true);
    if (regra.ok) {
        const r = regra.dados;
        opcao("REGRA", "Pela regra do prazo",
            (r.politica === "v2" && r.percentual
                ? `Multa de ${r.percentual}%: ficam ${reaisx(r.taxa)} (multa + taxa de serviço) e devolve ${reaisx(r.devolver)}.`
                : `Fica a taxa de ${reaisx(r.taxa)} e devolve ${reaisx(r.devolver)}.`) +
            (reserva.status_nome === "CANCELAMENTO_SOLICITADO"
                ? " É o valor que o cliente viu quando pediu."
                : " Mesma regra de quando o cliente cancela."), false);
    }

    elx("label", "", "Motivo (opcional, fica no histórico e nas observações da reserva)", form).htmlFor = "cnMotivo";
    const motivo = elx("textarea", "", undefined, form);
    motivo.id = "cnMotivo";
    motivo.maxLength = 300;
    motivo.rows = 3;

    const botoes = elx("div", "painel-botoes", undefined, form);
    const enviar = botaoPainel(botoes, "Cancelar reserva", "fa-ban", "btn-painel btn-painel-perigo");
    enviar.type = "submit";

    form.addEventListener("submit", async (evento) => {
        evento.preventDefault();
        const modo = form.querySelector("input[name=devolucao]:checked")?.value || "INTEGRAL";
        const escolhido = modo === "INTEGRAL" ? integral.dados : regra.dados;
        const pergunta = `Cancelar a reserva ${reserva.codigo_reserva} de ${reserva.cliente_nome || "cliente"} e devolver ${reaisx(escolhido.devolver)}? Não dá para desfazer.`;
        if (!(await confirmar(pergunta, { ok: "Cancelar reserva", cancelar: "Voltar", perigo: true }))) return;

        enviar.disabled = true;
        try {
            const { ok, dados } = await postarPainel(rota, { devolucao: modo, motivo: motivo.value.trim() });
            if (!ok) {
                avisar(mensagemDeErro(dados, "Não foi possível cancelar a reserva."), "erro");
                enviar.disabled = false;
                return;
            }
            avisar(dados.mensagem || "Reserva cancelada.", "sucesso");
            fecharModalPainel();
            depoisDeMudarReserva();
        } catch (erro) {
            avisar("Não foi possível cancelar a reserva.", "erro");
            enviar.disabled = false;
        }
    });
}

// ---------- devoluções manuais pendentes ----------

async function abrirDevolucoesPendentes() {
    const conteudo = abrirModalPainel("Devoluções pendentes", "fa-hand-holding-dollar");
    elx("p", "painel-dica", "Valores pagos por fora (dinheiro, Pix direto) de reservas canceladas. Devolva ao cliente e marque aqui como feito.", conteudo);
    const area = elx("div", "", undefined, conteudo);

    async function carregar() {
        area.replaceChildren(elx("p", "painel-vazio", "Carregando..."));
        let lista;
        try {
            const resposta = await fetchAdmin(`${API_URL}/painel/devolucoes-pendentes/`);
            lista = await lerJson(resposta);
            if (!resposta.ok) throw new Error();
        } catch (erro) {
            area.replaceChildren(elx("p", "painel-aviso", "Não foi possível carregar as devoluções."));
            return;
        }

        area.replaceChildren();
        if (!lista.length) {
            elx("p", "painel-vazio", "Nenhuma devolução pendente. 🎉", area);
            return;
        }

        lista.forEach((item) => {
            const card = elx("div", "devolucao-card", undefined, area);
            const topo = elx("div", "devolucao-topo", undefined, card);
            elx("strong", "", item.cliente, topo);
            elx("span", "devolucao-valor", reaisx(item.valor), topo);
            elx("p", "", `Reserva ${item.codigo_reserva} · ${dataBr(item.data_reserva)}${item.cancelado_em ? ` · cancelada em ${new Date(item.cancelado_em).toLocaleDateString("pt-BR")}` : ""}`, card);
            elx("p", "", [item.telefone, item.email].filter(Boolean).join(" · "), card);

            const linha = elx("div", "devolucao-acao", undefined, card);
            const como = elx("input", "", undefined, linha);
            como.placeholder = "Como devolveu (ex.: Pix para o CPF)";
            como.maxLength = 100;
            como.setAttribute("aria-label", `Como devolveu a ${item.cliente}`);
            const feito = botaoPainel(linha, "Marcar como feita", "fa-check", "btn-painel btn-painel-principal");
            feito.addEventListener("click", async () => {
                if (!(await confirmar(`Confirma que devolveu ${reaisx(item.valor)} a ${item.cliente}?`, { ok: "Já devolvi" }))) return;
                feito.disabled = true;
                try {
                    const { ok, dados } = await postarPainel(
                        `painel/reservas/${encodeURIComponent(item.codigo_reserva)}/devolucao-manual-feita/`,
                        { como: como.value.trim() }
                    );
                    if (!ok) {
                        avisar(mensagemDeErro(dados, "Não foi possível registrar."), "erro");
                        feito.disabled = false;
                        return;
                    }
                    avisar(dados.mensagem || "Devolução registrada.", "sucesso");
                    carregar();
                    depoisDeMudarReserva();
                } catch (erro) {
                    avisar("Não foi possível registrar.", "erro");
                    feito.disabled = false;
                }
            });
        });
    }

    carregar();
}

// ---------- ficha do cliente ----------

async function abrirFichaCliente(id) {
    const conteudo = abrirModalPainel("Ficha do cliente", "fa-id-card");
    const area = elx("div", "", undefined, conteudo);
    area.appendChild(elx("p", "painel-vazio", "Carregando..."));

    let f;
    try {
        const resposta = await fetchAdmin(`${API_URL}/painel/clientes/${encodeURIComponent(id)}/`);
        f = await lerJson(resposta);
        if (!resposta.ok) throw new Error();
    } catch (erro) {
        area.replaceChildren(elx("p", "painel-aviso", "Não foi possível carregar a ficha."));
        return;
    }

    area.replaceChildren();
    const topo = elx("div", "ficha-topo", undefined, area);
    elx("h3", "", f.nome, topo);
    elx("span", f.tem_conta ? "ficha-conta" : "ficha-conta sem-conta", f.tem_conta ? "Tem conta no site" : "Sem conta no site", topo);
    elx("p", "", [f.cpf && `CPF ${f.cpf}`, f.telefone, f.email].filter(Boolean).join(" · "), area);

    const r = f.resumo;
    blocoNumeros(area, [
        ["Reservas", String(r.reservas), `${r.canceladas} cancelada(s)`],
        ["Ativas", String(r.confirmadas), `${r.proximas} por vir`],
        ["Total pago", reaisx(r.total_pago), "já descontado o devolvido"]
    ]);

    let bloco = elx("div", "painel-bloco", undefined, area);
    elx("h3", "", "Reservas", bloco);
    tabela(bloco,
        [{ titulo: "Código" }, { titulo: "Data" }, { titulo: "Horário" }, { titulo: "Situação" }, { titulo: "Total", numero: true }],
        f.reservas.map((x) => [x.codigo_reserva, dataBr(x.data_reserva), `${x.hora_inicio} às ${x.hora_fim}`, NOMES_STATUS[x.status] || x.status, reaisx(x.valor_total)]),
        "Nenhuma reserva.");

    bloco = elx("div", "painel-bloco", undefined, area);
    elx("h3", "", "Pagamentos", bloco);
    tabela(bloco,
        [{ titulo: "Data" }, { titulo: "Reserva" }, { titulo: "Forma" }, { titulo: "Situação" }, { titulo: "Pago", numero: true }, { titulo: "Devolvido", numero: true }],
        f.pagamentos.map((p) => [new Date(p.data).toLocaleDateString("pt-BR"), p.codigo_reserva, NOMES_PAGAMENTO[p.forma] || p.forma, NOMES_PAGAMENTO[p.status] || p.status, reaisx(p.valor_pago), reaisx(p.valor_reembolsado)]),
        "Nenhum pagamento.");

    // Documentos aceitos (admin-documentos.js)
    if (typeof blocoAceitesDoCliente === "function") blocoAceitesDoCliente(area, id);
}

// ---------- histórico geral ----------

function abrirHistorico() {
    const conteudo = abrirModalPainel("Histórico", "fa-clock-rotate-left");
    elx("p", "painel-dica", "Tudo o que aconteceu no sistema: reservas, pagamentos, pedidos e cadastros, do mais novo ao mais antigo.", conteudo);

    const periodo = campoPeriodo(conteudo, carregar);

    const filtros = elx("div", "painel-filtros", undefined, conteudo);
    const tipo = elx("select", "", undefined, elx("label", "", "Assunto ", filtros));
    [["", "Tudo"], ["reservas", "Reservas"], ["cadastros", "Cadastros e configurações"]]
        .forEach(([v, t]) => { elx("option", "", t, tipo).value = v; });
    const origem = elx("select", "", undefined, elx("label", "", "Quem ", filtros));
    [["", "Todos"], ["ADMIN", "Administrador"], ["CLIENTE", "Cliente"], ["SISTEMA", "Sistema"]]
        .forEach(([v, t]) => { elx("option", "", t, origem).value = v; });
    const busca = elx("input", "", undefined, elx("label", "", "Buscar ", filtros));
    busca.type = "search";
    busca.placeholder = "código, nome, texto...";

    tipo.addEventListener("change", carregar);
    origem.addEventListener("change", carregar);
    let espera;
    busca.addEventListener("input", () => { clearTimeout(espera); espera = setTimeout(carregar, 400); });

    const area = elx("div", "", undefined, conteudo);

    async function carregar() {
        area.replaceChildren(elx("p", "painel-vazio", "Carregando..."));
        const query = [
            periodo(),
            tipo.value && `tipo=${encodeURIComponent(tipo.value)}`,
            origem.value && `origem=${encodeURIComponent(origem.value)}`,
            busca.value.trim() && `busca=${encodeURIComponent(busca.value.trim())}`
        ].filter(Boolean).join("&");

        let d;
        try {
            const resposta = await fetchAdmin(`${API_URL}/painel/historico/?${query}`);
            d = await lerJson(resposta);
            if (!resposta.ok) {
                area.replaceChildren(elx("p", "painel-aviso", mensagemDeErro(d, "Erro ao carregar.")));
                return;
            }
        } catch (erro) {
            area.replaceChildren(elx("p", "painel-aviso", "Não foi possível carregar o histórico."));
            return;
        }

        area.replaceChildren();
        if (!d.itens.length) {
            elx("p", "painel-vazio", "Nada registrado com esses filtros.", area);
            return;
        }
        if (d.total > d.itens.length) {
            elx("p", "painel-dica", `Mostrando os ${d.itens.length} mais recentes de ${d.total}. Diminua o período ou use a busca para ver os outros.`, area);
        }

        const lista = elx("ol", "historico-lista", undefined, area);
        d.itens.forEach((item) => {
            const li = elx("li", `historico-item historico-${(item.origem || "").toLowerCase()}`, undefined, lista);
            const topo = elx("div", "historico-topo", undefined, li);
            const titulo = elx("strong", "", item.titulo, topo);
            if (item.codigo_reserva) titulo.appendChild(document.createTextNode(` · ${item.codigo_reserva}`));
            else if (item.objeto) titulo.appendChild(document.createTextNode(` · ${item.objeto}`));
            elx("span", "", `${new Date(item.quando).toLocaleString("pt-BR")} · ${item.quem}`, topo);
            if (item.descricao) elx("p", "", item.descricao, li);
        });
    }

    carregar();
}

// ---------- exportar CSV ----------

async function baixarCsv(tipo, query, botao) {
    if (botao) botao.disabled = true;
    try {
        const resposta = await fetchAdmin(`${API_URL}/painel/exportar/${tipo}/?${query}`);
        if (!resposta.ok) {
            const dados = await lerJson(resposta);
            avisar(mensagemDeErro(dados, "Não foi possível exportar."), "erro");
            return;
        }
        const arquivo = await resposta.blob();
        const params = new URLSearchParams(query);
        const link = document.createElement("a");
        link.href = URL.createObjectURL(arquivo);
        link.download = `${tipo}_${params.get("inicio")}_a_${params.get("fim")}.csv`;
        document.body.appendChild(link);
        link.click();
        link.remove();
        setTimeout(() => URL.revokeObjectURL(link.href), 1000);
    } catch (erro) {
        avisar("Não foi possível exportar.", "erro");
    } finally {
        if (botao) botao.disabled = false;
    }
}

// Põe os botões de exportar logo abaixo do período em Relatórios.
function botoesExportar(pai, periodo) {
    const linha = elx("div", "painel-exportar", undefined, pai);
    elx("span", "", "Exportar para Excel (CSV):", linha);
    const reservas = botaoPainel(linha, "Reservas", "fa-file-csv");
    reservas.addEventListener("click", () => baixarCsv("reservas", periodo(), reservas));
    const pagamentos = botaoPainel(linha, "Pagamentos", "fa-file-csv");
    pagamentos.addEventListener("click", () => baixarCsv("pagamentos", periodo(), pagamentos));
}

window.acoesDaReservaNoModal = acoesDaReservaNoModal;
window.abrirEditarReserva = abrirEditarReserva;
window.abrirCancelarReserva = abrirCancelarReserva;
window.abrirDevolucoesPendentes = abrirDevolucoesPendentes;
window.abrirFichaCliente = abrirFichaCliente;
window.abrirHistorico = abrirHistorico;
window.botoesExportar = botoesExportar;
