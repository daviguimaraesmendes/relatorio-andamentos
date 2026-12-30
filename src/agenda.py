"""Agenda: audiências, perícias, sessões de julgamento e prazos a conferir, com arquivo .ics para o calendário.

De onde vem cada compromisso (nada é buscado na internet; só o que já está no computador):
  - publicações do Diário de Justiça guardadas por diario.py;
  - documentos e andamentos coletados (texto, resumo e os campos "Audiência" e "Prazo" da revisão);
  - histórico escrito no relatório anterior;
  - o que a pessoa acrescenta à mão.

Regra: a data precisa estar escrita perto da palavra "audiência", "perícia" ou "sessão de julgamento". Prazo NUNCA é calculado:
o programa cria um lembrete "conferir prazo" no dia de semana seguinte à publicação, com o texto do prazo como está no
documento; a contagem (dias úteis, feriados, recesso) é de quem confere.

Guarda em data/agenda.json só o que a pessoa fez: {"manuais": [...], "ocultos": [ids]}.
"""
import datetime
import hashlib
import re
from pathlib import Path

import comum
import diario
import ficha

ROTULOS = {"audiencia": "Audiência", "pericia": "Perícia", "julgamento": "Sessão de julgamento", "prazo": "Conferir prazo",
           "outro": "Compromisso"}
_PALAVRAS = {"audiencia": re.compile(r"\baudiencias?\b"), "pericia": re.compile(r"\b(?:pericias?|exame pericial|diligencia pericial)\b"),
             "julgamento": re.compile(r"\bsess(?:ao|oes)\b[^.;]{0,60}\bjulgamento\b|\bpauta de julgamento\b|\binclu\w+ (?:em|na) pauta\b")}
_MESES = {m: i for i, m in enumerate(("janeiro", "fevereiro", "marco", "abril", "maio", "junho", "julho", "agosto", "setembro",
                                      "outubro", "novembro", "dezembro"), 1)}
_DATA = re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b|\b(\d{1,2})[ºo°]?\s+de\s+([a-z]+)\s+de\s+(\d{4})\b")
_HORA = re.compile(r"^[\s,;()-]*(?:\(?[a-z]+-feira\)?[\s,]*)?(?:a?s\s+|as\s*)?(\d{1,2})\s*(?::|h(?:oras)?\s*(?:e\s+)?)\s*(\d{2})?(?:\s*min\w*)?\b")
_CANCELADA = re.compile(r"\b(?:cancelad|retirad[ao] de pauta|desmarcad|nao (?:se )?realizad|adiad|redesignad)")
_DEPOIS, _ANTES = 200, 90        # até onde procurar a data a partir da palavra
DIAS_DE_PRAZO = 45               # publicação mais antiga que isto não gera mais lembrete de prazo


def _data(m):
    try:
        if m.group(1):
            return datetime.date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        return datetime.date(int(m.group(6)), _MESES.get(m.group(5), 0), int(m.group(4)))
    except ValueError:
        return None


def _hora(base, fim):
    m = _HORA.match(base[fim:fim + 40])
    if not m or int(m.group(1)) > 23 or int(m.group(2) or 0) > 59:
        return None
    return f"{int(m.group(1)):02d}:{int(m.group(2) or 0):02d}"


def achar(texto, hoje):
    """[{"tipo", "data" ISO, "hora" "HH:MM"|None, "trecho", "duvida": bool}] dos atos com data de hoje em diante escritos no texto."""
    base = diario.plano(texto or "")
    datas = [(m, d) for m in _DATA.finditer(base) if (d := _data(m)) and d >= hoje]
    if not datas:
        return []
    palavras = sorted((m.start(), m.end(), tipo) for tipo, padrao in _PALAVRAS.items() for m in padrao.finditer(base))
    saida, vistos = [], set()
    for m, d in datas:
        # a palavra mais próxima manda: antes da data (o comum: "audiência para o dia...") ou logo depois ("dia..., audiência")
        antes = [(m.start() - f, i, f, t) for i, f, t in palavras if 0 <= m.start() - f <= _DEPOIS]
        depois = [(i - m.end() + _DEPOIS, i, f, t) for i, f, t in palavras if 0 <= i - m.end() <= _ANTES]
        perto = min(antes + depois, default=None)
        if perto is None:
            continue
        _, inicio, fim, tipo = perto
        chave = (tipo, d)
        if chave in vistos:
            continue
        vistos.add(chave)
        a, b = min(inicio, m.start()), max(fim, m.end())
        saida.append({"tipo": tipo, "data": d.isoformat(), "hora": _hora(base, m.end()), "trecho": diario.trecho(texto, a, b, 50, 90),
                      "duvida": bool(_CANCELADA.search(base[max(0, a - 80):b + 60]))})
    return saida


