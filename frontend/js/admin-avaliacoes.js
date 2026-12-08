// ======================================
// PAINEL: Avaliações das festas
//
// O que os clientes responderam no e-mail enviado depois da festa: média,
// quantas estrelas, o que não foi bom e as sugestões de melhoria.
// Usa fetchAdmin, API_URL (admin.js) e elx, lerJson, mensagemDeErro,
// abrirModalPainel, campoPeriodo, blocoNumeros, dataBr (admin-extra.js).
// Todo texto do cliente entra com textContent (nunca innerHTML).
// ======================================

function estrelasTexto(nota) {
    const n = Math.max(0, Math.min(5, Number(nota) || 0));
    return "★".repeat(n) + "☆".repeat(5 - n);
}

function abrirAvaliacoes() {
    const conteudo = abrirModalPainel("Avaliações", "fa-star");
    elx("p", "painel-dica", "Respostas dos clientes ao e-mail enviado no dia seguinte à festa. O período considera a data da festa.", conteudo);

    const periodo = campoPeriodo(conteudo, carregar);

    const filtros = elx("label", "aval-filtro", undefined, conteudo);
    const soBaixas = elx("input", "", undefined, filtros);
    soBaixas.type = "checkbox";
    elx("span", "", "Mostrar só as notas de 1 a 3 (o que precisa melhorar)", filtros);
    soBaixas.addEventListener("change", carregar);

    const area = elx("div", "", undefined, conteudo);

    async function carregar() {
        area.replaceChildren(elx("p", "painel-vazio", "Carregando..."));
        const filtroNota = soBaixas.checked ? "&nota_max=3" : "";
        try {
            const resposta = await fetchAdmin(`${API_URL}/painel/avaliacoes/?${periodo()}${filtroNota}`);
            const d = await lerJson(resposta);
            area.replaceChildren();

            if (!resposta.ok) {
                elx("p", "painel-aviso", mensagemDeErro(d, "Erro ao carregar."), area);
                return;
            }

            const r = d.resumo;
            const taxa = r.enviadas ? Math.round((r.respondidas / r.enviadas) * 100) : 0;
            blocoNumeros(area, [
                ["Nota média", r.media === null ? "—" : `${String(r.media).replace(".", ",")} ★`],
                ["Avaliações", String(r.respondidas), `${taxa}% dos ${r.enviadas} convites enviados`],
                ["Notas de 1 a 3", String((r.distribuicao["1"] || 0) + (r.distribuicao["2"] || 0) + (r.distribuicao["3"] || 0))]
            ]);

            const barras = elx("div", "painel-bloco aval-distribuicao", undefined, area);
            elx("h3", "", "Quantas estrelas", barras);
            const maior = Math.max(1, ...Object.values(r.distribuicao));
            [5, 4, 3, 2, 1].forEach((n) => {
                const qtd = r.distribuicao[String(n)] || 0;
                const linha = elx("div", "aval-barra-linha", undefined, barras);
                elx("span", "aval-barra-rotulo", `${n} ★`, linha);
                const trilho = elx("div", "aval-barra-trilho", undefined, linha);
                const cheio = elx("div", `aval-barra-cheia aval-nota-${n}`, undefined, trilho);
                cheio.style.width = `${Math.round((qtd / maior) * 100)}%`;
                elx("span", "aval-barra-qtd", String(qtd), linha);
            });

            const lista = elx("div", "aval-lista", undefined, area);
            if (!d.itens.length) {
                elx("p", "painel-vazio", soBaixas.checked ? "Nenhuma nota de 1 a 3 no período." : "Nenhuma avaliação no período.", lista);
                return;
            }

            d.itens.forEach((a) => {
                const card = elx("article", `aval-card${a.nota <= 3 ? " aval-card-baixa" : ""}`, undefined, lista);
                const topo = elx("div", "aval-card-topo", undefined, card);
                elx("span", `aval-estrelas aval-nota-${a.nota}`, estrelasTexto(a.nota), topo);
                elx("strong", "", a.cliente, topo);
                elx("span", "aval-card-meta", `Festa de ${dataBr(a.data_festa)} · ${a.codigo}`, topo);

                if (a.o_que_nao_foi_bom) {
                    const bloco = elx("div", "aval-texto aval-texto-ruim", undefined, card);
                    elx("span", "aval-texto-rotulo", "O que não foi bom", bloco);
                    elx("p", "", a.o_que_nao_foi_bom, bloco);
                }
                if (a.sugestao) {
                    const bloco = elx("div", "aval-texto", undefined, card);
                    elx("span", "aval-texto-rotulo", "Sugestão de melhoria", bloco);
                    elx("p", "", a.sugestao, bloco);
                }
                if (!a.o_que_nao_foi_bom && !a.sugestao) {
                    elx("p", "aval-sem-comentario", "Sem comentários.", card);
                }
            });
        } catch {
            area.replaceChildren(elx("p", "painel-aviso", "Não foi possível conectar ao servidor."));
        }
    }

    // Avaliações chegam aos poucos: abre mostrando o ano todo
    const esteAno = [...conteudo.querySelectorAll(".btn-atalho")].find((b) => b.textContent === "Este ano");
    if (esteAno) esteAno.click(); else carregar();
}

window.abrirAvaliacoes = abrirAvaliacoes;
