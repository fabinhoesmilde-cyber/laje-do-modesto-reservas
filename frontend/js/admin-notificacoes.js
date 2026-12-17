// ======================================
// PAINEL: central de notificações (sino no topo) e notificações no
// aparelho (Configurações → Notificações no celular).
//
// - O sino mostra quantas não lidas há (confere a cada 1 minuto com o
//   painel aberto). A lista abre ao clicar: marcar como lida, marcar
//   todas, abrir a reserva e "carregar mais".
// - Notificações no aparelho (Web Push): o navegador pede a permissão e
//   gera uma inscrição, que vai para o servidor. No iPhone só funciona
//   com o painel instalado na tela inicial (iOS 16.4 ou mais novo).
// - admin.html?reserva=CODIGO abre direto a reserva (link da
//   notificação no celular).
//
// Usa fetchAdmin/API_URL (admin.js), elx/lerJson/mensagemDeErro
// (admin-extra.js), avisar/confirmar (avisos.js) e os ajudantes da
// janela de Configurações (admin-config.js). Texto do servidor sempre por
// textContent.
// ======================================

const URL_NOTIFICACOES = () => `${API_URL}/painel/notificacoes/`;
const URL_PUSH = () => `${API_URL}/painel/push/`;
const CONFERIR_A_CADA_MS = 60 * 1000;

const ICONES_NOTIFICACAO = {
    NOVA_RESERVA: "fa-calendar-plus",
    CANCELAMENTO: "fa-calendar-xmark",
    ALTERACAO_PEDIDA: "fa-pen-to-square",
    RESERVA_ALTERADA: "fa-arrows-rotate",
    PAGAMENTO: "fa-money-bill-wave"
};

const estadoNotificacoes = { aberta: false, ultimoId: null, carregando: false };

function iconeNotif(classe, pai) {
    const i = elx("i", `fa-solid ${classe}`, undefined, pai);
    i.setAttribute("aria-hidden", "true");
    return i;
}

function quandoNotif(iso) {
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return "";
    return d.toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" });
}

// ---------- SINO ----------

function montarSino() {
    const acoes = document.querySelector(".topo .acoes-topo");
    if (!acoes || document.getElementById("btnNotificacoes")) return;

    const caixa = elx("div", "notif-caixa", undefined, null);
    acoes.prepend(caixa);

    const botao = elx("button", "btn-notificacoes", undefined, caixa);
    botao.id = "btnNotificacoes";
    botao.type = "button";
    botao.setAttribute("aria-haspopup", "true");
    botao.setAttribute("aria-expanded", "false");
    botao.setAttribute("aria-controls", "painelNotificacoes");
    botao.setAttribute("aria-label", "Notificações");
    iconeNotif("fa-bell", botao);
    const contador = elx("span", "notif-contador", "", botao);
    contador.id = "notifContador";
    contador.hidden = true;

    const painel = elx("section", "notif-painel", undefined, caixa);
    painel.id = "painelNotificacoes";
    painel.hidden = true;
    painel.setAttribute("aria-label", "Notificações");

    const topo = elx("div", "notif-topo", undefined, painel);
    elx("h2", "", "Notificações", topo);
    const todas = elx("button", "notif-link", "Marcar todas como lidas", topo);
    todas.type = "button";
    todas.id = "notifTodasLidas";
    todas.addEventListener("click", marcarTodasLidas);
    const fechar = elx("button", "notif-fechar", undefined, topo);
    fechar.type = "button";
    fechar.setAttribute("aria-label", "Fechar notificações");
    iconeNotif("fa-xmark", fechar);
    fechar.addEventListener("click", () => abrirNotificacoes(false));

    const lista = elx("div", "notif-lista", undefined, painel);
    lista.id = "notifLista";

    const rodape = elx("div", "notif-rodape", undefined, painel);
    const mais = elx("button", "notif-mais", "Carregar mais", rodape);
    mais.type = "button";
    mais.id = "notifMais";
    mais.hidden = true;
    mais.addEventListener("click", () => carregarNotificacoes(true));
    const celular = elx("button", "notif-link", undefined, rodape);
    celular.type = "button";
    iconeNotif("fa-mobile-screen", celular);
    elx("span", "", "Receber no celular", celular);
    celular.addEventListener("click", () => {
        abrirNotificacoes(false);
        abrirConfiguracoes();
        abrirNotificacoesConfig();
    });

    botao.addEventListener("click", () => abrirNotificacoes(!estadoNotificacoes.aberta));
    document.addEventListener("click", (evento) => {
        if (estadoNotificacoes.aberta && !caixa.contains(evento.target)) abrirNotificacoes(false);
    });
    document.addEventListener("keydown", (evento) => {
        if (evento.key === "Escape" && estadoNotificacoes.aberta) {
            abrirNotificacoes(false);
            botao.focus();
        }
    });
}

