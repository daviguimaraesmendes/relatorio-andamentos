"""Ficha v2: o registro único de cada processo, de onde saem os três entregáveis
(texto, planilha e dashboard). Substitui o item "magro" da carteira.json da
Fase 1 (número, tribunal, cliente, polo, parte contrária, responsável) sem
quebrá-lo: os campos antigos continuam planos, no mesmo arquivo, e o resto vai
em "campos", cada um com a sua ORIGEM.

    {"v": 2, "numero": "0000000-00.0000.0.00.0000", "tribunal": "TJCE", "cliente": "...",
     "polo_cliente": "passivo", "parte_contraria": "...", "responsavel": "...", "ativo": true,
     "vinculados": [{"numero": "...", "tipo": "agravo"}],
     "linha_de_base": {"data_base": "2026-09-18", "andamentos_texto": "...", "arquivo": "..."},
     "ultimo_texto_gravado": {"data_base": "2026-10-07", "texto": "...", "arquivo": "..."},
     "campos": {"vara": {"valor": "...", "origem": "coletado", "em": "2026-10-07T10:00:00",
                         "evidencia": "capa do processo, jus.br"}, ...}}

Chaves opcionais acrescentadas por outros módulos (todas aditivas): "ultimo_texto_gravado" (texto de andamentos
que o escritor deixou no arquivo, por ciclo), "consolidacao" (conflitos, linhas absorvidas e rótulos originais,
gravada por consolidar.py) e "sugestoes_recusadas" (sugestões que uma pessoa recusou na revisão).
Gravadas por fluxos.py (WS-14): "ultimo_texto_gravado" = {"data_base", "texto", "arquivo", "campos" (momento_atual e
ultimo_andamento como ficaram no .docx, para o aviso edicao_manual_sobrescrita), "por_entrega": {"docx_a": {...},
"xlsx_b": {...}}} (o texto do .docx e o da planilha têm formatos diferentes, então cada escritor lê o registro da sua
entrega; as chaves de cima espelham a gravação mais recente); "ultimos_valores_gravados" = {campo: valor} (colunas
mecânicas da planilha, para a mesma detecção); "precisa_relatorio_inicial" (True nos processos que vieram só como
número: "novo, precisa de relatório inicial"); "ultima_coleta" = {"em", "movimentos", "documentos", "profundidade"}.

Momento atual com qualificador ("CUMPRIMENTO DE SENTENÇA (HONORÁRIOS SUSPENSOS)"): `definir` separa o texto e grava
o momento do vocabulário em "momento_atual" e o parêntese em "momento_qualificador"; quando o momento muda, o
qualificador antigo é limpo (descrevia o momento anterior).

Origem de cada campo e quem vence (maior prioridade nunca é sobrescrita por menor):

    humano (5)  digitado/aprovado por pessoa, inclusive o que já estava lançado à mão
                num relatório migrado nas colunas de julgamento
    coletado (4) lido do tribunal/DJEN
    migrado (3) lido de um relatório antigo (texto de andamentos, colunas objetivas)
    derivado (2) calculado de outros campos por regra (ex.: ativo a partir do momento atual)
    sugerido (1) proposta automática dos campos de julgamento (julgamento.py); só vira
                definitiva quando uma pessoa aprova (passa a "humano")

Grau de tramitação (`grau_tramitacao`: "1º grau", "2º grau" ou "TST"): onde o processo está hoje. Serve de SINAL para a
coleta ir ao 2º grau/TST (junto do indício de recurso visto no 1º grau); a ferramenta o mantém atualizado com o maior grau
que leu (origem "coletado"), e um valor digitado por pessoa ("humano") nunca é sobrescrito.

Processo administrativo (`tipo_processo` = "Administrativo"): auto de infração, processo de agência reguladora, notificação
fiscal. O número é livre (`carteira.numero_administrativo`), sem dígito verificador, e nenhum tribunal o conhece: a ficha
entra no relatório e nas entregas, mas a coleta a pula (`coletavel`); quem acompanha é uma pessoa. Sem o campo, vale
"Judicial" (todas as fichas antigas).

Datas ficam em ISO (AAAA-MM-DD); dinheiro, em texto decimal com ponto e 2 casas
("1234.56"), para não ter erro de ponto flutuante. Use dinheiro() e data() para ler.

Grupo "contingencia" (relatórios de passivo contingente): `passivo_potencial` (valor em risco), `passivo_atualizado`
(com correção e juros), `ativo_potencial` (crédito a receber), `percentual_provisao` (fração: 0,5 = 50%), `provisao`
(valor provisionado), `deposito_judicial` (Sim/Não), `cnpj_processado`, `pagamento_realizado` e
`justificativa_probabilidade` (o texto que acompanha o grau: "REMOTA - processo extinto..."). `depositos_recursais`
continua sendo o VALOR depositado; `deposito_judicial` é o Sim/Não. `derivar_contingencia` completa um a partir do
outro (origem "derivado"): valor depositado maior que zero implica "Sim"; o percentual de provisão sai de
provisão ÷ passivo quando falta. Nunca inventa valores em dinheiro.
"""
import datetime
import re
from decimal import Decimal, InvalidOperation

