"""Planilha exportada de sistema de gestão de escritório -> grade com as colunas do programa.

Esses sistemas exportam uma linha por processo com cabeçalhos próprios: "Cliente principal", "Contrário principal",
"Envolvidos", "Ação", "Órgão", "Andamento" (a DATA do último) e "Descrição" (o histórico). Lidas pelo nome, as colunas
enganam: "Andamento" parecia o histórico, "Órgão" parecia o tribunal, e o polo e os valores vinham dentro de textos. Por
isso o arquivo é reconhecido pelo conjunto do cabeçalho e traduzido ANTES do mapeamento comum: a mesma linha, com os nomes
e os valores que o resto dos leitores já entende. Quem abre a tela de mapeamento vê as colunas já traduzidas.

O que a tradução decide (e avisa em `planilha_exportada`):

- lado do cliente, autores e réus saem de "NOME (Ativo)" / "NOME (Passivo)"; terceiros vão para Outras partes;
- "Resultado" vem do ponto de vista do cliente (Favorável, Desfavorável) e o programa registra o do PEDIDO (Procedente,
  Improcedente): a conversão depende do lado do cliente, e sem saber o lado o campo fica vazio;
- "Fase" mistura fase, situação e grau: "Arquivado" encerra o processo, "Recursal" indica o 2º grau;
- "Garantias e Depósitos" em texto ("CUSTAS PROCESSUAIS: R$ ...") é repartido nos campos de valor; o que não tem campo
  próprio vai para Observações, assim como honorários de êxito e órgãos de recurso;
- valor zerado é tratado como não informado.

As colunas que só servem ao sistema de origem (número interno da pasta, classificação, critério da garantia) não são
lidas; os nomes delas vão no aviso.
"""
import re
from decimal import Decimal

import taxonomia

from . import base

ASSINATURA = ("cliente principal", "contrario principal")      # as duas juntas só existem nesse tipo de exportação
SEM_USO = ("processo", "classificacao do processo", "criterio da garantia analise", "criterio da garantia")
COLUNAS = ("Número do Processo", "Tipo de Processo", "Cliente", "Polo do cliente", "Autor(es)", "Réu(s)", "Parte contrária",
           "Outra(s) parte(s)", "Área do direito", "Classe", "Assunto", "Matéria principal", "Objeto", "Resumo do processo",
           "Vara / Juízo", "Município", "UF", "Data do ajuizamento", "Situação", "Fase", "Grau de tramitação",
           "Momento atual do processo", "Resultado", "Probabilidade (do resultado)", "Valor da causa", "Valor estimado",
           "Valor da execução", "Valor do acordo", "Custas processuais", "Depósitos recursais", "Data do último andamento",
           "Andamentos", "Responsável", "Observações")
_SIGLAS = {"icms", "difal", "fgts", "inss", "clt", "iss", "iptu", "pis", "cofins", "irpj", "csll", "ltda", "antt", "ibama"}
# fase do sistema -> (fase, situação, momento atual)
_FASES = {"inicial": ("Conhecimento", None, None), "instrucao": ("Conhecimento", None, None),
          "conhecimento": ("Conhecimento", None, None), "postulatoria": ("Conhecimento", None, None),
          "recursal": ("Recurso", None, None), "recursal superior": ("Recurso", None, None),
          "liquidacao": ("Execução", None, "LIQUIDAÇÃO DE SENTENÇA"), "execucao": ("Execução", None, None),
          "suspenso": (None, "Suspenso", "SUSPENSO"), "arquivado": (None, "Encerrado", "PROCESSO ARQUIVADO"),
          "encerrado": (None, "Encerrado", None), "acordo": (None, "Encerrado", "ACORDO HOMOLOGADO")}


def _chaves(linha):
    return [base.chave(c) if isinstance(c, str) else "" for c in linha]


def achar_cabecalho(linhas, maximo=40):
    """Índice da linha de cabeçalho desse tipo de exportação, ou None."""
    for i, linha in enumerate(linhas[:maximo]):
        k = set(_chaves(linha))
        if all(a in k for a in ASSINATURA) and k & {"numero", "numero do processo"}:
            return i
    return None


