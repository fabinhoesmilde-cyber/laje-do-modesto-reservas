class ConfiguracaoService {

    async carregarConfiguracoes() {

        const resposta = await fetch(
            `${API_URL}/configuracao-laje/reserva/`
        );

        if (!resposta.ok) {
            throw new Error(
                "Erro ao carregar configurações."
            );
        }

        return await resposta.json();

    }

}

const configuracaoService = new ConfiguracaoService();