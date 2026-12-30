"""Aviso de pasta nova: compara a planilha de abertura de pastas do escritório com a carteira do relatório.

A planilha pode ter várias abas (uma por ano) e cabeçalhos que mudam de um ano para o outro; as colunas são reconhecidas pelo nome.
Só interessam as linhas dos clientes deste relatório. Nada entra na carteira sozinho: a pessoa marca o que incluir.

Guarda em data/pastas.json: {"caminho", "link", "arquivo", "mtime", "em", "resultado", "ignorados": [números]}.
"""
import datetime
import re
from pathlib import Path

import carteira as cart
import clientes as cli
import comum
import ficha

_COLUNAS = {"numero": ("numero", "numero do processo", "processo", "n do processo"), "cliente": ("cliente", "clientes"),
            "contraria": ("parte contraria", "contraria", "parte adversa"), "area": ("area",), "pasta": ("pasta", "n da pasta", "numero da pasta")}


def _arquivo():
    return comum.DATA / "pastas.json"


def guardado():
    dados = comum.load_json(_arquivo(), {}) or {}
    dados.setdefault("ignorados", [])
    return dados


def _chave(texto):
    return re.sub(r"[^a-z ]", "", comum.normalizar(str(texto or ""))).strip()


def _txt(valor):
    if isinstance(valor, float) and valor.is_integer():
        valor = int(valor)
    return " ".join(str(valor if valor is not None else "").split())


def _colunas(linha):
    mapa = {}
    for j, celula in enumerate(linha):
        for campo, nomes in _COLUNAS.items():
            if campo not in mapa and _chave(celula) in nomes:
                mapa[campo] = j
    return mapa if {"numero", "cliente"} <= mapa.keys() else None


def cliente_do_relatorio(nome, especs):
    """O cliente cadastrado que corresponde ao nome (muitas vezes abreviado) da planilha, ou None. "Exemplo" casa com "Exemplo
    Indústria Ltda". É só para mostrar à pessoa, que confirma."""
    alvo = cli.nucleo(nome)
    if not alvo or len(" ".join(alvo)) < 3:
        return None
    for e in especs:
        for v in [e["nome"], *(e.get("variacoes") or [])]:
            n = cli.nucleo(v)
            if n and (n[:len(alvo)] == alvo or alvo[:len(n)] == n):
                return e["nome"]
    return None


def comparar(caminho):
    """{"erro"} ou {"novos", "sem_numero", "invalidos", "ja_na_carteira", "outros_clientes", "abas_lidas"}. Só lê."""
    from leitores import grade
    caminho = Path(caminho)
    if caminho.suffix.lower() not in (".xlsx", ".csv"):
        return {"erro": "Use uma planilha .xlsx ou .csv. No Google Planilhas: Arquivo > Fazer download > Microsoft Excel (.xlsx)."}
    if not caminho.is_file():
        return {"erro": f"Não encontrei o arquivo {caminho.name}."}
    grades, avisos = (grade.carregar_csv if caminho.suffix.lower() == ".csv" else grade.carregar_xlsx)(caminho)
    if not grades:
        return {"erro": avisos[0]["mensagem"] if avisos else "Não consegui ler a planilha."}
    especs = cli.especs_do_projeto()
    if not especs:
        return {"erro": "Cadastre primeiro os clientes deste relatório em Clientes e processos: é por eles que a planilha é filtrada."}
    carteira = {n for f in ficha.carregar(todas=True) for n in ficha.todos_os_numeros(f)}
    ignorados = set(guardado()["ignorados"])
    saida = {"novos": [], "sem_numero": [], "invalidos": [], "ja_na_carteira": 0, "outros_clientes": 0, "abas_lidas": []}
    vistos = set()
    for g in grades:
        inicio, mapa = next(((i, m) for i, linha in enumerate(g.linhas[:15]) if (m := _colunas(linha))), (None, None))
        if mapa is None:
            continue
        saida["abas_lidas"].append(g.nome)
        for i in range(inicio + 1, len(g.linhas)):
            v = {c: _txt(g.celula(i, j)) for c, j in mapa.items()}
            if not v["cliente"]:
                continue
            cliente = cliente_do_relatorio(v["cliente"], especs)
            if cliente is None:
                saida["outros_clientes"] += 1
                continue
            linha = {"cliente": cliente, "na_planilha": v["cliente"], "contraria": v.get("contraria", ""), "area": v.get("area", ""),
                     "pasta": v.get("pasta", ""), "aba": g.nome.strip(), "linha": i + 1}
            validos, errados = cart.numeros_no_texto(v["numero"])
            administrativo = "admin" in _chave(v.get("area"))
            if not validos and not errados and administrativo and cart.numero_administrativo(v["numero"]):
                validos = [(cart.numero_administrativo(v["numero"]), "")]
            for numero, tribunal in validos:
                if numero in carteira:
                    saida["ja_na_carteira"] += numero not in vistos
                elif numero not in ignorados and numero not in vistos:
                    saida["novos"].append({**linha, "numero": numero, "tribunal": tribunal,
                                           "administrativo": administrativo and not cart.CNJ.search(numero)})
                vistos.add(numero)
            saida["invalidos"] += [{**linha, "numero": n} for n in errados]
            if not validos and not errados:
                saida["sem_numero"].append({**linha, "numero": v["numero"]})
    if not saida["abas_lidas"]:
        return {"erro": "Não achei as colunas de cliente e de número do processo em nenhuma aba. A linha de títulos precisa ter "
                        "\"Clientes\" e \"Número\"."}
    return saida