function mostrarContador(naoLidas) {
    const contador = document.getElementById("notifContador");
    const botao = document.getElementById("btnNotificacoes");
    if (!contador || !botao) return;
    const n = Number(naoLidas) || 0;
    contador.hidden = n === 0;
    contador.textContent = n > 99 ? "99+" : String(n);
    botao.setAttribute("aria-label", n ? `Notificações: ${n} não lida(s)` : "Notificações");
    const todas = document.getElementById("notifTodasLidas");
    if (todas) todas.disabled = n === 0;
    // Mesmo número no item "Notificações" do menu lateral.
    const selo = document.getElementById("menuNotifContador");
    if (selo) {
        selo.hidden = n === 0;
        selo.textContent = contador.textContent;
    }
}

async function conferirNaoLidas() {
    if (document.hidden) return;
    try {
        const resposta = await fetchAdmin(`${URL_NOTIFICACOES()}contagem/`);
        if (!resposta.ok) return;
        const dados = await lerJson(resposta);
        mostrarContador(dados.nao_lidas);
    } catch {
        // sem conexão: tenta de novo na próxima volta
    }
}

function abrirNotificacoes(abrir) {
    const painel = document.getElementById("painelNotificacoes");
    const botao = document.getElementById("btnNotificacoes");
    if (!painel || !botao) return;
    estadoNotificacoes.aberta = abrir;
    painel.hidden = !abrir;
    botao.setAttribute("aria-expanded", String(abrir));
    if (abrir) carregarNotificacoes(false);
}

async function carregarNotificacoes(maisAntigas) {
    const lista = document.getElementById("notifLista");
    const mais = document.getElementById("notifMais");
    if (!lista || estadoNotificacoes.carregando) return;
    estadoNotificacoes.carregando = true;

    if (!maisAntigas) {
        estadoNotificacoes.ultimoId = null;
        lista.replaceChildren();
        elx("p", "notif-vazio", "Carregando…", lista);
    }

    try {
        const filtro = maisAntigas && estadoNotificacoes.ultimoId ? `?antes=${estadoNotificacoes.ultimoId}` : "";
        const resposta = await fetchAdmin(`${URL_NOTIFICACOES()}${filtro}`);
        const dados = await lerJson(resposta);
        if (!resposta.ok) throw new Error();

        if (!maisAntigas) lista.replaceChildren();
        dados.itens.forEach((n) => lista.appendChild(itemNotificacao(n)));
        if (!lista.children.length) {
            const vazio = elx("div", "notif-vazio", undefined, lista);
            iconeNotif("fa-bell-slash", vazio);
            elx("p", "", "Nenhuma notificação por enquanto.", vazio);
        }
        if (dados.itens.length) estadoNotificacoes.ultimoId = dados.itens[dados.itens.length - 1].id;
        if (mais) mais.hidden = !dados.mais;
        mostrarContador(dados.nao_lidas);
    } catch {
        if (!maisAntigas) {
            lista.replaceChildren();
            elx("p", "notif-vazio", "Não foi possível carregar as notificações.", lista);
        } else {
            avisar("Não foi possível carregar mais notificações.", "erro");
        }
    } finally {
        estadoNotificacoes.carregando = false;
    }
}

function itemNotificacao(n) {
    const item = document.createElement("article");
    item.className = `notif-item notif-tipo-${n.tipo.toLowerCase()}` + (n.lida ? "" : " notif-nao-lida");

    const icone = elx("span", "notif-icone", undefined, item);
    iconeNotif(ICONES_NOTIFICACAO[n.tipo] || "fa-bell", icone);

    const corpo = elx("div", "notif-corpo", undefined, item);
    const linha = elx("div", "notif-linha", undefined, corpo);
    elx("strong", "", n.titulo, linha);
    if (!n.lida) elx("span", "notif-ponto", "Não lida", linha);
    if (n.texto) elx("p", "notif-texto", n.texto, corpo);
    const info = elx("div", "notif-info", undefined, corpo);
    elx("span", "notif-tipo", n.tipo_nome, info);
    elx("time", "", quandoNotif(n.criada_em), info).dateTime = n.criada_em;
    if (n.codigo_reserva) elx("span", "", n.codigo_reserva, info);

    const acoes = elx("div", "notif-acoes", undefined, corpo);
    if (n.codigo_reserva) {
        const ver = elx("button", "notif-btn", undefined, acoes);
        ver.type = "button";
        iconeNotif("fa-eye", ver);
        elx("span", "", "Ver reserva", ver);
        ver.addEventListener("click", async () => {
            if (!n.lida) await marcarLida(n, item);
            abrirNotificacoes(false);
            abrirReservaPelaNotificacao(n.codigo_reserva);
        });
    }
    if (!n.lida) {
        const lida = elx("button", "notif-btn notif-btn-leve", undefined, acoes);
        lida.type = "button";
        iconeNotif("fa-check", lida);
        elx("span", "", "Marcar como lida", lida);
        lida.addEventListener("click", () => marcarLida(n, item));
    }
    return item;
}

