"""Diagnóstico descartável: comportamento do programa num Windows real. Só dados fictícios; nenhum login."""
import json, os, re, socket, subprocess, sys, tempfile, threading, time, traceback, urllib.request
from pathlib import Path
RAIZ = Path(os.environ["GITHUB_WORKSPACE"]); SRC = RAIZ / "src"
sys.path.insert(0, str(SRC)); PY = sys.executable; EMB = os.environ.get("PY_EMB")
def caso(nome):
    def d(f):
        print(f"\n##### {nome}", flush=True)
        try: f()
        except Exception: traceback.print_exc(file=sys.stdout)
        sys.stdout.flush()
    return d
def pega(url, t=8):
    i = time.time()
    try:
        with urllib.request.urlopen(url, timeout=t) as r: return r.status, r.read().decode("utf-8", "replace"), time.time() - i
    except Exception as e: return type(e).__name__, str(e), time.time() - i
BASE = Path(tempfile.mkdtemp())
def novo_ambiente(nome):
    p = BASE / nome / "projetos"; d = p / "teste" / "data"; d.mkdir(parents=True)
    (p / "teste" / "projeto.json").write_text('{"nome":"Teste"}', encoding="utf-8")
    (p / "teste" / "carteira.json").write_text("[]"); (p / "teste" / "clientes.json").write_text('{"clientes":[]}')
    e = dict(os.environ, RELATORIO_PROJETOS=str(p)); return e, d
def painel(env, novo_console=True):
    f = subprocess.CREATE_NEW_CONSOLE if novo_console else 0
    p = subprocess.Popen([PY, "revisao.py"], cwd=SRC, env=env, creationflags=f)
    for _ in range(40):
        if pega("http://127.0.0.1:5072/versao.json", 2)[0] == 200: break
        time.sleep(.5)
    return p
def fim(p): subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)

@caso("1a faixa de atencao com pid de uma TAREFA viva: a tarefa sobrevive?")
def _():
    env, d = novo_ambiente("a"); p = painel(env)
    t = subprocess.Popen([PY, "-c", "import time; time.sleep(60)"], creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
    for alvo, nome in ((t.pid, "tarefa em outro console"),):
        (d / "atencao.json").write_text(json.dumps({"tipo": "login", "mensagem": "x", "desde": "2099-01-01T00:00:00", "pid": alvo}), encoding="utf-8")
        for i in range(3): print(nome, "GET", pega("http://127.0.0.1:5072/atencao.json")[:2]); time.sleep(1)
        print("tarefa viva:", t.poll(), "painel vivo:", p.poll())
    fim(t); fim(p)
@caso("1b tarefa filha do PROPRIO painel (como em /tarefa), mesmo console")
def _():
    prog = BASE / "pai.py"
    prog.write_text(f'''
import sys, subprocess, time, os
sys.path.insert(0, r"{SRC}")
import atencao
t = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"], creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
time.sleep(1)
def testa(n, pid):
    try: r = atencao._pid_vivo(pid)
    except BaseException as e: r = "EXCECAO " + type(e).__name__
    try: time.sleep(1.5)
    except BaseException as e: r = str(r) + " e depois " + type(e).__name__
    open(r"{BASE}\\saida.txt", "a").write(f"{{n}}: _pid_vivo={{r}}; tarefa poll={{t.poll()}}\\n")
testa("tarefa filha", t.pid)
testa("pid do proprio painel (coleta do Assistente)", os.getpid())
testa("pid inexistente", 999999)
open(r"{BASE}\\saida.txt", "a").write("chegou ao fim\\n")
''', encoding="utf-8")
    p = subprocess.Popen([PY, str(prog)], creationflags=subprocess.CREATE_NEW_CONSOLE); 
    try: p.wait(40)
    except Exception: pass
    print((BASE / "saida.txt").read_text() if (BASE / "saida.txt").exists() else "sem saida"); print("codigo de saida:", p.poll())
@caso("1c painel real: aviso gravado com o pid do painel")
def _():
    env, d = novo_ambiente("c"); p = painel(env)
    pid = p.pid
    (d / "atencao.json").write_text(json.dumps({"tipo": "captcha", "mensagem": "x", "desde": "2099-01-01T00:00:00", "pid": pid}), encoding="utf-8")
    for i in range(3): print("GET", pega("http://127.0.0.1:5072/atencao.json")[:2]); time.sleep(1.5)
    print("painel vivo (None = sim):", p.poll()); fim(p)
@caso("2 dois paineis na mesma porta")
def _():
    env, d = novo_ambiente("b"); p1 = painel(env); p2 = subprocess.Popen([PY, "revisao.py"], cwd=SRC, env=env, creationflags=subprocess.CREATE_NEW_CONSOLE)
    time.sleep(8); print("primeiro:", p1.poll(), "segundo:", p2.poll(), "(None = rodando)")
    saida = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True).stdout
    print("\n".join(l for l in saida.splitlines() if ":5072 " in l and "LISTENING" in l))
    fim(p1); fim(p2)
