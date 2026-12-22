# Gestão de Consultório — versão web (FastAPI + front-end em JavaScript puro)

## Como rodar
    pip install -r requirements.txt
    python run_web.py
Abre em http://127.0.0.1:8000 (acessível só neste computador). Primeiro acesso: usuário `admin`, senha `admin123`
(troque em "Alterar senha", no canto do menu lateral). Dados em `./dados` (banco `clinica.db` e fotos em `uploads/`).
Testes: `python testes_servicos.py` e `python testes_api.py`.

## Perfis
- **Administrativo:** Agendamentos, Pacientes, Médicos, Agenda dos médicos, Usuários.
- **Médico:** Atendimento (prontuário) e Minha agenda. Só o médico acessa prontuários; o administrativo recebe 403 na API.

## Estrutura
    run_web.py            inicia o servidor local
    clinica/api.py        rotas, sessão (cookie HttpOnly), permissões por perfil
    clinica/services/     regras de negócio (mesmas da versão desktop)
    clinica/database.py   schema SQLite
    clinica/storage.py    upload de arquivos (disco local; trocar por S3/GCS é só reescrever esta classe)
    clinica/static/       front-end (index.html, style.css, app.js), sem dependências e sem internet

## Caminho para a nuvem
1. Banco: trocar SQLite por PostgreSQL em `database.py` (SQL usado é simples; ajustar `INSERT OR IGNORE` e `datetime('now')`).
2. Arquivos: nova classe em `storage.py` com `salvar/caminho/remover` apontando para um bucket privado (entregar via URL assinada).
3. Sessões: hoje ficam em memória (reiniciar o servidor desloga todos). Em produção, usar Redis ou tabela no banco.
4. Rodar atrás de HTTPS e marcar o cookie como `secure=True` em `api.py`; trocar a senha do admin; definir backup.
5. LGPD: dados de saúde são sensíveis — criptografia em repouso, log de auditoria de acesso ao prontuário e política de retenção.
