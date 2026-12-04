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

    if (reserva.status === "CONFIRMADA") {
        esquecerPagamento();
        titulo.textContent = "Reserva confirmada!";
        mostrarMensagem(
            mensagem,
            `Pagamento aprovado. Guarde o código da sua reserva: ${reserva.codigo_reserva}.`,
            "ok"
        );
        return;
    }

    if (reserva.status === "EXPIRADA") {
        esquecerPagamento();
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
        titulo.textContent = "Reserva cancelada";
        mostrarMensagem(
            mensagem,
            "Esta reserva foi cancelada. Se houve pagamento, o valor será devolvido pelo Mercado Pago.",
            "erro"
        );
        return;
    }

    // Ainda aguardando pagamento
    titulo.textContent = "Aguardando a confirmação do pagamento";
    mostrarBotaoPagar(reserva.pagamento || {});
    repetirOuDesistir(chave);
}

function repetirOuDesistir(chave, erro) {
    if (tentativas >= MAXIMO_TENTATIVAS) {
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
    titulo.textContent = "Pagamento";
    mostrarMensagem(
        mensagem,
        "Não encontramos uma reserva em andamento neste navegador. Entre na sua conta para ver suas reservas.",
        ""
    );
}
