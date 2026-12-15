// ======================================
// ESTADO DA RESERVA
// ======================================

class ReservaState {

    constructor() {

        this.listeners = [];

        this.reset();

    }

    // ============================
    // RESET
    // ============================

    reset() {

        this.data = null;

        this.horario = null;

        this.horasExtras = 0;

        this.maxHorasExtras = 0;

        this.adicionais = {

            disponiveis: [],
            selecionados: []

        };

        this.cliente = {

            nome: "",
            cpf: "",
            telefone: "",
            email: "",
            convidados: 0

        };

        this.pagamento = {

            metodo: null

        };

        this.configuracoes = {

            valorReserva: 0,
            valorHoraExtra: 0,
            duracaoReserva: 0,
            horarioLimite: ""

        };

        this.notify();

    }

    // ============================
    // DATA
    // ============================

    setData(data) {

        this.data = data;

        this.notify();

    }

    getData() {

        return this.data;

    }

    // ============================
    // HORÁRIO
    // ============================

    setHorario(horario) {

        this.horario = horario;

        this.notify();

    }

    getHorario() {

        return this.horario;

    }

    // ============================
    // HORAS EXTRAS
    // ============================

    setHorasExtras(horas) {

        this.horasExtras = horas;

        this.notify();

    }

    getHorasExtras() {

        return this.horasExtras;

    }

    // ============================
    // LIMITE DE HORAS EXTRAS
    // ============================

    setMaxHorasExtras(valor) {

        this.maxHorasExtras = valor;

        this.notify();

    }

    getMaxHorasExtras() {

        return this.maxHorasExtras;

    }

// ============================
// ADICIONAIS
// ============================

    setAdicionaisDisponiveis(adicionais) {

        this.adicionais.disponiveis = adicionais;

        this.notify();

    }

    getAdicionaisDisponiveis() {

        return this.adicionais.disponiveis;

    }

    getAdicionaisSelecionados() {

        return this.adicionais.selecionados;

    }

    // Um adicional que já inclui outro tira o outro da seleção, e o que já
    // está incluso num escolhido não entra. Vale também para o rascunho,
    // em qualquer ordem.
    adicionarAdicional(adicional) {

        const selecionados = this.adicionais.selecionados;

        const existe =
            selecionados.some(item => item.id === adicional.id);

        if (!existe && !quemJaInclui(adicional.id, selecionados)) {

            const inclusos = idsInclusosEm(adicional);

            this.adicionais.selecionados = [
                ...selecionados.filter(item => !inclusos.includes(item.id)),
                adicional
            ];

            this.notify();

        }

    }

    removerAdicional(id) {

        this.adicionais.selecionados =
            this.adicionais.selecionados.filter(item => item.id !== id);

        this.notify();

    }

    // ============================
    // CONFIGURAÇÕES
    // ============================

setConfiguracoes(configuracoes) {

    this.configuracoes = {

        valorReserva: Number(
            configuracoes.valor_base ??
            configuracoes.valor_reserva ??
            0
        ),

        valorHoraExtra: Number(
            configuracoes.valor_hora_extra ??
            0
        ),

        duracaoReserva:
            configuracoes.duracao_reserva ?? 8,

        // Taxa de serviço: cobrada à parte, sem desconto de cupom.
        taxaServico: Number(
            configuracoes.taxa_servico ??
            0
        ),

        // Materiais de limpeza e higiene: já dentro do valor da festa.
        valorMateriais: Number(
            configuracoes.valor_materiais ??
            0
        ),

        // Tabela de multas da regra v2 (a mesma que o servidor aplica).
        faixasCancelamento:
            configuracoes.faixas_cancelamento ?? [],

        horarioLimite:
            configuracoes.horario_limite ?? 29

    };

    this.notify();

}

    getConfiguracoes() {

        return this.configuracoes;

    }

    // ============================
    // CLIENTE
    // ============================

    setCliente(cliente) {

        this.cliente = cliente;

        this.notify();

    }

    getCliente() {

        return this.cliente;

    }

    // ============================
    // PAGAMENTO
    // ============================

    setPagamento(pagamento) {

        this.pagamento = pagamento;

        this.notify();

    }

    getPagamento() {

        return this.pagamento;

    }

    // ============================
    // OBSERVER
    // ============================

    addListener(callback) {

        this.listeners.push(callback);

    }

    notify() {

        this.listeners.forEach(callback => callback(this));

    }

}

const reserva = new ReservaState();