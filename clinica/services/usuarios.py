import sqlite3

from ..database import conexao
from ..utils import ErroNegocio, hash_senha, verificar_senha

PERFIS = ("ADMINISTRATIVO", "MEDICO")


def criar(login, senha, nome, perfil, medico_id=None):
    login = (login or "").strip().lower()
    if not login or not (nome or "").strip():
        raise ErroNegocio("Informe nome e login.")
    if perfil not in PERFIS:
        raise ErroNegocio("Perfil inválido.")
    if perfil == "MEDICO" and not medico_id:
        raise ErroNegocio("Usuário médico precisa estar vinculado a um médico cadastrado.")
    if perfil != "MEDICO":
        medico_id = None
    if len(senha or "") < 6:
        raise ErroNegocio("A senha deve ter pelo menos 6 caracteres.")
    salt, h = hash_senha(senha)
    try:
        with conexao() as c:
            return c.execute(
                "INSERT INTO usuarios (login,nome,perfil,medico_id,senha_salt,senha_hash) VALUES (?,?,?,?,?,?)",
                (login, nome.strip(), perfil, medico_id, salt, h)).lastrowid
    except sqlite3.IntegrityError:
        raise ErroNegocio("Já existe um usuário com esse login.")


def autenticar(login, senha):
    with conexao() as c:
        u = c.execute("SELECT * FROM usuarios WHERE login=? AND ativo=1", ((login or "").strip().lower(),)).fetchone()
    if u and verificar_senha(senha or "", u["senha_salt"], u["senha_hash"]):
        d = dict(u)
        d.pop("senha_salt"); d.pop("senha_hash")
        return d
    return None


def listar():
    with conexao() as c:
        return [dict(r) for r in c.execute(
            "SELECT u.id,u.login,u.nome,u.perfil,u.medico_id,u.ativo,m.nome AS medico "
            "FROM usuarios u LEFT JOIN medicos m ON m.id=u.medico_id ORDER BY u.nome")]


def atualizar(id, nome, perfil, medico_id=None):
    if perfil == "MEDICO" and not medico_id:
        raise ErroNegocio("Usuário médico precisa estar vinculado a um médico.")
    with conexao() as c:
        c.execute("UPDATE usuarios SET nome=?, perfil=?, medico_id=? WHERE id=?",
                  (nome.strip(), perfil, medico_id if perfil == "MEDICO" else None, id))


def definir_ativo(id, ativo):
    with conexao() as c:
        if not ativo:
            admins = c.execute("SELECT COUNT(*) FROM usuarios WHERE perfil='ADMINISTRATIVO' AND ativo=1 AND id<>?", (id,)).fetchone()[0]
            alvo = c.execute("SELECT perfil FROM usuarios WHERE id=?", (id,)).fetchone()
            if alvo and alvo["perfil"] == "ADMINISTRATIVO" and admins == 0:
                raise ErroNegocio("Não é possível desativar o único administrativo ativo.")
        c.execute("UPDATE usuarios SET ativo=? WHERE id=?", (1 if ativo else 0, id))


def redefinir_senha(id, nova):
    if len(nova or "") < 6:
        raise ErroNegocio("A senha deve ter pelo menos 6 caracteres.")
    salt, h = hash_senha(nova)
    with conexao() as c:
        c.execute("UPDATE usuarios SET senha_salt=?, senha_hash=? WHERE id=?", (salt, h, id))


def garantir_admin_inicial():
    """Cria admin/admin123 se não existir nenhum usuário. TROQUE A SENHA no primeiro acesso."""
    with conexao() as c:
        existe = c.execute("SELECT COUNT(*) FROM usuarios").fetchone()[0]
    if not existe:
        criar("admin", "admin123", "Administrador", "ADMINISTRATIVO")
        return True
    return False


def alterar_propria_senha(id, atual, nova):
    with conexao() as c:
        u = c.execute("SELECT login FROM usuarios WHERE id=?", (id,)).fetchone()
    if not u or not autenticar(u["login"], atual):
        raise ErroNegocio("Senha atual incorreta.")
    redefinir_senha(id, nova)


def excluir(id):
    """Exclui o usuário. As consultas que ele agendou permanecem, apenas sem a indicação de quem agendou."""
    with conexao() as c:
        u = c.execute("SELECT perfil, ativo FROM usuarios WHERE id=?", (id,)).fetchone()
        if not u:
            raise ErroNegocio("Usuário não encontrado.")
        if u["perfil"] == "ADMINISTRATIVO" and u["ativo"]:
            outros = c.execute("SELECT COUNT(*) FROM usuarios WHERE perfil='ADMINISTRATIVO' AND ativo=1 AND id<>?", (id,)).fetchone()[0]
            if outros == 0:
                raise ErroNegocio("Não é possível excluir o único administrativo ativo.")
        c.execute("UPDATE agendamentos SET criado_por=NULL WHERE criado_por=?", (id,))
        c.execute("DELETE FROM usuarios WHERE id=?", (id,))