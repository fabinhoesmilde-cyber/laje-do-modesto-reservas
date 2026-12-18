// ======================================
// TOUR 360° (index.html)
// Mostra a foto panorâmica (equiretangular, proporção 2:1) com WebGL,
// sem biblioteca de fora: roda com a CSP do site (só scripts daqui).
// - arrastar (mouse ou dedo) gira a vista; no celular o arrasto vertical
//   continua rolando a página, a não ser em tela cheia;
// - roda do mouse e pinça dão zoom só em tela cheia (fora dela, os botões);
// - gira sozinho até a pessoa mexer (não gira com "reduzir movimento");
// - giroscópio no celular (o iPhone pede permissão no primeiro toque);
// - a foto só é baixada quando a seção chega perto da tela, e o desenho
//   para quando ela sai da tela.
// Uma foto por andar (e a vista aérea): os botões de #tourAndares trocam a
// foto, mantendo para onde a pessoa estava olhando. Cada botão tem duas
// versões da mesma foto 2:1: data-foto (4096x2048, ~1,3 MB, celular) e
// data-foto-grande (8192x4096, ~4 MB, computador com placa de vídeo que
// aguenta). Fotos do drone: o DJI salva a esfera pronta (12000x6000) em
// DCIM/DJI_001; reduzir e salvar SEM o EXIF (tem o GPS do local). Ao trocar
// uma foto já publicada, aumente a VERSAO do sw.js (as imagens ficam
// guardadas no aparelho).
// ======================================

