"""Agenda (disponibilidade do médico) e agendamentos (paciente em um horário)."""
import calendar
import sqlite3
from datetime import date, datetime, timedelta

from ..database import conexao
from ..utils import ErroNegocio, PlanoNaoAtendido, hora_valida
from . import medicos as svc_medicos

STATUS_ATIVOS = ("AGENDADO", "REALIZADO", "FALTOU")


# ---------- disponibilidade do médico ----------
def _slots(inicio, fim, duracao, pausa=None):
    t0, t1 = datetime.strptime(inicio, "%H:%M"), datetime.strptime(fim, "%H:%M")
    if t1 <= t0:
        raise ErroNegocio("O horário final deve ser maior que o inicial.")
    if duracao < 5:
        raise ErroNegocio("Duração mínima de 5 minutos.")
    p0 = p1 = None
    if pausa:
        p0, p1 = (datetime.strptime(hora_valida(x), "%H:%M") for x in pausa)
    t, out = t0, []
    while t + timedelta(minutes=duracao) <= t1:
        fimslot = t + timedelta(minutes=duracao)
        if not (p0 and t < p1 and fimslot > p0):
            out.append((t.strftime("%H:%M"), fimslot.strftime("%H:%M")))
        t = fimslot
    return out


def gerar_horarios(medico_id, datas, inicio, fim, duracao, pausa=None):
    """Define a disponibilidade nas datas informadas, SUBSTITUINDO os horários livres que já existiam nelas.
    Horários que já têm paciente agendado são preservados, e novos horários que colidirem com eles são pulados.
    Datas passadas são ignoradas. Retorna a quantidade de horários criados."""
    inicio, fim = hora_valida(inicio), hora_valida(fim)
    slots = _slots(inicio, fim, int(duracao), pausa)
    hoje = date.today()
    criados = 0
    with conexao() as c:
        for d in datas:
            if d < hoje:
                continue
            dia = d.isoformat()
            # 1) apaga agendamentos já cancelados (sem atendimento) dos horários do dia
            c.execute("""DELETE FROM agendamentos WHERE status='CANCELADO'
                           AND id NOT IN (SELECT agendamento_id FROM atendimentos WHERE agendamento_id IS NOT NULL)
                           AND horario_id IN (SELECT id FROM horarios WHERE medico_id=? AND data=?)""", (medico_id, dia))
            # 2) apaga os horários do dia que não têm nenhum agendamento ativo
            c.execute("DELETE FROM horarios WHERE medico_id=? AND data=? "
                      "AND id NOT IN (SELECT horario_id FROM agendamentos)", (medico_id, dia))
            # 3) o que sobrou está ocupado; cria os novos horários sem sobrepor
            mantidos = c.execute("SELECT hora_inicio, hora_fim FROM horarios WHERE medico_id=? AND data=?", (medico_id, dia)).fetchall()
            for hi, hf in slots:
                if any(hi < m["hora_fim"] and hf > m["hora_inicio"] for m in mantidos):
                    continue
                c.execute("INSERT INTO horarios (medico_id,data,hora_inicio,hora_fim) VALUES (?,?,?,?)", (medico_id, dia, hi, hf))
                criados += 1
    return criados


def gerar_mes(medico_id, ano, mes, dias_semana, inicio, fim, duracao, pausa=None):
    """dias_semana: conjunto com 0=segunda ... 6=domingo."""
    if not dias_semana:
        raise ErroNegocio("Selecione ao menos um dia da semana.")
    ult = calendar.monthrange(ano, mes)[1]
    datas = [date(ano, mes, d) for d in range(1, ult + 1) if date(ano, mes, d).weekday() in dias_semana]
    return gerar_horarios(medico_id, datas, inicio, fim, duracao, pausa)


def remover_horario(horario_id):
    with conexao() as c:
        ocupado = c.execute("SELECT 1 FROM agendamentos WHERE horario_id=? AND status<>'CANCELADO'", (horario_id,)).fetchone()
        if ocupado:
            raise ErroNegocio("Horário já possui paciente agendado. Cancele o agendamento primeiro.")
        c.execute("DELETE FROM agendamentos WHERE horario_id=?", (horario_id,))  # só cancelados
        c.execute("DELETE FROM horarios WHERE id=?", (horario_id,))