# ---------------------------------------------------------------- guardar o que a pessoa fez

def _arquivo():
    return comum.DATA / "agenda.json"


def _guardado():
    dados = comum.load_json(_arquivo(), {}) or {}
    return {"manuais": dados.get("manuais") or [], "ocultos": dados.get("ocultos") or []}


def acrescentar(data, descricao, *, hora=None, numero="", tipo="outro"):
    """Compromisso digitado pela pessoa. Devolve o id, ou None se a data ou a descrição não servem."""
    iso, descricao = ficha.parse_data(data), " ".join(str(descricao or "").split())
    if hora and not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", hora):
        hora = None
    if not iso or not descricao:
        return None
    dados = _guardado()
    novo = {"id": _id(numero, tipo, iso, descricao), "tipo": tipo if tipo in ROTULOS else "outro", "data": iso, "hora": hora or None,
            "numero": numero.strip(), "descricao": descricao[:300]}
    dados["manuais"] = [m for m in dados["manuais"] if m["id"] != novo["id"]] + [novo]
    dados["ocultos"] = [i for i in dados["ocultos"] if i != novo["id"]]
    comum.save_json(_arquivo(), dados)
    return novo["id"]


def ocultar(id_compromisso):
    """"Tirar da lista": sai da tela e do arquivo do calendário. O alerta do Diário continua em Avisos até ser conferido lá."""
    dados = _guardado()
    dados["manuais"] = [m for m in dados["manuais"] if m["id"] != id_compromisso]
    dados["ocultos"] = sorted(set(dados["ocultos"]) | {id_compromisso})
    comum.save_json(_arquivo(), dados)


# ---------------------------------------------------------------- montar a lista

def _id(*partes):
    return hashlib.sha1("|".join(str(p or "") for p in partes).encode()).hexdigest()[:16]


def _primeiro_dia_util(iso):
    """O dia de semana seguinte à publicação (feriado não é considerado: é só o dia do lembrete, não o do prazo)."""
    d = ficha.data(iso) + datetime.timedelta(days=1)
    while d.weekday() >= 5:
        d += datetime.timedelta(days=1)
    return d


def _texto_do_evento(ev):
    partes = [str(ev.get(c) or "") for c in ("titulo", "frase", "conteudo")]
    if ev.get("texto_arquivo"):
        try:
            partes.append(Path(ev["texto_arquivo"]).read_text(encoding="utf-8")[:200_000])
        except OSError:
            pass
    return " . ".join(partes)


def compromissos(hoje=None):
    """Tudo o que está por vir, em ordem de data: [{"id", "tipo", "rotulo", "data", "hora", "numero", "cliente", "descricao", "fonte",
    "duvida"}]. O mesmo ato visto em duas fontes sai uma vez só (vale a que tem hora)."""
    hoje = hoje or datetime.date.today()
    dados = _guardado()
    fichas = ficha.carregar(todas=True)
    cliente_de = {n: ficha.obter(f, "cliente") or "" for f in fichas for n in ficha.todos_os_numeros(f)}
    achados = {}

    def por(numero, tipo, data, hora, descricao, fonte, duvida=False, detalhe=""):
        chave = (numero, tipo, data, detalhe)
        c = {"id": _id(numero, tipo, "" if tipo == "prazo" else data, detalhe), "tipo": tipo, "rotulo": ROTULOS[tipo], "data": data, "hora": hora, "numero": numero,
             "cliente": cliente_de.get(numero, ""), "descricao": descricao, "fonte": fonte, "duvida": duvida}
        atual = achados.get(chave)
        if atual is None or (hora and not atual["hora"]):
            achados[chave] = c

    def ler(numero, texto, fonte):
        for a in achar(texto, hoje):
            por(numero, a["tipo"], a["data"], a["hora"], a["trecho"], fonte, a["duvida"])

    def lembrete(numero, publicado, quanto, descricao, fonte, detalhe):
        if publicado and 0 <= (hoje - ficha.data(publicado)).days <= DIAS_DE_PRAZO:
            dia = max(_primeiro_dia_util(publicado), hoje).isoformat()
            quando = ficha.data_br(publicado)
            por(numero, "prazo", dia, None, f"{quanto + ' · ' if quanto else ''}{descricao} (de {quando})", fonte, detalhe=detalhe)

    for p in diario.carregar()["publicacoes"].values():
        if p["cancelada"]:
            continue
        ler(p["numero"], p["texto"], "Diário de Justiça")
        pede = next((a for a in p["alertas"] if a["codigo"] in ("pagamento", "prazo")), None)
        if pede and not p.get("conferida"):
            lembrete(p["numero"], p["data"], pede["quanto"], f"{pede['rotulo']}: {pede['trecho']}", "Diário de Justiça", p["id"])
    for ev in comum.eventos():
        if ev.get("status") == "descartado" or ev.get("origem_texto") == "diario":
            continue
        fonte = "documento dos autos" if ev.get("tipo_evento") == "documento" else "andamento"
        if ev.get("audiencia"):
            ler(ev["numero"], f"audiência {ev['audiencia']}", "campo Audiência da revisão")
        ler(ev["numero"], _texto_do_evento(ev), fonte)
        if ev.get("prazo") and ev.get("status") in ("rascunho", "aprovado"):
            lembrete(ev["numero"], ficha.parse_data(ev.get("data")), ev["prazo"], ev.get("frase") or ev.get("titulo") or "", fonte, ev["id"])
    for f in fichas:
        ler(f["numero"], (f.get("linha_de_base") or {}).get("andamentos_texto") or "", "relatório anterior")
    lista = list(achados.values())
    # duas datas para o mesmo tipo de ato no mesmo processo: pode ter havido redesignação
    por_ato = {}
    for c in lista:
        if c["tipo"] != "prazo":
            por_ato.setdefault((c["numero"], c["tipo"]), []).append(c)
    for grupo in por_ato.values():
        if len(grupo) > 1:
            for c in grupo:
                c["duvida"] = True
    lista += [{**m, "rotulo": ROTULOS[m["tipo"]], "cliente": cliente_de.get(m["numero"], ""), "fonte": "incluído à mão", "duvida": False}
              for m in dados["manuais"] if m["data"] >= hoje.isoformat()]
    ocultos = set(dados["ocultos"])
    return sorted((c for c in lista if c["id"] not in ocultos), key=lambda c: (c["data"], c["hora"] or "", c["numero"], c["id"]))


