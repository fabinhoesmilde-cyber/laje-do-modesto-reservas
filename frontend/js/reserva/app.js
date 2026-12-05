class App {

    async iniciar() {

        try {

            console.log("Iniciando sistema...");

            const configuracoes =
                await configuracaoService.carregarConfiguracoes();

            reserva.setConfiguracoes(configuracoes);

            // Horários de início e limite da festa (configurados no painel)
            window.configHorarios = configuracoes;
            carregarHorarios(configuracoes);

            const adicionais =
                await adicionalService.carregarAdicionais();

            reserva.setAdicionaisDisponiveis(adicionais);

            console.log("Adicionais:");

            console.table(adicionais);

            console.log("Sistema iniciado com sucesso!");

        } catch (erro) {

            console.error(erro);

            alert("Erro ao iniciar o sistema.");

        }

    }

}

const app = new App();

document.addEventListener("DOMContentLoaded", () => {

    // rascunho.js espera o sistema carregar para retomar a reserva
    window.appPronto = app.iniciar();

});