async function marcarLida(n, item) {
    try {
        const resposta = await fetchAdmin(`${URL_NOTIFICACOES()}${n.id}/lida/`, { method: "POST" });
        const dados = await lerJson(resposta);
        if (!resposta.ok) throw new Error();
        n.lida = true;
        if (item?.isConnected) item.replaceWith(itemNotificacao(n));
        mostrarContador(dados.nao_lidas);
    } catch {
        avisar("Não foi possível marcar como lida.", "erro");
    }
}

async function marcarTodasLidas() {
    try {
        const resposta = await fetchAdmin(`${URL_NOTIFICACOES()}todas-lidas/`, { method: "POST" });
        if (!resposta.ok) throw new Error();
        mostrarContador(0);
        carregarNotificacoes(false);
    } catch {
        avisar("Não foi possível marcar as notificações como lidas.", "erro");
    }
}

// Abre a janela da reserva. Com o painel já aberto, busca a lista de novo
// antes: o pedido que gerou o aviso pode ser mais novo que a tela.
async function abrirReservaPelaNotificacao(codigo) {
    if (typeof todasReservas !== "undefined" && todasReservas.length > 0) {
        await carregarReservas();
        abrirReserva(codigo);
        return;
    }

    // Painel ainda abrindo: espera a primeira carga.
    let tentativas = 0;
    const tentar = () => {
        const carregadas = typeof todasReservas !== "undefined" && todasReservas.length > 0;
        if (carregadas || tentativas >= 40) {
            abrirReserva(codigo);
            return;
        }
        tentativas += 1;
        setTimeout(tentar, 250);
    };
    tentar();
}

function abrirReservaDoEndereco() {
    const parametros = new URLSearchParams(window.location.search);
    const codigo = parametros.get("reserva");
    if (!codigo || !/^[A-Za-z0-9-]{3,30}$/.test(codigo)) return;
    parametros.delete("reserva");
    const resto = parametros.toString();
    history.replaceState(null, "", window.location.pathname + (resto ? `?${resto}` : ""));
    abrirReservaPelaNotificacao(codigo);
}

// ---------- NOTIFICAÇÕES NO APARELHO (Web Push) ----------

function chaveParaBytes(base64) {
    const texto = (base64 + "=".repeat((4 - (base64.length % 4)) % 4)).replace(/-/g, "+").replace(/_/g, "/");
    const bruto = atob(texto);
    return Uint8Array.from(bruto, (c) => c.charCodeAt(0));
}

function pushSuportado() {
    return window.isSecureContext && "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;
}

// esperar=false: só consulta (para montar a tela sem demora).
async function registroDoApp(esperar = true) {
    if (!pushSuportado()) return null;
    const existente = await navigator.serviceWorker.getRegistration();
    if (existente || !esperar) return existente || null;
    return Promise.race([
        navigator.serviceWorker.ready,
        new Promise((resolver) => setTimeout(() => resolver(null), 8000))
    ]);
}

async function inscricaoDesteAparelho() {
    try {
        const registro = await registroDoApp(false);
        return registro ? await registro.pushManager.getSubscription() : null;
    } catch {
        return null;
    }
}

