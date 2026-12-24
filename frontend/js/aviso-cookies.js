// ======================================
// AVISO DE COOKIES E ARMAZENAMENTO + LINKS DO RODAPÉ
//
// O necessário para o site funcionar está em ARMAZENAMENTO_NECESSARIO e não
// depende de aceite. A contagem de visitantes (js/visita.js) é própria e não
// guarda nada no navegador; está explicada na janela de detalhes.
//
// A única ferramenta opcional é o Google Analytics (js/estatisticas.js), e
// só quando há um código em js/config.js. Sem código, o aviso é informativo.
// Com código, mostra "Recusar", "Escolher" e "Aceitar", nada vem marcado, e
// a escolha fica salva (com data e versão) até a pessoa mudar em
// "Preferências de cookies". Outra ferramenta opcional: cadastre-a em
// CATEGORIAS_OPCIONAIS e só carregue depois de consentimento.permitido(id).
//
// Texto vindo de fora não entra aqui; tudo é montado com textContent.
// ======================================

const consentimento = (() => {

    // Mude a versão quando os detalhes abaixo mudarem: o aviso aparece de
    // novo. (2: passou a explicar a contagem de visitantes. 3: Google
    // Analytics, só quando ligado em config.js.)
    const TEM_ANALYTICS = typeof GOOGLE_ANALYTICS_ID === "string" && GOOGLE_ANALYTICS_ID !== "";
    const VERSAO_AVISO = TEM_ANALYTICS ? 3 : 2;
    const CHAVE = "preferenciasCookies";

    const ARMAZENAMENTO_NECESSARIO = [
        {
            nome: "Login da sua conta",
            onde: "Armazenamento local do navegador",
            para: "Manter você conectado depois de entrar na conta.",
            duracao: "Até você sair da conta ou o login vencer (7 dias)."
        },
        {
            nome: "Rascunho da reserva",
            onde: "Armazenamento local do navegador",
            para: "Guardar suas escolhas (data, horário, adicionais) enquanto você entra ou cria a conta.",
            duracao: "Apagado quando a reserva é retomada depois do login, ou depois de 3 horas."
        },
        {
            nome: "Pagamento em andamento",
            onde: "Armazenamento local do navegador",
            para: "Mostrar a situação do pagamento quando você volta do Mercado Pago.",
            duracao: "Apagado quando o pagamento termina (aprovado, vencido ou cancelado)."
        },
        {
            nome: "Confirmação de senha salva",
            onde: "Armazenamento da aba do navegador",
            para: "Mostrar que a senha foi salva ao criar ou redefinir a senha.",
            duracao: "Some quando a aba é fechada."
        },
        {
            nome: "Este aviso",
            onde: "Armazenamento local do navegador",
            para: "Lembrar que você já viu este aviso (e, se houver, suas escolhas).",
            duracao: "Até você limpar os dados do navegador."
        }
    ];

    const SERVICOS_DE_TERCEIROS = [
        {
            nome: "Cloudflare (cdnjs) e jsDelivr",
            para: "Entregam os ícones e o calendário usados nas páginas. Como em qualquer acesso, recebem o endereço IP e dados técnicos do navegador."
        },
        {
            nome: "Mercado Pago",
            para: "O pagamento é feito no site do Mercado Pago, que segue as políticas dele."
        },
        {
            nome: "WhatsApp",
            para: "Só é aberto se você clicar no botão do WhatsApp."
        }
    ];

    // "destaque": envio de dados para fora do Brasil, que a LGPD manda
    // informar em destaque (art. 33, VIII).
    const CATEGORIAS_OPCIONAIS = TEM_ANALYTICS ? [
        {
            id: "estatisticas",
            nome: "Estatísticas de uso (Google Analytics)",
            descricao: "Mostra quais páginas são vistas, de onde vêm as visitas e em que etapa a reserva é concluída ou abandonada, para melhorarmos o site. Usa os cookies _ga e _ga_..., que duram até 13 meses. Não enviamos seu nome, CPF, telefone, e-mail nem o código da reserva, e não usamos para publicidade.",
            destaque: "Os dados são enviados ao Google e podem ser tratados fora do Brasil, inclusive nos Estados Unidos."
        }
    ] : [];

    const ouvintes = [];

    function lerPreferencias() {
        try {
            const salvo = JSON.parse(localStorage.getItem(CHAVE) || "null");
            return salvo && salvo.versao === VERSAO_AVISO ? salvo : null;
        } catch (erro) {
            return null;
        }
    }

    function salvarPreferencias(escolhas) {
        const registro = { versao: VERSAO_AVISO, escolhas, data: new Date().toISOString() };
        try {
            localStorage.setItem(CHAVE, JSON.stringify(registro));
        } catch (erro) {
            // sem armazenamento: o aviso volta na próxima visita
        }
        ouvintes.forEach((fn) => fn(escolhas));
    }

    function permitido(id) {
        const salvo = lerPreferencias();
        return Boolean(salvo && salvo.escolhas && salvo.escolhas[id] === true);
    }

    function aoMudar(fn) {
        ouvintes.push(fn);
    }

    function el(tag, classe, texto, pai) {
        const no = document.createElement(tag);
        if (classe) no.className = classe;
        if (texto !== undefined && texto !== null) no.textContent = texto;
        if (pai) pai.appendChild(no);
        return no;
    }

    function botao(texto, classe, pai) {
        const b = el("button", classe, texto, pai);
        b.type = "button";
        return b;
    }

    // ---------- aviso (primeira visita) ----------

    let aviso = null;

    function fecharAviso() {
        if (aviso) aviso.remove();
        aviso = null;
        document.body.classList.remove("aviso-cookies-aberto");
    }

    // Botões flutuantes (WhatsApp) sobem para não cobrir o aviso.
    function reservarEspaco() {
        if (!aviso) return;
        document.body.style.setProperty("--altura-aviso-cookies", `${aviso.offsetHeight}px`);
    }

    function mostrarAviso() {
        if (aviso) return;
        aviso = el("section", "aviso-cookies");
        aviso.setAttribute("role", "region");
        aviso.setAttribute("aria-label", "Aviso sobre cookies e armazenamento");

        const texto = el("div", "aviso-cookies-texto", undefined, aviso);
        const temOpcionais = CATEGORIAS_OPCIONAIS.length > 0;

        el("strong", "", temOpcionais ? "Cookies e privacidade" : "Sobre cookies", texto);
        el("p", "", temOpcionais
            ? "Guardamos no seu navegador o necessário para o site funcionar. Com a sua permissão, usamos também o Google Analytics para saber como o site é usado e melhorá-lo. Você pode mudar de ideia quando quiser, em \"Preferências de cookies\"."
            : "Este site não usa cookies de publicidade nem de estatística. Guardamos no seu navegador só o necessário para funcionar, como o login e o rascunho da reserva.",
        texto);
        CATEGORIAS_OPCIONAIS.forEach((cat) => {
            if (cat.destaque) el("p", "aviso-cookies-destaque", cat.destaque, texto);
        });

        const acoes = el("div", "aviso-cookies-acoes", undefined, aviso);

        if (temOpcionais) {
            botao("Recusar", "aviso-cookies-btn", acoes).addEventListener("click", () => {
                salvarPreferencias(Object.fromEntries(CATEGORIAS_OPCIONAIS.map((c) => [c.id, false])));
                fecharAviso();
            });
            botao("Escolher", "aviso-cookies-btn", acoes).addEventListener("click", () => abrirPreferencias());
            botao("Aceitar", "aviso-cookies-btn", acoes).addEventListener("click", () => {
                salvarPreferencias(Object.fromEntries(CATEGORIAS_OPCIONAIS.map((c) => [c.id, true])));
                fecharAviso();
            });
        } else {
            botao("Ver detalhes", "aviso-cookies-btn aviso-cookies-secundario", acoes)
                .addEventListener("click", () => abrirPreferencias());
            botao("Entendi", "aviso-cookies-btn", acoes).addEventListener("click", () => {
                salvarPreferencias({});
                fecharAviso();
            });
        }

        document.body.appendChild(aviso);
        document.body.classList.add("aviso-cookies-aberto");
        reservarEspaco();
        window.addEventListener("resize", reservarEspaco);
    }

    // ---------- janela de preferências ----------

    let janela = null;
    let focoAnterior = null;

    function fecharPreferencias() {
        if (!janela) return;
        janela.remove();
        janela = null;
        document.removeEventListener("keydown", teclaEsc);
        focoAnterior?.focus?.();
    }

    function teclaEsc(evento) {
        if (evento.key === "Escape") fecharPreferencias();
    }

    function abrirPreferencias() {
        fecharPreferencias();
        focoAnterior = document.activeElement;

        janela = el("div", "cookies-fundo");
        const caixa = el("div", "cookies-janela", undefined, janela);
        caixa.setAttribute("role", "dialog");
        caixa.setAttribute("aria-modal", "true");
        caixa.setAttribute("aria-labelledby", "cookiesTitulo");

        const topo = el("div", "cookies-topo", undefined, caixa);
        el("h2", "", "Preferências de cookies", topo).id = "cookiesTitulo";
        const fechar = botao("×", "cookies-fechar", topo);
        fechar.setAttribute("aria-label", "Fechar");
        fechar.addEventListener("click", fecharPreferencias);

        const corpo = el("div", "cookies-corpo", undefined, caixa);

        // Necessários
        const necessarios = el("section", "cookies-grupo", undefined, corpo);
        const cab = el("div", "cookies-grupo-topo", undefined, necessarios);
        el("h3", "", "Necessários para o site funcionar", cab);
        el("span", "cookies-selo", "Sempre ativos", cab);
        el("p", "cookies-dica", "Sem eles não é possível entrar na conta, reservar ou acompanhar o pagamento. Ficam só no seu navegador; você pode apagá-los nas configurações dele (e terá de entrar de novo).", necessarios);
        const lista = el("ul", "cookies-lista", undefined, necessarios);
        ARMAZENAMENTO_NECESSARIO.forEach((item) => {
            const li = el("li", "", undefined, lista);
            el("strong", "", item.nome, li);
            el("span", "", item.para, li);
            el("small", "", `${item.onde} · ${item.duracao}`, li);
        });

        // Contagem própria de visitantes (nada fica no navegador)
        const contagem = el("section", "cookies-grupo", undefined, corpo);
        el("h3", "", "Contagem de visitantes", contagem);
        el("p", "cookies-dica", "Para saber quantas pessoas visitam o site, o nosso servidor soma um número por dia. Isso não usa cookie, não guarda nada no seu navegador, não passa por outra empresa e não registra quem você é nem as páginas que abriu. O endereço IP não é guardado: vira um código embaralhado, usado só para não contar a mesma pessoa duas vezes no dia, e apagado no dia seguinte. Se o seu navegador estiver com \"não me rastreie\" (Do Not Track ou Global Privacy Control) ligado, a visita não é contada.", contagem);

        // Opcionais
        const opcionais = el("section", "cookies-grupo", undefined, corpo);
        el("h3", "", "Opcionais (estatística, publicidade, redes sociais)", opcionais);
        const caixas = [];
        if (!CATEGORIAS_OPCIONAIS.length) {
            el("p", "cookies-dica", "Nenhum em uso. Se um dia passarmos a usar, você poderá escolher aqui, e nada será ativado sem a sua permissão.", opcionais);
        } else {
            const salvo = lerPreferencias();
            CATEGORIAS_OPCIONAIS.forEach((cat) => {
                const rotulo = el("label", "cookies-opcao", undefined, opcionais);
                const caixa = el("input", "", undefined, rotulo);
                caixa.type = "checkbox";
                caixa.dataset.id = cat.id;
                caixa.checked = Boolean(salvo && salvo.escolhas && salvo.escolhas[cat.id]);
                const textos = el("span", "", undefined, rotulo);
                el("strong", "", cat.nome, textos);
                el("small", "", cat.descricao, textos);
                if (cat.destaque) el("small", "aviso-cookies-destaque", cat.destaque, textos);
                caixas.push(caixa);
            });
        }

        // Terceiros
        const terceiros = el("section", "cookies-grupo", undefined, corpo);
        el("h3", "", "Serviços de terceiros", terceiros);
        const listaTerceiros = el("ul", "cookies-lista", undefined, terceiros);
        SERVICOS_DE_TERCEIROS.forEach((item) => {
            const li = el("li", "", undefined, listaTerceiros);
            el("strong", "", item.nome, li);
            el("span", "", item.para, li);
        });

        const mais = el("p", "cookies-dica", undefined, corpo);
        mais.appendChild(document.createTextNode("Mais detalhes na "));
        const link = el("a", "", "Política de Cookies", mais);
        link.href = "documentos.html#cookies";
        mais.appendChild(document.createTextNode(" e na "));
        const link2 = el("a", "", "Política de Privacidade", mais);
        link2.href = "documentos.html#privacidade";
        mais.appendChild(document.createTextNode("."));

        const rodape = el("div", "cookies-rodape", undefined, caixa);
        if (caixas.length) {
            botao("Recusar todos", "aviso-cookies-btn", rodape).addEventListener("click", () => {
                salvarPreferencias(Object.fromEntries(caixas.map((c) => [c.dataset.id, false])));
                fecharPreferencias();
                fecharAviso();
            });
            botao("Salvar escolhas", "aviso-cookies-btn", rodape).addEventListener("click", () => {
                salvarPreferencias(Object.fromEntries(caixas.map((c) => [c.dataset.id, c.checked])));
                fecharPreferencias();
                fecharAviso();
            });
        } else {
            botao("Entendi", "aviso-cookies-btn", rodape).addEventListener("click", () => {
                salvarPreferencias({});
                fecharPreferencias();
                fecharAviso();
            });
        }

        janela.addEventListener("click", (e) => { if (e.target === janela) fecharPreferencias(); });
        document.addEventListener("keydown", teclaEsc);
        document.body.appendChild(janela);
        fechar.focus();
    }

    // ---------- links do rodapé ----------

    const LINKS = [
        ["Política de Privacidade", "documentos.html#privacidade"],
        ["Termos de Locação", "documentos.html#locacao"],
        ["Regulamento de Reservas", "documentos.html#regulamento"],
        ["Política de Cookies", "documentos.html#cookies"]
    ];

    function montarRodape() {
        if (document.querySelector(".rodape-legal")) return;

        // Usa o rodapé da página, se houver (o do assistente de reserva não conta).
        let rodape = [...document.querySelectorAll("body > footer")]
            .find((f) => !f.classList.contains("wizard-footer"));
        if (!rodape) {
            rodape = el("footer", "rodape-legal-pagina", undefined, document.body);
        }

        const nav = el("nav", "rodape-legal", undefined, rodape);
        nav.setAttribute("aria-label", "Documentos e privacidade");
        LINKS.forEach(([texto, href]) => {
            const a = el("a", "", texto, nav);
            a.href = href;
        });
        const prefs = botao("Preferências de cookies", "rodape-legal-botao", nav);
        prefs.addEventListener("click", () => abrirPreferencias());
    }

    function iniciar() {
        montarRodape();
        if (!lerPreferencias()) mostrarAviso();
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", iniciar);
    } else {
        iniciar();
    }

    return { permitido, aoMudar, abrirPreferencias };

})();
