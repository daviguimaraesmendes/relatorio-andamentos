"""Atualização a partir de outra planilha (ou de um relatório em Word), sem apagar o que o escritório escreveu.

Lê o arquivo com os mesmos leitores da importação e compara, campo a campo, com o que o relatório já tem:
  - campo VAZIO no relatório e preenchido no arquivo: proposta marcada para preencher;
  - campo DIFERENTE: proposta desmarcada, com os dois valores lado a lado; só troca se a pessoa marcar;
  - andamento do arquivo posterior à data-base e que o relatório não tem: vira rascunho em Revisar.
Nada muda antes de a pessoa aplicar, e antes de aplicar o programa guarda uma cópia da carteira em data/copias/.
O arquivo enviado nunca é alterado. A proposta em aberto fica em data/planilha_externa.json.
"""
import datetime
import hashlib
import re
import shutil
from difflib import SequenceMatcher
from pathlib import Path

import comum
import ficha

IGNORADOS = ("cliente", "momento_qualificador")     # o cliente vem abreviado nas planilhas; o qualificador acompanha o momento


def _arquivo():
    return comum.DATA / "planilha_externa.json"


def _iguais(a, b):
    return comum.normalizar(str(a)) == comum.normalizar(str(b))


def mostrar(campo, valor):
    """Valor da ficha como a pessoa lê."""
    tipo = ficha.CAMPOS[campo][2]
    if tipo == "data":
        return ficha.data_br(valor)
    if tipo == "dinheiro":
        return ficha.dinheiro_br(valor)
    if campo in ficha.PERCENTUAIS:
        return f"{float(valor) * 100:g}%".replace(".", ",")
    return str(valor)


def _parecido(novo, existentes):
    a = comum.normalizar(novo)
    for texto in existentes:
        b = comum.normalizar(texto)
        if a and b and (a in b or b in a or SequenceMatcher(None, a, b, autojunk=False).ratio() >= 0.6):
            return True
    return False


def _ja_no_relatorio(f, eventos):
    """{data ISO: [textos]} de tudo o que o relatório já conta sobre o processo."""
    from leitores.base import analisar_andamentos
    saida = {}
    textos = [(f.get("linha_de_base") or {}).get("andamentos_texto"), (f.get("ultimo_texto_gravado") or {}).get("texto")]
    for texto in textos:
        for a in analisar_andamentos(texto or "")["andamentos"]:
            saida.setdefault(a["data"], []).append(a["texto"])
    numeros = set(ficha.todos_os_numeros(f))
    for e in eventos:
        if e.get("numero") in numeros:
            data = ficha.parse_data(e.get("data"))
            saida.setdefault(data, []).append(" ".join(str(e.get(c) or "") for c in ("frase", "conteudo")))
    return saida


_DATA_NO_COMECO = re.compile(r"(?:^|\n)\s*(?:em\s+)?(\d{1,2}/\d{1,2}/\d{4})\s*[:,–-]\s*", re.I)


def _andamentos(p):
    """Os andamentos lidos pelo leitor; se o arquivo de fora não usa o nosso padrão ("Em DD/MM/AAAA, ..."), aceita também uma data no
    começo de cada linha ("DD/MM/AAAA: ..."). Fora disso não adivinha: a tela diz quais processos têm texto não comparado."""
    if p.get("andamentos"):
        return p["andamentos"]
    texto = p.get("andamentos_texto") or ""
    marcas = list(_DATA_NO_COMECO.finditer(texto))
    saida = []
    for m, seguinte in zip(marcas, marcas[1:] + [None]):
        data, corpo = ficha.parse_data(m.group(1)), " ".join(texto[m.end():seguinte.start() if seguinte else len(texto)].split())
        if data and corpo:
            saida.append({"data": data, "texto": corpo})
    return saida


