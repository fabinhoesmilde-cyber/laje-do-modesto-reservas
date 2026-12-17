from datetime import datetime, time, timedelta
from decimal import Decimal, ROUND_HALF_UP

from django.utils import timezone

# Regras de horário da festa (decididas pelo dono do negócio):
# - a reserva padrão dá direito a 8 horas de festa;
# - a festa não pode passar das 05:00 da manhã do dia seguinte.
DURACAO_BASE_HORAS = 8
HORA_LIMITE_FIM = time(5, 0)

# A festa só pode começar em hora cheia, entre 08:00 e 21:00
# (os mesmos horários que o site oferece ao cliente).
HORA_INICIO_MINIMA = time(8, 0)
HORA_INICIO_MAXIMA = time(21, 0)

# Máximo de convidados por reserva (decidido pelo dono do negócio).
MAX_CONVIDADOS = 100

# Até quanto tempo à frente uma festa pode ser marcada.
MAX_DIAS_ANTECEDENCIA = 730


def erro_da_data_da_festa(data, hoje=None):
    """Mensagem de erro, ou None se a festa pode ser nesta data."""
    hoje = hoje or timezone.localdate()

    if data < hoje:
        return "A data não pode ser no passado."

    if data > hoje + timedelta(days=MAX_DIAS_ANTECEDENCIA):
        return (
            "Só é possível reservar até "
            f"{MAX_DIAS_ANTECEDENCIA // 365} anos à frente."
        )

    return None

# Pagamento online: a reserva nasce "aguardando pagamento" e o cliente tem
# 30 minutos para pagar. Passado esse prazo, o dia volta a ficar livre.
PRAZO_PAGAMENTO_MINUTOS = 30
STATUS_AGUARDANDO_PAGAMENTO = "AGUARDANDO_PAGAMENTO"
STATUS_EXPIRADA = "EXPIRADA"


def calcular_expiracao(agora=None):
    """Momento limite para o cliente pagar uma reserva que acabou de nascer."""
    agora = agora or timezone.now()
    return agora + timedelta(minutes=PRAZO_PAGAMENTO_MINUTOS)


def convidados_validos(valor):
    """
    Devolve a quantidade de convidados como número inteiro, ou None se o
    valor for inválido (vazio, texto, decimal, zero, negativo ou acima
    do máximo permitido).
    """
    if isinstance(valor, bool) or valor is None:
        return None

    if isinstance(valor, str):
        valor = valor.strip()
        if not (valor.isascii() and valor.isdecimal()):
            return None
        valor = int(valor)

    if not isinstance(valor, int):
        return None

    if 1 <= valor <= MAX_CONVIDADOS:
        return valor

    return None


def horarios_configurados():
    """
    (início mais cedo, início mais tarde, fim máximo), como configurado no
    painel. Sem configuração, usa os valores padrão acima.
    """
    from configuracao_laje.models import ConfiguracaoReserva

    configuracao = ConfiguracaoReserva.objects.filter(pk=1).first()

    if configuracao is None:
        return HORA_INICIO_MINIMA, HORA_INICIO_MAXIMA, HORA_LIMITE_FIM

    def _hora(valor, padrao):
        if isinstance(valor, str):
            return datetime.strptime(valor[:5], "%H:%M").time()
        return valor or padrao

    return (
        _hora(configuracao.hora_inicio_minima, HORA_INICIO_MINIMA),
        _hora(configuracao.hora_inicio_maxima, HORA_INICIO_MAXIMA),
        _hora(configuracao.hora_limite_fim, HORA_LIMITE_FIM),
    )


def texto_faixa_de_inicio():
    minima, maxima, _ = horarios_configurados()
    return (
        "Escolha uma hora cheia entre "
        f"{minima.strftime('%H:%M')} e {maxima.strftime('%H:%M')}."
    )


def horario_inicio_valido(hora_inicio):
    """True se o início é uma hora cheia dentro da faixa configurada."""
    minima, maxima, _ = horarios_configurados()
    return hora_inicio.minute == 0 and minima <= hora_inicio <= maxima


