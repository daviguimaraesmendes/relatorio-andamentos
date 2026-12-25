"""Diagnóstico descartável (2a rodada): confere as correções num Windows real. Só dados fictícios; nenhum login."""
import os, subprocess, sys, tempfile, threading, time, traceback, locale
from pathlib import Path
RAIZ = Path(os.environ["GITHUB_WORKSPACE"]); SRC = RAIZ / "src"; sys.path.insert(0, str(SRC)); PY = sys.executable; EMB = os.environ.get("PY_EMB")
BASE = Path(tempfile.mkdtemp())
def caso(nome):
    def d(f):
        print(f"\n##### {nome}", flush=True)
        try: f()
        except Exception: traceback.print_exc(file=sys.stdout)
        sys.stdout.flush()
    return d
def jan(t, arq): return subprocess.Popen([PY, "-c", f"""
import tkinter as t
r=t.Tk(); r.title({t!r}); e=t.Entry(r); e.pack(); e.focus_set()
def ok(_): open({str(arq)!r},'w').write(e.get()); r.destroy()
r.bind('<Return>', ok); r.mainloop()"""])
@caso("A senha ficticia chega inteira ao dialogo, mesmo com outra janela na frente e duplicada")
def _():
    import janelas_win
    for ts in (["Informe a senha"], ["Informe a senha", "Outra janela qualquer"], ["Informe a senha", "Informe a senha"]):
        arqs = [BASE / f"{time.time()}{i}.txt" for i in range(len(ts))]; ps = []
        for t, a in zip(ts, arqs): ps.append(jan(t, a)); time.sleep(3)
        fake = "Ab+1%(x)~ {z}"; r = janelas_win.digitar_senha(fake); time.sleep(2)
        print(ts, "digitou:", r, "chegou:", [a.exists() and a.read_text() == fake for a in arqs]); [x.kill() for x in ps]; time.sleep(1)
    print("sem dialogo:", janelas_win.digitar_senha("x"))
    print([ (j["titulo"][:40], j["classe"], j["exe"][-30:]) for j in janelas_win.janelas()][:12])
@caso("B acentos no log com -X utf8, sem variavel de ambiente")
def _():
    print("codificacao do sistema:", locale.getencoding()); env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}
    for nome, exe in (("comum", PY), ("instalador", EMB)):
        for op in ([], ["-X", "utf8"]):
            log = BASE / "l.log"
            with log.open("w", encoding="utf-8") as f: r = subprocess.run([exe, *op, "-u", "-c", "print('Login concluído'); print('Decisa\\u0303o \\u2192 ok')"], stdout=f, stderr=subprocess.STDOUT, env=env)
            print(nome, op, r.returncode, ascii(log.read_text(encoding="utf-8", errors="replace")[-90:]))
@caso("C clicar em Permitir e trazer o navegador da automacao para a frente")
def _():
    import janela, janelas_win; from playwright.sync_api import sync_playwright
    from http.server import BaseHTTPRequestHandler, HTTPServer
    class H(BaseHTTPRequestHandler):
        def do_GET(s): s.send_response(200); s.send_header("Access-Control-Allow-Origin", "*"); s.end_headers(); s.wfile.write(b"ok")
        def log_message(s, *a): pass
    sv = HTTPServer(("127.0.0.1", 8801), H); threading.Thread(target=sv.serve_forever, daemon=True).start()
    with sync_playwright() as p:
        b = p.chromium.launch(headless=False); pg = b.new_page(); pg.goto("https://example.com")
        pg.evaluate("() => { window.r='pendente'; fetch('http://127.0.0.1:8801/').then(x=>x.text()).then(t=>window.r=t).catch(e=>window.r='ERRO '+e) }"); time.sleep(3)
        print("antes:", pg.evaluate("window.r")); print("clicou:", janelas_win.clicar_permitir()); time.sleep(2); print("depois:", pg.evaluate("window.r"))
        n = jan("Janela na frente", BASE / "n.txt"); time.sleep(3); print("navegador para frente:", janelas_win.navegador_para_frente()); n.kill(); b.close()
@caso("D Explorador com espaco no caminho")
def _():
    from painel import planilha_mes
    d = BASE / "Maria da Silva" / "saida"; d.mkdir(parents=True); a = d / "Planilha - Grupo Teste.xlsx"; a.write_bytes(b"x")
    subprocess.run(f'explorer /select,"{a.resolve()}"', check=False); time.sleep(6)
    print(subprocess.run(["powershell", "-NoProfile", "-Command", "(New-Object -ComObject Shell.Application).Windows() | % { $_.LocationURL }"], capture_output=True, text=True).stdout or "nenhuma janela")
@caso("E Ollama desligado e gravacoes concorrentes")
def _():
    import ia_local, comum; i = time.time(); ia_local.modelo_baixado("llama3.2:3b"); print(round(time.time() - i, 2), "s")
    alvo = BASE / "eventos.json"; dados = [{"id": i, "t": "x" * 300} for i in range(3000)]; comum.save_json(alvo, dados)
    l = subprocess.Popen([PY, "-c", f"import sys,time;sys.path.insert(0,r'{SRC}');import comum\nf=time.time()+18\nwhile time.time()<f: comum.load_json(r'{alvo}',[])\nprint('leitor sem erro')"], stdout=subprocess.PIPE, text=True)
    ok = ruim = 0; f = time.time() + 14
    while time.time() < f:
        try: comum.save_json(alvo, dados); ok += 1
        except OSError: ruim += 1
    print("gravacoes ok", ok, "falhas", ruim, "|", l.communicate()[0])