def listar_horarios(medico_id, de, ate, somente_livres=False):
    """de/ate: objetos date."""
    q = """SELECT h.id, h.data, h.hora_inicio, h.hora_fim, a.id AS agendamento_id, a.status, p.nome AS paciente
           FROM horarios h
           LEFT JOIN agendamentos a ON a.horario_id=h.id AND a.status<>'CANCELADO'
           LEFT JOIN pacientes p ON p.id=a.paciente_id
           WHERE h.medico_id=? AND h.data BETWEEN ? AND ?"""
    if somente_livres:
        q += " AND a.id IS NULL"
    q += " ORDER BY h.data, h.hora_inicio"
    with conexao() as c:
        return [dict(r) for r in c.execute(q, (medico_id, de.isoformat(), ate.isoformat()))]


# ---------- agendamento ----------
def agendar(horario_id, paciente_id, criado_por=None, obs="", aceitar_particular=False):
    with conexao() as c:
        h = c.execute("SELECT * FROM horarios WHERE id=?", (horario_id,)).fetchone()
        pac = c.execute("SELECT * FROM pacientes WHERE id=?", (paciente_id,)).fetchone()
    if not h or not pac:
        raise ErroNegocio("Horário ou paciente não encontrado.")
    if datetime.strptime(f"{h['data']} {h['hora_inicio']}", "%Y-%m-%d %H:%M") < datetime.now():
        raise ErroNegocio("Não é possível agendar em horário que já passou.")
    tipo, plano = "PARTICULAR", None
    if pac["tem_plano"]:
        if pac["plano"] in svc_medicos.planos_do_medico(h["medico_id"]):
            tipo, plano = "CONVENIO", pac["plano"]
        elif not aceitar_particular:
            raise PlanoNaoAtendido(f"O médico não atende o plano '{pac['plano']}'.")
    try:
        with conexao() as c:
            return c.execute("INSERT INTO agendamentos (horario_id,paciente_id,tipo,plano,obs,criado_por) VALUES (?,?,?,?,?,?)",
                             (horario_id, paciente_id, tipo, plano, obs, criado_por)).lastrowid
    except sqlite3.IntegrityError:
        raise ErroNegocio("Esse horário acabou de ser ocupado por outro agendamento.")


def alterar_status(agendamento_id, status):
    with conexao() as c:
        c.execute("UPDATE agendamentos SET status=? WHERE id=?", (status, agendamento_id))


def cancelar(agendamento_id):
    alterar_status(agendamento_id, "CANCELADO")


def listar_agendamentos(medico_id=None, de=None, ate=None, status=None):
    q = """SELECT a.id, a.status, a.tipo, a.plano, a.obs, a.paciente_id, h.medico_id, h.data, h.hora_inicio,
                  p.nome AS paciente, m.nome AS medico
           FROM agendamentos a JOIN horarios h ON h.id=a.horario_id
           JOIN pacientes p ON p.id=a.paciente_id JOIN medicos m ON m.id=h.medico_id WHERE 1=1"""
    args = []
    if medico_id:
        q += " AND h.medico_id=?"; args.append(medico_id)
    if de:
        q += " AND h.data>=?"; args.append(de.isoformat())
    if ate:
        q += " AND h.data<=?"; args.append(ate.isoformat())
    if status:
        q += " AND a.status=?"; args.append(status)
    q += " ORDER BY h.data, h.hora_inicio"
    with conexao() as c:
        return [dict(r) for r in c.execute(q, args)]


def obter_horario(horario_id):
    with conexao() as c:
        r = c.execute("SELECT * FROM horarios WHERE id=?", (horario_id,)).fetchone()
    return dict(r) if r else None


def obter_agendamento(agendamento_id):
    with conexao() as c:
        r = c.execute("SELECT a.*, h.medico_id, h.data, h.hora_inicio FROM agendamentos a "
                      "JOIN horarios h ON h.id=a.horario_id WHERE a.id=?", (agendamento_id,)).fetchone()
    return dict(r) if r else None