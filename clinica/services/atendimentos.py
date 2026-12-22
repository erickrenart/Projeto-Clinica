from ..database import conexao
from ..utils import ErroNegocio
from . import agenda


def abrir(medico_id, paciente_id, agendamento_id=None):
    """Abre (ou retoma, se já aberto) o atendimento de um paciente."""
    with conexao() as c:
        if agendamento_id:
            ex = c.execute("SELECT id FROM atendimentos WHERE agendamento_id=?", (agendamento_id,)).fetchone()
            if ex:
                return ex["id"]
        return c.execute("INSERT INTO atendimentos (medico_id,paciente_id,agendamento_id) VALUES (?,?,?)",
                         (medico_id, paciente_id, agendamento_id)).lastrowid


def obter(id):
    with conexao() as c:
        r = c.execute("SELECT * FROM atendimentos WHERE id=?", (id,)).fetchone()
    return dict(r) if r else None


def salvar(id, queixa="", anotacoes="", diagnostico="", prescricao=""):
    a = obter(id)
    if not a:
        raise ErroNegocio("Atendimento não encontrado.")
    if a["status"] == "FINALIZADO":
        raise ErroNegocio("Atendimento já finalizado; não pode ser alterado.")
    with conexao() as c:
        c.execute("UPDATE atendimentos SET queixa=?,anotacoes=?,diagnostico=?,prescricao=? WHERE id=?",
                  (queixa, anotacoes, diagnostico, prescricao, id))


def finalizar(id, **campos):
    salvar(id, **campos)
    a = obter(id)
    with conexao() as c:
        c.execute("UPDATE atendimentos SET status='FINALIZADO', fim=datetime('now','localtime') WHERE id=?", (id,))
    if a["agendamento_id"]:
        agenda.alterar_status(a["agendamento_id"], "REALIZADO")


def historico_paciente(paciente_id):
    with conexao() as c:
        return [dict(r) for r in c.execute(
            "SELECT a.*, m.nome AS medico FROM atendimentos a JOIN medicos m ON m.id=a.medico_id "
            "WHERE a.paciente_id=? ORDER BY a.inicio DESC", (paciente_id,))]