import carteira as cart
import comum
import taxonomia

VERSAO = 2
PRIORIDADE = {"humano": 5, "coletado": 4, "migrado": 3, "derivado": 2, "sugerido": 1}

# Campos que a Fase 1 já guarda planos na carteira.json (continuam espelhados, para o código antigo).
PLANOS = ("cliente", "polo_cliente", "parte_contraria", "responsavel", "contato", "apelido")

# nome: (rótulo, grupo, tipo, vocabulário ou None)   tipo: texto | data | dinheiro | numero | sim_nao | lista
CAMPOS = {
    # identificação e gestão
    "cliente": ("Cliente", "gestao", "texto", None),
    "tipo_processo": ("Tipo de processo", "gestao", "texto", "tipo_processo"),
    "apelido": ("Apelido do processo", "gestao", "texto", None),
    "responsavel": ("Responsável", "gestao", "texto", None),
    "contato": ("Contato", "gestao", "texto", None),
    "observacoes": ("Observações", "gestao", "texto", None),
    # partes
    "polo_cliente": ("Polo do cliente", "partes", "texto", "polo"),
    "autores": ("Autor(es)", "partes", "texto", None),
    "reus": ("Réu(s)", "partes", "texto", None),
    "parte_contraria": ("Parte contrária", "partes", "texto", None),
    "outras_partes": ("Outra(s) parte(s)", "partes", "texto", None),
    "terceirizado": ("Reclamante terceirizado?", "partes", "sim_nao", None),
    # capa
    "vara": ("Vara / Juízo", "capa", "texto", None),
    "municipio": ("Município", "capa", "texto", None),
    "uf": ("UF", "capa", "texto", None),
    "data_ajuizamento": ("Data do ajuizamento", "capa", "data", None),
    "data_citacao": ("Data de citação", "capa", "data", None),
    "classe": ("Classe", "capa", "texto", None),
    "assunto": ("Assunto", "capa", "texto", None),
    "area": ("Área do direito", "capa", "texto", "area"),
    "materia_principal": ("Matéria principal", "capa", "texto", None),
    "objeto": ("Objeto", "capa", "texto", None),
    "resumo": ("Resumo do processo", "capa", "texto", None),
    "valor_causa": ("Valor da causa", "capa", "dinheiro", None),
    # situação
    "momento_atual": ("Momento atual do processo", "situacao", "texto", "momento_atual"),
    "momento_qualificador": ("Momento atual: qualificador", "situacao", "texto", None),
    "situacao": ("Situação", "situacao", "texto", "situacao"),
    "fase": ("Fase", "situacao", "texto", "fase"),
    "ultimo_andamento": ("Data do último andamento", "situacao", "data", None),
    "houve_recurso": ("Houve recurso da empresa?", "situacao", "sim_nao", None),
    "grau_tramitacao": ("Grau de tramitação", "situacao", "texto", "grau_tramitacao"),
    # julgamento
    "resultado": ("Resultado", "julgamento", "texto", "resultado"),
    "probabilidade": ("Probabilidade (do resultado)", "julgamento", "texto", "probabilidade"),
    "valor_arbitrado": ("Valor arbitrado em juízo", "julgamento", "dinheiro", None),
    "valor_estimado": ("Valor estimado", "julgamento", "dinheiro", None),
    "valor_execucao": ("Valor da execução", "julgamento", "dinheiro", None),
    "valor_acordo": ("Valor do acordo", "julgamento", "dinheiro", None),
    "valor_economizado": ("Valor economizado", "julgamento", "dinheiro", None),
    "custas": ("Custas processuais", "julgamento", "dinheiro", None),
    "depositos_recursais": ("Depósitos recursais", "julgamento", "dinheiro", None),
    "garantias": ("Garantias processuais", "julgamento", "dinheiro", None),
    "data_transito": ("Data do trânsito em julgado", "julgamento", "data", None),
    "taxa_resolucao_dias": ("Taxa de resolução (dias)", "julgamento", "numero", None),
    "percentual_exito": ("Percentual de êxito", "julgamento", "numero", None),
    # contingência (relatórios de passivo contingente: valor em risco, provisão contábil, depósitos)
    "passivo_potencial": ("Passivo potencial", "contingencia", "dinheiro", None),
    "passivo_atualizado": ("Passivo potencial atualizado (correção)", "contingencia", "dinheiro", None),
    "ativo_potencial": ("Ativo potencial", "contingencia", "dinheiro", None),
    "percentual_provisao": ("Percentual de provisão", "contingencia", "numero", None),
    "provisao": ("Provisão constituída", "contingencia", "dinheiro", None),
    "deposito_judicial": ("Depósito judicial realizado?", "contingencia", "sim_nao", None),
    "cnpj_processado": ("CNPJ da empresa processada", "contingencia", "texto", None),
    "pagamento_realizado": ("Pagamento realizado", "contingencia", "dinheiro", None),
    "justificativa_probabilidade": ("Justificativa da probabilidade", "contingencia", "texto", None),
}
# O que é "julgamento humano": o leitor de relatórios grava estes campos com origem "humano"
# (alguém os digitou no relatório antigo) e julgamento.py só os sugere quando estão vazios.
CAMPOS_DE_JULGAMENTO = tuple(n for n, c in CAMPOS.items() if c[1] == "julgamento")
# Campos de contingência (passivo, provisão, depósitos): também são lançados à mão por quem acompanha o risco e nenhum
# tribunal os informa; os leitores os gravam como "humano". Os que são frações (0,5 = 50%) estão em PERCENTUAIS.
CAMPOS_DE_CONTINGENCIA = tuple(n for n, c in CAMPOS.items() if c[1] == "contingencia")
PERCENTUAIS = ("percentual_exito", "percentual_provisao")