def propor(caminho, nome=None):
    """Compara o arquivo com o relatório e guarda a proposta. Devolve-a, ou {"erro"}."""
    import fluxos
    import leitores
    rel = leitores.ler(caminho)
    if not rel.get("processos"):
        motivo = next((a["mensagem"] for a in rel.get("avisos", []) if a.get("nivel") == "erro"), "nenhum processo reconhecido.")
        return {"erro": f"Não consegui usar este arquivo: {motivo}"}
    novas, _ = fluxos.fichas_do_relatorio(rel, nome or Path(caminho).name)
    andamentos = {p["numero"]: _andamentos(p) for p in rel["processos"] if p.get("numero")}
    atuais = {n: f for f in ficha.carregar(todas=True) for n in ficha.todos_os_numeros(f)}
    eventos = comum.eventos()
    proposta = {"arquivo": nome or Path(caminho).name, "em": datetime.datetime.now().isoformat(timespec="seconds"), "processos": [],
                "fora_da_carteira": [], "sem_diferenca": 0, "antigos": 0,
                "texto_nao_comparado": [p["numero"] for p in rel["processos"] if p.get("numero") and p.get("andamentos_texto")
                                        and not andamentos[p["numero"]]],
                "colunas_sem_destino": [c["coluna"] for c in rel.get("colunas_sem_destino", []) if c.get("coluna")]}
    vistos = set()
    for nova in novas:
        numero, f = nova["numero"], atuais.get(nova["numero"])
        if f is None:
            proposta["fora_da_carteira"].append(numero)
            continue
        if numero in vistos:                # o mesmo processo em duas linhas: vale a primeira, a outra fica para a pessoa
            continue
        vistos.add(numero)
        item = {"numero": numero, "cliente": ficha.obter(f, "cliente") or "", "campos": [], "andamentos": []}
        if f["numero"] == numero:           # número vinculado (recurso, agravo) não mexe na capa do principal
            for campo, c in nova["campos"].items():
                if campo in IGNORADOS or c.get("origem") == "derivado":
                    continue
                atual = ficha.obter(f, campo)
                if atual not in (None, "") and _iguais(atual, c["valor"]):
                    continue
                item["campos"].append({"campo": campo, "rotulo": ficha.CAMPOS[campo][0], "atual": atual, "novo": c["valor"],
                                       "origem_atual": ficha.origem(f, campo) if atual not in (None, "") else None})
        base = fluxos.desde_do_processo(f) or ""
        ja = _ja_no_relatorio(f, eventos)
        for a in andamentos.get(numero, []):
            if not a.get("texto") or _parecido(a["texto"], ja.get(a["data"], [])):
                continue
            if a["data"] <= base:
                proposta["antigos"] += 1
                continue
            item["andamentos"].append({"data": a["data"], "texto": a["texto"]})
        if item["campos"] or item["andamentos"]:
            proposta["processos"].append(item)
        else:
            proposta["sem_diferenca"] += 1
    comum.save_json(_arquivo(), proposta)
    return proposta


def aberta():
    return comum.load_json(_arquivo(), None)


def descartar():
    _arquivo().unlink(missing_ok=True)


def chave_do_campo(numero, campo):
    return f"c|{numero}|{campo}"


def chave_do_andamento(numero, a):
    return f"a|{numero}|{hashlib.sha1((a['data'] + '|' + a['texto']).encode()).hexdigest()[:12]}"


def aplicar(escolhidas):
    """Grava só o que a pessoa marcou. Preencher vazio entra como "migrado"; trocar um valor é decisão da pessoa ("humano"). Campo que
    mudou no relatório depois da comparação não é tocado. Devolve {"campos", "andamentos", "mudaram", "copia"} ou None."""
    proposta = aberta()
    if not proposta:
        return None
    escolhidas = set(escolhidas)
    fichas = ficha.carregar(todas=True)
    por_numero = {f["numero"]: f for f in fichas}
    principal = {n: f for f in fichas for n in ficha.todos_os_numeros(f)}
    trabalho = comum.EventosEmUso()
    ids = {e["id"] for e in trabalho.lista}
    r = {"campos": 0, "andamentos": 0, "mudaram": 0, "copia": None}
    evidencia = f"arquivo {proposta['arquivo']}"
    for item in proposta["processos"]:
        numero = item["numero"]
        for c in item["campos"]:
            f = por_numero.get(numero)
            if f is None or chave_do_campo(numero, c["campo"]) not in escolhidas:
                continue
            if (ficha.obter(f, c["campo"]) or None) != (c["atual"] or None):
                r["mudaram"] += 1
                continue
            vazio = c["atual"] in (None, "")
            r["campos"] += ficha.definir(f, c["campo"], c["novo"], "migrado" if vazio else "humano", evidencia, forcar=not vazio)
        for a in item["andamentos"]:
            chave = chave_do_andamento(numero, a)
            id_evento = f"{numero}:pl{chave.rsplit('|', 1)[1][:10]}"
            if chave not in escolhidas or id_evento in ids or numero not in principal:
                continue
            f = principal[numero]
            cliente = ficha.obter(f, "cliente") or ""
            frase = a["texto"][:1].upper() + a["texto"][1:]
            trabalho.lista.append({
                "id": id_evento, "tipo_evento": "movimento", "numero": numero, "cliente": cliente, "apelido": f.get("apelido") or cliente,
                "titulo": frase, "detectado_em": datetime.datetime.now().isoformat(timespec="seconds"), "status": "rascunho",
                "data": ficha.data_br(a["data"]), "chave": chave, "print": None, "grau": None, "frase": frase, "conteudo": "",
                "motor": "regra", "fonte": evidencia, "alertas": [f"Veio do arquivo \"{proposta['arquivo']}\", não do tribunal: confira."]})
            ids.add(id_evento)
            r["andamentos"] += 1
    if r["campos"]:
        copia = comum.DATA / "copias" / f"carteira-{datetime.datetime.now():%Y%m%d-%H%M%S}.json"
        copia.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(comum.CARTEIRA_FILE, copia)
        r["copia"] = copia.name
        ficha.salvar(fichas)
    if r["andamentos"]:
        trabalho.gravar()
    descartar()
    return r
