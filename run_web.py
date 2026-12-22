"""Inicia o sistema em http://127.0.0.1:8000 (acessível apenas neste computador)."""
import socket
import sys
import threading
import time
import webbrowser

HOST, PORTA = "127.0.0.1", 8000
URL = f"http://{HOST}:{PORTA}"


def checar_dependencias():
    faltando = []
    for modulo, pacote in (("fastapi", "fastapi"), ("uvicorn", "uvicorn"), ("multipart", "python-multipart")):
        try:
            __import__(modulo)
        except ImportError:
            faltando.append(pacote)
    if faltando:
        print(f"\nFaltam bibliotecas: {', '.join(faltando)}")
        print(f"Instale com:\n  {sys.executable} -m pip install -r requirements.txt\n")
        sys.exit(1)


def porta_em_uso():
    with socket.socket() as s:
        return s.connect_ex((HOST, PORTA)) == 0


def abrir_navegador_quando_pronto():
    for _ in range(60):  # espera até ~15 s o servidor responder
        if porta_em_uso():
            webbrowser.open(URL)
            return
        time.sleep(0.25)


if __name__ == "__main__":
    checar_dependencias()
    if porta_em_uso():
        print(f"\nA porta {PORTA} já está em uso. Se o sistema já está aberto em outro terminal, acesse {URL}.")
        print("Senão, feche o programa que usa a porta ou mude PORTA no início deste arquivo.\n")
        sys.exit(1)

    import uvicorn
    from clinica.api import app
    from clinica.database import init_db
    from clinica.services import usuarios

    init_db()
    if usuarios.garantir_admin_inicial():
        print("\n  Primeiro acesso -> usuário: admin | senha: admin123  (troque a senha em 'Alterar senha')")
    print(f"\n  Sistema rodando em {URL}\n  Deixe esta janela aberta enquanto usa o sistema. Para encerrar: Ctrl+C.\n")
    threading.Thread(target=abrir_navegador_quando_pronto, daemon=True).start()
    uvicorn.run(app, host=HOST, port=PORTA)
