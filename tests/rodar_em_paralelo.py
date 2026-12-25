"""Roda a suíte com um processo por arquivo de teste, quatro de cada vez, com limite de tempo por arquivo: termina em
poucos minutos e, se algum teste travar, mostra qual foi.

    python tests/rodar_em_paralelo.py
"""
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

TESTES = Path(__file__).resolve().parent
LIMITE_S = 900
PROGRAMA = ("import faulthandler, sys, unittest; faulthandler.dump_traceback_later({limite}, exit=True); "
            "unittest.main(module=None, argv=['unittest', 'discover', '-s', {pasta!r}, '-p', {arquivo!r}])")


def rodar(arquivo):
    r = subprocess.run([sys.executable, "-X", "utf8", "-c", PROGRAMA.format(limite=LIMITE_S, pasta=str(TESTES), arquivo=arquivo.name)],
                       cwd=TESTES.parent, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return arquivo.name, r.returncode, r.stderr


def principal():
    total, falharam = 0, []
    with ThreadPoolExecutor(4) as grupo:
        for nome, codigo, saida in grupo.map(rodar, sorted(TESTES.glob("test_*.py"))):
            contagem = re.search(r"^Ran (\d+) tests? in (\S+)", saida, re.M)
            total += int(contagem[1]) if contagem else 0
            print(f"{'ok    ' if codigo == 0 else 'FALHOU'} {nome} {contagem[0] if contagem else 'não terminou'}", flush=True)
            if codigo:
                falharam.append(nome)
                inicio = saida.find("\n======")
                corpo = saida[inicio:] if inicio >= 0 else saida[-6000:]
                print("\n".join(linha[:600] for linha in corpo.splitlines()), flush=True)      # páginas inteiras vêm numa linha só
    print(f"{total} testes; arquivos com falha: {', '.join(falharam) or 'nenhum'}")
    return 1 if falharam or not total else 0


if __name__ == "__main__":
    sys.exit(principal())
