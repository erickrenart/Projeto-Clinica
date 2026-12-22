import sqlite3

from ..database import conexao
from ..storage import armazenamento
from ..utils import ErroNegocio, cpf_valido, so_digitos


def _validar(d):
    if not (d.get("nome") or "").strip():
        raise ErroNegocio("Informe o nome do paciente.")
    if not cpf_valido(d.get("cpf")):
        raise ErroNegocio("CPF inválido.")
    if d.get("tem_plano"):
        if not (d.get("plano") or "").strip() or not (d.get("carteirinha") or "").strip():
            raise ErroNegocio("Informe o plano e o número da carteirinha.")


def salvar(d, id=None, rg_origem=None, carteirinha_origem=None):
    """Cria (id=None) ou atualiza. rg_origem/carteirinha_origem: caminho do arquivo escolhido."""
    _validar(d)
    tem = 1 if d.get("tem_plano") else 0
    vals = (d["nome"].strip(), (d.get("endereco") or "").strip(), so_digitos(d["cpf"]), (d.get("rg") or "").strip(),
            tem, (d.get("plano") or "").strip() if tem else None, (d.get("carteirinha") or "").strip() if tem else None)
    try:
        with conexao() as c:
            if id is None:
                id = c.execute("INSERT INTO pacientes (nome,endereco,cpf,rg,tem_plano,plano,carteirinha) VALUES (?,?,?,?,?,?,?)", vals).lastrowid
            else:
                c.execute("UPDATE pacientes SET nome=?,endereco=?,cpf=?,rg=?,tem_plano=?,plano=?,carteirinha=? WHERE id=?", vals + (id,))
            atual = c.execute("SELECT foto_rg, foto_carteirinha FROM pacientes WHERE id=?", (id,)).fetchone()
            if rg_origem:
                nova = armazenamento.salvar(rg_origem, "pacientes", f"{id}_rg")
                armazenamento.remover(atual["foto_rg"])
                c.execute("UPDATE pacientes SET foto_rg=? WHERE id=?", (nova, id))
            if carteirinha_origem and tem:
                nova = armazenamento.salvar(carteirinha_origem, "pacientes", f"{id}_carteirinha")
                armazenamento.remover(atual["foto_carteirinha"])
                c.execute("UPDATE pacientes SET foto_carteirinha=? WHERE id=?", (nova, id))
        return id
    except sqlite3.IntegrityError:
        raise ErroNegocio("Já existe um paciente com esse CPF.")


def obter(id):
    with conexao() as c:
        r = c.execute("SELECT * FROM pacientes WHERE id=?", (id,)).fetchone()
    return dict(r) if r else None


def listar(busca=""):
    b = f"%{(busca or '').strip()}%"
    with conexao() as c:
        return [dict(r) for r in c.execute(
            "SELECT * FROM pacientes WHERE nome LIKE ? OR cpf LIKE ? ORDER BY nome", (b, f"%{so_digitos(busca) or busca}%" if busca else b))]


def anexar_documento(id, tipo, origem):
    """tipo: 'rg' ou 'carteirinha'. origem: caminho do arquivo já recebido."""
    if tipo not in ("rg", "carteirinha"):
        raise ErroNegocio("Tipo de documento inválido.")
    p = obter(id)
    if not p:
        raise ErroNegocio("Paciente não encontrado.")
    if tipo == "carteirinha" and not p["tem_plano"]:
        raise ErroNegocio("Este paciente não possui plano de saúde cadastrado.")
    campo = "foto_rg" if tipo == "rg" else "foto_carteirinha"
    nova = armazenamento.salvar(origem, "pacientes", f"{id}_{tipo}")
    armazenamento.remover(p[campo])
    with conexao() as c:
        c.execute(f"UPDATE pacientes SET {campo}=? WHERE id=?", (nova, id))


def caminho_documento(id, tipo):
    p = obter(id)
    campo = "foto_rg" if tipo == "rg" else "foto_carteirinha" if tipo == "carteirinha" else None
    if not p or not campo or not p[campo]:
        return None
    return armazenamento.caminho(p[campo])


def excluir(id):
    """Exclui o paciente e as fotos. Bloqueia se houver prontuário ou consultas que precisam ser mantidas."""
    p = obter(id)
    if not p:
        raise ErroNegocio("Paciente não encontrado.")
    with conexao() as c:
        if c.execute("SELECT 1 FROM atendimentos WHERE paciente_id=?", (id,)).fetchone():
            raise ErroNegocio("Este paciente tem atendimentos registrados no prontuário, que devem ser mantidos. Não é possível excluir.")
        if c.execute("SELECT 1 FROM agendamentos WHERE paciente_id=? AND status<>'CANCELADO'", (id,)).fetchone():
            raise ErroNegocio("Este paciente tem consultas agendadas ou no histórico. Cancele as consultas agendadas antes de excluir.")
        c.execute("DELETE FROM agendamentos WHERE paciente_id=?", (id,))  # restam só os cancelados
        c.execute("DELETE FROM pacientes WHERE id=?", (id,))
    armazenamento.remover(p["foto_rg"])
    armazenamento.remover(p["foto_carteirinha"])