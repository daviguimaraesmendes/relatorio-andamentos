"""Diário de Justiça (DJEN) como fonte reserva e alerta.

Duas serventias, sempre sem login e só leitura (API pública do CNJ, a mesma de djen.py):

1. ALERTA: lê as publicações novas dos processos do relatório e aponta, por regra fixa, as que parecem pedir providência
   (ordem de pagamento, penhora ou bloqueio, audiência, perícia, sessão de julgamento, prazo). O alerta fica na tela
   Avisos até uma pessoa marcar "Já conferi". Nenhum prazo é calculado: o programa mostra o trecho e quem conta é a pessoa.
2. RESERVA: quando o tribunal não pôde ser lido, as publicações desses processos viram rascunhos em Revisar, com aviso de
   que vieram do Diário. O processo continua na lista "conferir manualmente": o Diário só mostra o que foi publicado, não os
   autos, e por isso não autoriza o relatório a dizer "sem atualizações".

Guarda tudo em data/diario.json do relatório: {"consultas": {numero: quando}, "publicacoes": {id: publicação}, "falha": ...}.

Uso:  python diario.py --projeto <pasta> [--todos | --faltantes]
"""
import datetime
import hashlib
import os
import re
import sys
import unicodedata

if __name__ == "__main__" and "--projeto" in sys.argv:       # antes de importar comum: define o relatório ativo
    os.environ["RELATORIO_PROJETO"] = sys.argv[sys.argv.index("--projeto") + 1]

import carteira as cart  # noqa: E402
import comum  # noqa: E402
import ficha  # noqa: E402

DIAS_PRIMEIRA_CONSULTA = 60      # sem consulta anterior: quanto olhar para trás
DIAS_DE_FOLGA = 3                # sobreposição entre consultas: publicação pode entrar no Diário com atraso
FALHAS_SEGUIDAS = 2              # o Diário também pode estar fora do ar: não insiste processo a processo
FONTE = "Diário de Justiça Eletrônico Nacional"

ROTULOS = {"pagamento": "Ordem de pagamento", "penhora": "Penhora ou bloqueio", "audiencia": "Audiência", "pericia": "Perícia",
           "pauta": "Sessão de julgamento", "prazo": "Prazo"}
ORDEM = tuple(ROTULOS)           # do mais urgente ao menos urgente


# ---------------------------------------------------------------- texto

def plano(texto):
    """Minúsculas e sem acento, com UM caractere de saída por caractere de entrada: a posição achada aqui vale no original."""
    return "".join((unicodedata.normalize("NFKD", c)[0] if c.strip() else " ").lower()[:1] or " " for c in texto)


def texto_limpo(bruto):
    """O teor vem em HTML: só o texto, em uma linha."""
    import html
    from extrair import _SoTexto
    leitor = _SoTexto()
    leitor.feed(str(bruto or ""))
    leitor.close()
    return " ".join(html.unescape("".join(leitor.partes)).split())


