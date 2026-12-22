import sqlite3
from contextlib import contextmanager

from .config import BASE_DIR, DB_PATH, UPLOADS_DIR

SCHEMA = """
CREATE TABLE IF NOT EXISTS medicos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nome TEXT NOT NULL, endereco TEXT, cpf TEXT NOT NULL UNIQUE, rg TEXT,
    crm TEXT NOT NULL UNIQUE, ativo INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS medico_planos (
    medico_id INTEGER NOT NULL REFERENCES medicos(id) ON DELETE CASCADE,
    plano TEXT NOT NULL, PRIMARY KEY (medico_id, plano)
);
CREATE TABLE IF NOT EXISTS usuarios (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    login TEXT NOT NULL UNIQUE, nome TEXT NOT NULL,
    perfil TEXT NOT NULL CHECK (perfil IN ('ADMINISTRATIVO','MEDICO')),
    medico_id INTEGER REFERENCES medicos(id),
    senha_salt TEXT NOT NULL, senha_hash TEXT NOT NULL,
    ativo INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS pacientes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nome TEXT NOT NULL, endereco TEXT, cpf TEXT NOT NULL UNIQUE, rg TEXT,
    tem_plano INTEGER NOT NULL DEFAULT 0, plano TEXT, carteirinha TEXT,
    foto_rg TEXT, foto_carteirinha TEXT
);
CREATE TABLE IF NOT EXISTS horarios (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    medico_id INTEGER NOT NULL REFERENCES medicos(id),
    data TEXT NOT NULL, hora_inicio TEXT NOT NULL, hora_fim TEXT NOT NULL,
    UNIQUE (medico_id, data, hora_inicio)
);
CREATE TABLE IF NOT EXISTS agendamentos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    horario_id INTEGER NOT NULL REFERENCES horarios(id),
    paciente_id INTEGER NOT NULL REFERENCES pacientes(id),
    status TEXT NOT NULL DEFAULT 'AGENDADO' CHECK (status IN ('AGENDADO','CANCELADO','REALIZADO','FALTOU')),
    tipo TEXT NOT NULL DEFAULT 'PARTICULAR', plano TEXT, obs TEXT,
    criado_por INTEGER REFERENCES usuarios(id),
    criado_em TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
-- impede dois agendamentos ativos no mesmo horário (mesmo com concorrência)
CREATE UNIQUE INDEX IF NOT EXISTS ux_agendamento_ativo
    ON agendamentos(horario_id) WHERE status <> 'CANCELADO';
CREATE TABLE IF NOT EXISTS atendimentos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    medico_id INTEGER NOT NULL REFERENCES medicos(id),
    paciente_id INTEGER NOT NULL REFERENCES pacientes(id),
    agendamento_id INTEGER REFERENCES agendamentos(id),
    status TEXT NOT NULL DEFAULT 'ABERTO' CHECK (status IN ('ABERTO','FINALIZADO')),
    inicio TEXT NOT NULL DEFAULT (datetime('now','localtime')), fim TEXT,
    queixa TEXT, anotacoes TEXT, diagnostico TEXT, prescricao TEXT
);
"""


@contextmanager
def conexao():
    """Abre conexão; faz commit ao sair (ou rollback em caso de erro)."""
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys = ON")
    try:
        yield c
        c.commit()
    except Exception:
        c.rollback()
        raise
    finally:
        c.close()


def init_db():
    BASE_DIR.mkdir(parents=True, exist_ok=True)
    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    with conexao() as c:
        c.executescript(SCHEMA)
