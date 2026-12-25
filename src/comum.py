"""Caminhos, leitura/gravação de JSON e o arquivo de eventos.

Um "evento" é tudo o que pode virar uma linha do relatório ao cliente: um
documento novo nos autos ou uma movimentação sem documento. Todos ficam em
data/eventos.json, com um status que anda nesta ordem:

    coletado -> extraido -> rascunho -> aprovado -> relatado
                                    \\-> descartado

Os caminhos dependem do relatório (projeto) ativo; ver usar_projeto().
"""
import json
import os
import re
import sys
import tempfile
import time
import unicodedata
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
CONFIG_FILE = RAIZ / "config.json"
MOVIMENTOS_FILE = RAIZ / "movimentos.json"
PROJETOS_DIR = Path(os.environ.get("RELATORIO_PROJETOS", RAIZ / "projetos"))
ATUAL_FILE = PROJETOS_DIR / ".projeto_atual"

# Cada relatório é um projeto autônomo em projetos/<slug>/:
#   projeto.json   nome, planilha modelo, data do último relatório
#   clientes.json  carteira.json
#   data/          eventos, estado da coleta, documentos, prints, relatórios
# Os caminhos abaixo apontam para o projeto ativo (usar_projeto). Nos testes,
# RELATORIO_DATA / RELATORIO_CARTEIRA / RELATORIO_CLIENTES fixam tudo numa pasta temporária.
PROJETO = None
PROJETO_DIR = PROJETO_FILE = None
DATA = CARTEIRA_FILE = CLIENTES_FILE = EVENTOS_FILE = ESTADO_FILE = None
DOCS_DIR = TEXTOS_DIR = RELATORIOS_DIR = DIAG_DIR = PRINTS_DIR = None


def _apontar(data, carteira_file, clientes_file):
    global DATA, CARTEIRA_FILE, CLIENTES_FILE, EVENTOS_FILE, ESTADO_FILE
    global DOCS_DIR, TEXTOS_DIR, RELATORIOS_DIR, DIAG_DIR, PRINTS_DIR
    DATA, CARTEIRA_FILE, CLIENTES_FILE = Path(data), Path(carteira_file), Path(clientes_file)
    EVENTOS_FILE = DATA / "eventos.json"
    ESTADO_FILE = DATA / "estado_coleta.json"
    DOCS_DIR = DATA / "documentos"
    TEXTOS_DIR = DATA / "textos"
    RELATORIOS_DIR = DATA / "relatorios"
    DIAG_DIR = DATA / "diagnosticos"
    PRINTS_DIR = DATA / "prints"


def projetos():
    """[(slug, dados do projeto.json)] em ordem de nome."""
    if not PROJETOS_DIR.exists():
        return []
    achados = [(d.name, load_json(d / "projeto.json", {})) for d in PROJETOS_DIR.iterdir()
               if d.is_dir() and (d / "projeto.json").exists()]
    return sorted(achados, key=lambda x: x[1].get("nome", x[0]).lower())


def usar_projeto(slug):
    global PROJETO, PROJETO_DIR, PROJETO_FILE
    pasta = PROJETOS_DIR / slug
    if not (pasta / "projeto.json").exists():
        raise ValueError(f"Relatório não encontrado: {slug}")
    PROJETO, PROJETO_DIR, PROJETO_FILE = slug, pasta, pasta / "projeto.json"
    _apontar(pasta / "data", pasta / "carteira.json", pasta / "clientes.json")
    try:
        ATUAL_FILE.write_text(slug, encoding="utf-8")
    except OSError:
        pass


def projeto():
    """Dados do projeto ativo (projeto.json)."""
    return load_json(PROJETO_FILE, {}) if PROJETO_FILE else {}


def salvar_projeto(dados):
    save_json(PROJETO_FILE, dados)


def criar_projeto(nome):
    base = slug(nome)
    destino, n = PROJETOS_DIR / base, 2
    while destino.exists():
        destino, n = PROJETOS_DIR / f"{base}-{n}", n + 1
    (destino / "data").mkdir(parents=True)
    save_json(destino / "projeto.json", {"nome": nome.strip(), "planilha_modelo": "", "ultimo_relatorio": ""})
    save_json(destino / "clientes.json", {"clientes": []})
    save_json(destino / "carteira.json", [])
    return destino.name


def _inicial():
    if "RELATORIO_DATA" in os.environ:  # testes e ensaios: pasta fixa
        d = Path(os.environ["RELATORIO_DATA"])
        _apontar(d, os.environ.get("RELATORIO_CARTEIRA", d / "carteira.json"),
                 os.environ.get("RELATORIO_CLIENTES", d / "clientes.json"))
        return
    escolhido = os.environ.get("RELATORIO_PROJETO")
    if not escolhido and ATUAL_FILE.exists():
        escolhido = ATUAL_FILE.read_text(encoding="utf-8").strip()
    disponiveis = [s for s, _ in projetos()]
    if escolhido not in disponiveis:
        escolhido = disponiveis[0] if disponiveis else None
    if escolhido:
        usar_projeto(escolhido)
    else:  # nenhum relatório ainda: caminhos provisórios, nada é gravado até criar um
        _apontar(PROJETOS_DIR / "_vazio" / "data", PROJETOS_DIR / "_vazio" / "carteira.json",
                 PROJETOS_DIR / "_vazio" / "clientes.json")


