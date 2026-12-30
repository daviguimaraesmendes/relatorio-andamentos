"""Avisos que não dependem de nova coleta: tribunal sem cadastro, advogado antigo ainda intimado e administrativo parado.

Só leitura do que já está no computador. As listas de advogados ficam no projeto.json do relatório ("advogados_escritorio" e
"advogados_anteriores"), uma pessoa por linha: "Nome Completo, OAB/CE 12345".
"""
import datetime
import re

import comum
import ficha

DIAS_ADMINISTRATIVO = 180        # meio ano sem notícia: hora de olhar
DIAS_DE_INTIMACAO = 120          # intimação mais antiga que isto não diz quem é o advogado de hoje
UFS = "AC|AL|AP|AM|BA|CE|DF|ES|GO|MA|MT|MS|MG|PA|PB|PR|PE|PI|RJ|RN|RS|RO|RR|SC|SE|SP|TO"


# ---------------------------------------------------------------- tribunais

def tribunais():
    """Situação do cadastro no PJe de cada TRT da carteira: [{"tribunal", "processos", "situacao", "em"}].
    situacao: "sem_cadastro", "ok" ou "nao_testado"."""
    import pdpj
    import pje_trt
    cadastros, contagem = pdpj.cadastros(), {}
    for f in ficha.carregar():
        trt = pje_trt.trt_do_numero(f["numero"])
        if trt:
            contagem[f"TRT{trt}"] = contagem.get(f"TRT{trt}", 0) + 1
    nomes = sorted(set(contagem) | {t for t, c in cadastros.items() if c.get("situacao") == "sem_cadastro"},
                   key=lambda t: (int((re.search(r"\d+", t) or ["99"])[0]), t))
    return [{"tribunal": t, "processos": contagem.get(t.split(" ")[0], 0), "situacao": cadastros.get(t, {}).get("situacao") or "nao_testado",
             "em": cadastros.get(t, {}).get("em")} for t in nomes]


# ---------------------------------------------------------------- advogados

def ler_advogado(linha):
    """"Nome, OAB/CE 12.345" -> {"nome", "oab", "uf"}; None se a linha não tem nada."""
    linha = " ".join(str(linha or "").split())
    if not linha:
        return None
    m = re.search(rf"\boab\b[\s/:nº.-]*({UFS})?[\s/:nº.-]*(\d[\d.]*)(?:[-/ ]*[A-Z]\b)?(?:\s*[/-]?\s*({UFS})\b)?", linha, re.I)
    if not m:
        return {"nome": linha.strip(" ,;-"), "oab": "", "uf": ""}
    return {"nome": linha[:m.start()].strip(" ,;-("), "oab": re.sub(r"\D", "", m.group(2)).lstrip("0"), "uf": (m.group(1) or m.group(3) or "").upper()}


def advogados(quais):
    """`quais`: "escritorio" ou "anteriores"."""
    return [a for linha in comum.projeto().get(f"advogados_{quais}") or [] if (a := ler_advogado(linha))]


def guardar_advogados(escritorio, anteriores):
    proj = comum.projeto()
    for quais, texto in (("escritorio", escritorio), ("anteriores", anteriores)):
        proj[f"advogados_{quais}"] = [" ".join(l.split()) for l in str(texto or "").splitlines() if l.strip()]
    comum.salvar_projeto(proj)


def mesmo_advogado(a, b):
    """Com OAB nos dois, vale a OAB (e a UF, se as duas a trazem); senão, o nome completo igual."""
    if a["oab"] and b["oab"]:
        return a["oab"] == b["oab"] and (not a["uf"] or not b["uf"] or a["uf"] == b["uf"])
    return bool(a["nome"]) and comum.normalizar(a["nome"]) == comum.normalizar(b["nome"])


def intimacoes_a_conferir(hoje=None):
    """Pela intimação mais recente de cada processo no Diário: [{"numero", "cliente", "data", "codigo", "nomes"}].
    "advogado_anterior": alguém da lista de anteriores ainda foi intimado. "escritorio_ausente": havia advogados intimados, nenhum do
    escritório (pode ter sido intimada só a outra parte: é para conferir, não é certeza)."""
    import diario
    hoje = hoje or datetime.date.today()
    nossos, antigos = advogados("escritorio"), advogados("anteriores")
    if not nossos and not antigos:
        return []
    ativos = {n: ficha.obter(f, "cliente") or "" for f in ficha.carregar() for n in ficha.todos_os_numeros(f)}
    corte = (hoje - datetime.timedelta(days=DIAS_DE_INTIMACAO)).isoformat()
    ultima = {}
    for p in diario.carregar()["publicacoes"].values():
        if p["cancelada"] or not p["advogados"] or p["numero"] not in ativos or p["data"] < corte:
            continue
        if p["data"] > ultima.get(p["numero"], {"data": ""})["data"]:
            ultima[p["numero"]] = {"data": p["data"], "advogados": list(p["advogados"])}
        elif p["data"] == ultima[p["numero"]]["data"]:
            ultima[p["numero"]]["advogados"] += p["advogados"]      # no mesmo dia pode sair uma publicação para cada parte
    saida = []
    for numero, u in ultima.items():
        velhos = [a["nome"] for a in u["advogados"] if any(mesmo_advogado(a, x) for x in antigos)]
        temos = any(mesmo_advogado(a, x) for a in u["advogados"] for x in nossos)
        comum_ = {"numero": numero, "cliente": ativos[numero], "data": u["data"]}
        if velhos:
            saida.append({**comum_, "codigo": "advogado_anterior", "nomes": sorted(set(velhos)), "escritorio_tambem": temos})
        elif nossos and not temos:
            saida.append({**comum_, "codigo": "escritorio_ausente", "nomes": [], "escritorio_tambem": False})
    return sorted(saida, key=lambda x: (x["codigo"], x["data"]))


