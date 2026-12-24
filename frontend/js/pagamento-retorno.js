// Página para onde o Mercado Pago devolve o cliente depois de pagar.
//
// A reserva é identificada pela chave de acompanhamento guardada no
// navegador quando a reserva foi criada (ver reserva/wizard.js). O resultado
// que vem na URL (?resultado=aprovado) NÃO é usado para decidir nada: quem
// diz se a reserva está paga é sempre o servidor.

const CHAVE_PAGAMENTO = "pagamentoPendente";
const INTERVALO_MS = 5000;
const MAXIMO_TENTATIVAS = 24; // cerca de 2 minutos

const titulo = document.getElementById("titulo");
const mensagem = document.getElementById("mensagem");
const detalhes = document.getElementById("detalhes");
const estado = document.getElementById("estado");
const confirmada = document.getElementById("confirmada");

let tentativas = 0;

function lerPagamentoGuardado() {
    try {
        const texto = localStorage.getItem(CHAVE_PAGAMENTO);
        return texto ? JSON.parse(texto) : null;
    } catch (erro) {
        return null;
    }
}

function esquecerPagamento() {
    try {
        localStorage.removeItem(CHAVE_PAGAMENTO);
    } catch (erro) {
        // nada a fazer
    }
}

function linha(rotulo, valor) {
    const div = criar("div", null, "linha-info");
    div.append(criar("span", rotulo), criar("strong", valor));
    return div;
}