_PAGAR = r"(?:pagar|pague[m]?|quitar|depositar|(?:efetu\w+|comprov\w+|realiz\w+|proced\w+)\s+(?:a\s+|ao\s+|o\s+)?(?:pagamento|deposito|quitacao))"
_REGRAS = {
    "pagamento": (
        rf"\b(?:intim\w+|cit\w+|notific\w+)\b[^.;]{{0,200}}\b{_PAGAR}\b",
        rf"\b{_PAGAR}\b[^.;]{{0,160}}\b(?:no prazo|em \d+|dentro de|sob pena|execucao|penhora)",
        rf"\bprazo\b[^.;]{{0,80}}\b{_PAGAR}\b",
        r"\bmandado de (?:citacao,? (?:penhora|pagamento)|pagamento)",
    ),
    "penhora": (r"\b(?:penhora|sisbajud|bacenjud|renajud|arresto|bloqueio (?:de|dos) (?:valores|ativos|contas))\b",),
    "audiencia": (r"\baudiencia\b[^;]{0,160}?\b\d{1,2}/\d{1,2}/\d{4}", r"\b(?:design\w+|redesign\w+|inclu\w+)\b[^.;]{0,60}\baudiencia\b"),
    "pericia": (r"\b(?:pericia|exame pericial|diligencia pericial)\b[^;]{0,160}?\b\d{1,2}/\d{1,2}/\d{4}",
                r"\b(?:design\w+|agend\w+|marc\w+)\b[^.;]{0,60}\bpericia\b"),
    "pauta": (r"\bsess(?:ao|oes)\b[^.;]{0,60}\bjulgamento\b", r"\binclu\w+ (?:em|na) pauta\b", r"\bpauta de julgamento\b"),
    "prazo": (r"\bprazo\b[^.;]{0,60}?\b\d+\s*(?:\(\s*\w+\s*\)\s*)?(?:dias|horas)\b",
              r"\b(?:em(?: ate)?|no prazo (?:de|maximo de)|dentro de)\s+\d+\s*(?:\(\s*\w+\s*\)\s*)?(?:dias|horas)\b"),
}
_REGRAS = {c: tuple(re.compile(p) for p in ps) for c, ps in _REGRAS.items()}
# "condenar a reclamada a pagar..." é o resultado da sentença, não uma ordem para pagar agora
_NAO_E_ORDEM = re.compile(r"\bconden\w+\b[^.;]{0,120}$")
QUANTO = re.compile(r"\b(\d+)\s*(?:\(\s*\w+\s*\)\s*)?(dias(?:\s+uteis)?|horas)\b")


def trecho(texto, inicio, fim, antes=60, depois=140):
    a, b = max(0, inicio - antes), min(len(texto), fim + depois)
    return ("…" if a else "") + texto[a:b].strip() + ("…" if b < len(texto) else "")


def classificar(texto):
    """[{"codigo", "rotulo", "trecho", "quanto"}] do que o texto parece pedir. Regra fixa; `quanto` ("15 dias") só quando está
    escrito no próprio trecho. Nada é calculado."""
    base, saida = plano(texto), []
    for codigo in ORDEM:
        for padrao in _REGRAS[codigo]:
            achado = next((m for m in padrao.finditer(base)
                           if codigo != "pagamento" or not _NAO_E_ORDEM.search(base[max(0, m.start() - 140):m.start()])
                           and not re.search(r"\bconden", m.group(0))), None)
            if achado:
                volta = base[max(0, achado.start() - 60):achado.end() + 60]
                q = QUANTO.search(achado.group(0)) or (QUANTO.search(volta) if codigo in ("pagamento", "prazo") else None)
                saida.append({"codigo": codigo, "rotulo": ROTULOS[codigo], "trecho": trecho(texto, *achado.span()),
                              "quanto": f"{q.group(1)} {q.group(2).replace('uteis', 'úteis')}" if q else None})
                break
    return saida


# ---------------------------------------------------------------- publicações

def _arquivo():
    return comum.DATA / "diario.json"


def carregar():
    dados = comum.load_json(_arquivo(), {}) or {}
    for chave, vazio in (("consultas", {}), ("publicacoes", {}), ("falha", None)):
        dados.setdefault(chave, vazio)
    return dados


def salvar(dados):
    comum.save_json(_arquivo(), dados)


def _link(valor):
    return valor if re.match(r"https://[^\s\"'<>]+$", str(valor or "")) else ""


def publicacao(item, numero):
    """Item da API -> publicação guardada. A mesma intimação sai uma vez por destinatário: o id vem do teor."""
    texto = texto_limpo(item.get("texto"))
    data = ficha.parse_data(item.get("data_disponibilizacao") or item.get("datadisponibilizacao"))
    if not data:
        return None
    assinatura = hashlib.sha1(f"{numero}|{data}|{comum.normalizar(texto)}".encode()).hexdigest()[:16]
    advogados = []
    for a in item.get("destinatarioadvogados") or []:
        a = a.get("advogado") or {}
        if a.get("nome") or a.get("numero_oab"):
            advogados.append({"nome": " ".join(str(a.get("nome") or "").split()), "oab": re.sub(r"\D", "", str(a.get("numero_oab") or "")).lstrip("0"),
                              "uf": str(a.get("uf_oab") or "").strip().upper()})
    return {"id": assinatura, "numero": numero, "data": data, "tribunal": item.get("siglaTribunal") or "",
            "orgao": item.get("nomeOrgao") or "", "tipo": item.get("tipoComunicacao") or "", "documento": item.get("tipoDocumento") or "",
            "texto": texto, "link": _link(item.get("link")), "advogados": advogados,
            "cancelada": bool(item.get("data_cancelamento") or item.get("motivo_cancelamento")),
            "alertas": classificar(texto), "conferida": None}


