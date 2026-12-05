// ======================================
// HOME (index.html)
// - menu do celular;
// - topo transparente sobre a foto, sólido depois de rolar;
// - "a partir de" (valor base das configurações da reserva).
// ======================================

(function () {
    var topo = document.getElementById("homeTopo");
    var btn = document.getElementById("topoMenuBtn");
    var nav = document.getElementById("topoNav");

    function fecharMenu() {
        nav.classList.remove("aberto");
        topo.classList.remove("menu-aberto");
        btn.setAttribute("aria-expanded", "false");
        btn.setAttribute("aria-label", "Abrir menu");
        btn.firstElementChild.className = "fa-solid fa-bars";
    }

    if (btn && nav) {
        btn.addEventListener("click", function () {
            var aberto = nav.classList.toggle("aberto");
            topo.classList.toggle("menu-aberto", aberto);
            btn.setAttribute("aria-expanded", aberto ? "true" : "false");
            btn.setAttribute("aria-label", aberto ? "Fechar menu" : "Abrir menu");
            btn.firstElementChild.className = aberto ? "fa-solid fa-xmark" : "fa-solid fa-bars";
        });
        nav.addEventListener("click", function (e) {
            if (e.target.closest("a")) fecharMenu();
        });
        document.addEventListener("keydown", function (e) {
            if (e.key === "Escape" && nav.classList.contains("aberto")) {
                fecharMenu();
                btn.focus();
            }
        });
    }

    function marcarRolagem() {
        topo.classList.toggle("rolado", window.scrollY > 40);
    }
    window.addEventListener("scroll", marcarRolagem, { passive: true });
    marcarRolagem();

    var ano = document.getElementById("homeAno");
    if (ano) ano.textContent = String(new Date().getFullYear());

    // Valor base das configurações (se a API não responder, não aparece).
    if (typeof API_URL === "undefined") return;
    fetch(API_URL + "/configuracao-laje/reserva/")
        .then(function (r) { return r.ok ? r.json() : null; })
        .then(function (c) {
            if (!c) return;
            var valor = Number(c.valor_base);
            if (valor > 0) {
                document.getElementById("homePreco").textContent =
                    valor.toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
                document.getElementById("homePrecoItem").hidden = false;
            }
        })
        .catch(function () { /* sem preço na home */ });
})();
