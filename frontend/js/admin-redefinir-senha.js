// ======================================
// NOVA SENHA DO PAINEL (admin-redefinir-senha.html?token=...)
// O link vem por e-mail ("Esqueci a senha" da tela de entrada).
// ======================================

(() => {
    const parametros = new URLSearchParams(window.location.search);
    const token = parametros.get("token") || "";

    // Tira o token do endereço (histórico do navegador, prints).
    if (token) {
        window.history.replaceState(null, "", window.location.pathname);
    }

    const form = document.getElementById("formNovaSenha");
    const senha = document.getElementById("novaSenha");
    const repetir = document.getElementById("repetirSenha");
    const msg = document.getElementById("msgNovaSenha");
    const botao = document.getElementById("btnNovaSenha");

    function mensagem(texto) {
        msg.textContent = texto || "";
        msg.className = texto ? "adm-msg adm-msg-erro" : "adm-msg";
    }

    if (!token) {
        mensagem("Link inválido. Peça um novo em \"Esqueci a senha\", na tela de entrada do painel.");
        botao.disabled = true;
    }

    form.addEventListener("submit", async (evento) => {
        evento.preventDefault();
        if (!token) return;
        if (senha.value.length < 8) {
            mensagem("A senha precisa ter pelo menos 8 caracteres.");
            return;
        }
        if (senha.value !== repetir.value) {
            mensagem("As duas senhas não são iguais.");
            return;
        }

        botao.disabled = true;
        botao.textContent = "Salvando...";
        mensagem("");
        try {
            const resposta = await fetch(`${API_URL}/admin-redefinir-senha/`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ token, senha: senha.value }),
            });
            let dados = {};
            try { dados = await resposta.json(); } catch (erro) { /* sem corpo */ }

            if (!resposta.ok) {
                mensagem(dados.erro || "Não foi possível salvar a senha.");
                return;
            }
            localStorage.removeItem("adminToken");
            localStorage.removeItem("adminUsername");
            form.hidden = true;
            document.getElementById("senhaSalva").hidden = false;
        } catch (erro) {
            mensagem("Sem conexão com o servidor. Tente de novo.");
        } finally {
            // Volta a liberar o botão para tentar outra senha (o link continua valendo).
            botao.disabled = false;
            botao.textContent = "Salvar nova senha";
        }
    });

    document.querySelectorAll(".adm-ver-senha").forEach((b) => {
        b.addEventListener("click", () => {
            const campo = document.getElementById(b.dataset.alvo);
            const ver = campo.type === "password";
            campo.type = ver ? "text" : "password";
            repetir.type = campo.type;
            b.textContent = ver ? "Ocultar" : "Mostrar";
            b.setAttribute("aria-pressed", String(ver));
            b.setAttribute("aria-label", ver ? "Ocultar senha" : "Mostrar senha");
        });
    });
})();
