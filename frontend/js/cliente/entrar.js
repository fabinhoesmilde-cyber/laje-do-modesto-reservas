const formEntrar = document.getElementById("formEntrar");
const mensagemEntrar = document.getElementById("mensagemEntrar");
const botaoEntrar = document.getElementById("botaoEntrar");
const avisoEntrar = document.getElementById("avisoEntrar");

// Avisos vindos de outras páginas (?aviso=...)
const AVISOS = {
    "senha-alterada": "Senha alterada com sucesso! Entre com a sua nova senha.",
    "conta-criada": "Conta criada com sucesso! Entre com o seu e-mail e a senha que você escolheu."
};

const avisoDaUrl = new URLSearchParams(window.location.search).get("aviso");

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

    guardarToken(resultado.dados.token);

    // Quem veio da tela de reserva volta para ela depois do login.
    const voltar = new URLSearchParams(window.location.search).get("voltar");

    window.location.href =
        voltar === "reservas.html" ? "reservas.html" : "minha-conta.html";
});