async function ligarPushNesteAparelho(chavePublica) {
    const permissao = await Notification.requestPermission();
    if (permissao !== "granted") {
        throw new Error(permissao === "denied"
            ? "As notificações estão bloqueadas para este site. Libere nas configurações do aparelho e tente de novo."
            : "Permissão não concedida.");
    }
    const registro = await registroDoApp();
    if (!registro) throw new Error("O aplicativo ainda não terminou de carregar. Recarregue a página e tente de novo.");

    const chave = chaveParaBytes(chavePublica);
    let inscricao = await registro.pushManager.getSubscription();
    if (inscricao) {
        // Inscrição antiga com outra chave do servidor: refaz.
        const atual = inscricao.options?.applicationServerKey;
        const igual = atual && new Uint8Array(atual).every((b, i) => b === chave[i]);
        if (!igual) {
            await inscricao.unsubscribe();
            inscricao = null;
        }
    }
    if (!inscricao) {
        inscricao = await registro.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: chave });
    }

    const { ok, dados } = await postJson(`${URL_PUSH()}inscrever/`, inscricao.toJSON());
    if (!ok) throw new Error(mensagemDeErro(dados, "Não foi possível ligar as notificações."));
    return dados;
}

// Usado também no "Sair": este aparelho deixa de receber.
async function desligarPushDesteAparelho() {
    const inscricao = await inscricaoDesteAparelho();
    if (!inscricao) return;
    try {
        await fetchPainel(`${URL_PUSH()}cancelar/`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ endpoint: inscricao.endpoint })
        });
    } catch {
        // sem conexão: o servidor remove sozinho quando o envio falhar
    }
    try {
        await inscricao.unsubscribe();
    } catch {
        // nada a fazer
    }
}
window.desligarPushDesteAparelho = desligarPushDesteAparelho;

function abrirNotificacoesConfig() {
    const conteudo = telaConfig("notificacoes", "Receba um aviso no celular ou no computador quando algo acontecer nas reservas.");
    if (!conteudo) return;
    const caixa = elx("div", "cfg-acesso-direita", undefined, conteudo);
    caixa.id = "notifConfig";
    elx("div", "cfg-lista", "Carregando…", caixa);
    carregarNotificacoesConfig();
}

async function carregarNotificacoesConfig() {
    const caixa = document.getElementById("notifConfig");
    if (!caixa) return;
    try {
        const [{ ok, dados }, inscricao] = await Promise.all([pedirConfig(URL_PUSH()), inscricaoDesteAparelho()]);
        if (!ok) throw new Error();
        caixa.replaceChildren();
        montarNotificacoesConfig(caixa, dados, inscricao);
    } catch {
        caixa.replaceChildren();
        listaVaziaCfg(elx("div", "cfg-lista", undefined, caixa), "fa-triangle-exclamation", "Não foi possível carregar.");
    }
}

function situacaoDoAparelho(dados, inscricao) {
    const app = window.lajeApp || {};
    if (!window.isSecureContext) {
        return { texto: "As notificações só funcionam no site publicado (com HTTPS)." };
    }
    if (!pushSuportado()) {
        if (app.ehIphone?.() && !app.jaInstalado?.()) {
            return {
                texto: "No iPhone, as notificações só funcionam com o painel instalado na tela inicial (iOS 16.4 ou mais novo): no Safari, toque em Compartilhar → \"Adicionar à Tela de Início\", abra o painel pelo ícone e volte aqui.",
                instalar: true
            };
        }
        return { texto: "Este navegador não aceita notificações. No computador, use Chrome, Edge ou Firefox; no Android, o Chrome." };
    }
    if (!dados.ativo) {
        return { texto: "As notificações ainda não foram configuradas no servidor (falta gerar as chaves)." };
    }
    if (Notification.permission === "denied") {
        return { texto: "As notificações estão bloqueadas para este site neste aparelho. Libere nas configurações do navegador (ou do iPhone: Ajustes → Notificações) e volte aqui." };
    }
    const final = inscricao?.endpoint?.slice(-12);
    const ligado = Boolean(final) && dados.aparelhos.some((a) => a.endpoint_final === final);
    return { ligado, podeLigar: true };
}