def agora():
    return datetime.datetime.now().isoformat(timespec="seconds")


# ---------------------------------------------------------------- conversões

def data(valor):
    """datetime.date de um valor ISO (ou None)."""
    if not valor:
        return None
    try:
        return datetime.date.fromisoformat(str(valor)[:10])
    except ValueError:
        return None


def data_br(valor):
    d = data(valor)
    return d.strftime("%d/%m/%Y") if d else ""


def parse_data(texto):
    """'18/09/2026', '2026-09-18' ou date/datetime -> 'AAAA-MM-DD'; None se não der."""
    if isinstance(texto, datetime.datetime):
        return texto.date().isoformat()
    if isinstance(texto, datetime.date):
        return texto.isoformat()
    s = str(texto or "").strip()
    m = re.search(r"(\d{1,2})/(\d{1,2})/(\d{4})", s)
    try:
        if m:
            return datetime.date(int(m[3]), int(m[2]), int(m[1])).isoformat()
        if re.match(r"\d{4}-\d{2}-\d{2}", s):
            return datetime.date.fromisoformat(s[:10]).isoformat()
    except ValueError:
        pass
    return None


def parse_dinheiro(texto):
    """'R$ 1.234,56', '1,234.56', 1234.5, Decimal -> '1234.56'; None se não der."""
    if texto is None or texto == "":
        return None
    if isinstance(texto, (int, float, Decimal)):
        numero = Decimal(str(texto))
    else:
        s = re.sub(r"[^0-9.,-]", "", str(texto))
        if not re.search(r"\d", s):
            return None
        if "," in s and "." in s:
            s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
        elif "," in s:
            s = s.replace(",", ".")
        elif s.count(".") > 1 or re.search(r"\.\d{3}$", s):
            s = s.replace(".", "")
        try:
            numero = Decimal(s)
        except InvalidOperation:
            return None
    return f"{numero.quantize(Decimal('0.01')):.2f}"


