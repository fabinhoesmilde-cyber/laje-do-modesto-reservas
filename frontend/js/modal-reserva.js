function abrirReserva(codigoReserva) {
    const listaReservas = typeof todasReservas !== 'undefined' ? todasReservas : (typeof reservas !== 'undefined' ? reservas : []);
    const reserva = listaReservas.find(r => r.codigo_reserva === codigoReserva);
    if (!reserva) { avisar('Reserva não encontrada.'); return; }
    const modal = document.getElementById('modalReserva');
    const conteudo = document.getElementById('conteudoModal');
    const el=(tag,cls,text,parent)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined)n.textContent=text;parent?.appendChild(n);return n;};
    const section=(parent,title,full=false)=>{const box=el('div',full?'info-box info-box-full':'info-box',undefined,parent);el('h3','',title,box);return box;};
    const field=(box,label,value,cls='')=>{const p=el('p',cls,undefined,box);const strong=el('strong','',label,p);p.appendChild(document.createTextNode(' '+(value??'')));return p;};
    conteudo.replaceChildren();
    const head=el('div','cabecalho-modal',undefined,conteudo), details=el('div','',undefined,head);
    el('span','modal-subtitulo','Reserva',details);el('h2','','👤 '+(reserva.cliente_nome||''),details);el('span','codigo-modal','Código '+(reserva.codigo_reserva||''),details);
    const status=el('div','status-lateral',undefined,head);el('span','badge-status',reserva.status_nome||'',status);
    const grid=el('div','grid-modal',undefined,conteudo);
    let box=section(grid,'👤 Cliente');field(box,'Nome',reserva.cliente_nome);field(box,'CPF',reserva.cpf);field(box,'Telefone',reserva.telefone);field(box,'E-mail',reserva.email);
    box=section(grid,'📅 Reserva');field(box,'Data',reserva.data_reserva);field(box,'Horário',`${(reserva.hora_inicio||'').slice(0,5)} às ${(reserva.hora_fim||'').slice(0,5)}`);field(box,'Status',reserva.status_nome);field(box,'Código',reserva.codigo_reserva);
    const extra=Number(reserva.horas_extras)||0;const valorExtras=Math.max(Number(reserva.valor_total||0)+Number(reserva.valor_desconto||0)-Number(reserva.valor_base||0)-Number(reserva.valor_adicionais||0)-Number(reserva.valor_taxa_servico||0),0);
    if(reserva.alteracao){const a=reserva.alteracao;const nomes={PENDENTE:'aguardando sua decisão',APROVADO:'aprovado',REJEITADO:'rejeitado'};box=section(grid,`🔁 Pedido de alteração (${nomes[a.situacao]||a.situacao})`,true);box.classList.add('alteracao-modal');const ul=el('ul','',undefined,box);linhasDaAlteracao(a).forEach(t=>el('li','',t,ul));}
    box=section(grid,'💰 Financeiro');field(box,'Valor Base',`R$ ${reserva.valor_base??''}`);field(box,'Desconto',`R$ ${reserva.valor_desconto??''}`);field(box,'Horas Extras',`R$ ${valorExtras.toFixed(2)}`);field(box,'Adicionais',`R$ ${reserva.valor_adicionais??''}`);if(Number(reserva.valor_taxa_servico)>0)field(box,'Taxa de Serviço',`R$ ${reserva.valor_taxa_servico}`);if(Number(reserva.valor_materiais)>0)field(box,'Materiais (já no valor base)',`R$ ${reserva.valor_materiais}`);field(box,'',`R$ ${reserva.valor_total??''}`,'valor-total');
    field(box,'Regra de cancelamento',reserva.politica_cancelamento==='v2'?`v2 (multa de 20% a 50%)${reserva.politica_aceita_em?`, aceita em ${new Date(reserva.politica_aceita_em).toLocaleString('pt-BR')}`:''}`:'v1 (grátis até 7 dias antes)');
    if(reserva.taxa_cancelamento!==null&&reserva.taxa_cancelamento!==undefined){if(reserva.politica_cancelamento==='v2'&&reserva.percentual_multa)field(box,'Multa',`${reserva.percentual_multa}%`);field(box,'Valor retido',`R$ ${reserva.taxa_cancelamento}`);field(box,'Valor a devolver',`R$ ${reserva.valor_reembolso??''}`);}
    box=section(grid,' 🕒 Tempo da Reserva');field(box,'Horas Inclusas','8 horas');field(box,'Horas Extras',`${extra} hora(s)`);field(box,'Total Contratado',`${8+extra} horas`);field(box,'Horário',`${(reserva.hora_inicio||'').slice(0,5)} às ${(reserva.hora_fim||'').slice(0,5)}`);
    box=section(grid,'🎉 Adicionais Contratados',true);if(reserva.adicionais?.length){reserva.adicionais.forEach(ad=>{const item=el('div','item-adicional',undefined,box),left=el('div','',undefined,item);el('strong','',ad.nome,left);el('p','',`Quantidade: ${ad.quantidade}`,left);const right=el('div','',undefined,item);el('strong','',`R$ ${ad.valor_total}`,right);});}else el('div','sem-adicionais','Nenhum adicional contratado.',box);
    box=section(grid,'🏷 Cupom');field(box,'',reserva.cupom_codigo||'Nenhum cupom aplicado');box=section(grid,'📌 Status da Reserva');field(box,'',reserva.status_nome);
    box=section(grid,'💳 Pagamentos',true);if(reserva.pagamentos?.length){reserva.pagamentos.forEach(pg=>{const item=el('div','item-adicional',undefined,box),left=el('div','',undefined,item);el('strong','',`${pg.forma} — ${pg.status}`,left);el('p','',`${pg.data?new Date(pg.data).toLocaleString('pt-BR'):''}${Number(pg.valor_reembolsado)>0?` · devolvido R$ ${pg.valor_reembolsado}`:''}`,left);const right=el('div','',undefined,item);el('strong','',`R$ ${pg.valor_pago}`,right);});}else el('div','sem-adicionais','Nenhum pagamento online registrado.',box);
    box=section(grid,'📝 Observações',true);field(box,'',reserva.observacao||'Nenhuma observação cadastrada.');
    box=section(grid,'📄 Documentos aceitos',true);if(typeof carregarAceitesDaReserva==='function')carregarAceitesDaReserva(reserva.codigo_reserva,box);
    box=section(grid,'🕘 Histórico',true);carregarHistorico(reserva.id,box);
    if(typeof window.acoesDaReservaNoModal==='function') window.acoesDaReservaNoModal(reserva,conteudo);
    modal.style.display='flex';
}
// Quem fez o quê nesta reserva, do mais novo ao mais antigo.
async function carregarHistorico(reservaId, box) {
    const aviso = document.createElement('div');
    aviso.className = 'sem-adicionais';
    aviso.textContent = 'Carregando histórico...';
    box.appendChild(aviso);

    let itens;
    try {
        const resposta = await fetchPainel(`${API_URL}/reservas/${reservaId}/historico/`);
        if (resposta.status === 401 && typeof sairPorSessaoVencida === 'function') {
            sairPorSessaoVencida();
            return;
        }
        if (!resposta.ok) throw new Error(`HTTP ${resposta.status}`);
        itens = await resposta.json();
    } catch (erro) {
        console.error('Erro ao carregar o histórico:', erro);
        aviso.textContent = 'Não foi possível carregar o histórico.';
        return;
    }

    if (!itens.length) {
        aviso.textContent = 'Nenhum registro ainda. O histórico começou a ser gravado nesta versão do sistema.';
        return;
    }

    aviso.remove();
    const lista = document.createElement('ol');
    lista.className = 'historico-lista';
    itens.forEach(item => {
        const li = document.createElement('li');
        li.className = `historico-item historico-${(item.origem || '').toLowerCase()}`;
        const topo = document.createElement('div');
        topo.className = 'historico-topo';
        const titulo = document.createElement('strong');
        titulo.textContent = item.titulo;
        const meta = document.createElement('span');
        meta.textContent = `${new Date(item.quando).toLocaleString('pt-BR')} · ${item.quem}`;
        topo.append(titulo, meta);
        const texto = document.createElement('p');
        texto.textContent = item.descricao;
        li.append(topo, texto);
        lista.appendChild(li);
    });
    box.appendChild(lista);
}
function fecharModal() { const modal=document.getElementById('modalReserva'); if(modal) modal.style.display='none'; }
window.abrirReserva=abrirReserva;window.fecharModal=fecharModal;