def verificar(caminho, *, nome=None, lembrar=False):
    """Compara e guarda o resultado (para a tela e para o aviso no Início). `lembrar`: o arquivo fica no computador e pode ser relido."""
    r = comparar(caminho)
    if r.get("erro"):
        return r
    dados = guardado()
    dados.update(arquivo=nome or Path(caminho).name, em=datetime.datetime.now().isoformat(timespec="seconds"), resultado=r)
    if lembrar:
        dados.update(caminho=str(caminho), mtime=Path(caminho).stat().st_mtime)
    comum.save_json(_arquivo(), dados)
    return r


def mudou():
    """O arquivo lembrado foi salvo de novo depois da última comparação?"""
    dados = guardado()
    if not dados.get("caminho"):
        return False
    try:
        return Path(dados["caminho"]).stat().st_mtime != dados.get("mtime")
    except OSError:
        return False


def pendentes():
    """Pastas novas da última comparação que ainda não entraram nem foram ignoradas."""
    dados = guardado()
    fora = set(dados["ignorados"]) | {n for f in ficha.carregar(todas=True) for n in ficha.todos_os_numeros(f)}
    return [p for p in (dados.get("resultado") or {}).get("novos", []) if p["numero"] not in fora]


def guardar_link(texto):
    """Endereço de uma planilha do Google: guarda só o identificador. Devolve True se o endereço serve."""
    m = re.search(r"docs\.google\.com/spreadsheets/d/([A-Za-z0-9_-]{20,})", str(texto or ""))
    if not m:
        return False
    dados = guardado()
    dados["link"] = m.group(1)
    comum.save_json(_arquivo(), dados)
    return True


def link_para_baixar():
    """O endereço que baixa a planilha em Excel pelo navegador da pessoa, com a conta dela. O programa não acessa o Google."""
    chave = guardado().get("link")
    return f"https://docs.google.com/spreadsheets/d/{chave}/export?format=xlsx" if chave else ""


def incluir(numeros):
    """Põe na carteira os escolhidos entre os pendentes, marcados como novos (precisam de relatório inicial). Devolve quantos."""
    escolhidos = [p for p in pendentes() if p["numero"] in set(numeros)]
    fichas = ficha.carregar(todas=True)
    for p in escolhidos:
        f = ficha.nova_ficha(p["numero"])
        evidencia = f"planilha de abertura de pastas, aba {p['aba']}"
        ficha.definir(f, "cliente", p["cliente"], "migrado", evidencia)
        if p["contraria"]:
            ficha.definir(f, "parte_contraria", p["contraria"], "migrado", evidencia)
        if p["area"]:
            ficha.definir(f, "area", p["area"], "migrado", evidencia)
        if p["administrativo"]:
            ficha.definir(f, "tipo_processo", "Administrativo", "migrado", evidencia)
        f.update(precisa_relatorio_inicial=True, incluido_em=datetime.date.today().isoformat(), pasta=p["pasta"])
        fichas.append(f)
    if escolhidos:
        ficha.salvar(fichas)
    return len(escolhidos)


def ignorar(numeros):
    dados = guardado()
    dados["ignorados"] = sorted(set(dados["ignorados"]) | set(numeros))
    comum.save_json(_arquivo(), dados)
