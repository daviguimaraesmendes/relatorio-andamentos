"""Janelas do Windows: o que no Mac é feito por AppleScript (achar o diálogo da senha do PJe Office, preenchê-lo, clicar
em "Permitir" no aviso do navegador e trazer o navegador da automação para a frente).

Só funciona no Windows; nos outros sistemas as funções devolvem vazio/False, sem erro. A escolha das janelas é separada
da consulta ao sistema (`escolher_dialogo`, `escolher_navegadores`) para poder ser testada em qualquer computador."""
import re
import sys
import time

WINDOWS = sys.platform.startswith("win")
BOTOES_PERMITIR = ("permitir", "allow")
_CLASSE_DE_NAVEGADOR = "chrome_widgetwin"


def janelas():
    """[{"hwnd", "titulo", "classe", "exe"}] das janelas visíveis, da frente para trás."""
    if not WINDOWS:
        return []
    import ctypes
    from ctypes import wintypes
    u, k = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
    k.OpenProcess.restype = wintypes.HANDLE
    k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    tipo = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    u.EnumWindows.argtypes = [tipo, wintypes.LPARAM]
    for f in (u.GetWindowTextW, u.GetClassNameW):
        f.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    u.IsWindowVisible.argtypes = [wintypes.HWND]
    u.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    achadas = []

    def executavel(hwnd):
        pid = wintypes.DWORD()
        u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        h = k.OpenProcess(0x1000, False, pid.value)      # só consulta: funciona até com programa aberto como administrador
        if not h:
            return ""
        try:
            nome, tam = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
            return nome.value if k.QueryFullProcessImageNameW(h, 0, nome, ctypes.byref(tam)) else ""
        finally:
            k.CloseHandle(h)

    @tipo
    def cada(hwnd, _):
        if u.IsWindowVisible(hwnd):
            titulo, classe = ctypes.create_unicode_buffer(512), ctypes.create_unicode_buffer(256)
            u.GetWindowTextW(hwnd, titulo, 512)
            u.GetClassNameW(hwnd, classe, 256)
            achadas.append({"hwnd": hwnd, "titulo": titulo.value, "classe": classe.value, "exe": executavel(hwnd)})
        return True

    u.EnumWindows(cada, 0)
    return achadas


def _do_pje_office(j):
    nome = re.split(r"[\\/]", j["exe"].lower())[-1]
    return nome in ("java.exe", "javaw.exe") or "pjeoffice" in nome


def escolher_dialogo(lista, titulo="Informe a senha"):
    """O diálogo da senha: o título de sempre ou, no PJe Office, qualquer título com "senha" (muda entre versões). Página de
    navegador com a mesma palavra no título não conta. Havendo mais de um, vale o que está na frente."""
    for j in lista:
        if j["classe"].lower().startswith(_CLASSE_DE_NAVEGADOR):
            continue
        t = j["titulo"].lower()
        if titulo.lower() in t or ("senha" in t and _do_pje_office(j)):
            return j
    return None


def escolher_navegadores(lista):
    """Janelas do navegador da AUTOMAÇÃO (baixado pelo Playwright), nunca as do Chrome pessoal."""
    return [j for j in lista if "ms-playwright" in j["exe"].lower() and j["classe"].lower().startswith(_CLASSE_DE_NAVEGADOR)]


def titulos_do_pje_office():
    """Títulos das janelas do PJe Office, para o diagnóstico."""
    return [j["titulo"].strip() for j in janelas() if j["titulo"].strip() and _do_pje_office(j)][:10]


def trazer_para_frente(hwnd):
    """Põe a janela na frente e CONFIRMA. O Windows costuma recusar isso a programas em segundo plano."""
    if not WINDOWS:
        return False
    import ctypes
    from ctypes import wintypes
    u = ctypes.WinDLL("user32")
    u.GetForegroundWindow.restype = wintypes.HWND
    for _ in range(3):
        if u.GetForegroundWindow() == hwnd:
            return True
        try:
            from pywinauto import Desktop
            Desktop(backend="win32").window(handle=hwnd).set_focus()
        except Exception:
            pass
        time.sleep(0.4)
    return u.GetForegroundWindow() == hwnd


def digitar_senha(senha, titulo="Informe a senha"):
    """Digita a senha no diálogo do PJe Office. A digitação vai para a janela que estiver na frente: se não for
    comprovadamente o diálogo, não digita nada (a senha poderia cair num e-mail ou num documento aberto)."""
    j = escolher_dialogo(janelas(), titulo)
    if j is None or not trazer_para_frente(j["hwnd"]):
        return False
    from pywinauto.keyboard import send_keys
    escapada = re.sub(r"([{}+^%~()\[\]])", r"{\1}", senha)        # caracteres especiais do send_keys
    send_keys(escapada + "{ENTER}", with_spaces=True, pause=0.02)
    return True


def navegador_para_frente():
    achadas = escolher_navegadores(janelas())
    return bool(achadas) and trazer_para_frente(achadas[0]["hwnd"])


def clicar_permitir():
    """Clica em "Permitir" no aviso do navegador da automação ("acessar outros apps e serviços neste dispositivo")."""
    if not WINDOWS:
        return False
    for j in escolher_navegadores(janelas()):
        try:
            from pywinauto import Desktop
            for botao in Desktop(backend="uia").window(handle=j["hwnd"]).descendants(control_type="Button"):
                if (botao.window_text() or "").strip().lower() in BOTOES_PERMITIR:
                    botao.invoke()
                    return True
        except Exception:
            continue
    return False
