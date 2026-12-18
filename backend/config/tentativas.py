"""
Limite de senhas erradas por conta, usado no login do painel e no login
do cliente.

Duas contagens:
- por conta + IP: depois de POR_IP erros, aquele endereço fica bloqueado
  naquela conta por BLOQUEIO_MINUTOS (o prazo recomeça a cada erro);
- por conta, de qualquer IP: depois de POR_CONTA erros em JANELA_CONTA_MINUTOS,
  a conta não aceita mais tentativas até a janela acabar. Isso segura quem
  troca de IP a cada tentativa.

Assim um desconhecido que erra a senha de propósito bloqueia só o próprio
endereço; para travar a conta inteira ele precisa de muitos erros, e o
painel ainda deixa entrar quem está num aparelho confiável.
"""
import hashlib

from django.core.cache import cache

POR_IP = 5
BLOQUEIO_MINUTOS = 15
POR_CONTA = 30
JANELA_CONTA_MINUTOS = 60


def _hash(texto):
    return hashlib.sha256(texto.encode()).hexdigest()


def _chaves(tipo, conta, ip):
    conta = _hash(str(conta).strip().lower())
    return (
        f"login_falhas:{tipo}:{conta}:{_hash(str(ip or '-'))}",
        f"login_falhas:{tipo}:{conta}",
    )


def bloqueado(tipo, conta, ip, aparelho_confiavel=False):
    por_ip, por_conta = _chaves(tipo, conta, ip)

    if cache.get(por_ip, 0) >= POR_IP:
        return True

    if aparelho_confiavel:
        return False

    return cache.get(por_conta, 0) >= POR_CONTA


def contar_falha(tipo, conta, ip):
    """Conta o erro. Devolve quantos erros seguidos este IP tem na conta."""
    por_ip, por_conta = _chaves(tipo, conta, ip)

    falhas = cache.get(por_ip, 0) + 1
    cache.set(por_ip, falhas, BLOQUEIO_MINUTOS * 60)

    # A janela da conta não recomeça a cada erro: começa no primeiro.
    if not cache.add(por_conta, 1, JANELA_CONTA_MINUTOS * 60):
        try:
            cache.incr(por_conta)
        except ValueError:
            cache.set(por_conta, 1, JANELA_CONTA_MINUTOS * 60)

    return falhas


def limpar(tipo, conta, ip):
    """
    Senha certa: zera a contagem deste IP. A da conta continua: se não,
    cada entrada do dono daria mais chances a quem tenta adivinhar.
    """
    cache.delete(_chaves(tipo, conta, ip)[0])