def _nome_e_lado(texto):
    """"FULANO DE TAL (Ativo)" -> ("FULANO DE TAL", "ativo"); o lado é None quando o texto não o diz."""
    t = base.limpar_texto(texto)
    m = re.match(r"^(.*?)\s*\(([^()]*)\)\s*$", t, re.S)
    if not m:
        return t, None
    k = base.chave(m.group(2))
    if k in ("ativo", "polo ativo", "autor", "autora"):
        return m.group(1), "ativo"
    if k in ("passivo", "polo passivo", "reu", "re"):
        return m.group(1), "passivo"
    if "terceir" in k or "interess" in k:
        return m.group(1), "terceiro"
    return t, None                       # parênteses que fazem parte do nome


def sem_caixa_alta(texto):
    """"RECLAMAÇÃO TRABALHISTA" -> "Reclamação trabalhista" (as siglas conhecidas ficam); texto normal não muda."""
    t = base.limpar_texto(texto)
    if t != t.upper() or not re.search(r"[^\W\d_]{5,}", t):
        return t
    saida = re.sub(r"[^\W\d_]+", lambda m: m.group(0) if m.group(0).lower() in _SIGLAS else m.group(0).lower(), t)
    return re.sub(r"\bc/c\b", "c/c", saida[:1].upper() + saida[1:])


def _resultado(texto, polo, fase):
    """Resultado do ponto de vista do cliente -> resultado do pedido. None = ainda sem resultado ou lado desconhecido."""
    k = base.chave(texto)
    if fase == "acordo":
        return "Acordo"
    if not k or k.startswith("em fase"):
        return None
    if "sem merito" in k:
        return "Extinto sem resolução de mérito"
    if "favoravel" not in k:
        return texto                     # já no vocabulário comum (ou desconhecido: o conversor avisa)
    if k.startswith("parcial"):
        return "Parcialmente procedente"
    if polo not in ("ativo", "passivo"):
        return None
    ganhou = not k.startswith("desfavoravel")
    return "Procedente" if ganhou == (polo == "ativo") else "Improcedente"


def _repartir_garantias(texto):
    """"CUSTAS PROCESSUAIS: R$ 10,00" (uma por linha) -> ({coluna: Decimal}, [linhas sem campo próprio])."""
    valores, resto = {}, []
    for linha in re.split(r"[\r\n;]+", base.limpar_texto(texto)):
        rotulo, _, bruto = linha.partition(":")
        k = base.chave(rotulo)
        valor = base.converter_dinheiro(bruto)[0] if bruto else None
        coluna = ("Depósitos recursais" if "deposito recursal" in k else "Custas processuais" if k.startswith("custas") else
                  "Valor do acordo" if k == "acordo" else "Valor da execução" if k == "execucao" else None)
        if coluna and valor is not None:
            valores[coluna] = valores.get(coluna, Decimal(0)) + Decimal(valor)      # recurso ordinário + recurso de revista
        elif linha.strip():
            resto.append(sem_caixa_alta(rotulo) + (":" + bruto if bruto else ""))
    return valores, resto


def _valor(bruto):
    """Valor em reais; zero vira vazio (nesses sistemas, "R$ 0,00" é o valor que ninguém informou)."""
    v, _ = base.converter_dinheiro(bruto)
    if v is None:
        return bruto                     # ilegível: o conversor comum avisa
    return None if Decimal(v) == 0 else v