def _juntar(guardadas, nova):
    """Acrescenta ou completa a publicação. Devolve True se é nova. O "já conferi" da pessoa nunca se perde."""
    atual = guardadas.get(nova["id"])
    if atual is None:
        guardadas[nova["id"]] = nova
        return True
    vistos = {(a["nome"], a["oab"], a["uf"]) for a in atual["advogados"]}
    atual["advogados"] += [a for a in nova["advogados"] if (a["nome"], a["oab"], a["uf"]) not in vistos]
    atual["cancelada"] = atual["cancelada"] or nova["cancelada"]
    return False


def numeros_do_relatorio():
    """Os processos judiciais ativos do relatório (com os vinculados), um número por vez e sem repetir."""
    saida = []
    for f in ficha.carregar():
        saida += [n for n in ficha.todos_os_numeros(f) if cart.CNJ.search(n) and n not in saida]
    return saida


def consultar(numeros=None, *, hoje=None, buscar=None, ao_progresso=None):
    """Lê no Diário as publicações de cada processo desde a última consulta. Grava a cada processo (pode ser interrompida).
    Devolve {"consultados": [...], "novas": [ids], "falharam": [...], "fora_do_ar": bool}."""
    import djen
    buscar = buscar or djen.buscar
    hoje = hoje or datetime.date.today()
    numeros = numeros_do_relatorio() if numeros is None else list(dict.fromkeys(numeros))
    fichas = {n: f for f in ficha.carregar(todas=True) for n in ficha.todos_os_numeros(f)}
    saida = {"consultados": [], "novas": [], "falharam": [], "fora_do_ar": False}
    seguidas = 0
    for i, numero in enumerate(numeros, 1):
        dados = carregar()                          # relê: a pessoa pode ter marcado "já conferi" enquanto isto roda
        inicio = _desde(dados["consultas"].get(numero), fichas.get(numero), hoje)
        try:
            itens = buscar(numeroProcesso=numero, dataDisponibilizacaoInicio=inicio.isoformat(), dataDisponibilizacaoFim=hoje.isoformat())
        except Exception as erro:  # noqa: BLE001 - sem rede, bloqueio ou erro do Diário: o resto do programa segue
            saida["falharam"].append(numero)
            seguidas += 1
            if ao_progresso:
                ao_progresso(f"  {numero}: o Diário não respondeu ({type(erro).__name__})")
            if seguidas >= FALHAS_SEGUIDAS:
                saida["fora_do_ar"] = True
                saida["falharam"] += numeros[i:]
                break
            continue
        seguidas = 0
        novas = 0
        dados = carregar()
        for item in itens or []:
            p = publicacao(item, numero)
            if p and _juntar(dados["publicacoes"], p):
                saida["novas"].append(p["id"])
                novas += 1
        dados["consultas"][numero] = hoje.isoformat()
        salvar(dados)
        saida["consultados"].append(numero)
        if ao_progresso:
            ao_progresso(f"  {i} de {len(numeros)}: {numero}: {novas} publicação(ões) nova(s)")
    dados = carregar()
    dados["falha"] = ({"em": datetime.datetime.now().isoformat(timespec="seconds"), "processos": len(saida["falharam"])}
                      if saida["falharam"] else None)
    salvar(dados)
    return saida