# ---------------------------------------------------------------- arquivo .ics

def _escapar(texto):
    texto = re.sub(r"[\x00-\x08\x0b-\x1f]", " ", str(texto or ""))
    return texto.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _dobrar(linha):
    """Linhas de até 75 bytes, sem cortar um caractere no meio (exigência do formato)."""
    partes, atual, limite = [], "", 75
    for c in linha:
        if len((atual + c).encode()) > limite:
            partes.append(atual)
            atual, limite = "", 74
        atual += c
    return "\r\n ".join(partes + [atual])


def ics(lista, *, com_cliente=False, agora=None):
    """Arquivo de calendário (serve para Google, Outlook e Apple). Sem hora escrita no documento, vira evento de dia inteiro. O
    identificador é estável: importar de novo atualiza em vez de repetir. Lembrete um dia antes."""
    agora = agora or datetime.datetime.now(datetime.timezone.utc)
    linhas = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Relatorio de Andamentos//Agenda//PT-BR", "CALSCALE:GREGORIAN", "METHOD:PUBLISH"]
    for c in lista:
        d = ficha.data(c["data"])
        titulo = f"{c['rotulo']}{' (confirmar)' if c['duvida'] else ''}: {c['numero'] or c['descricao'][:60]}"
        if com_cliente and c["cliente"]:
            titulo += f" - {c['cliente']}"
        descricao = f"Fonte: {c['fonte']}. Confira nos autos antes de confiar nesta data."
        if com_cliente or c["fonte"] == "incluído à mão":       # o trecho do documento pode trazer nomes
            descricao = f"{c['descricao']}\n{descricao}"
        linhas += ["BEGIN:VEVENT", f"UID:{c['id']}@relatorio-andamentos", f"DTSTAMP:{agora:%Y%m%dT%H%M%SZ}"]
        if c["hora"]:
            inicio = datetime.datetime.combine(d, datetime.time.fromisoformat(c["hora"]))
            linhas += [f"DTSTART:{inicio:%Y%m%dT%H%M%S}", f"DTEND:{inicio + datetime.timedelta(hours=1):%Y%m%dT%H%M%S}"]
        else:
            linhas += [f"DTSTART;VALUE=DATE:{d:%Y%m%d}", f"DTEND;VALUE=DATE:{d + datetime.timedelta(days=1):%Y%m%d}"]
        linhas += [f"SUMMARY:{_escapar(titulo)}", f"DESCRIPTION:{_escapar(descricao)}", "BEGIN:VALARM", "ACTION:DISPLAY",
                   f"DESCRIPTION:{_escapar(titulo)}", "TRIGGER:-P1D", "END:VALARM", "END:VEVENT"]
    return "\r\n".join(_dobrar(l) for l in linhas + ["END:VCALENDAR"]) + "\r\n"