def load_json(path, default):
    path = Path(path)
    for espera in (*ESPERAS_ARQUIVO_EM_USO, None):
        if not path.exists():
            return default
        try:
            return json.loads(path.read_text(encoding="utf-8-sig"))     # -sig: o Bloco de Notas pode gravar com BOM
        except PermissionError:                  # Windows: o arquivo está sendo trocado neste instante
            if espera is None:
                raise
            time.sleep(espera)


# No Windows não se troca nem se lê um arquivo que outro programa segura (o painel lendo enquanto a coleta grava, o antivírus,
# o Excel). Quase sempre passa em milésimos: vale esperar um pouco antes de desistir. No total, cerca de 3 segundos.
ESPERAS_ARQUIVO_EM_USO = (0.02, 0.05, 0.1, 0.2, 0.4, 0.8, 1.5)


def decodificar_texto(dados):
    """bytes -> texto (UTF-8 com ou sem BOM; senão Windows-1252, comum em CSV do Excel brasileiro)."""
    for cod in ("utf-8-sig", "cp1252"):
        try:
            return dados.decode(cod)
        except UnicodeDecodeError:
            continue
    return dados.decode("latin-1", errors="replace")


class ArquivoEmUso(PermissionError):
    """O arquivo está preso por outro programa. A mensagem já serve para a pessoa."""


def trocar_arquivo(origem, destino):
    """`os.replace` que espera o outro programa soltar o arquivo. Se não soltar, apaga a origem (provisória) e levanta
    ArquivoEmUso com o que fazer."""
    for espera in (*ESPERAS_ARQUIVO_EM_USO, None):
        try:
            os.replace(origem, destino)
            return
        except PermissionError:
            if espera is None:
                Path(origem).unlink(missing_ok=True)
                raise ArquivoEmUso(f"O arquivo \"{Path(destino).name}\" está em uso por outro programa (Excel ou Word, por "
                                   "exemplo). Feche-o e tente de novo.") from None
            time.sleep(espera)


def pid_vivo(pid):
    """O programa com este número ainda está rodando? No Windows `os.kill(pid, 0)` NÃO serve: lá o 0 é um Ctrl+C."""
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if sys.platform.startswith("win"):
        import ctypes
        from ctypes import wintypes
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.OpenProcess.restype = wintypes.HANDLE
        k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        k.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        k.CloseHandle.argtypes = [wintypes.HANDLE]
        h = k.OpenProcess(0x1000, False, pid)
        if not h:
            return ctypes.get_last_error() == 5      # acesso negado: existe, mas é de outro usuário
        try:
            codigo = wintypes.DWORD()
            return not k.GetExitCodeProcess(h, ctypes.byref(codigo)) or codigo.value == 259     # 259 = ainda rodando
        finally:
            k.CloseHandle(h)
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except OSError:
        return True


def save_json(path, data):
    """Grava num arquivo temporário e troca no fim: uma queda no meio da
    gravação nunca deixa o JSON pela metade."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    trocar_arquivo(tmp, path)


def config():
    """config.json é pessoal (fora do repositório); sem ele, vale o config.exemplo.json."""
    if CONFIG_FILE.exists():
        return load_json(CONFIG_FILE, {})
    return load_json(RAIZ / "config.exemplo.json", {})


def carteira():
    """Processos ativos da carteira, indexados pelo número."""
    return {p["numero"]: p for p in load_json(CARTEIRA_FILE, []) if p.get("ativo", True)}


def eventos():
    return load_json(EVENTOS_FILE, [])


def salvar_eventos(lista):
    save_json(EVENTOS_FILE, lista)


class EventosEmUso:
    """Os eventos para um trabalho DEMORADO (coleta, resumo por IA, geração de arquivos), durante o qual a pessoa pode
    continuar revisando. Trabalha-se em `.lista`; `gravar()` relê o disco e só troca o que o trabalho mudou: evento que
    a pessoa aprovou, corrigiu ou descartou nesse meio tempo fica como ela deixou (antes, a gravação do trabalho
    desfazia a revisão). Pode ser chamado várias vezes."""

    def __init__(self):
        self.lista = eventos()
        self._base = {k: self._retrato(ev) for k, ev in self._com_chave(self.lista)}

    @staticmethod
    def _com_chave(lista):
        return [(ev.get("id") or f"#{i}", ev) for i, ev in enumerate(lista)]

    @staticmethod
    def _retrato(ev):
        return json.dumps(ev, ensure_ascii=False, sort_keys=True, default=str)

    def gravar(self):
        no_disco = dict(self._com_chave(eventos()))
        meus = self._com_chave(self.lista)
        for chave, ev in meus:
            atual = no_disco.get(chave)
            if atual is not None and self._retrato(atual) != self._base.get(chave):
                atual = dict(atual)
                ev.clear()                       # no lugar: quem guarda referência ao evento vê a versão da pessoa
                ev.update(atual)
        proprias = {chave for chave, _ in meus}
        salvar_eventos(self.lista + [ev for chave, ev in no_disco.items() if chave not in proprias])
        self._base = {chave: self._retrato(ev) for chave, ev in meus}


def versao_do_programa():
    """Texto do arquivo VERSAO (ex.: '2.0.0-beta3'); vazio se não existir. Vai na primeira linha dos logs."""
    try:
        return (RAIZ / "VERSAO").read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def slug(texto):
    texto = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Za-z0-9]+", "-", texto).strip("-").lower() or "sem-nome"


def normalizar(texto):
    """Minúsculas, sem acento e com espaços colapsados -- para comparar trechos
    de texto vindos do PDF (quebras de linha e hifenização variam)."""
    texto = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()
    texto = re.sub(r"-\s*\n\s*", "", texto)
    return re.sub(r"\s+", " ", texto).strip()


_inicial()