def horas_extras_maximas(data, hora_inicio):
    """
    Diz quantas horas extras (inteiras) cabem sem passar das 05:00.

    Retorna um número negativo quando nem as 8 horas base cabem
    (ou seja, o horário de início é inválido).
    """
    inicio = datetime.combine(data, hora_inicio)
    limite = datetime.combine(
        data + timedelta(days=1),
        horarios_configurados()[2]
    )

    minutos_disponiveis = (limite - inicio).total_seconds() // 60
    minutos_extras = minutos_disponiveis - DURACAO_BASE_HORAS * 60

    # // arredonda para baixo: só contam horas extras inteiras
    return int(minutos_extras // 60)

# Regras de cancelamento (decididas pelo dono do negócio).
#
# Cada reserva guarda a política com que foi vendida
# (Reserva.politica_cancelamento); mudar a regra não muda reserva vendida.
# A política das reservas novas é a do Regulamento vigente que o cliente
# aceita (Documento.politica_cancelamento).
#
# Política v1:
# - cancelamento grátis até 7 dias antes da data do evento;
# - depois disso, a taxa de serviço fica retida e cobra-se 20% do restante;
# - direito de arrependimento (art. 49 do Código de Defesa do Consumidor):
#   em até 7 dias da contratação o cancelamento é grátis, com devolução
#   integral, qualquer que seja a data do evento.
#
# Política v2:
# - arrependimento igual ao da v1 (é a única situação sem multa);
# - depois dele, a multa depende dos dias que faltam para o evento
#   (FAIXAS_V2) e vale sobre o total menos a taxa de serviço e a parte dos
#   materiais de limpeza e higiene (horas extras e adicionais entram);
# - a parte dos materiais volta sempre inteira; a taxa de serviço fica
#   retida quando há multa.
POLITICA_V1 = "v1"
POLITICA_V2 = "v2"
POLITICAS_CANCELAMENTO = [
    (POLITICA_V1, "v1: grátis até 7 dias antes; depois, taxa de serviço + 20%"),
    (POLITICA_V2, "v2: multa por faixa de dias (20% a 50%)"),
]

# (a partir de quantos dias antes do evento, percentual da multa)
FAIXAS_V2 = ((15, 20), (7, 30), (3, 40), (0, 50))

PRAZO_CANCELAMENTO_GRATIS_DIAS = 7
PRAZO_ARREPENDIMENTO_DIAS = 7
TAXA_CANCELAMENTO = Decimal("0.20")

CENTAVOS = Decimal("0.01")


def dentro_do_arrependimento(contratado_em, hoje):
    """
    True se hoje ainda está no prazo de arrependimento. O dia da
    contratação não conta e o último dia conta (contratou dia 1, pode
    desistir até o dia 8).
    """
    if contratado_em is None:
        return False
    return (hoje - contratado_em).days <= PRAZO_ARREPENDIMENTO_DIAS


def percentual_da_multa(dias_restantes):
    """Percentual da política v2 para quem cancela faltando esses dias."""
    for minimo, percentual in FAIXAS_V2:
        if dias_restantes >= minimo:
            return percentual
    return FAIXAS_V2[-1][1]


def faixas_para_mostrar():
    """Tabela da política v2, para o site, o painel e os e-mails."""
    faixas = []
    maximo = None
    for minimo, percentual in FAIXAS_V2:
        if maximo is None:
            texto = f"{minimo} dias ou mais antes do evento"
        elif minimo == 0:
            texto = f"Menos de {maximo + 1} dias antes do evento"
        else:
            texto = f"De {maximo} a {minimo} dias antes do evento"
        faixas.append({
            "de_dias": minimo,
            "ate_dias": maximo,
            "percentual": percentual,
            "texto": texto,
        })
        maximo = minimo - 1
    return faixas


def materiais_com_desconto(valor_materiais, subtotal, desconto):
    """
    Parte dos materiais depois do cupom: o desconto é dividido na mesma
    proporção entre a data e os materiais. subtotal: festa + horas extras +
    adicionais, antes do desconto e sem a taxa de serviço.
    """
    zero = Decimal("0.00")
    subtotal = Decimal(subtotal or 0)
    if subtotal <= 0:
        return zero
    materiais = min(max(Decimal(valor_materiais or 0), zero), subtotal)
    pago = max(subtotal - Decimal(desconto or 0), zero)
    return (materiais * pago / subtotal).quantize(CENTAVOS, rounding=ROUND_HALF_UP)


def _calcular_v2(valor_total, dias_restantes, arrependimento, taxa_servico, materiais):
    zero = Decimal("0.00")
    materiais = min(max(Decimal(materiais or 0), zero), valor_total - taxa_servico)
    base = valor_total - taxa_servico - materiais

    if arrependimento:
        percentual, multa, servico_retido = 0, zero, zero
    else:
        percentual = percentual_da_multa(dias_restantes)
        multa = (base * percentual / 100).quantize(CENTAVOS, rounding=ROUND_HALF_UP)
        servico_retido = taxa_servico

    taxa = servico_retido + multa
    return {
        "politica": POLITICA_V2,
        "dentro_do_prazo": arrependimento,
        "arrependimento": arrependimento,
        "dias_restantes": dias_restantes,
        "percentual": percentual,
        "base_da_multa": base,
        "materiais": materiais,
        "taxa": taxa,
        "taxa_servico_retida": servico_retido,
        "multa": multa,
        "reembolso": valor_total - taxa,
    }


def calcular_cancelamento(data_reserva, valor_total, hoje=None, contratado_em=None,
                          taxa_servico=0, politica=POLITICA_V1, materiais=0):
    """
    Calcula o que acontece se a reserva for cancelada hoje.

    contratado_em: data (date) em que a reserva foi contratada; sem ela não
    se aplica o arrependimento (use calcular_cancelamento_da_reserva).

    Retorna um dicionário com:
    - dentro_do_prazo: True se o cancelamento é grátis;
    - arrependimento: True se é grátis por estar em até 7 dias da contratação;
    - taxa: valor retido pela laje (taxa de serviço + multa);
    - taxa_servico_retida e multa: as duas partes da taxa;
    - reembolso: valor que volta para o cliente;
    - politica, percentual da multa e dias_restantes.

    politica: a guardada na reserva. Na v2 também vale `materiais` (a parte
    dos materiais já com o desconto do cupom), que nunca é retida.

    taxa_servico: a taxa de serviço já somada em valor_total. No prazo grátis
    e no arrependimento ela volta inteira (CDC, art. 49, parágrafo único);
    fora dele fica retida e a multa vale só sobre o resto.
    """
    if hoje is None:
        # Data de hoje no fuso configurado em settings.TIME_ZONE
        hoje = timezone.localdate()

    valor_total = Decimal(valor_total)

    # Quantos dias faltam até o evento (pode ser 0 ou negativo).
    dias_restantes = (data_reserva - hoje).days

    if politica == POLITICA_V2:
        zero = Decimal("0.00")
        return _calcular_v2(
            valor_total,
            dias_restantes,
            dentro_do_arrependimento(contratado_em, hoje),
            min(max(Decimal(taxa_servico or 0), zero), valor_total),
            materiais,
        )

    antecedencia = dias_restantes >= PRAZO_CANCELAMENTO_GRATIS_DIAS
    arrependimento = not antecedencia and dentro_do_arrependimento(contratado_em, hoje)
    dentro_do_prazo = antecedencia or arrependimento

    zero = Decimal("0.00")
    taxa_servico = min(max(Decimal(taxa_servico or 0), zero), valor_total)

    if dentro_do_prazo:
        servico_retido = zero
        multa = zero
    else:
        servico_retido = taxa_servico
        multa = ((valor_total - taxa_servico) * TAXA_CANCELAMENTO).quantize(
            CENTAVOS, rounding=ROUND_HALF_UP
        )

    taxa = servico_retido + multa

    return {
        "politica": POLITICA_V1,
        "dias_restantes": dias_restantes,
        "percentual": 0 if dentro_do_prazo else int(TAXA_CANCELAMENTO * 100),
        "dentro_do_prazo": dentro_do_prazo,
        "arrependimento": arrependimento,
        "taxa": taxa,
        "taxa_servico_retida": servico_retido,
        "multa": multa,
        "reembolso": valor_total - taxa,
    }


def data_da_contratacao(reserva):
    """
    Data (local) em que a reserva foi contratada: o primeiro pagamento
    registrado (a confirmação) ou, sem pagamento, a criação da reserva.
    Pagamentos de alteração vêm depois e não reabrem o prazo.
    """
    # .all() usa o prefetch_related("pagamento_set") das listas, sem
    # uma consulta por reserva.
    datas = [p.data_pagamento for p in reserva.pagamento_set.all() if p.data_pagamento]
    momento = min(datas) if datas else reserva.criado_em
    if momento is None:
        return None
    return timezone.localtime(momento).date()


def materiais_da_reserva(reserva):
    """Parte dos materiais de uma reserva, já com o desconto do cupom."""
    desconto = Decimal(reserva.valor_desconto or 0)
    subtotal = (
        Decimal(reserva.valor_total) - Decimal(reserva.valor_taxa_servico or 0) + desconto
    )
    return materiais_com_desconto(reserva.valor_materiais, subtotal, desconto)


def calcular_cancelamento_da_reserva(reserva, hoje=None):
    return calcular_cancelamento(
        reserva.data_reserva,
        reserva.valor_total,
        hoje=hoje,
        contratado_em=data_da_contratacao(reserva),
        taxa_servico=reserva.valor_taxa_servico,
        politica=reserva.politica_cancelamento,
        materiais=materiais_da_reserva(reserva),
    )


def festa_ja_comecou(reserva, agora=None):
    """
    True a partir do horário de início da festa. Depois disso o cliente
    não cancela mais: o espaço já está sendo usado.
    """
    if agora is None:
        agora = timezone.localtime()
    inicio = timezone.make_aware(
        datetime.combine(reserva.data_reserva, reserva.hora_inicio),
        timezone.get_current_timezone(),
    )
    return agora >= inicio