function montarNotificacoesConfig(pai, dados, inscricao) {
    const situacao = situacaoDoAparelho(dados, inscricao);
    const finalDesteAparelho = inscricao?.endpoint?.slice(-12);

    const painel = painelCfg(pai, "Este aparelho", "fa-mobile-screen");
    if (situacao.podeLigar) {
        const linha = elx("div", "cfg-item-linha", undefined, painel);
        seloCfg(situacao.ligado ? "Recebendo notificações" : "Desligado", situacao.ligado ? "info" : "neutro", linha);
        elx("p", "cfg-ajuda", situacao.ligado
            ? "Avisos de nova reserva, cancelamento, pedido de alteração, reserva alterada e pagamento chegam aqui, mesmo com o painel fechado. O texto não mostra dados do cliente."
            : "Ligue para receber os avisos aqui mesmo com o painel fechado. O aparelho vai pedir a sua permissão.", painel);

        const { rodape, salvar } = rodapeCfg(painel, situacao.ligado ? "Enviar notificação de teste" : "Ativar neste aparelho", situacao.ligado ? "fa-paper-plane" : "fa-bell");
        salvar.addEventListener("click", () => comBotaoOcupado(salvar, situacao.ligado ? "Enviando…" : "Ativando…", async () => {
            try {
                if (situacao.ligado) {
                    const { ok, dados: r } = await postJson(`${URL_PUSH()}teste/`);
                    avisar(ok ? r.mensagem : mensagemDeErro(r, "Não foi possível enviar o teste."), ok ? "sucesso" : "erro");
                } else {
                    const r = await ligarPushNesteAparelho(dados.chave_publica);
                    avisar(r.mensagem || "Notificações ligadas neste aparelho.", "sucesso");
                }
            } catch (erro) {
                avisar(erro?.message || "Não foi possível ligar as notificações.", "erro");
            }
            carregarNotificacoesConfig();
        }));
        if (situacao.ligado) {
            const desligar = botaoCfg("Desligar neste aparelho", "cfg-btn-secundario", "fa-bell-slash", rodape);
            desligar.addEventListener("click", () => comBotaoOcupado(desligar, "Desligando…", async () => {
                await desligarPushDesteAparelho();
                avisar("Notificações desligadas neste aparelho.", "sucesso");
                carregarNotificacoesConfig();
            }));
        }
    } else {
        elx("p", "cfg-ajuda", situacao.texto, painel);
        if (situacao.instalar) {
            const link = elx("a", "notif-link", "Ver como instalar o painel", painel);
            link.href = "instalar.html";
        }
    }

    const lista = painelCfg(pai, "Aparelhos que recebem", "fa-bell");
    elx("p", "cfg-ajuda", "Os seus aparelhos com as notificações ligadas. Ao clicar em \"Sair\" no painel, o aparelho deixa de receber.", lista);
    const itens = elx("div", "cfg-lista", undefined, lista);
    if (!dados.aparelhos.length) {
        listaVaziaCfg(itens, "fa-bell-slash", "Nenhum aparelho recebendo notificações.");
        return;
    }
    dados.aparelhos.forEach((a) => {
        const item = elx("div", "cfg-item", undefined, itens);
        const info = elx("div", "cfg-item-info", undefined, item);
        const linha = elx("div", "cfg-item-linha", undefined, info);
        elx("strong", "", a.nome, linha);
        if (finalDesteAparelho && a.endpoint_final === finalDesteAparelho) seloCfg("Este aparelho", "info", linha);
        elx("span", "", `Ligado em ${dataHoraBr(a.criada_em)}`, info);
        if (a.ultimo_envio_em) elx("span", "", `Último aviso: ${dataHoraBr(a.ultimo_envio_em)}`, info);
        const acoes = elx("div", "cfg-item-acoes", undefined, item);
        const remover = botaoCfg("", "cfg-icone-btn", "fa-trash-can", acoes);
        remover.title = "Parar de enviar para este aparelho";
        remover.setAttribute("aria-label", `Parar de enviar notificações para ${a.nome}`);
        remover.addEventListener("click", async () => {
            if (!(await confirmar(`Parar de enviar notificações para ${a.nome}?`, { ok: "Remover", perigo: true }))) return;
            try {
                const { ok, dados: r } = await postJson(`${URL_PUSH()}${a.id}/remover/`);
                avisar(ok ? r.mensagem : mensagemDeErro(r, "Não foi possível remover."), ok ? "sucesso" : "erro");
            } catch {
                avisar("Não foi possível conectar ao servidor.", "erro");
            }
            carregarNotificacoesConfig();
        });
    });
}

async function resumoNotificacoesConfig() {
    try {
        const { ok, dados } = await pedirConfig(URL_PUSH());
        if (!ok) return "Não foi possível carregar";
        if (!dados.ativo) return "Ainda não configurado no servidor";
        return dados.aparelhos.length
            ? `${dados.aparelhos.length} aparelho(s) recebendo`
            : "Nenhum aparelho recebendo";
    } catch {
        return "Não foi possível carregar";
    }
}

// ---------- INÍCIO ----------

if (document.querySelector(".topo .acoes-topo")) {
    montarSino();
    conferirNaoLidas();
    setInterval(conferirNaoLidas, CONFERIR_A_CADA_MS);
    document.addEventListener("visibilitychange", () => {
        if (!document.hidden) conferirNaoLidas();
    });
    abrirReservaDoEndereco();
}
