"""Lançador do painel (usado por "Abrir painel.command" e "Abrir painel.bat").

    python abrir_painel.py [caminho-da-tela]

- Painel fechado: sobe o servidor (revisao.py --abrir) e abre o navegador.
- Painel aberto e na versão do disco: só abre o navegador.
- Painel aberto numa versão ANTIGA (pacote novo copiado por cima, ou atualização do GitHub): encerra o servidor
  antigo e sobe o novo, para que o código novo realmente rode. Se houver coleta ou tarefa em andamento, não encerra
  nada: avisa e deixa para depois (reiniciar mataria a coleta).
"""
import json
import os
import re
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path

AQUI = Path(__file__).resolve().parent
WINDOWS = sys.platform.startswith("win")
AVISOU = []          # avisos escritos na janela, que a pessoa precisa ter tempo de ler


def porta():
    sys.path.insert(0, str(AQUI))
    import comum
    return int(comum.config().get("porta_revisao", 5072))


def _get(url, timeout=3):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return r.status, r.read().decode("utf-8", "replace")


def porta_aceita(porta_):
    """Há alguém escutando a porta, mesmo que não responda?"""
    try:
        socket.create_connection(("127.0.0.1", porta_), timeout=1).close()
        return True
    except OSError:
        return False


def estado_do_painel(porta_):
    """'parado' | 'sem_resposta' (há um painel aberto, mas não responde agora) | 'atual' | 'velho' |
    'ocupado_velho' | 'ocupado' (ocupado = coleta ou tarefa em andamento)."""
    base = f"http://127.0.0.1:{porta_}"
    try:
        _get(base + "/atencao.json", 2)
    except Exception:
        try:
            _get(base + "/", 2)
        except urllib.error.HTTPError:
            pass                       # respondeu (mesmo com erro): há um servidor
        except Exception:
            return "sem_resposta" if porta_aceita(porta_) else "parado"
    try:
        _, corpo = _get(base + "/versao.json")
        d = json.loads(corpo)
    except Exception:
        # servidor tão antigo que nem tem /versao.json: vale ver se está coletando antes de decidir reiniciar
        try:
            _, corpo = _get(base + "/fluxo/progresso.json")
            if json.loads(corpo).get("estado") in ("rodando", "pausada", "pausado"):
                return "ocupado_velho"
            _, pagina = _get(base + "/atualizar")
            if "tarefa em andamento" in pagina or "Interromper" in pagina:
                return "ocupado_velho"
        except Exception:
            pass
        return "velho"
    velho = d.get("carregada") != d.get("arquivo")
    if d.get("coleta") or d.get("tarefa"):
        return "ocupado_velho" if velho else "ocupado"
    return "velho" if velho else "atual"


def pids_na_porta(porta_):
    """PIDs que escutam a porta (vazio se não souber)."""
    try:
        if WINDOWS:
            saida = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True, errors="replace", timeout=15).stdout
            # quem escuta tem endereço externo zerado; o nome do estado ("LISTENING") muda com o idioma do Windows
            return sorted({int(m.group(1)) for linha in saida.splitlines()
                           for m in [re.match(rf"\s*TCP\s+\S+:{porta_}\s+(?:0\.0\.0\.0|\[::\]):0\s.*?(\d+)\s*$", linha)] if m})
        saida = subprocess.run(["lsof", "-nP", f"-iTCP:{porta_}", "-sTCP:LISTEN", "-t"], capture_output=True, text=True, timeout=15).stdout
        return sorted({int(x) for x in saida.split()})
    except Exception:
        return []


def encerrar_servidor(porta_):
    """Encerra o servidor antigo e espera a porta ser liberada. True se liberou."""
    for pid in pids_na_porta(porta_):
        try:
            if WINDOWS:
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(pid)], capture_output=True, timeout=15)
            else:
                os.kill(pid, 15)
        except Exception:
            pass
    for _ in range(10):
        if not pids_na_porta(porta_) and not porta_aceita(porta_):
            return True
        time.sleep(1)
    return False


def principal(argv=None):
    argv = argv if argv is not None else sys.argv[1:]
    tela = argv[0] if argv else ""
    p = porta()
    url = f"http://127.0.0.1:{p}/{tela}"
    estado = estado_do_painel(p)
    for _ in range(3):                           # pode estar só ocupado, gerando um arquivo
        if estado != "sem_resposta":
            break
        time.sleep(2)
        estado = estado_do_painel(p)
    if estado == "sem_resposta":
        print("O painel já está aberto, mas não está respondendo. Espere um minuto e recarregue a página. Se continuar assim, "
              "feche a outra janela do painel e abra de novo.", flush=True)
        AVISOU.append(estado)
        webbrowser.open(url)
        return 0
    if estado == "atual" or estado == "ocupado":
        webbrowser.open(url)
        return 0
    if estado == "ocupado_velho":
        print("Há uma coleta ou tarefa em andamento num painel de versão ANTIGA. Não vou reiniciar agora para não perdê-la.\n"
              "Quando terminar, feche a janela do painel e abra de novo.", flush=True)
        AVISOU.append(estado)
        webbrowser.open(url)
        return 0
    if estado == "velho":
        print("O painel aberto é de uma versão antiga; reiniciando para carregar a nova...", flush=True)
        if not encerrar_servidor(p):
            print(f"Não consegui encerrar o painel antigo (porta {p}). Feche a janela dele e abra de novo.", flush=True)
            return 1
    os.chdir(AQUI)
    comando = [sys.executable, "revisao.py", "--abrir"]
    if WINDOWS:
        return subprocess.call(comando)
    os.execv(sys.executable, comando)


def _direto():
    """Plano B: sobe o servidor sem nenhuma verificação (o que o lançador antigo fazia)."""
    os.chdir(AQUI)
    return subprocess.call([sys.executable, "revisao.py", "--abrir"])


def segurar_janela(codigo):
    """No Windows, a janela aberta pelo atalho some assim que o programa termina, e a mensagem de erro vai junto."""
    if WINDOWS and (codigo or AVISOU) and not os.environ.get("PAINEL_PELO_BAT"):      # o .bat já tem a sua pausa
        try:
            input("\nAperte Enter para fechar esta janela.")
        except (EOFError, KeyboardInterrupt):
            pass
    return codigo


if __name__ == "__main__":
    try:
        sys.exit(segurar_janela(principal()))
    except SystemExit:
        raise
    except Exception as erro:  # noqa: BLE001 - o lançador nunca pode impedir o painel de abrir
        print(f"Aviso: o lançador falhou ({type(erro).__name__}: {erro}); abrindo o painel direto.", flush=True)
        sys.exit(segurar_janela(_direto()))
