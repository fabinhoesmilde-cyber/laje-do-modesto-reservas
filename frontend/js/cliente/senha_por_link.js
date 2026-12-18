// Usado por confirmar-cadastro.html e redefinir-senha.html:
// o cliente chega pelo link do e-mail (?token=...) e escolhe uma senha.
// O formulário diz, em data-caminho, data-sucesso e data-destino, para onde
// mandar a senha, o texto de sucesso e a página seguinte.

const formSenha = document.getElementById("formSenha");
const mensagemSenha = document.getElementById("mensagemSenha");
const botaoSenha = document.getElementById("botaoSenha");
const linksFinais = document.getElementById("linksFinais");

const CONFIG_LINK = {
    caminho: formSenha.dataset.caminho,
    sucesso: formSenha.dataset.sucesso,
    destino: formSenha.dataset.destino,
};

// O token sai do endereço logo ao abrir (histórico do navegador, prints,
// registros do servidor) e fica só nesta aba, para a página continuar
// funcionando se for recarregada.
const CHAVE_TOKEN_DO_LINK = "tokenDoLink:" + window.location.pathname;

function lerTokenDoLink() {
    const doEndereco = new URLSearchParams(window.location.search).get("token");

    try {
        if (doEndereco) {
            sessionStorage.setItem(CHAVE_TOKEN_DO_LINK, doEndereco);
        } else {
            return sessionStorage.getItem(CHAVE_TOKEN_DO_LINK);
        }
    } catch (erro) {
        // sem armazenamento: o token só vale enquanto a página está aberta
    }

    return doEndereco;
}

const tokenDoLink = lerTokenDoLink();

if (new URLSearchParams(window.location.search).has("token")) {
    window.history.replaceState(null, "", window.location.pathname);
}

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