def dinheiro(valor):
    """Decimal de um valor monetário da ficha (ou None)."""
    try:
        return Decimal(valor) if valor not in (None, "") else None
    except InvalidOperation:
        return None


def dinheiro_br(valor):
    d = dinheiro(valor)
    if d is None:
        return ""
    inteiro, frac = f"{d:.2f}".split(".")
    sinal = "-" if inteiro.startswith("-") else ""
    inteiro = inteiro.lstrip("-")
    grupos = []
    while inteiro:
        grupos.insert(0, inteiro[-3:])
        inteiro = inteiro[:-3]
    return f"R$ {sinal}{'.'.join(grupos) or '0'},{frac}"


# ---------------------------------------------------------------- criação e acesso

def nova_ficha(numero, **campos):
    """Ficha vazia; campos opcionais entram com origem 'migrado' (use definir() para outra origem)."""
    numero_ok, tribunal = _numero_e_tribunal(numero)
    ficha = {"v": VERSAO, "numero": numero_ok, "tribunal": tribunal, "ativo": True, "vinculados": [],
             "linha_de_base": None, "campos": {}}
    for nome, valor in campos.items():
        definir(ficha, nome, valor, "migrado")
    return ficha


def _numero_e_tribunal(numero):
    validos, _ = cart.numeros_no_texto(str(numero))
    if validos:
        return validos[0]
    return str(numero).strip(), ""


def eh_administrativo(ficha):
    """A ficha é de processo administrativo? (Sem o campo, não: as fichas antigas são todas judiciais.)"""
    return obter(ficha, "tipo_processo") == "Administrativo"


def coletavel(ficha):
    """O número dá para procurar nos tribunais? Processo administrativo com numeração própria do órgão, não."""
    return not eh_administrativo(ficha) or bool(cart.numeros_no_texto(ficha.get("numero", ""))[0])


def sem_consulta(ficha):
    """Ninguém consultou o processo neste ciclo: administrativo (o programa não acompanha) ou coleta que não deu certo
    (`fluxos.entregar` marca `sem_consulta` na cópia). O relatório não pode dizer "sem atualizações" do que não olhou."""
    return bool(ficha.get("sem_consulta")) or eh_administrativo(ficha)


def sigla_do_orgao(texto):
    """"Agência Tal de Coisas - ATC" ou "Agência Tal de Coisas (ATC/CE)" -> "ATC"; "" se o nome não traz a sigla."""
    texto = str(texto or "").strip()
    inicio = re.match(r"([A-Z]{3,12})\s+-\s", texto)          # "ATC - AGÊNCIA TAL DE COISAS"
    if inicio:
        return inicio.group(1)
    achados = re.findall(r"(?:\(|[-–]\s*)([A-Z]{3,12})(?:[/-][A-Z]{2})?\s*(?=\)|$|;)", texto)
    return achados[0] if achados else ""


def de_carteira_v1(item):
    """Item da carteira.json da Fase 1 -> ficha v2 (sem perda; campos antigos ficam planos)."""
    if item.get("v") == VERSAO:
        return item
    ficha = dict(item)
    ficha.update(v=VERSAO, vinculados=item.get("vinculados", []), linha_de_base=item.get("linha_de_base"),
                 campos=dict(item.get("campos", {})))
    ficha.setdefault("ativo", True)
    for nome in PLANOS:
        if item.get(nome) and nome not in ficha["campos"]:
            ficha["campos"][nome] = {"valor": item[nome], "origem": "migrado", "em": item.get("incluido_em") or agora()}
    return ficha


def obter(ficha, nome, padrao=None):
    """Valor atual do campo (campos[nome] ou, para os planos antigos, a chave plana)."""
    c = ficha.get("campos", {}).get(nome)
    if c is not None and c.get("valor") not in (None, ""):
        return c["valor"]
    if nome in PLANOS and ficha.get(nome) not in (None, ""):
        return ficha[nome]
    return padrao


