import hashlib
import hmac
import os
import re
from datetime import datetime


class ErroNegocio(Exception):
    """Erro de regra de negócio (mensagem pode ser exibida ao usuário)."""


class PlanoNaoAtendido(ErroNegocio):
    """Paciente tem plano que o médico não atende."""


def so_digitos(s):
    return re.sub(r"\D", "", s or "")


def cpf_valido(cpf):
    c = so_digitos(cpf)
    if len(c) != 11 or c == c[0] * 11:
        return False
    for n in (9, 10):
        soma = sum(int(c[i]) * (n + 1 - i) for i in range(n))
        if (soma * 10 % 11) % 10 != int(c[n]):
            return False
    return True


def formatar_cpf(cpf):
    c = so_digitos(cpf)
    return f"{c[:3]}.{c[3:6]}.{c[6:9]}-{c[9:]}" if len(c) == 11 else cpf or ""


def hash_senha(senha, salt=None):
    salt = salt or os.urandom(16).hex()
    h = hashlib.pbkdf2_hmac("sha256", senha.encode(), bytes.fromhex(salt), 200_000).hex()
    return salt, h


def verificar_senha(senha, salt, hash_esperado):
    _, h = hash_senha(senha, salt)
    return hmac.compare_digest(h, hash_esperado)


def data_br(iso):
    return datetime.strptime(iso, "%Y-%m-%d").strftime("%d/%m/%Y") if iso else ""


def data_iso(br):
    try:
        return datetime.strptime(br.strip(), "%d/%m/%Y").strftime("%Y-%m-%d")
    except ValueError:
        raise ErroNegocio("Data inválida. Use o formato dd/mm/aaaa.")


def hora_valida(h):
    try:
        return datetime.strptime(h.strip(), "%H:%M").strftime("%H:%M")
    except ValueError:
        raise ErroNegocio("Hora inválida. Use o formato HH:MM.")
