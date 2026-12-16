// ======================================
// ADICIONAL QUE JÁ INCLUI OUTRO
//
// A relação vem do servidor (`inclui_todos`, configurada no painel em
// Configurações > Adicionais). As telas que escolhem adicionais (reserva,
// alteração em "Minha conta" e nova reserva do painel) usam estas funções
// para bloquear o que já está incluso. O servidor confere tudo de novo.
// ======================================

// Ids do que este adicional já inclui.
function idsInclusosEm(adicional) {

    return (adicional && adicional.inclui_todos) || [];

}

// O adicional escolhido que já inclui o de número `id`, ou null.
function quemJaInclui(id, escolhidos) {

    return escolhidos.find(outro =>
        outro.id !== id && idsInclusosEm(outro).includes(id)
    ) || null;

}