# ---------------------------------------------------------------- administrativos

def _ultima_noticia(f, eventos):
    base = f.get("linha_de_base") or {}
    datas = [ficha.obter(f, "ultimo_andamento"), base.get("ultimo_andamento"), (f.get("conferencia_manual") or {}).get("em")]
    datas += [ficha.parse_data(e.get("data")) for e in eventos if e.get("numero") == f["numero"] and e.get("status") != "descartado"]
    return max((d for d in datas if d), default=None)


def administrativos_parados(dias=DIAS_ADMINISTRATIVO, hoje=None):
    """Administrativos ativos sem notícia há `dias` ou mais (ou sem data nenhuma), do mais antigo ao mais recente."""
    hoje = hoje or datetime.date.today()
    eventos, saida = comum.eventos(), []
    for f in ficha.carregar():
        if not ficha.eh_administrativo(f):
            continue
        ultima = _ultima_noticia(f, eventos)
        parado = (hoje - ficha.data(ultima)).days if ultima else None
        if parado is None or parado >= dias:
            saida.append({"numero": f["numero"], "orgao": f.get("tribunal") or "", "cliente": ficha.obter(f, "cliente") or "",
                          "objeto": ficha.obter(f, "objeto") or ficha.obter(f, "assunto") or "", "ultima": ultima, "dias": parado})
    return sorted(saida, key=lambda x: (x["ultima"] or "", x["numero"]))


def registrar_conferencia(numero, nota="", hoje=None):
    """A pessoa olhou o processo no órgão: o lembrete recomeça a contar. Com `nota`, o que ela viu vira rascunho em Revisar."""
    hoje = hoje or datetime.date.today()
    fichas = ficha.carregar(todas=True)
    f = next((x for x in fichas if x["numero"] == numero and ficha.eh_administrativo(x)), None)
    if f is None:
        return False
    f["conferencia_manual"] = {"em": hoje.isoformat()}
    ficha.salvar(fichas)
    nota = " ".join(str(nota or "").split())
    if nota:
        import fluxos
        lista = comum.eventos()
        id_evento = fluxos._id_do_evento(numero, "manual", f"{hoje.isoformat()}|{nota}")
        if all(e["id"] != id_evento for e in lista):
            cliente = ficha.obter(f, "cliente") or ""
            lista.append({"id": id_evento, "tipo_evento": "movimento", "numero": numero, "cliente": cliente, "apelido": f.get("apelido") or cliente,
                          "titulo": nota, "detectado_em": datetime.datetime.now().isoformat(timespec="seconds"), "status": "rascunho",
                          "data": hoje.strftime("%d/%m/%Y"), "chave": f"manual|{hoje.isoformat()}|{nota}", "print": None, "grau": None,
                          "frase": nota, "conteudo": "", "motor": "regra", "fonte": "conferência manual",
                          "alertas": ["Anotado na conferência manual. A data é a do dia da conferência: troque se o ato for de outro dia."]})
            comum.salvar_eventos(lista)
    return True


# ---------------------------------------------------------------- resumo para o Início

def resumo():
    """Contagens para o cartão do Início. Cada parte é independente: a falha de uma não esconde as outras."""
    import agenda
    import diario
    import pastas

    def contar(funcao):
        try:
            return funcao()
        except Exception:  # noqa: BLE001 - o cartão é informativo
            return 0
    limite = (datetime.date.today() + datetime.timedelta(days=7)).isoformat()
    return {"diario": contar(lambda: len(diario.alertas())),
            "agenda": contar(lambda: sum(c["data"] <= limite for c in agenda.compromissos())),
            "tribunais": contar(lambda: sum(t["situacao"] == "sem_cadastro" for t in tribunais())),
            "advogados": contar(lambda: sum(i["codigo"] == "advogado_anterior" for i in intimacoes_a_conferir())),
            "administrativos": contar(lambda: len(administrativos_parados())),
            "pastas": contar(lambda: len(pastas.pendentes()))}
