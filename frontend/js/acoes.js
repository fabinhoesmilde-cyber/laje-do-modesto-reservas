// Botões e links do painel: data-acao="nomeDaFuncao" chama a função ao
// clicar (no lugar de onclick="..." no HTML, que a política de segurança
// de conteúdo do site bloqueia). Links não navegam.
document.addEventListener("click", function (evento) {
    const alvo = evento.target.closest("[data-acao]");

    if (!alvo) return;

    const funcao = window[alvo.dataset.acao];

    if (typeof funcao !== "function") return;

    if (alvo.tagName === "A") evento.preventDefault();

    funcao(evento);
});
