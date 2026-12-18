const formEntrar = document.getElementById("formEntrar");
const mensagemEntrar = document.getElementById("mensagemEntrar");
const botaoEntrar = document.getElementById("botaoEntrar");
const avisoEntrar = document.getElementById("avisoEntrar");

// Avisos vindos de outras páginas (?aviso=...)
const AVISOS = {
    "senha-alterada": "Senha alterada com sucesso! Entre com a sua nova senha.",
    "conta-criada": "Conta criada com sucesso! Entre com o seu e-mail e a senha que você escolheu."
};

function temReservaEmAndamento() {
    try {
        const rascunho = JSON.parse(localStorage.getItem("reservaRascunho"));
        return Boolean(
            rascunho &&
            rascunho.data &&
            Date.now() - Number(rascunho.salvoEm || 0) < 3 * 60 * 60 * 1000
        );
    } catch (erro) {
        return false;
    }
}

const avisoDaUrl = new URLSearchParams(window.location.search).get("aviso");

if (!avisoDaUrl && temReservaEmAndamento()) {
    avisoEntrar.textContent =
        "Sua reserva está guardada. Entre na sua conta para ir ao pagamento. " +
        "Ainda não tem conta? Clique em Criar conta: depois de confirmar o e-mail, é só entrar aqui.";
    avisoEntrar.hidden = false;
}

if (avisoDaUrl && AVISOS[avisoDaUrl]) {
    avisoEntrar.textContent = AVISOS[avisoDaUrl];
    avisoEntrar.hidden = false;
}

formEntrar.addEventListener("submit", async function (event) {
    event.preventDefault();

    botaoEntrar.disabled = true;
    mostrarMensagem(mensagemEntrar, "Entrando...", "");

    const resultado = await chamarApi("/cliente/login/", {
        metodo: "POST",
        corpo: {
            email: document.getElementById("email").value.trim(),
            senha: document.getElementById("senha").value
        }
    });

    botaoEntrar.disabled = false;

    if (!resultado.ok) {
        mostrarMensagem(
            mensagemEntrar,
            resultado.dados.erro || "Não foi possível entrar.",
            "erro"
        );
        return;
    }

    // O login ficou no cookie que o servidor gravou (credentials: "include").

    // Quem montou uma reserva antes de entrar volta para ela e segue
    // direto para o pagamento (ver reserva/rascunho.js). Vale também para
    // quem acabou de criar a conta pelo link do e-mail.
    if (temReservaEmAndamento()) {
        window.location.href = "reservas.html?continuar=1";
        return;
    }

    const voltar = new URLSearchParams(window.location.search).get("voltar");

    window.location.href =
        voltar === "reservas.html" ? "reservas.html" : "minha-conta.html";
});