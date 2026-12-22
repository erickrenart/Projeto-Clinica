"""Teste ponta a ponta da API e das permissões. Uso: python testes_api.py"""
import os, tempfile
os.environ["CLINICA_DATA"] = tempfile.mkdtemp()
from datetime import date, timedelta
from fastapi.testclient import TestClient
from clinica.api import app

amanha = date.today() + timedelta(days=1)
with TestClient(app) as adm, TestClient(app) as med, TestClient(app) as anon:
    assert anon.get("/api/pacientes").status_code == 401
    assert anon.get("/").status_code == 200 and "Content-Security-Policy" in anon.get("/").headers
    assert adm.post("/api/login", json={"login": "admin", "senha": "x"}).status_code == 401
    assert adm.post("/api/login", json={"login": "admin", "senha": "admin123"}).status_code == 200

    m = adm.post("/api/medicos", json={"nome": "Dra. Ana", "cpf": "529.982.247-25", "crm": "1-PR", "planos": ["Unimed"]}).json()["id"]
    assert adm.post("/api/usuarios", json={"login": "ana", "senha": "senha123", "nome": "Ana", "perfil": "MEDICO", "medico_id": m}).status_code == 200
    p1 = adm.post("/api/pacientes", json={"nome": "João", "cpf": "111.444.777-35", "tem_plano": True, "plano": "Unimed", "carteirinha": "9"}).json()["id"]
    p2 = adm.post("/api/pacientes", json={"nome": "Maria", "cpf": "390.533.447-05", "tem_plano": True, "plano": "Outro", "carteirinha": "1"}).json()["id"]
    assert adm.post("/api/pacientes", json={"nome": "X", "cpf": "123"}).status_code == 400
    assert adm.post("/api/pacientes", json={"nome": "X"}).status_code == 422
    r = adm.post(f"/api/pacientes/{p1}/documentos/rg", files={"arquivo": ("rg.png", b"\x89PNG....", "image/png")}); assert r.status_code == 200, r.text
    assert adm.get(f"/api/pacientes/{p1}/documentos/rg").content.startswith(b"\x89PNG")
    assert adm.post(f"/api/pacientes/{p1}/documentos/rg", files={"arquivo": ("x.exe", b"MZ", "application/octet-stream")}).status_code == 400

    assert med.post("/api/login", json={"login": "ana", "senha": "senha123"}).status_code == 200
    for url in ("/api/pacientes", "/api/usuarios"): assert med.get(url).status_code == 403
    assert adm.get(f"/api/pacientes/{p1}/historico").status_code == 403   # admin não vê prontuário

    r = med.post("/api/agenda/gerar-datas", json={"datas": [amanha.isoformat()], "inicio": "08:00", "fim": "10:00", "duracao": 30})
    assert r.json()["criados"] == 4, r.text
    assert med.get("/api/agenda/horarios", params={"medico_id": m + 1, "de": amanha.isoformat(), "ate": amanha.isoformat()}).status_code == 403
    hs = adm.get("/api/agenda/horarios", params={"medico_id": m, "de": amanha.isoformat(), "ate": amanha.isoformat(), "livres": True}).json()
    assert len(hs) == 4
    assert med.post("/api/agendamentos", json={"horario_id": hs[0]["id"], "paciente_id": p1}).status_code == 403
    ag = adm.post("/api/agendamentos", json={"horario_id": hs[0]["id"], "paciente_id": p1}).json()["id"]
    r = adm.post("/api/agendamentos", json={"horario_id": hs[1]["id"], "paciente_id": p2}); assert r.status_code == 409 and r.json()["codigo"] == "PLANO_NAO_ATENDIDO"
    assert adm.post("/api/agendamentos", json={"horario_id": hs[1]["id"], "paciente_id": p2, "aceitar_particular": True}).status_code == 200
    assert adm.post("/api/agendamentos", json={"horario_id": hs[0]["id"], "paciente_id": p2, "aceitar_particular": True}).status_code == 400

    a = med.post("/api/atendimentos", json={"agendamento_id": ag}).json(); assert a["paciente"] == "João"
    assert med.put(f"/api/atendimentos/{a['id']}", json={"queixa": "dor"}).status_code == 200
    assert adm.get(f"/api/atendimentos/{a['id']}").status_code == 403
    assert med.post(f"/api/atendimentos/{a['id']}/finalizar", json={"queixa": "dor", "diagnostico": "ok"}).json()["status"] == "FINALIZADO"
    assert med.put(f"/api/atendimentos/{a['id']}", json={"queixa": "x"}).status_code == 400
    assert len(med.get(f"/api/pacientes/{p1}/historico").json()) == 1
    assert med.get("/api/agendamentos", params={"de": amanha.isoformat(), "ate": amanha.isoformat()}).json()[0]["status"] == "REALIZADO"

    assert adm.put("/api/me/senha", json={"atual": "errada", "nova": "novasenha1"}).status_code == 400
    assert adm.put("/api/me/senha", json={"atual": "admin123", "nova": "novasenha1"}).status_code == 200
    uid = [u for u in adm.get("/api/usuarios").json() if u["login"] == "ana"][0]["id"]
    adm.post(f"/api/usuarios/{uid}/ativo", json={"ativo": False})
    assert med.get("/api/me").status_code == 401   # sessão derrubada ao desativar
print("API OK")
