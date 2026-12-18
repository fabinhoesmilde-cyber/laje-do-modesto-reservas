// ======================================
// ENTRADA NO PAINEL (admin-login.html)
//
// 1. Usuário e senha  -> POST /admin-login/        (resposta: desafio)
// 2. Código do e-mail -> POST /admin-login/codigo/ (com "confiar" marcado,
//    o aparelho entra só com a senha por 30 dias). Com o aplicativo
//    autenticador ativo (etapa "aplicativo"), o código é o do celular ou um
//    código de recuperação, e nada vai por e-mail.
// 3. Esqueci a senha  -> POST /admin-esqueci-senha/
//
// Entrou: o servidor grava a sessão em cookies seguros (js/admin-sessao.js);
// a resposta traz só o nome. Em aparelho confiável (ou com
// LOGIN_ADMIN_COM_CODIGO=False) a etapa 1 já entra. A senha fica só na
// memória desta página, para o "Reenviar código", e é apagada ao entrar.
// ======================================

(() => {
    // Já está logado (sessão ainda vale): vai direto para o painel.
    if (painelComSessao()) {
        fetchPainel(`${API_URL}/admin-sessao/`)
            .then((resposta) => resposta.ok ? resposta.json() : null)
            .then((dados) => {
                if (!dados) return;
                localStorage.setItem("adminUsername", dados.username);
                window.location.replace("admin.html");
            })
            .catch(() => { /* sem conexão: fica na tela de entrar */ });
    }

    const etapas = {
        senha: document.getElementById("etapaSenha"),
        codigo: document.getElementById("etapaCodigo"),
        esqueci: document.getElementById("etapaEsqueci"),
    };

    const campos = {
        usuario: document.getElementById("username"),
        senha: document.getElementById("password"),
        codigo: document.getElementById("codigo"),
        email: document.getElementById("emailEsqueci"),
    };

    let credenciais = null;   // {username, password} enquanto espera o código
    let desafio = "";
    let modoRecuperacao = false;   // aceita letras (código de recuperação)

    function prepararCampoCodigo(recuperacao) {
        modoRecuperacao = recuperacao;
        campos.codigo.value = "";
        campos.codigo.maxLength = recuperacao ? 11 : 7;
        campos.codigo.inputMode = recuperacao ? "text" : "numeric";
        campos.codigo.placeholder = recuperacao ? "ABCDE-FGH23" : "000000";
        campos.codigo.autocomplete = recuperacao ? "off" : "one-time-code";
    }

    function mostrar(nome) {
        Object.entries(etapas).forEach(([chave, form]) => { form.hidden = chave !== nome; });
        const foco = { senha: campos.usuario.value ? campos.senha : campos.usuario, codigo: campos.codigo, esqueci: campos.email }[nome];
        foco?.focus();
    }

    function mensagem(id, texto, tipo = "erro") {
        const el = document.getElementById(id);
        el.textContent = texto || "";
        el.className = texto ? `adm-msg adm-msg-${tipo}` : "adm-msg";
    }

    function ocupado(botao, sim, texto) {
        if (sim) {
            botao.dataset.texto = botao.textContent;
            botao.textContent = texto;
        } else if (botao.dataset.texto) {
            botao.textContent = botao.dataset.texto;
        }
        botao.disabled = sim;
    }

    async function postar(rota, corpo) {
        // credentials: o navegador guarda os cookies da sessão e manda o do
        // aparelho confiável.
        const resposta = await fetch(`${API_URL}/${rota}`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(corpo),
            credentials: "include",
        });
        let dados = {};
        try { dados = await resposta.json(); } catch (erro) { /* sem corpo */ }
        if (resposta.status === 429 && !dados.erro) {
            dados.erro = "Muitas tentativas. Aguarde um pouco e tente de novo.";
        }
        return { ok: resposta.ok, dados };
    }

    function entrar(dados) {
        credenciais = null;
        localStorage.setItem("adminUsername", dados.username);
        window.location.replace("admin.html");
    }

    async function enviarSenha(botao, idMsg) {
        const { ok, dados } = await postar("admin-login/", credenciais);
        if (!ok) {
            mensagem(idMsg, dados.erro || "Não foi possível entrar.");
            return;
        }
        if (dados.username) {
            entrar(dados);
            return;
        }
        desafio = dados.desafio;
        const porAplicativo = dados.etapa === "aplicativo";
        document.getElementById("textoCodigo").textContent = porAplicativo
            ? "Abra o aplicativo autenticador no celular e digite o código de 6 números da Laje do Modesto."
            : `Enviamos um código de 6 números para ${dados.email}. Ele vale por ${dados.validade_minutos} minutos.`;
        document.getElementById("seloCodigo").textContent = porAplicativo ? "📱" : "✉️";
        document.getElementById("reenviarCodigo").hidden = porAplicativo;
        document.getElementById("dicaCodigo").hidden = porAplicativo;
        document.getElementById("dicaAplicativo").hidden = !porAplicativo;
        prepararCampoCodigo(false);
        mensagem("msgCodigo", "");
        mostrar("codigo");
    }

    // ---------- etapa 1 ----------
    etapas.senha.addEventListener("submit", async (evento) => {
        evento.preventDefault();
        const username = campos.usuario.value.trim();
        const password = campos.senha.value;
        if (!username || !password) {
            mensagem("msgSenha", "Informe o usuário e a senha.");
            return;
        }
        const botao = document.getElementById("btnEntrar");
        ocupado(botao, true, "Conferindo...");
        mensagem("msgSenha", "");
        credenciais = { username, password };
        try {
            await enviarSenha(botao, "msgSenha");
        } catch (erro) {
            mensagem("msgSenha", "Sem conexão com o servidor. Tente de novo.");
        } finally {
            ocupado(botao, false);
        }
    });

    // ---------- etapa 2 ----------
    campos.codigo.addEventListener("input", () => {
        if (modoRecuperacao) {
            campos.codigo.value = campos.codigo.value.toUpperCase().replace(/[^A-Z0-9-]/g, "").slice(0, 11);
            return;
        }
        campos.codigo.value = campos.codigo.value.replace(/\D/g, "").slice(0, 6);
        if (campos.codigo.value.length === 6) etapas.codigo.requestSubmit();
    });

    document.getElementById("usarRecuperacao").addEventListener("click", () => {
        prepararCampoCodigo(true);
        mensagem("msgCodigo", "");
        campos.codigo.focus();
    });

    etapas.codigo.addEventListener("submit", async (evento) => {
        evento.preventDefault();
        const codigo = modoRecuperacao
            ? campos.codigo.value.replace(/[^A-Z0-9]/gi, "")
            : campos.codigo.value.replace(/\D/g, "");
        if (!modoRecuperacao && codigo.length !== 6) {
            mensagem("msgCodigo", "Digite os 6 números do código.");
            return;
        }
        if (modoRecuperacao && codigo.length !== 10) {
            mensagem("msgCodigo", "O código de recuperação tem 10 letras e números.");
            return;
        }
        const botao = document.getElementById("btnCodigo");
        if (botao.disabled) return;
        ocupado(botao, true, "Entrando...");
        try {
            const { ok, dados } = await postar("admin-login/codigo/", {
                desafio,
                codigo,
                confiar: document.getElementById("confiarAparelho").checked,
            });
            if (ok) {
                entrar(dados);
                return;
            }
            mensagem("msgCodigo", dados.erro || "Código incorreto.");
            campos.codigo.select();
        } catch (erro) {
            mensagem("msgCodigo", "Sem conexão com o servidor. Tente de novo.");
        } finally {
            ocupado(botao, false);
        }
    });

    document.getElementById("reenviarCodigo").addEventListener("click", async (evento) => {
        if (!credenciais) {
            mostrar("senha");
            return;
        }
        const botao = evento.currentTarget;
        ocupado(botao, true, "Enviando...");
        try {
            await enviarSenha(botao, "msgCodigo");
            mensagem("msgCodigo", "Enviamos um código novo. O anterior não vale mais.", "ok");
        } catch (erro) {
            mensagem("msgCodigo", "Sem conexão com o servidor. Tente de novo.");
        } finally {
            ocupado(botao, false);
        }
    });

    document.getElementById("voltarSenha").addEventListener("click", () => {
        credenciais = null;
        campos.senha.value = "";
        mostrar("senha");
    });

    // ---------- etapa 3 ----------
    document.getElementById("abrirEsqueci").addEventListener("click", () => {
        mensagem("msgEsqueci", "");
        mostrar("esqueci");
    });
    document.getElementById("voltarDoEsqueci").addEventListener("click", () => mostrar("senha"));

    etapas.esqueci.addEventListener("submit", async (evento) => {
        evento.preventDefault();
        const email = campos.email.value.trim();
        if (!email) {
            mensagem("msgEsqueci", "Informe o e-mail.");
            return;
        }
        const botao = document.getElementById("btnEsqueci");
        ocupado(botao, true, "Enviando...");
        try {
            const { ok, dados } = await postar("admin-esqueci-senha/", { email });
            mensagem("msgEsqueci", dados.mensagem || dados.erro || "", ok ? "ok" : "erro");
        } catch (erro) {
            mensagem("msgEsqueci", "Sem conexão com o servidor. Tente de novo.");
        } finally {
            ocupado(botao, false);
        }
    });

    // ---------- mostrar senha ----------
    document.querySelectorAll(".adm-ver-senha").forEach((botao) => {
        botao.addEventListener("click", () => {
            const campo = document.getElementById(botao.dataset.alvo);
            const ver = campo.type === "password";
            campo.type = ver ? "text" : "password";
            botao.textContent = ver ? "Ocultar" : "Mostrar";
            botao.setAttribute("aria-pressed", String(ver));
            botao.setAttribute("aria-label", ver ? "Ocultar senha" : "Mostrar senha");
        });
    });

    mostrar("senha");
})();