(function () {
    var raiz = document.getElementById("tour360");
    if (!raiz) return;

    var canvas = raiz.querySelector(".tour-canvas");
    var carregando = raiz.querySelector(".tour-carregando");
    var barra = raiz.querySelector(".tour-barra span");
    var dica = raiz.querySelector(".tour-dica");
    var bussola = raiz.querySelector(".tour-bussola i");
    var btnGirar = raiz.querySelector("[data-tour='girar']");
    var btnGiro = raiz.querySelector("[data-tour='giroscopio']");
    var btnTela = raiz.querySelector("[data-tour='tela']");
    var btnMais = raiz.querySelector("[data-tour='mais']");
    var btnMenos = raiz.querySelector("[data-tour='menos']");
    var palco = raiz.querySelector(".tour-palco");
    var botoesAndar = Array.prototype.slice.call(document.querySelectorAll("#tourAndares [data-foto]"));
    var andarAtual = botoesAndar.filter(function (b) { return b.getAttribute("aria-pressed") === "true"; })[0] || botoesAndar[0];
    var pedidoAtual = null, textura = null, geracao = 0;

    var reduzMovimento = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    var GRAU = Math.PI / 180;
    var FOV_MIN = 35 * GRAU, FOV_MAX = 100 * GRAU, FOV_INICIAL = 80 * GRAU;
    var PITCH_MAX = 85 * GRAU;

    var vista = { yaw: 0, pitch: 0, fov: FOV_MAX };
    var alvoFov = FOV_INICIAL;
    var inercia = { yaw: 0, pitch: 0 };
    var girando = !reduzMovimento;
    var visivel = false, pronto = false, pedindoQuadro = false;
    var gl, programa, uni = {}, comMipmap = false;

    function limitar(v, a, b) { return Math.min(b, Math.max(a, v)); }

    function falhar(msg) {
        pronto = false;
        raiz.classList.remove("pronto");
        raiz.classList.add("tour-erro");
        carregando.hidden = false;
        carregando.querySelector("p").textContent = msg;
    }

    // ---------- WebGL ----------

    var VERT = "attribute vec2 p; void main(){ gl_Position = vec4(p, 0.0, 1.0); }";
    // Com mipmaps (versões reduzidas da foto) a placa de vídeo não precisa ler
    // a foto inteira quando ela aparece pequena: fica leve e sem chuvisco. Na
    // emenda da foto (atrás da vista inicial) o "u" pula de 1 para 0 e o
    // mipmap borraria uma linha ali; por isso escolhe, em cada ponto, a conta
    // de "u" que não pula (precisa da extensão de derivadas, que quase todo
    // aparelho tem; sem ela, fica sem mipmap).
    var FRAG_COM_MIPMAP = [
        "#extension GL_OES_standard_derivatives : enable",
        "#define COM_MIPMAP 1"
    ].join("\n");
    var FRAG = [
        "precision highp float;",
        "uniform sampler2D foto;",
        "uniform vec2 tamanho;",
        "uniform float yaw, pitch, tanMeio;",
        "const float PI = 3.14159265359;",
        "void main(){",
        "  vec2 q = (gl_FragCoord.xy * 2.0 - tamanho) / tamanho.y;",
        "  vec3 d = normalize(vec3(q * tanMeio, -1.0));",
        "  float cp = cos(pitch), sp = sin(pitch);",
        "  d = vec3(d.x, d.y * cp + d.z * sp, -d.y * sp + d.z * cp);",
        "  float cy = cos(yaw), sy = sin(yaw);",
        "  d = vec3(d.x * cy - d.z * sy, d.y, d.x * sy + d.z * cy);",
        "  float u = atan(d.x, -d.z) / (2.0 * PI) + 0.5;",
        "#ifdef COM_MIPMAP",
        // Só na emenda o u pula (de 1 para 0) e o fwidth passa de 0,5; ali
        // todos os pontos do grupo de 2x2 trocam juntos. Não comparar os dois
        // fwidth: fora da emenda eles empatam, e no celular o arredondamento
        // fazia pontos vizinhos escolherem contas diferentes (chuvisco).
        "  if (fwidth(u) > 0.5) u = fract(u + 0.5) - 0.5;",
        "#endif",
        "  float v = 0.5 - asin(clamp(d.y, -1.0, 1.0)) / PI;",
        "  gl_FragColor = texture2D(foto, vec2(u, v));",
        "}"
    ].join("\n");

    function compilar(tipo, codigo) {
        var s = gl.createShader(tipo);
        gl.shaderSource(s, codigo);
        gl.compileShader(s);
        if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
        return s;
    }

    function iniciarGL() {
        gl = canvas.getContext("webgl", { antialias: false, alpha: false, preserveDrawingBuffer: false });
        if (!gl) return false;
        programa = gl.createProgram();
        gl.attachShader(programa, compilar(gl.VERTEX_SHADER, VERT));
        comMipmap = !!gl.getExtension("OES_standard_derivatives");
        gl.attachShader(programa, compilar(gl.FRAGMENT_SHADER, comMipmap ? FRAG_COM_MIPMAP + "\n" + FRAG : FRAG));
        gl.linkProgram(programa);
        gl.useProgram(programa);
        var buf = gl.createBuffer();
        gl.bindBuffer(gl.ARRAY_BUFFER, buf);
        gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
        var loc = gl.getAttribLocation(programa, "p");
        gl.enableVertexAttribArray(loc);
        gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
        ["tamanho", "yaw", "pitch", "tanMeio", "foto"].forEach(function (n) {
            uni[n] = gl.getUniformLocation(programa, n);
        });
        return true;
    }

    // Redimensiona para potência de 2 que caiba na placa de vídeo do aparelho
    // (celulares costumam aceitar no máximo 4096): assim a emenda das bordas
    // da foto fica invisível (REPEAT) e funciona em qualquer WebGL.
    function enviarFoto(img) {
        var max = Math.min(gl.getParameter(gl.MAX_TEXTURE_SIZE), 8192);
        var largura = 1024;
        while (largura * 2 <= max && largura * 2 <= img.naturalWidth * 1.2) largura *= 2;
        var c = document.createElement("canvas");
        c.width = largura;
        c.height = largura / 2;
        var ctx = c.getContext("2d");
        ctx.imageSmoothingQuality = "high";
        ctx.drawImage(img, 0, 0, c.width, c.height);

        criarTextura(gl.REPEAT);
        gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB, gl.RGB, gl.UNSIGNED_BYTE, c);
        if (comMipmap) {
            gl.generateMipmap(gl.TEXTURE_2D);
            gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
        }
    }

    function criarTextura(repetirNaHorizontal) {
        if (textura) gl.deleteTexture(textura); // só uma foto na placa de vídeo
        textura = gl.createTexture();
        gl.bindTexture(gl.TEXTURE_2D, textura);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, repetirNaHorizontal);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
        gl.uniform1i(uni.foto, 0);
    }

    function ajustarTamanho() {
        var dpr = Math.min(window.devicePixelRatio || 1, 2);
        var w = Math.round(canvas.clientWidth * dpr), h = Math.round(canvas.clientHeight * dpr);
        if (canvas.width !== w || canvas.height !== h) {
            canvas.width = w;
            canvas.height = h;
            gl.viewport(0, 0, w, h);
        }
    }

    function desenhar() {
        ajustarTamanho();
        gl.uniform2f(uni.tamanho, canvas.width, canvas.height);
        gl.uniform1f(uni.yaw, vista.yaw);
        gl.uniform1f(uni.pitch, vista.pitch);
        gl.uniform1f(uni.tanMeio, Math.tan(vista.fov / 2));
        gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
        bussola.style.transform = "rotate(" + (-vista.yaw / GRAU) + "deg)";
        posicionarPontos();
    }

    // ---------- setas e pontos de informação dentro das fotos ----------
    // Posição em graus, como na foto 2:1: giro de -180 (borda esquerda) a 180
    // (borda direita), 0 no meio; inclinação negativa = para cima, positiva =
    // para baixo, 0 no horizonte. Para achar um ponto: x da foto / largura *
    // 360 - 180 e y / altura * 180 - 90.
    // - "ir": seta para outro andar (para = data-andar do botão; chegada =
    //   para onde olhar ao chegar);
    // - "info": ícone "i" que abre um cartão com título e texto.
    var PONTOS = {
        andar1: [
            { tipo: "ir", para: "andar2", giro: 78, inclina: -4, chegada: [0, 0] },
            { tipo: "info", giro: -8, inclina: -6, titulo: "Área coberta",
              texto: "Espaço coberto embaixo do 2º andar, protegido do sol e da chuva." },
            { tipo: "info", giro: -40, inclina: 32, titulo: "Área aberta",
              texto: "Piso amplo ao ar livre, com espaço para mesas, decoração e pista de dança." },
            { tipo: "info", giro: 150, inclina: 2, titulo: "Vista para o mar",
              texto: "Do 1º andar já dá para ver o mar e a cidade." }
        ],
        andar2: [
            { tipo: "ir", para: "andar3", giro: 165, inclina: -8, chegada: [-60, 0] },
            { tipo: "ir", para: "andar1", giro: -176, inclina: 18, chegada: [0, 0] },
            { tipo: "info", giro: 22, inclina: 2, titulo: "Churrasqueira",
              texto: "Churrasqueira de alvenaria na área coberta." },
            { tipo: "info", giro: -8, inclina: -8, titulo: "TV e som",
              texto: "TV e caixa de som para transmitir jogos e tocar música." },
            { tipo: "info", giro: 80, inclina: 20, titulo: "Freezer",
              texto: "Freezer para manter as bebidas geladas." },
            { tipo: "info", giro: -75, inclina: 0, titulo: "Vista da cidade",
              texto: "A área coberta se abre para a cidade e o mar." }
        ],
        andar3: [
            { tipo: "ir", para: "andar2", giro: 44, inclina: 8, chegada: [0, 0] },
            { tipo: "info", giro: -47, inclina: -18, titulo: "Varal de luzes",
              texto: "Lâmpadas penduradas que deixam o terraço bonito à noite." },
            { tipo: "info", giro: -80, inclina: 4, titulo: "Vista para o mar",
              texto: "O ponto mais alto da laje, com guarda-corpo de vidro e vista aberta para o mar." }
        ],
        aerea: [
            { tipo: "ir", para: "andar1", giro: 0, inclina: 28, chegada: [0, 0] },
            { tipo: "ir", para: "andar2", giro: -12, inclina: 8, chegada: [0, 0] },
            { tipo: "ir", para: "andar3", giro: 12, inclina: -4, chegada: [-60, 0] }
        ]
    };

    var camadaPontos = raiz.querySelector(".tour-pontos");
    var marcadores = [];
    var animacao = null;

    function botaoDoAndar(id) {
        return botoesAndar.filter(function (b) { return b.getAttribute("data-andar") === id; })[0];
    }

    function fecharCartoes(exceto) {
        marcadores.forEach(function (m) {
            if (m.cartao && m !== exceto) {
                m.cartao.hidden = true;
                m.botao.setAttribute("aria-expanded", "false");
                m.el.classList.remove("aberto");
            }
        });
    }

    function montarPontos() {
        camadaPontos.textContent = "";
        marcadores = [];
        var lista = (andarAtual && PONTOS[andarAtual.getAttribute("data-andar")]) || [];
        lista.forEach(function (p) {
            var el = document.createElement("div");
            el.className = "tour-marcador tour-marcador-" + p.tipo;
            var botao = document.createElement("button");
            botao.type = "button";
            var icone = document.createElement("i");
            icone.setAttribute("aria-hidden", "true");
            botao.appendChild(icone);
            el.appendChild(botao);
            var m = { p: p, el: el, botao: botao, fora: null, cartao: null };

            if (p.tipo === "ir") {
                var destino = botaoDoAndar(p.para);
                if (!destino) return;
                var nome = destino.textContent.trim();
                var ordem = botoesAndar.indexOf(destino) - botoesAndar.indexOf(andarAtual);
                var aerea = andarAtual.getAttribute("data-andar") === "aerea";
                icone.className = "fa-solid " + (aerea ? "fa-location-dot" : ordem > 0 ? "fa-angles-up" : "fa-angles-down");
                botao.setAttribute("aria-label", aerea ? "Ir para o " + nome : (ordem > 0 ? "Subir para o " : "Descer para o ") + nome);
                var rotulo = document.createElement("span");
                rotulo.textContent = nome;
                botao.appendChild(rotulo);
                botao.addEventListener("click", function () { irPara(p, destino); });
            } else {
                icone.className = "fa-solid fa-info";
                botao.setAttribute("aria-label", p.titulo);
                botao.setAttribute("aria-expanded", "false");
                var cartao = document.createElement("div");
                cartao.className = "tour-cartao";
                cartao.hidden = true;
                var titulo = document.createElement("strong");
                titulo.textContent = p.titulo;
                var texto = document.createElement("p");
                texto.textContent = p.texto;
                cartao.appendChild(titulo);
                cartao.appendChild(texto);
                el.appendChild(cartao);
                m.cartao = cartao;
                botao.addEventListener("click", function () {
                    var abrir = cartao.hidden;
                    fecharCartoes(m);
                    cartao.hidden = !abrir;
                    botao.setAttribute("aria-expanded", abrir ? "true" : "false");
                    el.classList.toggle("aberto", abrir);
                    posicionarPontos();
                    pararGiro();
                    esconderDica();
                });
            }
            camadaPontos.appendChild(el);
            marcadores.push(m);
        });
        posicionarPontos();
    }

    // A mesma conta do shader, ao contrário: da direção do ponto no mundo
    // para a posição na tela.
    function posicionarPontos() {
        if (!marcadores.length) return;
        var w = canvas.clientWidth, h = canvas.clientHeight;
        var tanMeio = Math.tan(vista.fov / 2);
        var cy = Math.cos(vista.yaw), sy = Math.sin(vista.yaw);
        var cp = Math.cos(vista.pitch), sp = Math.sin(vista.pitch);
        marcadores.forEach(function (m) {
            var lon = m.p.giro * GRAU, lat = -m.p.inclina * GRAU;
            var x = Math.cos(lat) * Math.sin(lon), y = Math.sin(lat), z = -Math.cos(lat) * Math.cos(lon);
            var x1 = x * cy + z * sy, z1 = -x * sy + z * cy;            // desfaz o giro
            var y2 = y * cp - z1 * sp, z2 = y * sp + z1 * cp;           // desfaz a inclinação
            var fora = z2 > -0.05;
            var px = 0, py = 0;
            if (!fora) {
                px = (x1 / -z2 / tanMeio * h + w) / 2;
                py = (h - y2 / -z2 / tanMeio * h) / 2;
                fora = px < -40 || px > w + 40 || py < -40 || py > h + 40;
            }
            if (!fora) m.el.style.transform = "translate3d(" + px.toFixed(1) + "px," + py.toFixed(1) + "px,0)";
            if (fora !== m.fora) {
                m.fora = fora;
                m.el.classList.toggle("fora", fora);
                m.botao.tabIndex = fora ? -1 : 0;
                if (fora && m.cartao && !m.cartao.hidden) fecharCartoes();
            }
            if (m.cartao && !fora && !m.cartao.hidden) {
                m.el.classList.toggle("cartao-abaixo", py < 170);
                // perto da borda, o cartão anda para dentro da imagem
                var cw = m.cartao.offsetWidth, esquerda = px - cw / 2;
                m.cartao.style.marginLeft = (limitar(esquerda, 8, w - cw - 8) - esquerda).toFixed(1) + "px";
            }
        });
    }

    // Seta: vira na direção dela com um zoom (como dar um passo), e troca de
    // andar; a foto nova chega com o fade do canvas.
    function irPara(p, destino) {
        pararGiro();
        esconderDica();
        fecharCartoes();
        if (reduzMovimento) return escolherAndar(destino, p.chegada);
        var dy = p.giro * GRAU - vista.yaw;
        dy = Math.atan2(Math.sin(dy), Math.cos(dy)); // o caminho mais curto
        animacao = {
            inicio: performance.now(), dur: 650,
            yaw0: vista.yaw, yaw1: vista.yaw + dy,
            pitch0: vista.pitch, pitch1: limitar(p.inclina * GRAU, -PITCH_MAX, PITCH_MAX),
            fim: function () { escolherAndar(destino, p.chegada); }
        };
        alvoFov = FOV_MIN;
        pedirQuadro();
    }

    function animar(agora) {
        var t = Math.min(1, (agora - animacao.inicio) / animacao.dur);
        var e = t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2;
        vista.yaw = animacao.yaw0 + (animacao.yaw1 - animacao.yaw0) * e;
        vista.pitch = animacao.pitch0 + (animacao.pitch1 - animacao.pitch0) * e;
        if (t >= 1) {
            var fim = animacao.fim;
            animacao = null;
            fim();
        }
    }

    document.addEventListener("keydown", function (e) {
        if (e.key === "Escape") fecharCartoes();
    });
    canvas.addEventListener("pointerdown", function () { fecharCartoes(); });

    // ---------- animação ----------

    var arrastando = false, ultimo = 0;

    function quadro(agora) {
        pedindoQuadro = false;
        if (!pronto || !visivel) return;
        var dt = ultimo ? Math.min((agora - ultimo) / 1000, 0.05) : 0.016;
        ultimo = agora;

        if (animacao) {
            animar(agora);
        } else if (!arrastando && !giroAtivo) {
            if (girando) vista.yaw += 0.08 * dt;
            vista.yaw += inercia.yaw;
            vista.pitch = limitar(vista.pitch + inercia.pitch, -PITCH_MAX, PITCH_MAX);
            inercia.yaw *= 0.92;
            inercia.pitch *= 0.92;
        }
        vista.fov += (alvoFov - vista.fov) * Math.min(1, dt * 6);
        desenhar();
        pedirQuadro();
    }

    function pedirQuadro() {
        if (pedindoQuadro) return;
        pedindoQuadro = true;
        requestAnimationFrame(quadro);
    }

    function pararGiro() {
        if (!girando) return;
        girando = false;
        btnGirar.setAttribute("aria-pressed", "false");
    }

    function esconderDica() { dica.classList.add("sumiu"); }

    // ---------- arrastar, pinçar, roda do mouse ----------

    var toques = new Map();
    var distPinca = 0;

    canvas.addEventListener("pointerdown", function (e) {
        if (!pronto) return;
        toques.set(e.pointerId, { x: e.clientX, y: e.clientY });
        canvas.setPointerCapture(e.pointerId);
        arrastando = true;
        inercia.yaw = inercia.pitch = 0;
        pararGiro();
        esconderDica();
        raiz.classList.add("arrastando");
        if (toques.size === 2) distPinca = distanciaToques();
    });

    canvas.addEventListener("pointermove", function (e) {
        var t = toques.get(e.pointerId);
        if (!t) return;
        if (toques.size === 2) {
            t.x = e.clientX; t.y = e.clientY;
            var d = distanciaToques();
            if (distPinca) alvoFov = limitar(alvoFov * distPinca / d, FOV_MIN, FOV_MAX);
            distPinca = d;
            return;
        }
        var porPixel = vista.fov / canvas.clientHeight;
        var dy = (e.clientY - t.y) * porPixel, dx = (e.clientX - t.x) * porPixel;
        vista.yaw -= dx;
        // pitch positivo = olhar para baixo; arrastar para cima mostra o chão
        vista.pitch = limitar(vista.pitch - dy, -PITCH_MAX, PITCH_MAX);
        inercia.yaw = -dx * 0.25;
        inercia.pitch = -dy * 0.25;
        t.x = e.clientX; t.y = e.clientY;
    });

    function soltar(e) {
        toques.delete(e.pointerId);
        distPinca = 0;
        if (!toques.size) {
            arrastando = false;
            raiz.classList.remove("arrastando");
        }
    }
    canvas.addEventListener("pointerup", soltar);
    canvas.addEventListener("pointercancel", soltar);

    function distanciaToques() {
        var p = Array.from(toques.values());
        return Math.hypot(p[0].x - p[1].x, p[0].y - p[1].y) || 1;
    }

    canvas.addEventListener("wheel", function (e) {
        if (!emTelaCheia()) return;
        e.preventDefault();
        alvoFov = limitar(alvoFov * Math.exp(e.deltaY * 0.0012), FOV_MIN, FOV_MAX);
    }, { passive: false });

    // teclado: setas giram, + e - dão zoom
    canvas.addEventListener("keydown", function (e) {
        var passo = 6 * GRAU;
        var acoes = {
            ArrowLeft: function () { vista.yaw -= passo; },
            ArrowRight: function () { vista.yaw += passo; },
            ArrowUp: function () { vista.pitch = limitar(vista.pitch - passo, -PITCH_MAX, PITCH_MAX); },
            ArrowDown: function () { vista.pitch = limitar(vista.pitch + passo, -PITCH_MAX, PITCH_MAX); },
            "+": function () { zoom(0.85); },
            "=": function () { zoom(0.85); },
            "-": function () { zoom(1.18); }
        };
        if (!acoes[e.key]) return;
        e.preventDefault();
        pararGiro();
        esconderDica();
        acoes[e.key]();
    });

    function zoom(fator) { alvoFov = limitar(alvoFov * fator, FOV_MIN, FOV_MAX); }

    // ---------- botões ----------

    btnGirar.setAttribute("aria-pressed", girando ? "true" : "false");
    btnGirar.addEventListener("click", function () {
        girando = !girando;
        btnGirar.setAttribute("aria-pressed", girando ? "true" : "false");
    });
    btnMais.addEventListener("click", function () { zoom(0.8); });
    btnMenos.addEventListener("click", function () { zoom(1.25); });

    // Tela cheia de verdade onde existe; no iPhone (que não deixa), a seção
    // ocupa a janela inteira.
    function emTelaCheia() {
        return document.fullscreenElement === palco || raiz.classList.contains("expandido");
    }

    function marcarTela() {
        var cheia = emTelaCheia();
        btnTela.setAttribute("aria-label", cheia ? "Sair da tela cheia" : "Tela cheia");
        btnTela.firstElementChild.className = cheia ? "fa-solid fa-compress" : "fa-solid fa-expand";
        raiz.classList.toggle("tela-cheia", cheia);
        if (pronto) desenhar();
    }

    btnTela.addEventListener("click", function () {
        if (document.fullscreenElement) {
            document.exitFullscreen();
        } else if (raiz.classList.contains("expandido")) {
            raiz.classList.remove("expandido");
            document.documentElement.classList.remove("tour-travado");
            marcarTela();
        } else if (palco.requestFullscreen) {
            // Alguns navegadores embutidos (app do Instagram, WhatsApp) nem
            // recusam nem abrem: se não abrir logo, ocupa a janela.
            var desistir = setTimeout(function () {
                if (!document.fullscreenElement) expandir();
            }, 500);
            palco.requestFullscreen().catch(function () {
                clearTimeout(desistir);
                expandir();
            });
        } else {
            expandir();
        }
    });

    function expandir() {
        raiz.classList.add("expandido");
        document.documentElement.classList.add("tour-travado");
        marcarTela();
    }

    document.addEventListener("fullscreenchange", marcarTela);
    document.addEventListener("keydown", function (e) {
        if (e.key === "Escape" && raiz.classList.contains("expandido")) btnTela.click();
    });

    // ---------- giroscópio ----------

    var giroAtivo = false, base = null;
    var temGiro = "DeviceOrientationEvent" in window && window.matchMedia("(pointer: coarse)").matches;
    if (temGiro) btnGiro.hidden = false;

    function angulos(e) {
        var ang = (screen.orientation && screen.orientation.angle) || window.orientation || 0;
        // retrato: inclinação para frente/trás é o beta; deitado: é o gamma
        var inclina = ang === 0 ? e.beta - 90 : ang === 90 ? -e.gamma - 90 : ang === -90 || ang === 270 ? e.gamma - 90 : 90 - e.beta;
        if (ang !== 0 && Math.abs(inclina) > 180) inclina = inclina > 0 ? inclina - 180 : inclina + 180;
        return { yaw: e.alpha, pitch: inclina };
    }

    function aoGirarAparelho(e) {
        if (!giroAtivo || e.alpha == null) return;
        var a = angulos(e);
        if (!base) base = { alpha: a.yaw, yaw: vista.yaw };
        var delta = a.yaw - base.alpha;
        if (delta > 180) delta -= 360;
        if (delta < -180) delta += 360;
        vista.yaw = base.yaw - delta * GRAU;
        vista.pitch = limitar(-a.pitch * GRAU, -PITCH_MAX, PITCH_MAX);
    }

    btnGiro.addEventListener("click", function () {
        if (giroAtivo) {
            giroAtivo = false;
            btnGiro.setAttribute("aria-pressed", "false");
            window.removeEventListener("deviceorientation", aoGirarAparelho);
            return;
        }
        var pedir = typeof DeviceOrientationEvent.requestPermission === "function"
            ? DeviceOrientationEvent.requestPermission()
            : Promise.resolve("granted");
        pedir.then(function (resposta) {
            if (resposta !== "granted") return;
            giroAtivo = true;
            base = null;
            pararGiro();
            esconderDica();
            btnGiro.setAttribute("aria-pressed", "true");
            window.addEventListener("deviceorientation", aoGirarAparelho);
        }).catch(function () { /* sem permissão: segue no arrasto */ });
    });

    // ---------- carregar quando chegar perto ----------

    function carregar() {
        try {
            if (!iniciarGL()) return falhar("Seu navegador não mostra imagens 360°. Veja as fotos abaixo.");
        } catch (erro) {
            return falhar("Não deu para abrir o tour 360° neste aparelho.");
        }
        carregarFoto();
    }

    // Depois que o andar abre, baixa em segundo plano as fotos para onde as
    // setas levam: ao tocar na seta, a foto já está no cache do navegador.
    var jaAdiantadas = {};
    function adiantarVizinhos() {
        var conexao = navigator.connection || {};
        if (conexao.saveData) return;
        var lista = PONTOS[andarAtual.getAttribute("data-andar")] || [];
        lista.forEach(function (p) {
            var destino = p.tipo === "ir" && botaoDoAndar(p.para);
            if (!destino) return;
            var url = enderecoDaFoto(destino);
            if (jaAdiantadas[url]) return;
            jaAdiantadas[url] = true;
            var img = new Image();
            img.decoding = "async";
            img.src = url;
        });
    }

    function ficarPronto() {
        pronto = true;
        montarPontos();
        setTimeout(adiantarVizinhos, 800);
        raiz.classList.add("pronto");
        carregando.hidden = true;
        pedirQuadro();
    }

    // 8192 px só onde faz diferença e cabe: tela grande, placa de vídeo que
    // aceita textura de 8192 e sem "economia de dados".
    function enderecoDaFoto(botao) {
        var grande = botao.getAttribute("data-foto-grande");
        var conexao = navigator.connection || {};
        var telaGrande = window.matchMedia("(min-width: 901px)").matches;
        if (grande && telaGrande && !conexao.saveData && gl.getParameter(gl.MAX_TEXTURE_SIZE) >= 8192) return grande;
        return botao.getAttribute("data-foto");
    }

    function nomeDoAndar() { return andarAtual ? andarAtual.textContent.trim() : "tour 360°"; }

    function carregarFoto() {
        if (!andarAtual) return falhar("O tour 360° ainda não foi publicado.");
        if (pedidoAtual) pedidoAtual.abort();
        pronto = false;
        animacao = null;
        camadaPontos.textContent = "";
        marcadores = [];
        raiz.classList.remove("pronto", "tour-erro");
        carregando.hidden = false;
        carregando.querySelector("p").textContent = "Carregando " + nomeDoAndar() + "…";
        barra.style.width = "0";

        // Baixa com progresso (XHR) e entrega à <img> como blob.
        var xhr = new XMLHttpRequest();
        var minha = ++geracao;
        pedidoAtual = xhr;
        xhr.open("GET", enderecoDaFoto(andarAtual));
        xhr.responseType = "blob";
        xhr.onprogress = function (e) {
            if (e.lengthComputable) barra.style.width = Math.round(e.loaded / e.total * 100) + "%";
        };
        xhr.onload = function () {
            pedidoAtual = null;
            if (xhr.status !== 200) return falhar("A foto 360° (" + nomeDoAndar() + ") ainda não foi publicada.");
            var url = URL.createObjectURL(xhr.response);
            var img = new Image();
            img.onload = function () {
                if (minha !== geracao) return; // a pessoa já escolheu outro andar
                enviarFoto(img);
                URL.revokeObjectURL(url);
                ficarPronto();
            };
            img.onerror = function () { if (minha === geracao) falhar("Não deu para abrir a foto 360°."); };
            img.src = url;
        };
        xhr.onerror = function () { pedidoAtual = null; falhar("Sem conexão para carregar o tour 360°."); };
        xhr.send();
    }

    // chegada: [giro, inclinação] de uma seta. Sem ela, vale o data-vista do
    // botão ("giro,inclinação": a vista aérea abre de frente para a laje);
    // sem os dois, mantém a direção em que a pessoa estava olhando.
    function escolherAndar(botao, chegada) {
        if (botao === andarAtual) return;
        botoesAndar.forEach(function (b) { b.setAttribute("aria-pressed", b === botao ? "true" : "false"); });
        andarAtual = botao;
        var vistaFixa = chegada || (botao.getAttribute("data-vista") || "").split(",");
        if (vistaFixa.length === 2) {
            vista.yaw = Number(vistaFixa[0]) * GRAU;
            vista.pitch = limitar(Number(vistaFixa[1]) * GRAU, -PITCH_MAX, PITCH_MAX);
            inercia.yaw = inercia.pitch = 0;
        }
        alvoFov = FOV_INICIAL;
        canvas.setAttribute("aria-label", "Foto 360° (" + nomeDoAndar() + ") da Laje do Modesto. Arraste ou use as setas do teclado para olhar em volta.");
        if (gl) carregarFoto(); // senão carrega quando a seção chegar perto
    }

    botoesAndar.forEach(function (botao) {
        botao.addEventListener("click", function () { escolherAndar(botao); });
    });

    var jaCarregou = false;
    var observador = new IntersectionObserver(function (entradas) {
        visivel = entradas[0].isIntersecting;
        if (visivel && !jaCarregou) {
            jaCarregou = true;
            carregar();
        }
        if (visivel) { ultimo = 0; pedirQuadro(); }
    }, { rootMargin: "300px 0px" });
    observador.observe(raiz);

    window.addEventListener("resize", function () { if (pronto) desenhar(); });
})();
