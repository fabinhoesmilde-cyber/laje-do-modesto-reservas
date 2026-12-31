// ======================================
// FELIZ 2027 (index.html) - campanha temporária
// - troca a mensagem do topo e solta fogos por alguns segundos;
// - antes da meia-noite, mostra a contagem para a virada;
// - depois de FIM não faz nada: a página volta sozinha ao normal.
//
// Horários de Brasília. Para tirar antes, mude FIM ou apague este arquivo,
// o css/ano-novo.css e as duas linhas "ano-novo" do index.html.
// ======================================

(function () {
    var VIRADA = Date.parse("2027-01-01T00:00:00-03:00");
    var FIM = Date.parse("2027-01-04T00:00:00-03:00"); // domingo, 03/01, é o último dia
    var DURACAO_FOGOS = 12 * 1000;

    var topo = document.querySelector(".home-hero");
    if (!topo || Date.now() >= FIM) return;

    var titulo = topo.querySelector("h1");
    var texto = topo.querySelector(".home-hero-conteudo p");
    var selo = topo.querySelector(".home-selo");
    if (!titulo || !texto || !selo) return;

    topo.classList.add("ano-novo");
    selo.textContent = "Boas festas";
    var ano = document.createElement("strong");
    ano.textContent = "2027";
    titulo.textContent = "Feliz ";
    titulo.appendChild(ano);
    texto.textContent = "Que o ano novo venha cheio de festa, música e gente querida..";

    var soltarFogos = prepararFogos();
    iniciarContagem();
    soltarFogos();

    function iniciarContagem() {
        if (Date.now() >= VIRADA) return;
        var linha = document.createElement("p");
        linha.className = "ano-novo-contagem";
        texto.parentNode.insertBefore(linha, texto);

        function dois(n) { return (n < 10 ? "0" : "") + n; }
        function atualizar() {
            var s = Math.ceil((VIRADA - Date.now()) / 1000);
            if (s <= 0) {
                clearInterval(relogio);
                linha.hidden = true;
                soltarFogos();
                return;
            }
            linha.textContent = "Faltam " + Math.floor(s / 3600) + "h " +
                dois(Math.floor(s / 60) % 60) + "min " + dois(s % 60) + "s para a virada";
        }
        var relogio = setInterval(atualizar, 1000);
        atualizar();
    }

    // Fogos num canvas atrás do texto. Param sozinhos, não rodam com a aba
    // escondida e não aparecem para quem pediu "reduzir movimento".
    function prepararFogos() {
        var tela = document.createElement("canvas");
        var ctx = tela.getContext && tela.getContext("2d");
        if (!ctx || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return function () {};
        tela.className = "ano-novo-fogos";
        tela.setAttribute("aria-hidden", "true");
        topo.insertBefore(tela, topo.firstChild);

        var CORES = ["#ffd166", "#fff3d1", "#6ea8fe", "#ff8a5c"];
        var faiscas = [], rodando = false, restante = 0, proximo = 0, anterior = 0;
        var largura, altura;

        function medir() {
            var escala = Math.min(window.devicePixelRatio || 1, 2);
            largura = topo.clientWidth;
            altura = topo.clientHeight;
            tela.width = largura * escala;
            tela.height = altura * escala;
            ctx.setTransform(escala, 0, 0, escala, 0, 0);
            ctx.lineCap = "round";
        }

        function estourar() {
            var estreita = largura < 700;
            // No computador, do lado direito (o texto fica à esquerda).
            var x = largura * (estreita ? 0.15 + Math.random() * 0.75 : 0.5 + Math.random() * 0.45);
            var y = Math.min(altura, window.innerHeight) * (0.12 + Math.random() * (estreita ? 0.25 : 0.4));
            var cor = CORES[Math.floor(Math.random() * CORES.length)];
            var total = estreita ? 60 : 100;
            var forca = (estreita ? 150 : 250) * (0.75 + Math.random() * 0.5);
            for (var i = 0; i < total; i++) {
                var angulo = Math.PI * 2 * i / total;
                var v = forca * (0.35 + Math.random() * 0.65);
                faiscas.push({
                    x: x, y: y, vx: Math.cos(angulo) * v, vy: Math.sin(angulo) * v,
                    vida: 0, dura: 1.3 + Math.random() * 0.9, cor: cor
                });
            }
        }

        function quadro(agora) {
            var dt = Math.min((agora - anterior) / 1000, 0.05);
            anterior = agora;
            restante -= dt * 1000;
            proximo -= dt * 1000;
            if (restante > 0 && proximo <= 0) {
                estourar();
                proximo = 450 + Math.random() * 650;
            }

            ctx.clearRect(0, 0, largura, altura);
            faiscas = faiscas.filter(function (f) {
                f.vida += dt;
                if (f.vida >= f.dura) return false;
                var freio = Math.pow(0.22, dt);
                f.vx *= freio;
                f.vy = f.vy * freio + 70 * dt;
                f.x += f.vx * dt;
                f.y += f.vy * dt;
                ctx.globalAlpha = 1 - f.vida / f.dura;
                ctx.strokeStyle = f.cor;
                ctx.lineWidth = 2.5;
                ctx.beginPath();
                ctx.moveTo(f.x, f.y);
                ctx.lineTo(f.x - f.vx * 0.16, f.y - f.vy * 0.16);
                ctx.stroke();
                return true;
            });
            ctx.globalAlpha = 1;

            if (restante > 0 || faiscas.length) requestAnimationFrame(quadro);
            else rodando = false;
        }

        window.addEventListener("resize", medir);

        return function () {
            restante = DURACAO_FOGOS;
            proximo = 0;
            if (rodando) return;
            rodando = true;
            medir();
            anterior = performance.now();
            requestAnimationFrame(quadro);
        };
    }
})();