function linkDoMercadoPago(link) {
    // Só aceita link https do próprio Mercado Pago.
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

// Ícone e cor do cartão de estado: carregando, aguardando, ok, erro, neutro.
function marcarEstado(tipo) {
    estado.dataset.tipo = tipo;
}

function mostrarReserva(reserva) {
    detalhes.replaceChildren(
        criar("h2", `Reserva ${reserva.codigo_reserva}`),
        linha("Data", formatarData(reserva.data_reserva)),
        linha(
            "Horário",
            `${formatarHora(reserva.hora_inicio)} às ${formatarHora(reserva.hora_fim)}`
        ),
        linha("Valor total", formatarReais(reserva.valor_total))
    );
    detalhes.hidden = false;
}

function mostrarBotaoPagar(pagamento) {
    const link = linkDoMercadoPago(pagamento.link);

    if (!link) {
        return;
    }

    if (pagamento.expira_em) {
        const limite = new Date(pagamento.expira_em);
        detalhes.append(linha(
            "Pague até",
            limite.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" })
        ));
    }

    const botao = criar("a", "Pagar agora", "btn-link btn-destaque");
    botao.href = link;
    botao.rel = "noopener noreferrer";
    detalhes.append(botao);
}

async function conferir(chave) {
    tentativas += 1;

    const resultado = await chamarApi(
        `/situacao-pagamento/?chave=${encodeURIComponent(chave)}`
    );

    if (!resultado.ok) {
        if (resultado.status === 404) {
            esquecerPagamento();
            marcarEstado("erro");
            titulo.textContent = "Reserva não encontrada";
            mostrarMensagem(
                mensagem,
                "Não encontramos esta reserva. Entre na sua conta para ver suas reservas.",
                "erro"
            );
            return;
        }

        repetirOuDesistir(chave, resultado.dados.erro);
        return;
    }

    const reserva = resultado.dados;
    mostrarReserva(reserva);

    if (guardado.alteracao) {
        tratarAlteracao(reserva, chave);
        return;
    }

    if (reserva.status === "CONFIRMADA") {
        esquecerPagamento();
        mostrarConfirmada(reserva);
        // Estatística (só com permissão). O número é sorteado: o código da
        // reserva não vai para o Google.
        window.medirEvento?.("purchase", {
            transaction_id: crypto.randomUUID?.() || String(Date.now()),
            currency: "BRL",
            value: Number(reserva.valor_total) || 0
        });
        return;
    }

    if (reserva.status === "EXPIRADA") {
        esquecerPagamento();
        marcarEstado("erro");
        titulo.textContent = "Prazo de pagamento encerrado";
        mostrarMensagem(
            mensagem,
            "O prazo de 30 minutos para pagar terminou e a data foi liberada. Você pode fazer uma nova reserva.",
            "erro"
        );
        return;
    }

    if (reserva.status === "CANCELADA") {
        esquecerPagamento();
        marcarEstado("erro");
        titulo.textContent = "Reserva cancelada";
        mostrarMensagem(
            mensagem,
            "Esta reserva foi cancelada. Se houve pagamento, o valor será devolvido pelo Mercado Pago.",
            "erro"
        );
        return;
    }

    // Ainda aguardando pagamento
    marcarEstado("aguardando");
    titulo.textContent = "Aguardando a confirmação do pagamento";
    mostrarBotaoPagar(reserva.pagamento || {});
    repetirOuDesistir(chave);
}

// Pagamento da diferença de um pedido de alteração.
function tratarAlteracao(reserva, chave) {
    const pedido = reserva.alteracao;

    if (!pedido || pedido.id !== guardado.alteracao) {
        repetirOuDesistir(chave);
        return;
    }

    const situacao = pedido.situacao;

    if (situacao === "PENDENTE" || situacao === "APROVADO" || situacao === "REJEITADO") {
        esquecerPagamento();
        marcarEstado("ok");
        titulo.textContent = "Diferença paga!";
        mostrarMensagem(
            mensagem,
            situacao === "PENDENTE"
                ? "Recebemos o pagamento. Seu pedido de alteração foi enviado e aguarda a aprovação da Laje do Modesto. Se não for aprovado, a diferença é devolvida."
                : "Recebemos o pagamento. Veja o resultado do pedido em Minha conta.",
            "ok"
        );
        mostrarLinkMinhaConta();
        return;
    }

    if (situacao === "EXPIRADO" || situacao === "CANCELADO") {
        esquecerPagamento();
        marcarEstado("erro");
        titulo.textContent = "Pedido de alteração encerrado";
        mostrarMensagem(
            mensagem,
            "Este pedido não está mais valendo e a sua reserva continua como estava. Se houve pagamento, o valor é devolvido pelo Mercado Pago.",
            "erro"
        );
        mostrarLinkMinhaConta();
        return;
    }

    marcarEstado("aguardando");
    titulo.textContent = "Aguardando o pagamento da diferença";
    mostrarBotaoPagar(pedido.pagamento || {});
    repetirOuDesistir(chave);
}

function mostrarLinkMinhaConta() {
    const link = criar("a", "Ir para Minha conta", "btn-link btn-destaque");
    link.href = "minha-conta.html";
    detalhes.append(link);
}

// ----- Reserva confirmada: tela de agradecimento -----

const DIAS_SEMANA = ["domingo", "segunda-feira", "terça-feira", "quarta-feira",
    "quinta-feira", "sexta-feira", "sábado"];

function dataLocal(dataIso) {
    const [ano, mes, dia] = dataIso.split("-").map(Number);
    return new Date(ano, mes - 1, dia);
}

function dataPorExtenso(dataIso) {
    const data = dataLocal(dataIso);
    const texto = data.toLocaleDateString("pt-BR", {
        day: "numeric", month: "long", year: "numeric"
    });
    return `${DIAS_SEMANA[data.getDay()]}, ${texto}`;
}

function minutos(hora) {
    const [h, m] = hora.split(":").map(Number);
    return h * 60 + m;
}

// O fim pode ser no dia seguinte (festa das 18:00 às 02:00).
function terminaNoDiaSeguinte(reserva) {
    return minutos(reserva.hora_fim) <= minutos(reserva.hora_inicio);
}

function textoHorario(reserva) {
    const fim = formatarHora(reserva.hora_fim);
    const seguinte = terminaNoDiaSeguinte(reserva) ? " (do dia seguinte)" : "";
    return `${formatarHora(reserva.hora_inicio)} às ${fim}${seguinte}`;
}

function textoDuracao(reserva, info) {
    let total = (minutos(reserva.hora_fim) - minutos(reserva.hora_inicio)) / 60;
    if (total <= 0) total += 24;
    const horas = Math.round(total * 10) / 10;
    const extras = info && info.horas_extras;
    if (!extras) return `${horas} horas`;
    const rotulo = extras === 1 ? "1 hora extra" : `${extras} horas extras`;
    return `${horas} horas (inclui ${rotulo})`;
}

function textoFaltam(dataIso) {
    const hoje = dataLocal(dataDeHoje());
    const dias = Math.round((dataLocal(dataIso) - hoje) / 86400000);
    if (dias > 1) return `Faltam ${dias} dias para a sua festa! 🎉`;
    if (dias === 1) return "Sua festa é amanhã! 🎉";
    if (dias === 0) return "Sua festa é hoje! 🎉";
    return "";
}

function preencher(id, texto) {
    const elemento = document.getElementById(id);
    if (elemento) elemento.textContent = texto;
    return elemento;
}

function mostrarItens(reserva, info) {
    const lista = document.getElementById("cfItens");
    const itens = (info && Array.isArray(info.itens)) ? info.itens : [];
    lista.replaceChildren();

    itens.forEach((item) => {
        const valor = Number(item.valor);
        const li = criar("li", null, valor < 0 ? "pr-desconto" : "");
        li.append(
            criar("span", item.descricao),
            criar("span", valor < 0
                ? `- ${formatarReais(-valor)}`
                : formatarReais(valor))
        );
        lista.append(li);
    });

    lista.hidden = itens.length === 0;
    preencher("cfTotal", formatarReais(reserva.valor_total));
    preencher("cfForma", info && info.pagamento
        ? `✓ ${info.pagamento}`
        : "✓ Pagamento aprovado pelo Mercado Pago");
}

function mostrarCancelamento(info) {
    const caixa = document.getElementById("cfCancelamento");
    const regra = info && info.cancelamento;
    caixa.replaceChildren();

    if (regra && Array.isArray(regra.faixas)) {
        caixa.append(criar(
            "p",
            `Até ${regra.arrependimento_dias} dias depois da contratação você pode desistir sem multa, com devolução de tudo o que pagou (direito de arrependimento).`
        ));
        caixa.append(criar("p", "Depois desse prazo, a multa depende de quantos dias faltam para a festa:"));
        const lista = criar("ul", null, "pr-faixas");
        regra.faixas.forEach((faixa) => {
            const li = criar("li");
            li.append(criar("span", faixa.texto), criar("strong", `${faixa.percentual}%`));
            lista.append(li);
        });
        caixa.append(lista);
        return;
    }

    caixa.append(criar(
        "p",
        "Você pode pedir o cancelamento em Minha conta até o início da festa. O valor a devolver aparece antes de você confirmar, conforme o Regulamento de Reservas."
    ));
}

function soDigitos(texto) {
    return String(texto || "").replace(/\D/g, "");
}

function linkContato(href, texto, classe) {
    const link = criar("a", texto, classe || "");
    link.href = href;
    if (href.startsWith("https://")) {
        link.target = "_blank";
        link.rel = "noopener noreferrer";
    }
    return link;
}

function mostrarContato(reserva, info) {
    const laje = info && info.laje;
    const cartao = document.getElementById("cfContato");
    const botoes = document.getElementById("cfBotoesContato");
    botoes.replaceChildren();

    if (!laje || !(laje.endereco || laje.telefone || laje.email)) {
        cartao.hidden = true;
        return;
    }

    if (laje.endereco) {
        const endereco = preencher("cfEndereco", laje.endereco);
        endereco.hidden = false;
        botoes.append(linkContato(
            `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(laje.endereco)}`,
            "🗺️ Como chegar (abrir no mapa)"
        ));
    }

    let digitos = soDigitos(laje.telefone);
    if (digitos.length === 10 || digitos.length === 11) digitos = `55${digitos}`;
    if (digitos.length >= 12) {
        const texto = `Olá! Acabei de fazer a reserva ${reserva.codigo_reserva} para ${formatarData(reserva.data_reserva)}.`;
        botoes.append(linkContato(
            `https://wa.me/${digitos}?text=${encodeURIComponent(texto)}`,
            `💬 Falar no WhatsApp: ${laje.telefone}`,
            "pr-whats"
        ));
    } else if (laje.telefone) {
        botoes.append(linkContato(`tel:${soDigitos(laje.telefone)}`, `📞 ${laje.telefone}`));
    }

    if (laje.email) {
        botoes.append(linkContato(`mailto:${laje.email}`, `✉️ ${laje.email}`));
    }

    cartao.hidden = false;
}

// Arquivo .ics: abre na agenda do celular ou do computador.
function baixarAgenda(reserva, info) {
    const [ano, mes, dia] = reserva.data_reserva.split("-");
    const inicio = `${ano}${mes}${dia}T${reserva.hora_inicio.substring(0, 5).replace(":", "")}00`;

    const fimData = dataLocal(reserva.data_reserva);
    if (terminaNoDiaSeguinte(reserva)) fimData.setDate(fimData.getDate() + 1);
    const fimIso = fimData.toLocaleDateString("en-CA").replace(/-/g, "");
    const fim = `${fimIso}T${reserva.hora_fim.substring(0, 5).replace(":", "")}00`;

    const escapar = (texto) => String(texto || "")
        .replace(/\\/g, "\\\\").replace(/;/g, "\;").replace(/,/g, "\\,").replace(/\n/g, "\\n");
    const laje = (info && info.laje) || {};
    const carimbo = new Date().toISOString().replace(/[-:]/g, "").replace(/\.\d+/, "");

    const linhas = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Laje do Modesto//Reservas//PT-BR",
        "BEGIN:VEVENT",
        `UID:${reserva.codigo_reserva}@lajedomodesto`,
        `DTSTAMP:${carimbo}`,
        `DTSTART:${inicio}`,
        `DTEND:${fim}`,
        `SUMMARY:${escapar(`Festa na ${laje.nome || "Laje do Modesto"}`)}`,
        `DESCRIPTION:${escapar(`Reserva ${reserva.codigo_reserva}`)}`,
        laje.endereco ? `LOCATION:${escapar(laje.endereco)}` : "",
        "END:VEVENT",
        "END:VCALENDAR"
    ].filter(Boolean);

    const arquivo = new Blob([linhas.join("\r\n")], { type: "text/calendar" });
    const link = document.createElement("a");
    link.href = URL.createObjectURL(arquivo);
    link.download = `reserva-${reserva.codigo_reserva}.ics`;
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

async function copiarCodigo(codigo, botao) {
    try {
        await navigator.clipboard.writeText(codigo);
        botao.textContent = "Copiado ✓";
    } catch (erro) {
        botao.textContent = "Selecione e copie";
    }
    setTimeout(() => { botao.textContent = "Copiar"; }, 2000);
}

function mostrarConfirmada(reserva) {
    const info = reserva.confirmacao || null;

    estado.hidden = true;
    document.title = "Reserva confirmada - Laje do Modesto";

    preencher("cfCodigo", reserva.codigo_reserva);
    const faltam = textoFaltam(reserva.data_reserva);
    const contagem = preencher("cfContagem", faltam);
    contagem.hidden = !faltam;

    preencher("cfData", dataPorExtenso(reserva.data_reserva));
    preencher("cfHorario", textoHorario(reserva));
    preencher("cfDuracao", textoDuracao(reserva, info));
    preencher(
        "cfTextoHorario",
        `O espaço fica reservado para você em ${formatarData(reserva.data_reserva)}, das ${textoHorario(reserva)}. Organize a chegada e a saída dentro desse horário.`
    );

    const convidados = info && info.convidados;
    document.getElementById("cfConvidadosLinha").hidden = !convidados;
    document.getElementById("cfPassoConvidados").hidden = !convidados;
    if (convidados) {
        preencher("cfConvidados", `${convidados} pessoas`);
        preencher(
            "cfTextoConvidados",
            `A reserva foi feita para ${convidados} convidados. Em caso de dúvida, fale com a Laje do Modesto.`
        );
    }

    mostrarItens(reserva, info);
    mostrarCancelamento(info);
    mostrarContato(reserva, info);

    const copiar = document.getElementById("cfCopiar");
    copiar.onclick = () => copiarCodigo(reserva.codigo_reserva, copiar);
    document.getElementById("cfAgenda").onclick = () => baixarAgenda(reserva, info);
    document.getElementById("cfImprimir").onclick = () => window.print();

    confirmada.hidden = false;
    window.scrollTo({ top: 0 });
}

function repetirOuDesistir(chave, erro) {
    if (tentativas >= MAXIMO_TENTATIVAS) {
        marcarEstado("neutro");
        mostrarMensagem(
            mensagem,
            erro ||
                "Ainda não recebemos a confirmação. Se você já pagou, ela pode levar alguns minutos: recarregue esta página mais tarde.",
            "erro"
        );
        return;
    }

    mostrarMensagem(
        mensagem,
        "Assim que o Mercado Pago confirmar, esta página se atualiza sozinha.",
        ""
    );

    setTimeout(() => conferir(chave), INTERVALO_MS);
}

const guardado = lerPagamentoGuardado();

if (guardado && typeof guardado.chave === "string") {
    conferir(guardado.chave);
} else {
    marcarEstado("neutro");
    titulo.textContent = "Pagamento";
    mostrarMensagem(
        mensagem,
        "Não encontramos uma reserva em andamento neste navegador. Entre na sua conta para ver suas reservas.",
        ""
    );
}
