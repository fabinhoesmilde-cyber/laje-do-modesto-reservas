"""
Contato da laje no fim dos e-mails enviados ao cliente.

Os dados vêm de Configurações > Informações da Laje. Campo vazio não
aparece; sem nenhum dado, fica só o nome.
"""
from .models import ConfiguracaoReserva


def assinatura():
    config = ConfiguracaoReserva.objects.filter(pk=1).first()
    nome = (config.nome_laje if config else "") or "Laje do Modesto"

    linhas = ["", "--", nome]
    if config:
        if config.telefone:
            linhas.append(f"Telefone / WhatsApp: {config.telefone}")
        if config.email_contato:
            linhas.append(f"E-mail: {config.email_contato}")
        if config.endereco:
            linhas.append(f"Endereço: {config.endereco}")
    return "\n".join(linhas)


def com_assinatura(mensagem):
    return mensagem.rstrip() + "\n" + assinatura()