def _desde(ultima, f, hoje):
    """Data inicial da consulta: a última menos a folga. Na primeira vez, 60 dias atrás ou a data-base do relatório, a que for
    mais antiga (para não deixar buraco), no máximo um ano."""
    if ultima:
        return min(datetime.date.fromisoformat(ultima), hoje) - datetime.timedelta(days=DIAS_DE_FOLGA)
    padrao = hoje - datetime.timedelta(days=DIAS_PRIMEIRA_CONSULTA)
    import fluxos
    base = ficha.data(fluxos.desde_do_processo(f)) if f else None
    return max(min(base, padrao), hoje - datetime.timedelta(days=365)) if base else padrao


def alertas(incluir_conferidas=False):
    """Publicações que pedem conferência, da mais recente para a mais antiga."""
    saida = [p for p in carregar()["publicacoes"].values()
             if p["alertas"] and not p["cancelada"] and (incluir_conferidas or not p.get("conferida"))]
    return sorted(saida, key=lambda p: (p["data"], p["numero"]), reverse=True)


def conferir(id_publicacao):
    dados = carregar()
    p = dados["publicacoes"].get(id_publicacao)
    if p is None:
        return False
    p["conferida"] = datetime.datetime.now().isoformat(timespec="seconds")
    salvar(dados)
    return True


# ---------------------------------------------------------------- publicação -> rascunho em Revisar

_FRASES = ((r"senten", "Sentença", "Publicada sentença"), (r"acord", "Acórdão", "Publicado acórdão"),
           (r"decis", "Decisão", "Publicada decisão"), (r"despacho", "Despacho", "Publicado despacho"),
           (r"pauta", "Pauta de julgamento", "Publicada pauta de julgamento"), (r"edital", "Edital", "Publicado edital"),
           (r"distribui", "Distribuição", "Publicada a distribuição do processo"))
ALERTA_RESERVA = ("Veio do Diário de Justiça, não dos autos. A data é a da publicação, que pode ser posterior à do ato. Confira se o "
                  "mesmo ato já não está no relatório.")


def _tipo_e_frase(p):
    alvo = plano(f"{p['documento']} {p['tipo']}")
    for padrao, tipo, frase in _FRASES:
        if re.search(padrao, alvo):
            return tipo, f"{frase} no Diário de Justiça."
    return "Intimação", "Publicada intimação no Diário de Justiça."


def para_revisao(ids):
    """Cria um rascunho por publicação (documento com o texto já extraído: o resumo segue as regras de IA e consentimento do
    relatório). Não repete o que já existe. Devolve quantos criou."""
    dados = carregar()
    fichas = {n: f for f in ficha.carregar(todas=True) for n in ficha.todos_os_numeros(f)}
    trabalho = comum.EventosEmUso()
    existentes = {e["id"] for e in trabalho.lista}
    criados = 0
    for chave in ids:
        p = dados["publicacoes"].get(chave)
        if p is None or p["cancelada"]:
            continue
        f = fichas.get(p["numero"])
        id_evento = f"{p['numero']}:dj{p['id'][:10]}"
        p["evento"] = id_evento
        if id_evento in existentes:
            continue
        tipo, frase = _tipo_e_frase(p)
        destino = comum.TEXTOS_DIR / f"{id_evento.replace(':', '_')}.txt"
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(p["texto"], encoding="utf-8")
        cliente = (ficha.obter(f, "cliente") if f else "") or ""
        avisos = [ALERTA_RESERVA]
        avisos += [f"{a['rotulo']}{' (' + a['quanto'] + ')' if a['quanto'] else ''}: “{a['trecho']}”" for a in p["alertas"]]
        trabalho.lista.append({
            "id": id_evento, "tipo_evento": "documento", "numero": p["numero"], "cliente": cliente,
            "apelido": (f or {}).get("apelido") or cliente, "titulo": f"{tipo} (Diário de Justiça)", "detectado_em": datetime.datetime.now().isoformat(timespec="seconds"), "status": "extraido",
            "tipo": tipo, "descricao": "", "doc_id": "", "data": ficha.data_br(p["data"]), "grau": None, "arquivo": None, "print": None,
            "texto_arquivo": str(destino), "origem_texto": "diario", "fonte": FONTE, "frase_fixa": frase, "alertas": avisos})
        existentes.add(id_evento)
        criados += 1
    if criados:
        trabalho.gravar()
    salvar(dados)
    return criados