def _traduzir_linha(d):
    """{chave do cabeçalho: valor} da linha original -> {coluna do programa: valor}."""
    g = lambda *nomes: next((d[n] for n in nomes if not base.vazio(d.get(n))), None)
    tipo = g("tipo", "tipo de processo")
    administrativo = taxonomia.normalizar("tipo_processo", tipo or "") == "Administrativo"
    cliente, polo = _nome_e_lado(g("cliente principal") or "")
    contrario, lado_contrario = _nome_e_lado(g("contrario principal") or "")
    lados = {"ativo": [], "passivo": [], "terceiro": [], None: []}
    lados[polo if cliente else None].append(cliente)
    lados[lado_contrario].append(contrario)
    for linha in str(g("envolvidos") or "").splitlines():
        nome, lado = _nome_e_lado(linha)
        lados[lado].append(nome)
    partes = {k: "; ".join(dict.fromkeys(n for n in v if n)) or None for k, v in lados.items()}
    bruta = g("fase")
    fase_k = base.chave(bruta or "")
    fase, situacao, momento = _FASES.get(fase_k, (bruta, None, None))
    orgaos = [o.strip() for o in str(g("orgao") or "").split(";") if o.strip()]
    vara = orgaos[0] if orgaos else None
    grau, notas = None, []
    if administrativo:
        vara = "; ".join(orgaos) or None
    elif orgaos:
        vara = re.sub(r"\s+-\s+(?:TRT|TRF|TJ|TRE)[\w-]*$", "", vara)
        if len(orgaos) > 1:
            notas.append("Órgãos de recurso: " + "; ".join(orgaos[1:]) + ".")
        if fase_k.startswith("recursal"):
            grau = "TST" if any("superior do trabalho" in base.chave(o) for o in orgaos) else "2º grau"
    valores, resto = _repartir_garantias(g("garantias e depositos") or "")
    notas += [r.rstrip(".") + "." for r in resto]
    honorarios = g("honorarios sucumbenciais de exito", "honorarios sucumbenciais")
    if honorarios:
        texto = base.limpar_texto(honorarios).rstrip(".") + "."
        notas.append(texto if base.chave(texto).startswith("honorarios") else "Honorários sucumbenciais: " + texto)
    fim = base.converter_data(g("data do encerramento"))[0]
    if fim:
        notas.append(f"Encerrado em {fim[8:10]}/{fim[5:7]}/{fim[:4]}.")
    if g("observacoes"):
        notas.insert(0, base.limpar_texto(g("observacoes")))
    classe = sem_caixa_alta(g("acao") or "") or None
    return {
        "Número do Processo": g("numero", "numero do processo"), "Tipo de Processo": tipo, "Cliente": cliente or None,
        "Polo do cliente": polo if polo in ("ativo", "passivo") else None, "Autor(es)": partes["ativo"],
        "Réu(s)": partes["passivo"], "Parte contrária": contrario or None,
        "Outra(s) parte(s)": "; ".join(p for p in (partes["terceiro"], partes[None]) if p) or None,
        "Área do direito": g("natureza"), "Classe": classe, "Assunto": classe,
        "Matéria principal": sem_caixa_alta(g("objetos") or "") or None, "Objeto": g("pedidos"),
        "Resumo do processo": g("resumo do processo", "resumo"), "Vara / Juízo": vara, "Município": g("comarca"), "UF": g("uf"),
        "Data do ajuizamento": g("data da distribuicao"), "Situação": situacao or g("status"), "Fase": fase,
        "Grau de tramitação": grau, "Momento atual do processo": momento,
        "Resultado": _resultado(g("resultado") or "", polo, fase_k), "Probabilidade (do resultado)": re.sub(r"(?i)^\s*(perda|[êe]xito)\s+", "", str(g("probabilidade") or "")) or None,
        "Valor da causa": _valor(g("valor da causa")), "Valor estimado": _valor(g("valor envolvido")), **valores,
        "Data do último andamento": g("andamento"), "Andamentos": g("descricao"),
        "Responsável": g("responsavel principal"), "Observações": " ".join(notas) or None}


def traduzir(grade, avisos=None):
    """A mesma grade se não for desse tipo de exportação; senão, uma nova, com as linhas nas mesmas posições (os avisos
    continuam apontando a linha do arquivo) e as colunas do programa."""
    i0 = achar_cabecalho(grade.linhas)
    if i0 is None:
        return grade
    chaves = _chaves(grade.linhas[i0])
    linhas = [[] for _ in range(i0)] + [list(COLUNAS)]
    for linha in grade.linhas[i0 + 1:]:
        d = {}
        for k, v in zip(chaves, linha):
            if k and not base.vazio(v):
                d.setdefault(k, v)
        t = _traduzir_linha(d) if len(d) > 2 else {}
        linhas.append([t.get(c) for c in COLUNAS])
    if avisos is not None:
        fora = [str(c) for c, k in zip(grade.linhas[i0], chaves) if k in SEM_USO]
        avisos.append(base.aviso(
            "info", "planilha_exportada", f"aba {grade.nome!r}",
            "Planilha exportada de um sistema de escritório: as colunas foram traduzidas para as do programa. O resultado "
            "(favorável ou desfavorável ao cliente) virou o resultado do pedido conforme o lado do cliente; confira."
            + (f" Colunas que só servem ao sistema de origem não foram lidas: {', '.join(fora)}." if fora else ""), fora))
    return type(grade)(grade.nome, linhas, epoch=grade.epoch, oculta=grade.oculta)
