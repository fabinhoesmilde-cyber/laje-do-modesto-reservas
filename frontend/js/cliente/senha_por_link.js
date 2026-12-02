// Usado por confirmar-cadastro.html e redefinir-senha.html:
// o cliente chega pelo link do e-mail (?token=...) e escolhe uma senha.
// A página define, antes deste arquivo, a constante CONFIG_LINK:
//   { caminho: "/cliente/...", sucesso: "texto de fallback" }

const formSenha = document.getElementById("formSenha");
const mensagemSenha = document.getElementById("mensagemSenha");
const botaoSenha = document.getElementById("botaoSenha");
const linksFinais = document.getElementById("linksFinais");

const tokenDoLink = new URLSearchParams(window.location.search).get("token");

// Guardamos (só nesta aba) que a senha deste link já foi salva. Assim, se a
// página for recarregada depois (por exemplo, pelo recarregamento automático
// do editor), ela continua mostrando o sucesso em vez de voltar ao formulário.
const CHAVE_SUCESSO = "senhaSalva:" + tokenDoLink;

function lembrarSucesso() {
    try {
        sessionStorage.setItem(CHAVE_SUCESSO, "1");
    } catch (erro) {
        // sem armazenamento: só não sobrevive ao recarregamento
    }
}

function sucessoJaRegistrado() {
    try {
        return sessionStorage.getItem(CHAVE_SUCESSO) === "1";
    } catch (erro) {
        return false;
    }
}

function mostrarSucesso() {
    formSenha.hidden = true;

    // A mensagem fica na tela até o cliente clicar; sem redirecionar sozinho.
    mostrarMensagem(
        mensagemSenha,
        `${CONFIG_LINK.sucesso} Agora é só entrar com a sua senha.`,
        "ok"
    );
    mensagemSenha.className = "aviso-sucesso";

    const linkEntrar = linksFinais.querySelector("a");
    linkEntrar.href = CONFIG_LINK.destino;
    linkEntrar.textContent = "Ir para a tela de entrada";
    linkEntrar.className = "btn-link btn-destaque";

    linksFinais.hidden = false;
}

if (tokenDoLink && sucessoJaRegistrado()) {
    mostrarSucesso();
} else if (!tokenDoLink) {
    formSenha.hidden = true;
    mostrarMensagem(
        mensagemSenha,
        "Link inválido. Abra novamente o link que enviamos por e-mail.",
        "erro"
    );
}

formSenha.addEventListener("submit", async function (event) {
    event.preventDefault();

    const senha = document.getElementById("senha").value;
    const confirmacao = document.getElementById("confirmacao").value;

    if (senha !== confirmacao) {
        mostrarMensagem(mensagemSenha, "As senhas não são iguais.", "erro");
        return;
    }

    botaoSenha.disabled = true;
    mostrarMensagem(mensagemSenha, "Salvando...", "");

    const resultado = await chamarApi(CONFIG_LINK.caminho, {
        metodo: "POST",
        corpo: { token: tokenDoLink, senha: senha }
    });

    botaoSenha.disabled = false;

    if (!resultado.ok) {
        mostrarMensagem(
            mensagemSenha,
            resultado.dados.erro || "Não foi possível salvar a senha.",
            "erro"
        );
        return;
    }

    lembrarSucesso();
    mostrarSucesso();
});