def origem(ficha, nome):
    c = ficha.get("campos", {}).get(nome)
    if c and c.get("valor") not in (None, ""):
        return c.get("origem")
    return "migrado" if nome in PLANOS and ficha.get(nome) else None


def definir(ficha, nome, valor, origem_nova, evidencia=None, forcar=False):
    """Grava um campo respeitando a prioridade das origens. Volta True se gravou.

    - valor vazio nunca apaga um campo existente (só `limpar` apaga);
    - o valor é normalizado pelo tipo do campo e, quando o campo tem vocabulário,
      pelo vocabulário (rótulo desconhecido NÃO é gravado: volta False);
    - origem de prioridade menor não sobrescreve a maior; igual só sobrescreve se
      o valor já estiver vazio ou `forcar` (ex.: nova coleta do tribunal substitui a anterior).
    """
    if nome not in CAMPOS:
        raise KeyError(f"Campo desconhecido: {nome}")
    if origem_nova not in PRIORIDADE:
        raise ValueError(f"Origem desconhecida: {origem_nova}")
    if nome == "momento_atual" and isinstance(valor, str) and "(" in valor:
        momento, qualificador = taxonomia.normalizar_momento(valor)
        if momento:
            gravou = definir(ficha, nome, momento, origem_nova, evidencia, forcar)
            if qualificador:
                definir(ficha, "momento_qualificador", qualificador, origem_nova, evidencia, forcar=True)
            return gravou
    _, _, tipo, vocab = CAMPOS[nome]
    valor = _normalizar_valor(tipo, vocab, valor, nome)
    if valor in (None, ""):
        return False
    atual_origem, atual = origem(ficha, nome), obter(ficha, nome)
    if atual not in (None, "") and atual_origem:
        pa, pn = PRIORIDADE[atual_origem], PRIORIDADE[origem_nova]
        if pn < pa or (pn == pa and (atual == valor or (not forcar and origem_nova != "humano"))):
            return False  # humano novo sobre humano antigo vale (é o mais recente)
    registro = {"valor": valor, "origem": origem_nova, "em": agora()}
    if evidencia:
        registro["evidencia"] = evidencia
    if nome == "momento_atual" and atual not in (None, "") and atual != valor:
        ficha.get("campos", {}).pop("momento_qualificador", None)  # descrevia o momento anterior
    ficha.setdefault("campos", {})[nome] = registro
    if nome in PLANOS:
        ficha[nome] = valor  # espelho para o código da Fase 1
    return True


def limpar(ficha, nome):
    ficha.get("campos", {}).pop(nome, None)
    if nome in PLANOS:
        ficha[nome] = ""


def _normalizar_valor(tipo, vocab, valor, nome=None):
    if valor is None or valor == "":
        return None
    if tipo == "data":
        return parse_data(valor)
    if tipo == "dinheiro":
        return parse_dinheiro(valor)
    if tipo == "numero":
        try:
            numero = float(str(valor).replace(",", ".").replace("%", "").strip())
        except ValueError:
            return None
        if nome in PERCENTUAIS and ("%" in str(valor) or abs(numero) > 1):
            numero = round(numero / 100.0, 6)       # "50%" e 50 viram 0,5; 0,5 já é fração
        return numero
    if tipo == "sim_nao":
        n = str(valor).strip().lower()
        return {"sim": "Sim", "s": "Sim", "true": "Sim", "1": "Sim", "nao": "Não", "não": "Não", "n": "Não",
                "false": "Não", "0": "Não"}.get(n)
    texto = str(valor).strip()
    if vocab == "momento_atual" and texto.upper() in taxonomia.MOMENTO_ATUAL:
        return texto.upper()
    return taxonomia.normalizar(vocab, texto) if vocab else texto


