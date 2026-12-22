"""Teste rápido da camada de regras (roda sem interface). Uso: python testes_servicos.py"""
import os, tempfile
os.environ["CLINICA_DATA"] = tempfile.mkdtemp()

from datetime import date, timedelta
from clinica.database import init_db
from clinica.services import usuarios, pacientes, medicos, agenda, atendimentos
from clinica.utils import ErroNegocio, PlanoNaoAtendido

init_db()
assert usuarios.garantir_admin_inicial()
assert usuarios.autenticar("admin", "admin123")
assert not usuarios.autenticar("admin", "errada")

mid = medicos.salvar({"nome": "Dra. Ana", "cpf": "529.982.247-25", "crm": "12345-PR"}, ["Unimed", "Bradesco"])
uid = usuarios.criar("ana", "senha123", "Dra. Ana", "MEDICO", mid)
try: usuarios.criar("x", "senha123", "X", "MEDICO"); assert False
except ErroNegocio: pass

try: pacientes.salvar({"nome": "Z", "cpf": "111.111.111-11"}); assert False
except ErroNegocio: pass
img = os.path.join(os.environ["CLINICA_DATA"], "rg.png"); open(img, "wb").write(b"x")
p1 = pacientes.salvar({"nome": "João", "cpf": "529.982.247-25".replace("25","25"), "tem_plano": True, "plano": "Unimed", "carteirinha": "999"}, rg_origem=img, carteirinha_origem=img)
assert pacientes.obter(p1)["foto_rg"].startswith("pacientes/")
p2 = pacientes.salvar({"nome": "Maria", "cpf": "111.444.777-35", "tem_plano": True, "plano": "SulAmérica", "carteirinha": "1"})

hoje = date.today()
amanha = hoje + timedelta(days=1)
n = agenda.gerar_mes(mid, amanha.year, amanha.month, {amanha.weekday()}, "08:00", "12:00", 30, pausa=("10:00", "10:30"))
print("horários criados no mês:", n)
assert agenda.gerar_horarios(mid, [amanha], "08:00", "09:00", 30) == 0  # duplicados ignorados
livres = agenda.listar_horarios(mid, amanha, amanha, somente_livres=True)
if not livres:
    agenda.gerar_horarios(mid, [amanha], "08:00", "12:00", 30, pausa=("10:00", "10:30"))
    livres = agenda.listar_horarios(mid, amanha, amanha, somente_livres=True)
assert len(livres) == 7, len(livres)
ag = agenda.agendar(livres[0]["id"], p1, uid)
try: agenda.agendar(livres[0]["id"], p2, uid, aceitar_particular=True); assert False
except ErroNegocio: pass
try: agenda.agendar(livres[1]["id"], p2, uid); assert False
except PlanoNaoAtendido: pass
ag2 = agenda.agendar(livres[1]["id"], p2, uid, aceitar_particular=True)
assert agenda.listar_agendamentos(medico_id=mid)[1]["tipo"] == "PARTICULAR"
try: agenda.remover_horario(livres[0]["id"]); assert False
except ErroNegocio: pass
agenda.cancelar(ag2); agenda.agendar(livres[1]["id"], p1, uid)  # horário liberado após cancelar

at = atendimentos.abrir(mid, p1, ag)
assert atendimentos.abrir(mid, p1, ag) == at
atendimentos.finalizar(at, queixa="dor", anotacoes="ok", diagnostico="x", prescricao="y")
assert agenda.listar_agendamentos(medico_id=mid)[0]["status"] == "REALIZADO"
try: atendimentos.salvar(at, queixa="mudar"); assert False
except ErroNegocio: pass
assert len(atendimentos.historico_paciente(p1)) == 1
print("TUDO OK")