@caso("3 conexao ociosa do navegador trava o painel?")
def _():
    env, d = novo_ambiente("e"); p = painel(env)
    print("sem conexao ociosa:", pega("http://127.0.0.1:5072/ia")[::2])
    s = socket.create_connection(("127.0.0.1", 5072)); time.sleep(.5)
    print("com conexao ociosa:", pega("http://127.0.0.1:5072/ia", 8)[::2])
    import abrir_painel; print("lancador enxerga o painel como:", abrir_painel.estado_do_painel(5072))
    s.close(); fim(p)
@caso("4 log da tarefa: acentos e caracteres fora do cp1252")
def _():
    for nome, exe in (("python comum", PY), ("python do instalador", EMB)):
        if not exe or not Path(exe).exists(): print(nome, "indisponivel"); continue
        for env in ({}, {"PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}):
            log = BASE / "l.log"
            with log.open("w", encoding="utf-8") as f:
                r = subprocess.run([exe, "-u", "-c", "print('Login concluído: sessão válida'); print('Decisa\\u0303o \\u2192 ok')"], stdout=f, stderr=subprocess.STDOUT, env=dict(os.environ, **env))
            print(nome, env, "codigo", r.returncode, ascii(log.read_text(encoding="utf-8", errors="replace")[-260:]))
        print(subprocess.run([exe, "-c", "import sys; print(sys.flags)"], capture_output=True, text=True).stdout)
@caso("5 salvar_eventos com outro programa lendo o mesmo arquivo")
def _():
    import comum
    alvo = BASE / "eventos.json"; comum.save_json(alvo, [])
    with open(alvo): 
        try: comum.save_json(alvo, [1]); print("gravou")
        except Exception as e: print("falhou:", type(e).__name__, e)
    print("sobras .tmp:", len(list(BASE.glob("*.tmp"))))
    dados = [{"id": i, "t": "x" * 300} for i in range(3000)]; comum.save_json(alvo, dados)
    leitor = subprocess.Popen([PY, "-c", f"import sys,time;sys.path.insert(0,r'{SRC}');import comum\nf=time.time()+20\nwhile time.time()<f:\n  try: comum.load_json(r'{alvo}',[])\n  except OSError: pass\n  time.sleep(.2)"])
    ok = ruim = 0; f = time.time() + 15
    while time.time() < f:
        try: comum.save_json(alvo, dados); ok += 1
        except OSError: ruim += 1
        time.sleep(.2)
    print("gravacoes ok", ok, "falhas", ruim); leitor.kill()
@caso("6 Gemini CLI / Claude instalado pelo npm (.cmd): a instrucao chega inteira?")
def _():
    import ia, resumir
    pasta = BASE / "npm"; pasta.mkdir(); (pasta / "ver.py").write_text("import sys,json;print(json.dumps(sys.argv[1:]))")
    (pasta / "gemini.cmd").write_text(f'@echo off\r\n"{PY}" "{pasta}\\ver.py" %*\r\n')
    for cls in ("ProvedorGeminiCLI", "ProvedorClaudeCLI"):
        c = getattr(ia, cls); o = c.__new__(c); o.config = {}; o.nome = "x"
        try: o.modelo = None
        except Exception: pass
        cmd = o._comando(str(pasta / "gemini.cmd"), resumir.SISTEMA, getattr(resumir, "ESQUEMA", {"type": "object"}))
        r = subprocess.run(cmd, input="texto", capture_output=True, text=True, encoding="utf-8", errors="replace")
        try: got = json.loads(r.stdout)
        except Exception: got = None
        print(cls, "enviados", len(cmd) - 1, "tamanhos", [len(x) for x in cmd[1:]], "recebidos", None if got is None else [len(x) for x in got], "igual:", got == cmd[1:], "stderr", ascii(r.stderr[:300]))
@caso("7 tempo para descobrir que o Ollama esta desligado")
def _():
    import ia_local; i = time.time(); ia_local.modelo_baixado("llama3.2:3b"); print(round(time.time() - i, 2), "s")
@caso("8 deteccao do PJe Office (tasklist) e memoria")
def _():
    import acesso, resumir; print("pje_office_aberto:", acesso.pje_office_aberto(), "GB:", resumir.memoria_gb(), resumir.modelo_escolhido(), "| dialogo:", acesso._dialogo_aberto(), "| permitir:", acesso.liberar_permissao_do_navegador())
@caso("9 duas janelas com o titulo do dialogo; titulo diferente")
def _():
    import acesso
    def jan(t): return subprocess.Popen([PY, "-c", f"import tkinter as t;r=t.Tk();r.title({t!r});t.Entry(r).pack();r.mainloop()"])
    for ts in (["Informe a senha"], ["Informe a senha", "Informe a senha"], ["Senha do certificado"]):
        ps = [jan(t) for t in ts]; time.sleep(4); print(ts, "->", acesso._dialogo_aberto()); [x.kill() for x in ps]; time.sleep(1)
@caso("10 navegador: abrir, minimizar, print, mostrar; acesso a rede local")
def _():
    import janela; from playwright.sync_api import sync_playwright
    from http.server import BaseHTTPRequestHandler, HTTPServer
    class H(BaseHTTPRequestHandler):
        def do_GET(s): s.send_response(200); s.send_header("Access-Control-Allow-Origin", "*"); s.end_headers(); s.wfile.write(b"ok")
        def log_message(s, *a): pass
    sv = HTTPServer(("127.0.0.1", 8801), H); threading.Thread(target=sv.serve_forever, daemon=True).start()
    JS = "() => Promise.race([fetch('http://127.0.0.1:8801/').then(r=>r.text()).catch(e=>'ERRO '+e), new Promise(r=>setTimeout(()=>r('PENDENTE (aviso nativo esperando clique?)'),8000))])"
    with sync_playwright() as p:
        print("tela:", janela.tamanho_da_tela())
        b, c = janela.abrir_navegador(p); pg = janela.nova_pagina(c); pg.goto("https://example.com")
        s, j = janela._janela(pg); print("minimizada:", s.send("Browser.getWindowBounds", {"windowId": j}))
        i = time.time(); f = janela.print_da_pagina(pg, BASE / "p.png"); print("print", f.stat().st_size, round(time.time() - i, 1), "s")
        janela.mostrar(pg, maximizar=True); print("mostrar:", s.send("Browser.getWindowBounds", {"windowId": j}))
        print("rede local COM a permissao do programa:", pg.evaluate(JS)); b.close()
        b = p.chromium.launch(headless=False); pg = b.new_page(); pg.goto("https://example.com"); print("rede local SEM permissao:", pg.evaluate(JS)); b.close()
@caso("11 mostrar no Explorador com espaco no caminho")
def _():
    d = BASE / "Maria da Silva" / "saida"; d.mkdir(parents=True); a = d / "Planilha - Grupo Teste.xlsx"; a.write_bytes(b"x")
    subprocess.run(["explorer", f"/select,{a}"], check=False); time.sleep(6)
    print(subprocess.run(["powershell", "-NoProfile", "-Command", "(New-Object -ComObject Shell.Application).Windows() | % { $_.LocationURL }"], capture_output=True, text=True).stdout or "nenhuma janela")
@caso("12 caminhos longos")
def _():
    import winreg
    try: print("LongPathsEnabled:", winreg.QueryValueEx(winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\FileSystem"), "LongPathsEnabled"))
    except OSError as e: print(e)
