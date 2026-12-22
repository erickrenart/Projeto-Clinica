import sqlite3

from ..database import conexao
from ..utils import ErroNegocio, cpf_valido, so_digitos


def salvar(d, planos, id=None):
    """planos: lista de nomes de planos atendidos."""
    if not (d.get("nome") or "").strip():
        raise ErroNegocio("Informe o nome do médico.")
    if not cpf_valido(d.get("cpf")):
        raise ErroNegocio("CPF inválido.")
    if not (d.get("crm") or "").strip():
        raise ErroNegocio("Informe o CRM.")
    planos = sorted({p.strip() for p in planos if p.strip()})
    vals = (d["nome"].strip(), (d.get("endereco") or "").strip(), so_digitos(d["cpf"]), (d.get("rg") or "").strip(), d["crm"].strip())
    try:
        with conexao() as c:
            if id is None:
                id = c.execute("INSERT INTO medicos (nome,endereco,cpf,rg,crm) VALUES (?,?,?,?,?)", vals).lastrowid
            else:
                c.execute("UPDATE medicos SET nome=?,endereco=?,cpf=?,rg=?,crm=? WHERE id=?", vals + (id,))
            c.execute("DELETE FROM medico_planos WHERE medico_id=?", (id,))
            c.executemany("INSERT INTO medico_planos VALUES (?,?)", [(id, p) for p in planos])
        return id
    except sqlite3.IntegrityError:
        raise ErroNegocio("Já existe médico com esse CPF ou CRM.")


def planos_do_medico(id):
    with conexao() as c:
        return [r[0] for r in c.execute("SELECT plano FROM medico_planos WHERE medico_id=? ORDER BY plano", (id,))]


def obter(id):
    with conexao() as c:
        r = c.execute("SELECT * FROM medicos WHERE id=?", (id,)).fetchone()
    if not r:
        return None
    d = dict(r)
    d["planos"] = planos_do_medico(id)
    return d


def listar(somente_ativos=True):
    with conexao() as c:
        q = "SELECT * FROM medicos" + (" WHERE ativo=1" if somente_ativos else "") + " ORDER BY nome"
        rows = [dict(r) for r in c.execute(q)]
    for r in rows:
        r["planos"] = planos_do_medico(r["id"])
    return rows


def definir_ativo(id, ativo):
    with conexao() as c:
        c.execute("UPDATE medicos SET ativo=? WHERE id=?", (1 if ativo else 0, id))


def excluir(id):
    """Exclui o médico. Bloqueia se houver usuário vinculado, prontuário ou consultas ativas."""
    if not obter(id):
        raise ErroNegocio("Médico não encontrado.")
    with conexao() as c:
        if c.execute("SELECT 1 FROM usuarios WHERE medico_id=?", (id,)).fetchone():
            raise ErroNegocio("Há um usuário de login vinculado a este médico. Desative o usuário e use 'Inativar médico' em vez de excluir.")
        if c.execute("SELECT 1 FROM atendimentos WHERE medico_id=?", (id,)).fetchone():
            raise ErroNegocio("Este médico tem atendimentos registrados no prontuário, que devem ser mantidos. Use 'Inativar médico'.")
        if c.execute("SELECT 1 FROM agendamentos a JOIN horarios h ON h.id=a.horario_id "
                     "WHERE h.medico_id=? AND a.status<>'CANCELADO'", (id,)).fetchone():
            raise ErroNegocio("Este médico tem consultas agendadas ou no histórico. Cancele as agendadas ou use 'Inativar médico'.")
        c.execute("DELETE FROM agendamentos WHERE horario_id IN (SELECT id FROM horarios WHERE medico_id=?)", (id,))
        c.execute("DELETE FROM horarios WHERE medico_id=?", (id,))
        c.execute("DELETE FROM medicos WHERE id=?", (id,))  # planos saem por ON DELETE CASCADE