def reserva(numeros, *, hoje=None, buscar=None, ao_progresso=None):
    """O tribunal não respondeu para `numeros`: lê o Diário e leva o que houver de novo a Revisar.
    Devolve o resultado de `consultar` mais "rascunhos"."""
    if not numeros or (buscar is None and os.environ.get("RELATORIO_SEM_DIARIO")):
        return {"consultados": [], "novas": [], "falharam": [], "fora_do_ar": False, "rascunhos": 0}
    r = consultar(numeros, hoje=hoje, buscar=buscar, ao_progresso=ao_progresso)
    alvo = set(r["consultados"])
    base = {n: _data_base(f) for f in ficha.carregar(todas=True) for n in ficha.todos_os_numeros(f)}
    ids = [p["id"] for p in carregar()["publicacoes"].values()       # inclui o que só tinha virado alerta em consulta anterior
           if p["numero"] in alvo and not p.get("evento") and p["data"] > (base.get(p["numero"]) or "")]
    r["rascunhos"] = para_revisao(ids)
    return r


def _data_base(f):
    import fluxos
    return fluxos.desde_do_processo(f) or ""


def nao_lidos_no_tribunal():
    """Processos que a última coleta não leu: os da lista "conferir manualmente" e os que ficaram pendentes na fila."""
    import fila
    f = fila.Fila()
    numeros = [i["numero"] for i in f.conferir_manualmente()]
    numeros += [i["numero"] for i in f.itens() if i["estado"] in ("pendente", "coletando", "erro")]
    return [n for n in dict.fromkeys(numeros) if cart.CNJ.search(n)]


def aviso_da_reserva(r):
    """O aviso estruturado que o ciclo guarda e a tela mostra, ou None."""
    if not r["consultados"] and not r["falharam"]:
        return None
    if r["consultados"]:
        texto = (f"O tribunal não pôde ser lido em {len(r['consultados'])} processo(s); procurei no Diário de Justiça e levei "
                 f"{r['rascunhos']} publicação(ões) para Revisar. O Diário mostra só o que foi publicado: confira esses processos à mão.")
    else:
        texto = "O tribunal não pôde ser lido e o Diário de Justiça também não respondeu. Tente de novo mais tarde, em Avisos."
    return {"nivel": "atencao", "codigo": "diario_reserva" if r["consultados"] else "diario_fora_do_ar", "onde": "Diário de Justiça", "mensagem": texto}


def main(args):
    faltantes = "--faltantes" in args
    numeros = nao_lidos_no_tribunal() if faltantes else numeros_do_relatorio()
    if not numeros:
        print("Nenhum processo judicial para procurar no Diário de Justiça.", flush=True)
        return
    print(f"Procurando {len(numeros)} processo(s) no Diário de Justiça (cerca de {max(1, round(len(numeros) * 3.5 / 60))} minuto(s); sem login).", flush=True)
    escrever = lambda t: print(t, flush=True)  # noqa: E731
    r = reserva(numeros, ao_progresso=escrever) if faltantes else consultar(numeros, ao_progresso=escrever)
    if r["fora_do_ar"]:
        print("O Diário de Justiça não está respondendo agora. Tente de novo mais tarde.", flush=True)
    if r.get("rascunhos"):
        import fluxos
        fluxos.processar_eventos(None)
        print(f"{r['rascunhos']} publicação(ões) foram para Revisar.", flush=True)
    print(f"{len(r['consultados'])} processo(s) consultado(s), {len(r['novas'])} publicação(ões) nova(s), "
          f"{len(alertas())} alerta(s) para conferir na tela Avisos.", flush=True)


if __name__ == "__main__":
    if "--help" in sys.argv or "-h" in sys.argv:
        print(__doc__)
    else:
        main(sys.argv[1:])