def derivar_contingencia(campos):
    """Completa, em `campos` ({nome: {"valor", "origem", ...}}), o que dá para calcular sem inventar:
    - `deposito_judicial` = "Sim" quando `depositos_recursais` é maior que zero e o Sim/Não não foi informado;
    - `percentual_provisao` = provisão ÷ passivo potencial (4 casas) quando o percentual não foi informado.
    Registra origem "derivado". Devolve a lista dos nomes derivados."""
    def valor(nome):
        c = campos.get(nome)
        return c.get("valor") if isinstance(c, dict) else None

    derivados = []
    dep = dinheiro(valor("depositos_recursais"))
    if valor("deposito_judicial") in (None, "") and dep is not None and dep > 0:
        campos["deposito_judicial"] = {"valor": "Sim", "origem": "derivado", "em": agora(),
                                       "evidencia": "há valor de depósito lançado"}
        derivados.append("deposito_judicial")
    prov, passivo = dinheiro(valor("provisao")), dinheiro(valor("passivo_potencial"))
    if valor("percentual_provisao") in (None, "") and prov is not None and passivo is not None and passivo > 0 and prov >= 0:
        fracao = round(float(prov / passivo), 4)
        if fracao <= 1.0:
            campos["percentual_provisao"] = {"valor": fracao, "origem": "derivado", "em": agora(),
                                             "evidencia": "provisão ÷ passivo potencial"}
            derivados.append("percentual_provisao")
    return derivados


def derivar_situacao(f):
    """Preenche `situacao` (Ativo/Encerrado) quando o arquivo não trouxe: vem do próprio `ativo` da ficha (momento atual,
    aba de arquivados ou coluna Ativo). Origem "derivado" (confira na revisão); nunca sobrescreve valor informado.
    Devolve True se preencheu."""
    if obter(f, "situacao"):
        return False
    return definir(f, "situacao", "Ativo" if f.get("ativo", True) else "Encerrado", "derivado",
                   evidencia="deduzido de o processo estar ativo ou arquivado/encerrado")


# ---------------------------------------------------------------- vínculos

def vincular(ficha, numero, tipo):
    """Registra processo vinculado (recurso, agravo, apenso, reajuizamento, mesma ação)."""
    tipo = taxonomia.normalizar("tipo_vinculo", tipo) or tipo
    num, _ = _numero_e_tribunal(numero)
    if num != ficha["numero"] and all(v["numero"] != num for v in ficha["vinculados"]):
        ficha["vinculados"].append({"numero": num, "tipo": tipo})
    return ficha


def todos_os_numeros(ficha):
    """Número principal + vinculados (o relatório trata o conjunto como uma linha)."""
    return [ficha["numero"], *[v["numero"] for v in ficha.get("vinculados", [])]]


# ---------------------------------------------------------------- validação

def validar(ficha):
    """Lista de problemas (texto); vazia = ficha coerente."""
    problemas = []
    validos, invalidos = cart.numeros_no_texto(ficha.get("numero", ""))
    if not validos and not (eh_administrativo(ficha) and cart.numero_administrativo(ficha.get("numero"))):
        problemas.append(f"Número CNJ inválido: {ficha.get('numero')!r}")
    for nome, c in ficha.get("campos", {}).items():
        if nome not in CAMPOS:
            problemas.append(f"Campo desconhecido: {nome}")
            continue
        if c.get("origem") not in PRIORIDADE:
            problemas.append(f"{nome}: origem inválida")
        _, _, tipo, vocab = CAMPOS[nome]
        v = c.get("valor")
        if tipo == "data" and not data(v):
            problemas.append(f"{nome}: data inválida ({v!r})")
        if tipo == "dinheiro" and dinheiro(v) is None:
            problemas.append(f"{nome}: valor monetário inválido ({v!r})")
        if vocab and vocab != "momento_atual" and isinstance(v, str) and taxonomia.normalizar(vocab, v) != v:
            problemas.append(f"{nome}: fora do vocabulário ({v!r})")
    ativo, momento = ficha.get("ativo", True), obter(ficha, "momento_atual")
    if momento and taxonomia.momento_ativo(momento) is not None and taxonomia.momento_ativo(momento) != ativo:
        problemas.append(f"'ativo' ({ativo}) conflita com o momento atual ({momento})")
    return problemas


# ---------------------------------------------------------------- arquivo

def carregar(todas=False):
    """Fichas v2 do relatório ativo (converte itens da Fase 1 ao ler; o arquivo só muda ao salvar)."""
    itens = [de_carteira_v1(p) for p in comum.load_json(comum.CARTEIRA_FILE, [])]
    return itens if todas else [f for f in itens if f.get("ativo", True)]


def salvar(fichas):
    comum.save_json(comum.CARTEIRA_FILE, fichas)
