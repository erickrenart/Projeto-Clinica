"""API web (FastAPI). Toda autorização por perfil acontece aqui; as regras de negócio ficam em services/."""
import os
import secrets
import tempfile
import time
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path
from typing import Optional

from fastapi import Depends, FastAPI, HTTPException, Request, Response, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .database import init_db
from .services import agenda as svc_ag
from .services import atendimentos as svc_at
from .services import medicos as svc_med
from .services import pacientes as svc_pac
from .services import usuarios as svc_usr
from .utils import ErroNegocio, PlanoNaoAtendido

STATIC = Path(__file__).parent / "static"
TTL_SESSAO = 8 * 3600
MAX_UPLOAD = 10 * 1024 * 1024
SESSOES: dict = {}        # token -> {"usuario": {...}, "expira": ts}
FALHAS: dict = {}         # (ip, login) -> [timestamps]


@asynccontextmanager
async def lifespan(app):
    init_db()
    svc_usr.garantir_admin_inicial()
    yield


app = FastAPI(title="Gestão de Consultório", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


# ---------- erros e cabeçalhos de segurança ----------
@app.exception_handler(PlanoNaoAtendido)
async def _plano(request, exc):
    return JSONResponse({"detail": str(exc), "codigo": "PLANO_NAO_ATENDIDO"}, status_code=409)


@app.exception_handler(ErroNegocio)
async def _negocio(request, exc):
    return JSONResponse({"detail": str(exc)}, status_code=400)


@app.exception_handler(RequestValidationError)
async def _validacao(request, exc):
    campos = ", ".join(sorted({str(e["loc"][-1]) for e in exc.errors()}))
    return JSONResponse({"detail": f"Dados inválidos ou ausentes: {campos}."}, status_code=422)


@app.middleware("http")
async def cabecalhos(request: Request, call_next):
    resp = await call_next(request)
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Referrer-Policy"] = "no-referrer"
    if request.url.path.startswith("/api"):
        resp.headers["Cache-Control"] = "no-store"
    else:
        resp.headers["Content-Security-Policy"] = ("default-src 'self'; img-src 'self' data:; object-src 'none'; "
                                                   "frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
    return resp


# ---------- sessão e permissões ----------
def usuario_atual(request: Request):
    s = SESSOES.get(request.cookies.get("sessao", ""))
    if not s or s["expira"] < time.time():
        raise HTTPException(401, "Sessão expirada. Entre novamente.")
    s["expira"] = time.time() + TTL_SESSAO
    return s["usuario"]


def exige(perfil):
    def dep(u=Depends(usuario_atual)):
        if u["perfil"] != perfil:
            raise HTTPException(403, "Seu perfil não tem acesso a esta função.")
        return u
    return dep


admin = Depends(exige("ADMINISTRATIVO"))
medico = Depends(exige("MEDICO"))
logado = Depends(usuario_atual)


def encerrar_sessoes(usuario_id):
    for t in [t for t, s in SESSOES.items() if s["usuario"]["id"] == usuario_id]:
        SESSOES.pop(t, None)


def _medico_alvo(u, medico_id):
    """Médico só enxerga a própria agenda; administrativo escolhe o médico."""
    if u["perfil"] == "MEDICO":
        if medico_id and medico_id != u["medico_id"]:
            raise HTTPException(403, "Você só pode acessar a sua própria agenda.")
        return u["medico_id"]
    if not medico_id:
        raise ErroNegocio("Selecione o médico.")
    return medico_id


# ---------- autenticação ----------
class LoginIn(BaseModel):
    login: str
    senha: str


class SenhaIn(BaseModel):
    atual: str
    nova: str


@app.post("/api/login")
def login(d: LoginIn, request: Request, response: Response):
    chave = (request.client.host if request.client else "?", d.login.strip().lower())
    agora = time.time()
    FALHAS[chave] = [t for t in FALHAS.get(chave, []) if agora - t < 300]
    if len(FALHAS[chave]) >= 5:
        raise HTTPException(429, "Muitas tentativas. Aguarde alguns minutos.")
    u = svc_usr.autenticar(d.login, d.senha)
    if not u:
        FALHAS[chave].append(agora)
        raise HTTPException(401, "Login ou senha inválidos.")
    FALHAS.pop(chave, None)
    token = secrets.token_urlsafe(32)
    SESSOES[token] = {"usuario": u, "expira": agora + TTL_SESSAO}
    response.set_cookie("sessao", token, httponly=True, samesite="strict", max_age=TTL_SESSAO)
    return u


@app.post("/api/logout")
def logout(request: Request, response: Response):
    SESSOES.pop(request.cookies.get("sessao", ""), None)
    response.delete_cookie("sessao")
    return {"ok": True}


@app.get("/api/me")
def me(u=logado):
    return u


@app.put("/api/me/senha")
def alterar_senha(d: SenhaIn, u=logado):
    svc_usr.alterar_propria_senha(u["id"], d.atual, d.nova)
    return {"ok": True}


# ---------- pacientes ----------
class PacienteIn(BaseModel):
    nome: str
    cpf: str
    endereco: str = ""
    rg: str = ""
    tem_plano: bool = False
    plano: str = ""
    carteirinha: str = ""


@app.get("/api/pacientes/busca")
def buscar_pacientes(q: str = "", u=logado):
    """Busca enxuta (nome/CPF) usada por agendamento e atendimento."""
    return [{"id": p["id"], "nome": p["nome"], "cpf": p["cpf"], "tem_plano": p["tem_plano"], "plano": p["plano"]}
            for p in svc_pac.listar(q)[:30]]


@app.get("/api/pacientes")
def listar_pacientes(busca: str = "", u=admin):
    return svc_pac.listar(busca)


@app.get("/api/pacientes/{id}")
def obter_paciente(id: int, u=admin):
    p = svc_pac.obter(id)
    if not p:
        raise HTTPException(404, "Paciente não encontrado.")
    return p


@app.post("/api/pacientes")
def criar_paciente(d: PacienteIn, u=admin):
    return {"id": svc_pac.salvar(d.model_dump())}


@app.put("/api/pacientes/{id}")
def atualizar_paciente(id: int, d: PacienteIn, u=admin):
    if not svc_pac.obter(id):
        raise HTTPException(404, "Paciente não encontrado.")
    return {"id": svc_pac.salvar(d.model_dump(), id)}


@app.delete("/api/pacientes/{id}")
def excluir_paciente(id: int, u=admin):
    svc_pac.excluir(id)
    return {"ok": True}


@app.post("/api/pacientes/{id}/documentos/{tipo}")
async def enviar_documento(id: int, tipo: str, arquivo: UploadFile, u=admin):
    dados = await arquivo.read(MAX_UPLOAD + 1)
    if len(dados) > MAX_UPLOAD:
        raise ErroNegocio("Arquivo maior que 10 MB.")
    with tempfile.NamedTemporaryFile(suffix=Path(arquivo.filename or "").suffix, delete=False) as t:
        t.write(dados)
    try:
        svc_pac.anexar_documento(id, tipo, t.name)
    finally:
        os.unlink(t.name)
    return {"ok": True}


@app.get("/api/pacientes/{id}/documentos/{tipo}")
def ver_documento(id: int, tipo: str, u=admin):
    caminho = svc_pac.caminho_documento(id, tipo)
    if not caminho or not caminho.exists():
        raise HTTPException(404, "Nenhum arquivo anexado.")
    return FileResponse(caminho)


@app.get("/api/pacientes/{id}/historico")
def historico(id: int, u=medico):
    return svc_at.historico_paciente(id)


# ---------- médicos ----------
class MedicoIn(BaseModel):
    nome: str
    cpf: str
    crm: str
    endereco: str = ""
    rg: str = ""
    planos: list[str] = []


class AtivoIn(BaseModel):
    ativo: bool


@app.get("/api/medicos")
def listar_medicos(todos: bool = False, u=logado):
    if u["perfil"] == "MEDICO":
        return [svc_med.obter(u["medico_id"])]
    return svc_med.listar(somente_ativos=not todos)


@app.post("/api/medicos")
def criar_medico(d: MedicoIn, u=admin):
    return {"id": svc_med.salvar(d.model_dump(exclude={"planos"}), d.planos)}


@app.put("/api/medicos/{id}")
def atualizar_medico(id: int, d: MedicoIn, u=admin):
    return {"id": svc_med.salvar(d.model_dump(exclude={"planos"}), d.planos, id)}


@app.delete("/api/medicos/{id}")
def excluir_medico(id: int, u=admin):
    svc_med.excluir(id)
    return {"ok": True}


@app.post("/api/medicos/{id}/ativo")
def medico_ativo(id: int, d: AtivoIn, u=admin):
    svc_med.definir_ativo(id, d.ativo)
    return {"ok": True}


# ---------- usuários ----------
class UsuarioIn(BaseModel):
    login: str
    senha: str
    nome: str
    perfil: str
    medico_id: Optional[int] = None


class UsuarioUp(BaseModel):
    nome: str
    perfil: str
    medico_id: Optional[int] = None


class NovaSenhaIn(BaseModel):
    senha: str


@app.get("/api/usuarios")
def listar_usuarios(u=admin):
    return svc_usr.listar()


@app.post("/api/usuarios")
def criar_usuario(d: UsuarioIn, u=admin):
    return {"id": svc_usr.criar(d.login, d.senha, d.nome, d.perfil, d.medico_id)}


@app.put("/api/usuarios/{id}")
def atualizar_usuario(id: int, d: UsuarioUp, u=admin):
    svc_usr.atualizar(id, d.nome, d.perfil, d.medico_id)
    encerrar_sessoes(id)
    return {"ok": True}


@app.delete("/api/usuarios/{id}")
def excluir_usuario(id: int, u=admin):
    if id == u["id"]:
        raise ErroNegocio("Você não pode excluir o próprio usuário.")
    svc_usr.excluir(id)
    encerrar_sessoes(id)
    return {"ok": True}


@app.post("/api/usuarios/{id}/ativo")
def usuario_ativo(id: int, d: AtivoIn, u=admin):
    if id == u["id"] and not d.ativo:
        raise ErroNegocio("Você não pode desativar o próprio usuário.")
    svc_usr.definir_ativo(id, d.ativo)
    if not d.ativo:
        encerrar_sessoes(id)
    return {"ok": True}


@app.post("/api/usuarios/{id}/senha")
def usuario_senha(id: int, d: NovaSenhaIn, u=admin):
    svc_usr.redefinir_senha(id, d.senha)
    encerrar_sessoes(id)
    return {"ok": True}


# ---------- agenda (disponibilidade) ----------
class GerarMesIn(BaseModel):
    medico_id: Optional[int] = None
    ano: int
    mes: int
    dias_semana: list[int]
    inicio: str
    fim: str
    duracao: int
    pausa_inicio: str = ""
    pausa_fim: str = ""


class GerarDatasIn(BaseModel):
    medico_id: Optional[int] = None
    datas: list[date]
    inicio: str
    fim: str
    duracao: int
    pausa_inicio: str = ""
    pausa_fim: str = ""


def _pausa(d):
    return (d.pausa_inicio, d.pausa_fim) if d.pausa_inicio.strip() and d.pausa_fim.strip() else None


@app.get("/api/agenda/horarios")
def horarios(de: date, ate: date, medico_id: Optional[int] = None, livres: bool = False, u=logado):
    return svc_ag.listar_horarios(_medico_alvo(u, medico_id), de, ate, livres)


@app.post("/api/agenda/gerar-mes")
def gerar_mes(d: GerarMesIn, u=logado):
    mid = _medico_alvo(u, d.medico_id)
    if not 1 <= d.mes <= 12 or any(x not in range(7) for x in d.dias_semana):
        raise ErroNegocio("Mês ou dias da semana inválidos.")
    return {"criados": svc_ag.gerar_mes(mid, d.ano, d.mes, set(d.dias_semana), d.inicio, d.fim, d.duracao, _pausa(d))}


@app.post("/api/agenda/gerar-datas")
def gerar_datas(d: GerarDatasIn, u=logado):
    mid = _medico_alvo(u, d.medico_id)
    return {"criados": svc_ag.gerar_horarios(mid, d.datas, d.inicio, d.fim, d.duracao, _pausa(d))}


@app.delete("/api/agenda/horarios/{id}")
def remover_horario(id: int, u=logado):
    h = svc_ag.obter_horario(id)
    if not h:
        raise HTTPException(404, "Horário não encontrado.")
    _medico_alvo(u, h["medico_id"])
    svc_ag.remover_horario(id)
    return {"ok": True}


# ---------- agendamentos ----------
class AgendarIn(BaseModel):
    horario_id: int
    paciente_id: int
    obs: str = ""
    aceitar_particular: bool = False


@app.get("/api/agendamentos")
def listar_agendamentos(medico_id: Optional[int] = None, de: Optional[date] = None, ate: Optional[date] = None,
                        status: Optional[str] = None, u=logado):
    if u["perfil"] == "MEDICO":
        medico_id = _medico_alvo(u, medico_id)
    return svc_ag.listar_agendamentos(medico_id, de, ate, status)


@app.post("/api/agendamentos")
def agendar(d: AgendarIn, u=admin):
    return {"id": svc_ag.agendar(d.horario_id, d.paciente_id, u["id"], d.obs, d.aceitar_particular)}


def _ag_permitido(u, id):
    a = svc_ag.obter_agendamento(id)
    if not a:
        raise HTTPException(404, "Agendamento não encontrado.")
    _medico_alvo(u, a["medico_id"])
    return a


@app.post("/api/agendamentos/{id}/cancelar")
def cancelar(id: int, u=admin):
    _ag_permitido(u, id)
    svc_ag.cancelar(id)
    return {"ok": True}


@app.post("/api/agendamentos/{id}/falta")
def falta(id: int, u=logado):
    _ag_permitido(u, id)
    svc_ag.alterar_status(id, "FALTOU")
    return {"ok": True}


# ---------- atendimentos (somente perfil médico) ----------
class AbrirAtendimentoIn(BaseModel):
    paciente_id: Optional[int] = None
    agendamento_id: Optional[int] = None


class ProntuarioIn(BaseModel):
    queixa: str = ""
    anotacoes: str = ""
    diagnostico: str = ""
    prescricao: str = ""


def _atendimento_do_medico(id, u):
    a = svc_at.obter(id)
    if not a or a["medico_id"] != u["medico_id"]:
        raise HTTPException(404, "Atendimento não encontrado.")
    return a


@app.post("/api/atendimentos")
def abrir_atendimento(d: AbrirAtendimentoIn, u=medico):
    paciente_id = d.paciente_id
    if d.agendamento_id:
        ag = svc_ag.obter_agendamento(d.agendamento_id)
        if not ag or ag["medico_id"] != u["medico_id"]:
            raise HTTPException(404, "Agendamento não encontrado.")
        if ag["status"] == "CANCELADO":
            raise ErroNegocio("Este agendamento foi cancelado.")
        paciente_id = ag["paciente_id"]
    if not paciente_id or not svc_pac.obter(paciente_id):
        raise ErroNegocio("Selecione o paciente.")
    id = svc_at.abrir(u["medico_id"], paciente_id, d.agendamento_id)
    return {**svc_at.obter(id), "paciente": svc_pac.obter(paciente_id)["nome"]}


@app.get("/api/atendimentos/{id}")
def obter_atendimento(id: int, u=medico):
    return _atendimento_do_medico(id, u)


@app.put("/api/atendimentos/{id}")
def salvar_atendimento(id: int, d: ProntuarioIn, u=medico):
    _atendimento_do_medico(id, u)
    svc_at.salvar(id, **d.model_dump())
    return {"ok": True}


@app.post("/api/atendimentos/{id}/finalizar")
def finalizar_atendimento(id: int, d: ProntuarioIn, u=medico):
    _atendimento_do_medico(id, u)
    svc_at.finalizar(id, **d.model_dump())
    return svc_at.obter(id)


# ---------- front-end ----------
@app.get("/", include_in_schema=False)
def index():
    return FileResponse(STATIC / "index.html")


app.mount("/static", StaticFiles(directory=STATIC), name="static")