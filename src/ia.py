"""Provedores de IA: local (Ollama), Claude (API da Anthropic), Claude pelo Claude Code instalado
neste computador (login da assinatura, sem chave de API), Gemini (API do Google), Gemini pelo
Gemini CLI instalado neste computador (conta Google, sem chave de API) e API compatível com OpenAI,
com consentimento por relatório e por cliente.

Padrão: **tudo local**. Nada sai do computador sem `true` explícito em
`perfil["ia"]["consentimento_externo"]` (do relatório) ou em `perfil["ia"]["por_cliente"][cliente]`
(que vale para aquele cliente e prevalece sobre o do relatório, nos dois sentidos). Perfil
malformado, valor que não seja o booleano `True` (texto "true", número 1...) ou provedor
desconhecido = sem consentimento.

Uso (CONTRATOS §8):

    import ia
    prov = ia.provedor(perfil, cliente)                       # local ou externo, conforme o consentimento
    r = prov.gerar(sistema, usuario, esquema=ESQ, cliente=cliente, partes=["Fulano"])
    r["texto"], r["json"], r["motor"], r["avisos"]            # `avisos`: Avisos estruturados (CONTRATOS §0)
    ia.selo(r["motor"])                                       # "local" | "externa: <provedor>", para as telas
    ia.registro_de_envios(projeto)                            # tudo o que saiu do computador (só externo)

`motor` é o que **realmente** respondeu: `local:<modelo>`, `externo:<provedor>:<modelo>` ou
`nenhum` (nem o local respondeu; `texto` vem vazio e há aviso com o motivo).

Provedores externos são cadastrados no painel (/ia): nome, tipo, endereço, modelo e chave. (Os tipos
`claude_cli` e `gemini_cli` não têm chave nem endereço: usam o Claude Code ou o Gemini CLI deste
computador, já conectados à conta do usuário; ver `ProvedorClaudeCLI` e `ProvedorGeminiCLI`. Continuam
sendo envio externo: o texto vai à Anthropic ou ao Google.) A chave
vai para o cofre do sistema (`acesso.guardar`, serviço do jusbr-autologin, nome `ia_chave:<provedor>`);
o catálogo (sem a chave) fica em `config.json`, na chave `ia_provedores`. A chave nunca é mostrada de
volta, nunca vai para log, aviso, registro nem HTML.

O que sai: só o texto de `sistema` e `usuario` (texto extraído dos documentos, nunca print,
certificado, senha ou arquivo). Antes do envio: (1) o texto é barrado se contiver a senha do
certificado, o segredo do autenticador ou a chave do provedor; (2) caminhos do computador viram
"[CAMINHO]"; (3) com `perfil["ia"]["pseudonimizar"]` verdadeiro (padrão: ligado), nomes das partes,
CPF, CNPJ, número de processo e e-mail viram marcadores como `[PARTE_1]`, e a resposta é devolvida
com os nomes de volta (`pseudonimizar` e `restaurar`). O mapa marcador -> original fica só em
`data/ia/mapa_pseudonimos.json` do relatório. É um esforço razoável, não uma garantia: um nome
escrito de forma diferente da cadastrada (apelido, abreviação) passa.

Registro local (`data/ia/envios.jsonl`, uma linha JSON por evento, só acrescenta): para cada envio,
quando, provedor, modelo, cliente, número de caracteres e SHA-256 do que foi enviado -- **sem** o
texto. É gravado ANTES da chamada (se o registro não puder ser gravado, nada é enviado).

Falha (sem chave, sem rede, erro ou recusa do provedor, resposta fora do esquema, pacote ausente)
cai no motor local e devolve o aviso. Códigos estáveis dos avisos: `ia_externa_sem_consentimento`,
`ia_provedor_desconhecido`, `ia_sem_chave`, `ia_chave_invalida`, `ia_falha_rede`, `ia_erro_provedor`,
`ia_recusa_do_provedor`, `ia_resposta_invalida`, `ia_pacote_ausente`, `ia_conteudo_bloqueado`,
`ia_registro_falhou`, `ia_local_indisponivel`, `ia_cofre_indisponivel`, `ia_cli_ausente` (CLI não
encontrado), `ia_login_necessario` (CLI sem login) e `ia_limite_assinatura` (limite de uso da conta).

Testes e ensaios: nada de rede. `provedor(..., transporte=..., fabrica_cliente=...)` troca o HTTP dos
provedores Gemini e compatível com OpenAI, o cliente do SDK da Anthropic e a execução do Claude Code /
Gemini CLI (`executar=`); `ProvedorLocal(ollama=...)` troca o Ollama.
O pacote `anthropic` só é importado quando um provedor Anthropic é de fato chamado.
"""
import copy
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime
from pathlib import Path

import acesso
import comum

TIPOS = {"anthropic": "Claude (API da Anthropic)",
         "claude_cli": "Claude pelo Claude Code deste computador (assinatura, sem chave de API)",
         "gemini": "Gemini (API do Google)",
         "gemini_cli": "Gemini pelo Gemini CLI deste computador (conta Google, sem chave de API)",
         "openai_compativel": "API compatível com OpenAI"}
TIPOS_CLI = ("claude_cli", "gemini_cli")
MODELO_ANTHROPIC_PADRAO = "claude-opus-5-5"
MODELO_GEMINI_PADRAO = "gemini-2.5-pro"
ENDERECO_GEMINI_PADRAO = "https://generativelanguage.googleapis.com/v1beta"
# modelos para os quais o reencaminhamento no servidor da Anthropic (fallbacks) é ligado por padrão
MODELOS_COM_FALLBACK = {"claude-opus-5-5", "claude-opus-5", "claude-sonnet-5-5", "claude-fable-5-1"}
BETA_FALLBACK = "server-side-fallback-2026-07-01"
PREFIXO_CHAVE = "ia_chave:"
CHAVE_CONFIG = "ia_provedores"
TIMEOUT_S = 120
TIMEOUT_CLI_S = 240      # o Claude Code / Gemini CLI leva alguns segundos só para subir
VARIAVEIS_DE_API = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "GEMINI_API_KEY", "GOOGLE_API_KEY",
                    "GOOGLE_GENAI_USE_VERTEXAI")   # fora do ambiente: o login da assinatura/conta é que vale
MAX_TOKENS = 16000
MIN_SEGREDO = 6          # tamanho mínimo para um segredo contar como "achado no texto"
CLIENTE_TESTE = "(teste de conexão)"


def aviso(codigo, mensagem, nivel="atencao", onde="ia"):
    """Aviso estruturado (CONTRATOS §0)."""
    return {"nivel": nivel, "codigo": codigo, "onde": onde, "mensagem": mensagem, "candidatos": []}


class ErroProvedor(Exception):
    """Falha esperada de um provedor externo; vira aviso + queda no local."""

    def __init__(self, codigo, mensagem):
        super().__init__(mensagem)
        self.codigo, self.mensagem = codigo, mensagem


# --- consentimento -----------------------------------------------------------

def _chave_nome(texto):
    return comum.normalizar(texto) if isinstance(texto, str) else ""


def consentimento(perfil, cliente, provedor=None):
    """(permitido, motivo). `True` só com consentimento explícito; qualquer dúvida é "não".

    Vale `por_cliente[cliente]` quando o cliente consta ali (todas as grafias equivalentes precisam
    ser `True`); senão, `consentimento_externo` do relatório. `provedor`, se dado, precisa ser o
    escolhido no perfil."""
    try:
        cfg = perfil.get("ia") if isinstance(perfil, dict) else None
        if not isinstance(cfg, dict):
            return False, "O perfil não tem a seção de IA: vale o motor local."
        escolhido = cfg.get("provedor")
        if not isinstance(escolhido, str) or comum.slug(escolhido) in ("sem-nome", "local"):
            return False, "O relatório usa a IA local."
        if provedor is not None and comum.slug(escolhido) != comum.slug(provedor):
            return False, "O provedor pedido não é o escolhido para este relatório."
        por = cfg.get("por_cliente")
        if isinstance(por, dict) and isinstance(cliente, str) and cliente.strip():
            achados = [v for k, v in por.items() if _chave_nome(k) == _chave_nome(cliente)]
            if achados:
                if all(v is True for v in achados):
                    return True, "Consentimento registrado para este cliente."
                return False, "Sem consentimento: este cliente não autorizou o envio a provedor externo."
        if cfg.get("consentimento_externo") is True:
            return True, "Consentimento registrado para este relatório."
        return False, "Falta o consentimento para enviar texto a provedor externo (tela IA)."
    except Exception:
        return False, "Perfil de IA ilegível: vale o motor local."


def _pseudonimizar_ligado(perfil):
    try:
        return perfil["ia"].get("pseudonimizar") is not False   # só desliga com `false` explícito
    except Exception:
        return True


# --- pastas do relatório -----------------------------------------------------

def _pasta(projeto=None):
    """Pasta do relatório: `Path` (a própria pasta), `str` (slug em projetos/) ou None (o relatório ativo)."""
    if isinstance(projeto, Path):
        return projeto
    if isinstance(projeto, str) and projeto:
        return comum.PROJETOS_DIR / projeto
    return comum.PROJETO_DIR or Path(comum.DATA).parent


def _dir_ia(projeto=None):
    return _pasta(projeto) / "data" / "ia"


def arquivo_perfil(projeto=None):
    return _pasta(projeto) / "perfil.json"


def carregar_perfil(projeto=None):
    try:
        perfil = comum.load_json(arquivo_perfil(projeto), {})
    except (OSError, ValueError):
        return {}
    return perfil if isinstance(perfil, dict) else {}


def salvar_ia_no_perfil(dados_ia, projeto=None):
    """Mescla `dados_ia` em `perfil["ia"]` sem tocar no resto do perfil (que é do WS-9)."""
    perfil = carregar_perfil(projeto)
    atual = perfil.get("ia") if isinstance(perfil.get("ia"), dict) else {}
    perfil.setdefault("versao", 1)
    perfil["ia"] = {**atual, **dados_ia}
    comum.save_json(arquivo_perfil(projeto), perfil)
    return perfil


# --- registro de envios ------------------------------------------------------

def _agora():
    return datetime.now().isoformat(timespec="seconds")


def _acrescentar(projeto, linha):
    pasta = _dir_ia(projeto)
    pasta.mkdir(parents=True, exist_ok=True)
    arquivo = pasta / "envios.jsonl"
    novo = not arquivo.exists()
    with arquivo.open("a", encoding="utf-8") as f:
        f.write(json.dumps(linha, ensure_ascii=False) + "\n")
    if novo:
        try:
            arquivo.chmod(0o600)
        except OSError:
            pass


def registro_de_envios(projeto=None):
    """Tudo o que saiu do computador (só provedor externo), do mais antigo ao mais recente.

    Cada item: `id`, `quando`, `provedor`, `modelo`, `cliente`, `caracteres`, `sha256`,
    `pseudonimizado`, `resultado` (`ok`, `erro:<codigo>` ou `pendente`: a chamada começou e não
    terminou) e, se outro modelo respondeu, `modelo_resposta`. Nunca contém o texto enviado."""
    arquivo = _dir_ia(projeto) / "envios.jsonl"
    if not arquivo.exists():
        return []
    envios, ordem = {}, []
    for bruta in arquivo.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            linha = json.loads(bruta)
        except ValueError:
            continue
        if not isinstance(linha, dict) or "id" not in linha:
            continue
        if linha.get("tipo") == "envio":
            envios[linha["id"]] = {k: v for k, v in linha.items() if k != "tipo"} | {"resultado": "pendente"}
            ordem.append(linha["id"])
        elif linha.get("tipo") == "resultado" and linha["id"] in envios:
            envios[linha["id"]]["resultado"] = linha.get("resultado", "pendente")
            if linha.get("modelo_resposta"):
                envios[linha["id"]]["modelo_resposta"] = linha["modelo_resposta"]
    return [envios[i] for i in ordem]


# --- pseudonimização ---------------------------------------------------------

_ACENTOS = {"a": "aáàâãä", "e": "eéèêë", "i": "iíìîï", "o": "oóòôõö", "u": "uúùûü", "c": "cç", "n": "nñ"}
_MARCADOR = re.compile(r"\[([A-Z]+)_(\d+)\]")
# Em ordem: o mais específico primeiro, para um CNPJ não ser lido como CPF.
_DOCUMENTOS = [
    ("EMAIL", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")),
    ("PROCESSO", re.compile(r"(?<!\d)\d{7}-\d{2}\.\d{4}\.\d\.\d{2}\.\d{4}(?!\d)")),
    ("CNPJ", re.compile(r"(?<!\d)\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}(?!\d)")),
    ("CPF", re.compile(r"(?<!\d)\d{3}\.?\d{3}\.?\d{3}-?\d{2}(?!\d)")),
]


def _padrao_parte(nome):
    """Regex que casa o nome sem diferenciar maiúsculas, acentos nem quebras/espaços repetidos."""
    base = "".join(c for c in unicodedata.normalize("NFKD", nome.strip()) if not unicodedata.combining(c))
    pedacos = []
    for c in base:
        if c.isspace():
            if not pedacos or pedacos[-1] != r"\s+":
                pedacos.append(r"\s+")
        elif c.lower() in _ACENTOS:
            pedacos.append("[" + _ACENTOS[c.lower()] + "]")
        else:
            pedacos.append(re.escape(c))
    return "".join(pedacos)


def _indice_do_mapa(mapa):
    """(categoria, chave do original) -> marcador, e o maior número usado por categoria."""
    achados, maior = {}, {}
    for marcador, original in mapa.items():
        m = _MARCADOR.fullmatch(marcador)
        if not m:
            continue
        cat, n = m.group(1), int(m.group(2))
        chave = _chave_nome(original) if cat == "PARTE" else original
        achados[(cat, chave)] = marcador
        maior[cat] = max(maior.get(cat, 0), n)
    return achados, maior


def pseudonimizar(texto, partes, mapa=None):
    """Troca nomes de `partes`, CPF, CNPJ, número de processo e e-mail por marcadores.

    Devolve `(texto_pseudonimizado, mapa)`; o `mapa` (marcador -> original) é o que permite
    `restaurar` e só deve ficar no computador. Passe o mapa de chamadas anteriores para reaproveitar
    os marcadores (o mesmo nome sempre vira o mesmo marcador). Partes com menos de 3 letras são
    ignoradas. Nomes casam sem diferenciar maiúsculas/acentos, mas voltam como foram cadastrados."""
    mapa = dict(mapa or {})
    achados, maior = _indice_do_mapa(mapa)

    def marcador(cat, original, chave):
        if (cat, chave) not in achados:
            maior[cat] = maior.get(cat, 0) + 1
            achados[(cat, chave)] = f"[{cat}_{maior[cat]}]"
            mapa[achados[(cat, chave)]] = original
        return achados[(cat, chave)]

    nomes, vistos = [], set()
    for p in sorted((p.strip() for p in (partes or ()) if isinstance(p, str)), key=len, reverse=True):
        if len(p) >= 3 and _chave_nome(p) not in vistos:
            vistos.add(_chave_nome(p))
            nomes.append(p)
    texto = texto if isinstance(texto, str) else str(texto)
    if nomes:
        alternativas = "|".join(f"(?P<p{i}>{_padrao_parte(n)})" for i, n in enumerate(nomes))
        regex = re.compile(rf"(?<!\w)(?:{alternativas})(?!\w)", re.IGNORECASE)
        texto = regex.sub(lambda m: marcador("PARTE", nomes[int(m.lastgroup[1:])], _chave_nome(nomes[int(m.lastgroup[1:])])),
                          texto)
    for cat, regex in _DOCUMENTOS:
        texto = regex.sub(lambda m, cat=cat: marcador(cat, m.group(0), m.group(0)), texto)
    return texto, mapa


def restaurar(texto, mapa):
    """Desfaz `pseudonimizar` (marcador desconhecido fica como está)."""
    if not isinstance(texto, str) or not mapa:
        return texto
    return _MARCADOR.sub(lambda m: mapa.get(m.group(0), m.group(0)), texto)


def _restaurar_json(valor, mapa):
    if isinstance(valor, str):
        return restaurar(valor, mapa)
    if isinstance(valor, list):
        return [_restaurar_json(v, mapa) for v in valor]
    if isinstance(valor, dict):
        return {k: _restaurar_json(v, mapa) for k, v in valor.items()}
    return valor


def _mapa_arquivo(projeto):
    return _dir_ia(projeto) / "mapa_pseudonimos.json"


def _carregar_mapa(projeto):
    try:
        mapa = comum.load_json(_mapa_arquivo(projeto), {})
        return mapa if isinstance(mapa, dict) else {}
    except (OSError, ValueError):
        return {}


def _partes_do_relatorio(projeto):
    """Nomes de clientes e partes que constam do relatório (carteira.json e clientes.json), para
    pseudonimizar mesmo quando quem chama não os informa. Melhor esforço: falha vira lista vazia."""
    nomes = []
    try:
        if projeto:
            carteira_file, clientes_file = _pasta(projeto) / "carteira.json", _pasta(projeto) / "clientes.json"
        else:  # o relatório ativo (nos testes, os arquivos fixados por isolamento.py)
            carteira_file, clientes_file = comum.CARTEIRA_FILE, comum.CLIENTES_FILE
        carteira, clientes = comum.load_json(carteira_file, []), comum.load_json(clientes_file, {})
        for c in (clientes.get("clientes", []) if isinstance(clientes, dict) else []):
            nomes.append(c.get("nome", ""))
            nomes.extend(c.get("variacoes", []))
        for p in (carteira if isinstance(carteira, list) else []):
            for campo in ("cliente", "parte_contraria", "autores", "reus"):
                valor = p.get(campo)
                if isinstance(valor, str):
                    nomes.extend(re.split(r"[;\n]", valor))
                elif isinstance(valor, list):
                    nomes.extend(v for v in valor if isinstance(v, str))
    except Exception:
        pass
    return [n for n in nomes if isinstance(n, str) and n.strip()]


# --- guardas do que sai ------------------------------------------------------

def _segredos_locais(chave):
    return [s for s in (acesso.obter("cert_senha"), acesso.obter("totp_secret"), chave)
            if isinstance(s, str) and len(s) >= MIN_SEGREDO]


def _tira_caminhos(texto):
    for raiz in {str(comum.RAIZ), str(comum.PROJETOS_DIR), str(Path.home())}:
        if len(raiz) > 3:
            texto = texto.replace(raiz, "[CAMINHO]")
    return texto


def _sem_chave(texto, chave):
    texto = str(texto)
    if chave:
        texto = texto.replace(chave, "***")
    return re.sub(r"\b(sk-[A-Za-z0-9_-]{6,}|AIza[A-Za-z0-9_-]{6,}|Bearer\s+\S+)", "***", texto)[:300]


# --- provedor local ----------------------------------------------------------

class ProvedorLocal:
    """Ollama no próprio computador (reaproveita `resumir._ollama`, `modelo_escolhido` e `ollama_pronto`)."""

    nome = "local"

    def __init__(self, *, modelo=None, ollama=None, avisos=()):
        self._modelo, self._ollama, self.avisos_iniciais = modelo, ollama, list(avisos)

    def com_avisos(self, avisos):
        novo = copy.copy(self)
        novo.avisos_iniciais = list(avisos)
        return novo

    def _resolver(self):
        import resumir
        return self._modelo or resumir.modelo_escolhido(), self._ollama or resumir._ollama, resumir.ollama_pronto

    def gerar(self, sistema, usuario, *, esquema=None, cliente="", partes=()):
        avisos = list(self.avisos_iniciais)
        modelo = pronto = None
        try:
            modelo, ollama, pronto = self._resolver()
            corpo = {"model": modelo, "stream": False, "options": {"temperature": 0, "num_ctx": 8192},
                     "messages": [{"role": "system", "content": sistema}, {"role": "user", "content": usuario}]}
            if esquema:
                corpo["format"] = esquema
            texto = ollama("/api/chat", corpo)["message"]["content"]
        except Exception as e:  # Ollama parado, modelo não baixado, resposta fora do formato
            motivo = None
            try:
                motivo = pronto(modelo) if pronto and modelo else None
            except Exception:
                pass
            avisos.append(aviso("ia_local_indisponivel", motivo or f"O motor local não respondeu ({type(e).__name__}).",
                                "erro"))
            return {"texto": "", "json": None, "motor": "nenhum", "avisos": avisos}
        dados = None
        if esquema:
            dados = _json_da_resposta(texto)
            if dados is None:
                avisos.append(aviso("ia_resposta_invalida", "O motor local não devolveu o JSON pedido: conferir."))
        return {"texto": texto, "json": dados, "motor": f"local:{modelo}", "avisos": avisos}


def _json_da_resposta(texto):
    """O objeto JSON da resposta (aceita cerca de código ```json), ou None."""
    texto = (texto or "").strip()
    texto = re.sub(r"^```(?:json)?\s*|\s*```$", "", texto, flags=re.I)
    try:
        dados = json.loads(texto)
    except ValueError:
        return None
    return dados if isinstance(dados, dict) else None


# --- provedores externos -----------------------------------------------------

def _esquema_estrito(esquema, tipos_em_anyof):
    """Cópia do esquema com `additionalProperties: false` em todo objeto (exigido pelas saídas
    estruturadas) e, se `tipos_em_anyof`, `type: [a, "null"]` reescrito como `anyOf`."""
    if isinstance(esquema, list):
        return [_esquema_estrito(e, tipos_em_anyof) for e in esquema]
    if not isinstance(esquema, dict):
        return esquema
    novo = {k: _esquema_estrito(v, tipos_em_anyof) for k, v in esquema.items()}
    if novo.get("type") == "object" or "properties" in novo:
        novo.setdefault("additionalProperties", False)
    if tipos_em_anyof and isinstance(novo.get("type"), list):
        novo["anyOf"] = [{"type": t} for t in novo.pop("type")]
    return novo


def _classificar(e):
    """ErroProvedor a partir de uma exceção do SDK ou da rede (pelo nome da classe: não exige o SDK)."""
    nomes = {c.__name__ for c in type(e).__mro__}
    msg = _sem_chave(e, None)
    if nomes & {"APIConnectionError", "APITimeoutError", "DeadlineExceededError", "URLError", "TimeoutError",
                "ConnectionError"}:
        return ErroProvedor("ia_falha_rede", "Sem conexão com o provedor ou tempo esgotado.")
    if nomes & {"AuthenticationError", "PermissionDeniedError"}:
        return ErroProvedor("ia_chave_invalida", "O provedor recusou a chave: confira a chave cadastrada.")
    return ErroProvedor("ia_erro_provedor", f"O provedor devolveu erro ({type(e).__name__}): {msg}")


class ProvedorExterno:
    """Base dos provedores externos. `gerar` confere consentimento, barra segredos, pseudonimiza,
    registra, chama (`_chamar`, de cada tipo) e, se algo falhar, cai no motor local."""

    tipo = ""
    precisa_chave = True     # `False`: o provedor se autentica por conta própria (ex.: Claude Code já conectado)

    def __init__(self, nome, config, *, perfil, projeto=None, local=None):
        self.nome, self.config, self.perfil, self.projeto = comum.slug(nome), dict(config), perfil, projeto
        self.local = local or ProvedorLocal()
        self.modelo = self.config.get("modelo", "")

    def _chave(self):
        return acesso.obter(PREFIXO_CHAVE + self.nome)

    def _chamar(self, chave, sistema, usuario, esquema):
        """-> (texto, json | None, modelo que respondeu). Levanta ErroProvedor."""
        raise NotImplementedError

    def _motor(self, modelo):
        return f"externo:{self.nome}:{modelo or self.modelo}"

    def _enviar(self, sistema, usuario, esquema, cliente, partes, pseudonimizar_ligado):
        """Um envio completo. -> (resultado | None, avisos). None = nada foi respondido (ver avisos)."""
        permitido, motivo = consentimento(self.perfil, cliente, self.nome)
        if not permitido:
            return None, [aviso("ia_externa_sem_consentimento", motivo)]
        chave = self._chave() if self.precisa_chave else None
        if self.precisa_chave and not chave:
            return None, [aviso("ia_sem_chave", f"O provedor '{self.config.get('nome', self.nome)}' está sem chave "
                                                "no cofre do sistema (tela IA).")]
        sistema, usuario = str(sistema), str(usuario)
        if any(s in sistema or s in usuario for s in _segredos_locais(chave)):
            return None, [aviso("ia_conteudo_bloqueado", "O texto continha uma senha ou chave guardada no cofre; "
                                                          "nada foi enviado.", "erro")]
        mapa = {}
        if pseudonimizar_ligado:
            todas = list(partes) + [cliente] + _partes_do_relatorio(self.projeto)
            mapa = _carregar_mapa(self.projeto)
            sistema, mapa = pseudonimizar(sistema, todas, mapa)
            usuario, mapa = pseudonimizar(usuario, todas, mapa)
        sistema, usuario = _tira_caminhos(sistema), _tira_caminhos(usuario)
        identificador = uuid.uuid4().hex[:12]
        try:
            if mapa:
                comum.save_json(_mapa_arquivo(self.projeto), mapa)
            _acrescentar(self.projeto, {
                "tipo": "envio", "id": identificador, "quando": _agora(), "provedor": self.nome,
                "modelo": self.modelo, "cliente": cliente, "caracteres": len(sistema) + len(usuario),
                "sha256": hashlib.sha256((sistema + "\n" + usuario).encode("utf-8")).hexdigest(),
                "pseudonimizado": bool(pseudonimizar_ligado)})
        except OSError:
            return None, [aviso("ia_registro_falhou", "Não foi possível gravar o registro de envios; nada foi enviado.",
                                "erro")]
        try:
            texto, dados, modelo_real = self._chamar(chave, sistema, usuario, esquema)
        except ErroProvedor as e:
            erro = e
        except Exception as e:
            erro = _classificar(e)
            erro.mensagem = _sem_chave(erro.mensagem, chave)
        else:
            extra = {"modelo_resposta": modelo_real} if modelo_real and modelo_real != self.modelo else {}
            self._resultado(identificador, "ok", **extra)
            if mapa:
                texto, dados = restaurar(texto, mapa), _restaurar_json(dados, mapa)
            return {"texto": texto, "json": dados, "motor": self._motor(modelo_real)}, []
        self._resultado(identificador, f"erro:{erro.codigo}")
        return None, [aviso(erro.codigo, erro.mensagem)]

    def _resultado(self, identificador, resultado, **extra):
        try:
            _acrescentar(self.projeto, {"tipo": "resultado", "id": identificador, "quando": _agora(),
                                        "resultado": resultado, **extra})
        except OSError:
            pass

    def gerar(self, sistema, usuario, *, esquema=None, cliente, partes=()):
        resultado, avisos = self._enviar(sistema, usuario, esquema, cliente, partes, _pseudonimizar_ligado(self.perfil))
        if resultado is not None:
            return {**resultado, "avisos": avisos}
        local = self.local.gerar(sistema, usuario, esquema=esquema, cliente=cliente, partes=partes)
        for a in avisos:
            a["mensagem"] += " O resumo foi feito pelo motor local."
        return {**local, "avisos": avisos + local["avisos"]}


def _criar_cliente_anthropic(chave, endereco):
    try:
        import anthropic
    except ImportError:
        raise ErroProvedor("ia_pacote_ausente", "O pacote 'anthropic' não está instalado (rode: pip install anthropic).")
    return anthropic.Anthropic(api_key=chave, base_url=endereco or None, timeout=TIMEOUT_S)


class ProvedorAnthropic(ProvedorExterno):
    """API de mensagens da Anthropic, pelo SDK oficial. Saída JSON forçada por esquema
    (`output_config.format`); sem `thinking` (o modelo padrão decide) e sem pré-preenchimento."""

    tipo = "anthropic"

    def __init__(self, nome, config, *, fabrica_cliente=None, **kw):
        config = {"modelo": MODELO_ANTHROPIC_PADRAO, **config}
        super().__init__(nome, config, **kw)
        self._fabrica = fabrica_cliente or _criar_cliente_anthropic

    def _pedido(self, sistema, usuario, esquema):
        pedido = {"model": self.modelo, "max_tokens": int(self.config.get("max_tokens") or MAX_TOKENS),
                  "messages": [{"role": "user", "content": usuario}]}
        if sistema:
            pedido["system"] = sistema
        saida = {}
        if esquema:
            saida["format"] = {"type": "json_schema", "schema": _esquema_estrito(esquema, True)}
        if self.config.get("esforco"):
            saida["effort"] = self.config["esforco"]
        if saida:
            pedido["output_config"] = saida
        return pedido

    def _chamar(self, chave, sistema, usuario, esquema):
        cliente = self._fabrica(chave, self.config.get("endereco") or None)
        pedido = self._pedido(sistema, usuario, esquema)
        if self.config.get("fallback_servidor", self.modelo in MODELOS_COM_FALLBACK):
            resposta = cliente.beta.messages.create(betas=[BETA_FALLBACK], fallbacks="default", **pedido)
        else:
            resposta = cliente.messages.create(**pedido)
        if getattr(resposta, "stop_reason", None) == "refusal":
            raise ErroProvedor("ia_recusa_do_provedor", "O provedor recusou a solicitação.")
        texto = "".join(b.text for b in resposta.content if getattr(b, "type", "") == "text")
        dados = None
        if esquema:
            dados = _json_da_resposta(texto)
            if dados is None:
                raise ErroProvedor("ia_resposta_invalida", "A resposta do provedor não veio no formato pedido.")
        return texto, dados, getattr(resposta, "model", None)


def _atalho_do_npm(exe):
    """No Windows, o que o npm instala é um `.cmd`, e o interpretador dele corta o argumento na primeira quebra de linha."""
    return str(exe).lower().endswith((".cmd", ".bat"))


def localizar_claude(informado=None):
    """Caminho do executável do Claude Code neste computador, ou None. Vale primeiro o caminho informado
    no cadastro; depois o PATH, os lugares usuais de instalação e o Claude Code que acompanha o aplicativo
    Claude para desktop (a versão mais nova)."""
    if isinstance(informado, str) and informado.strip():
        achado = shutil.which(informado.strip())
        return achado if achado and Path(achado).is_file() else None
    casa = Path.home()
    candidatos = [shutil.which("claude"), casa / ".local/bin/claude", casa / ".claude/local/claude",
                  "/opt/homebrew/bin/claude", "/usr/local/bin/claude", casa / ".local/bin/claude.exe",
                  casa / "AppData/Roaming/npm/claude.cmd"]
    for c in candidatos:
        if c and Path(c).is_file() and os.access(c, os.X_OK):
            return str(c)
    app = sorted((casa / "Library/Application Support/Claude/claude-code").glob("*/*/claude.app/Contents/MacOS/claude"),
                 key=lambda p: [int(x) if x.isdigit() else 0 for x in re.split(r"\D+", p.parts[-6])])
    return str(app[-1]) if app else None


class ProvedorClaudeCLI(ProvedorExterno):
    """Claude pelo Claude Code instalado neste computador (`claude -p`), usando o login da assinatura do
    usuário: sem chave de API. **Continua sendo envio externo** (o texto vai à Anthropic), por isso passa
    pelo mesmo consentimento, pseudonimização, barreira de segredos e registro de envios dos demais.

    Execução enxuta e isolada: sem ferramentas (`--tools ""`), sem configurações de usuário/projeto
    (`--setting-sources ""`), sem gravar sessão, em uma pasta temporária vazia (não lê CLAUDE.md nem
    arquivos do relatório) e sem `ANTHROPIC_API_KEY` no ambiente (para valer a assinatura, não a API). O
    texto dos documentos vai por stdin, nunca pela linha de comando; só a instrução fixa (`sistema`) vai
    em `--system-prompt`. Config: `modelo` (apelido como `opus`/`sonnet` ou nome completo; vazio = o padrão
    da conta), `executavel` (caminho do Claude Code; vazio = procurar), `esforco`."""

    tipo = "claude_cli"
    precisa_chave = False

    def __init__(self, nome, config, *, executar=None, **kw):
        super().__init__(nome, config, **kw)
        self._executar = executar or subprocess.run

    def _motor(self, modelo):
        return f"externo:{self.nome}:{modelo or self.modelo or 'padrao'}"

    def _comando(self, exe, sistema, esquema):
        cmd = [exe, "-p", "--output-format", "json", "--tools", "", "--no-session-persistence",
               "--setting-sources", "", "--system-prompt",
               " ".join(sistema.split()) if sistema and _atalho_do_npm(exe) else sistema or "Responda em português, de forma objetiva."]
        if self.modelo:
            cmd += ["--model", self.modelo]
        if self.config.get("esforco"):
            cmd += ["--effort", str(self.config["esforco"])]
        if esquema:
            cmd += ["--json-schema", json.dumps(_esquema_estrito(esquema, False), ensure_ascii=False)]
        return cmd

    def _chamar(self, chave, sistema, usuario, esquema):
        exe = localizar_claude(self.config.get("executavel"))
        if not exe:
            raise ErroProvedor("ia_cli_ausente", "O Claude Code não foi encontrado neste computador. Instale-o "
                                                  "(claude.com/claude-code) ou informe o caminho no cadastro do provedor.")
        ambiente = {k: v for k, v in os.environ.items() if k not in VARIAVEIS_DE_API}
        with tempfile.TemporaryDirectory(prefix="relatorio-ia-") as pasta:
            try:
                r = self._executar(self._comando(exe, sistema, esquema), input=usuario, capture_output=True, text=True,
                                   encoding="utf-8", cwd=pasta, env=ambiente, timeout=TIMEOUT_CLI_S)
            except subprocess.TimeoutExpired:
                raise ErroProvedor("ia_falha_rede", "O Claude Code não respondeu a tempo.")
            except OSError as e:
                raise ErroProvedor("ia_cli_ausente", f"Não foi possível executar o Claude Code ({type(e).__name__}).")
        try:
            saida = json.loads(r.stdout)
            if not isinstance(saida, dict):
                raise ValueError
        except ValueError:
            detalhe = _sem_chave((r.stderr or "").strip(), None)
            raise ErroProvedor("ia_erro_provedor", "O Claude Code não devolveu uma resposta legível"
                                                    f"{': ' + detalhe if detalhe else ''}.")
        resultado = str(saida.get("result") or "")
        if saida.get("is_error") or r.returncode != 0:
            baixo = resultado.lower()
            if "not logged in" in baixo or "/login" in baixo or "authentication" in baixo or "invalid api key" in baixo:
                raise ErroProvedor("ia_login_necessario", "O Claude Code não está conectado à sua conta: abra o Claude "
                                                           "Code e faça login (comando /login), depois tente de novo.")
            if "limit" in baixo and ("usage" in baixo or "rate" in baixo or "reached" in baixo):
                raise ErroProvedor("ia_limite_assinatura", "O limite de uso da assinatura foi atingido. Tente mais tarde.")
            raise ErroProvedor("ia_erro_provedor", f"O Claude Code devolveu erro: {_sem_chave(resultado, None)}")
        if saida.get("stop_reason") == "refusal":
            raise ErroProvedor("ia_recusa_do_provedor", "O provedor recusou a solicitação.")
        dados = None
        texto = resultado
        if esquema:
            estruturado = saida.get("structured_output")
            if isinstance(estruturado, dict):
                dados, texto = estruturado, json.dumps(estruturado, ensure_ascii=False)
            else:
                dados = _json_da_resposta(resultado)
            if dados is None:
                raise ErroProvedor("ia_resposta_invalida", "A resposta do provedor não veio no formato pedido.")
        usados = saida.get("modelUsage")
        modelo = next(iter(usados)) if isinstance(usados, dict) and len(usados) == 1 else None
        return texto, dados, modelo


def _http_post(url, cabecalhos, corpo, timeout):
    """Transporte padrão do provedor compatível com OpenAI: (status, corpo em bytes)."""
    pedido = urllib.request.Request(url, data=corpo, headers=cabecalhos, method="POST")
    try:
        with urllib.request.urlopen(pedido, timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


class ProvedorOpenAI(ProvedorExterno):
    """Qualquer serviço com `POST <endereço>/chat/completions` no formato da OpenAI.
    `formato_json` (config): `json_schema` (padrão), `json_object` ou `nenhum` (o esquema vai no texto)."""

    tipo = "openai_compativel"

    def __init__(self, nome, config, *, transporte=None, **kw):
        super().__init__(nome, config, **kw)
        self._transporte = transporte or _http_post

    def _url(self):
        base = (self.config.get("endereco") or "").rstrip("/")
        return base if base.endswith("/chat/completions") else base + "/chat/completions"

    def _chamar(self, chave, sistema, usuario, esquema):
        formato = self.config.get("formato_json", "json_schema")
        if esquema and formato != "json_schema":
            sistema += "\n\nResponda apenas com um objeto JSON neste esquema:\n" + json.dumps(esquema, ensure_ascii=False)
        corpo = {"model": self.modelo, "messages": [{"role": "system", "content": sistema},
                                                     {"role": "user", "content": usuario}]}
        if esquema and formato == "json_schema":
            corpo["response_format"] = {"type": "json_schema", "json_schema": {
                "name": "resposta", "strict": True, "schema": _esquema_estrito(esquema, False)}}
        elif esquema and formato == "json_object":
            corpo["response_format"] = {"type": "json_object"}
        cabecalhos = {"Content-Type": "application/json", "Authorization": f"Bearer {chave}"}
        status, bruto = self._transporte(self._url(), cabecalhos, json.dumps(corpo).encode("utf-8"), TIMEOUT_S)
        if status in (401, 403):
            raise ErroProvedor("ia_chave_invalida", "O provedor recusou a chave: confira a chave cadastrada.")
        if status != 200:
            raise ErroProvedor("ia_erro_provedor", f"O provedor respondeu com erro HTTP {status}"
                                                   f"{_detalhe_http(bruto, chave)}.")
        try:
            escolha = json.loads(bruto)["choices"][0]
            texto = escolha["message"]["content"] or ""
        except (ValueError, KeyError, IndexError, TypeError):
            raise ErroProvedor("ia_resposta_invalida", "A resposta do provedor não tem o formato esperado.")
        if escolha.get("finish_reason") == "content_filter":
            raise ErroProvedor("ia_recusa_do_provedor", "O provedor recusou a solicitação.")
        dados = None
        if esquema:
            dados = _json_da_resposta(texto)
            if dados is None:
                raise ErroProvedor("ia_resposta_invalida", "A resposta do provedor não veio no formato pedido.")
        return texto, dados, json.loads(bruto).get("model")


def _detalhe_http(bruto, chave):
    try:
        msg = json.loads(bruto)["error"]["message"]
    except Exception:
        return ""
    return ": " + _sem_chave(msg, chave)


class ProvedorGemini(ProvedorExterno):
    """API Gemini do Google (`generateContent`), via HTTP padrão (sem pacote externo).
    A chave vai apenas no cabeçalho `x-goog-api-key` (nunca na URL). Saída JSON forçada por esquema
    (`generationConfig.responseJsonSchema`)."""

    tipo = "gemini"

    def __init__(self, nome, config, *, transporte=None, **kw):
        config = {"modelo": MODELO_GEMINI_PADRAO, **config}
        if not config.get("modelo"):
            config["modelo"] = MODELO_GEMINI_PADRAO
        super().__init__(nome, config, **kw)
        self._transporte = transporte or _http_post

    def _url(self):
        base = (self.config.get("endereco") or ENDERECO_GEMINI_PADRAO).rstrip("/")
        if base.endswith(":generateContent"):
            return base
        modelo = (self.modelo or MODELO_GEMINI_PADRAO).removeprefix("models/")
        if not base.endswith("/models"):
            base += "/models"
        return f"{base}/{modelo}:generateContent"

    def _pedido(self, sistema, usuario, esquema):
        corpo = {"contents": [{"role": "user", "parts": [{"text": usuario}]}]}
        if sistema:
            corpo["systemInstruction"] = {"parts": [{"text": sistema}]}
        gen = {"temperature": 0, "maxOutputTokens": int(self.config.get("max_tokens") or MAX_TOKENS)}
        if esquema:
            gen["responseMimeType"] = "application/json"
            gen["responseJsonSchema"] = _esquema_estrito(esquema, True)
        if self.config.get("esforco") in ("low", "medium", "high"):
            orcamento = {"low": 1024, "medium": 4096, "high": 16384}[self.config["esforco"]]
            gen["thinkingConfig"] = {"thinkingBudget": orcamento}
        corpo["generationConfig"] = gen
        return corpo

    def _chamar(self, chave, sistema, usuario, esquema):
        corpo = self._pedido(sistema, usuario, esquema)
        cabecalhos = {"Content-Type": "application/json", "x-goog-api-key": chave}
        status, bruto = self._transporte(self._url(), cabecalhos, json.dumps(corpo).encode("utf-8"), TIMEOUT_S)
        if status in (401, 403) or (status == 400 and b"API_KEY_INVALID" in (bruto or b"")):
            raise ErroProvedor("ia_chave_invalida", "O provedor recusou a chave: confira a chave cadastrada.")
        if status != 200:
            raise ErroProvedor("ia_erro_provedor", f"O provedor respondeu com erro HTTP {status}"
                                                   f"{_detalhe_http(bruto, chave)}.")
        try:
            resp = json.loads(bruto)
            if not isinstance(resp, dict):
                raise ValueError
        except ValueError:
            raise ErroProvedor("ia_resposta_invalida", "A resposta do provedor não tem o formato esperado.")
        if (resp.get("promptFeedback") or {}).get("blockReason"):
            raise ErroProvedor("ia_recusa_do_provedor", "O provedor recusou a solicitação.")
        candidatos = resp.get("candidates")
        if not isinstance(candidatos, list) or not candidatos or not isinstance(candidatos[0], dict):
            raise ErroProvedor("ia_resposta_invalida", "A resposta do provedor não tem o formato esperado.")
        escolha = candidatos[0]
        if escolha.get("finishReason") in ("SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST", "RECITATION", "SPII"):
            raise ErroProvedor("ia_recusa_do_provedor", "O provedor recusou a solicitação.")
        partes = (escolha.get("content") or {}).get("parts")
        if not isinstance(partes, list):
            raise ErroProvedor("ia_resposta_invalida", "A resposta do provedor não tem o formato esperado.")
        texto = "".join(p.get("text", "") for p in partes if isinstance(p, dict) and not p.get("thought"))
        dados = None
        if esquema:
            dados = _json_da_resposta(texto)
            if dados is None:
                raise ErroProvedor("ia_resposta_invalida", "A resposta do provedor não veio no formato pedido.")
        return texto, dados, resp.get("modelVersion") or self.modelo


def localizar_gemini(informado=None):
    """Caminho do executável do Gemini CLI neste computador, ou None. Vale primeiro o caminho informado
    no cadastro; depois o PATH e os lugares usuais de instalação."""
    if isinstance(informado, str) and informado.strip():
        achado = shutil.which(informado.strip())
        return achado if achado and Path(achado).is_file() else None
    casa = Path.home()
    candidatos = [shutil.which("gemini"), casa / ".local/bin/gemini", "/opt/homebrew/bin/gemini",
                  "/usr/local/bin/gemini", casa / ".npm-global/bin/gemini", casa / ".local/bin/gemini.cmd",
                  casa / ".local/bin/gemini.exe", casa / "AppData/Roaming/npm/gemini.cmd"]
    for c in candidatos:
        if c and Path(c).is_file() and os.access(c, os.X_OK):
            return str(c)
    return None


class ProvedorGeminiCLI(ProvedorExterno):
    """Gemini pelo Gemini CLI instalado neste computador (`gemini -p`), usando o login da conta Google
    do usuário: sem chave de API. **Continua sendo envio externo** (o texto vai ao Google), por isso passa
    pelo mesmo consentimento, pseudonimização, barreira de segredos e registro de envios dos demais.

    Execução isolada em uma pasta temporária vazia e sem variáveis de chave de API no ambiente (para
    valer o login da conta, não uma chave solta no terminal). O texto dos documentos vai por stdin,
    nunca pela linha de comando."""

    tipo = "gemini_cli"
    precisa_chave = False

    def __init__(self, nome, config, *, executar=None, **kw):
        super().__init__(nome, config, **kw)
        self._executar = executar or subprocess.run

    def _motor(self, modelo):
        return f"externo:{self.nome}:{modelo or self.modelo or 'padrao'}"

    def _instrucao(self, sistema, esquema):
        instrucao = sistema or "Responda em português, de forma objetiva."
        if esquema:
            instrucao += "\n\nResponda apenas com um objeto JSON neste esquema:\n" + json.dumps(esquema, ensure_ascii=False)
        return instrucao

    def _comando(self, exe, sistema, esquema):
        # atalho do npm no Windows: a instrução inteira vai na entrada, junto do documento (ver `_chamar`)
        instrucao = ("Siga as instruções do início do texto recebido na entrada." if _atalho_do_npm(exe)
                     else self._instrucao(sistema, esquema))
        cmd = [exe, "-p", instrucao, "--output-format", "json"]
        if self.modelo:
            cmd += ["-m", self.modelo]
        return cmd

    def _chamar(self, chave, sistema, usuario, esquema):
        exe = localizar_gemini(self.config.get("executavel"))
        if not exe:
            raise ErroProvedor("ia_cli_ausente", "O Gemini CLI não foi encontrado neste computador. Instale-o "
                                                  "(@google/gemini-cli) ou informe o caminho no cadastro do provedor.")
        if _atalho_do_npm(exe):
            usuario = f"{self._instrucao(sistema, esquema)}\n\n{usuario}"
        ambiente = {k: v for k, v in os.environ.items() if k not in VARIAVEIS_DE_API}
        with tempfile.TemporaryDirectory(prefix="relatorio-ia-") as pasta:
            try:
                r = self._executar(self._comando(exe, sistema, esquema), input=usuario, capture_output=True, text=True,
                                   encoding="utf-8", cwd=pasta, env=ambiente, timeout=TIMEOUT_CLI_S)
            except subprocess.TimeoutExpired:
                raise ErroProvedor("ia_falha_rede", "O Gemini CLI não respondeu a tempo.")
            except OSError as e:
                raise ErroProvedor("ia_cli_ausente", f"Não foi possível executar o Gemini CLI ({type(e).__name__}).")
        saida = None
        try:
            saida = json.loads(r.stdout)
            if not isinstance(saida, dict):
                saida = None
        except ValueError:
            saida = None
        if saida is None:
            detalhe = _sem_chave((r.stderr or r.stdout or "").strip(), None)
            baixo = detalhe.lower()
            if "login" in baixo or "auth" in baixo or "sign in" in baixo or "credentials" in baixo:
                raise ErroProvedor("ia_login_necessario", "O Gemini CLI não está conectado à sua conta: abra o Gemini "
                                                           "CLI e faça login na sua conta Google, depois tente de novo.")
            raise ErroProvedor("ia_erro_provedor", "O Gemini CLI não devolveu uma resposta legível"
                                                    f"{': ' + detalhe if detalhe else ''}.")
        erro_obj = saida.get("error")
        msg_erro = erro_obj.get("message", str(erro_obj)) if isinstance(erro_obj, dict) else str(erro_obj or "")
        resultado = str(saida.get("response") if "response" in saida else saida.get("result") or "")
        if erro_obj or saida.get("is_error") or r.returncode != 0:
            texto_erro = (msg_erro or resultado or (r.stderr or "").strip())
            baixo = texto_erro.lower()
            if "login" in baixo or "auth" in baixo or "sign in" in baixo or "credentials" in baixo or "unauthenticated" in baixo:
                raise ErroProvedor("ia_login_necessario", "O Gemini CLI não está conectado à sua conta: abra o Gemini "
                                                           "CLI e faça login na sua conta Google, depois tente de novo.")
            if ("limit" in baixo or "quota" in baixo or "429" in baixo or "exhausted" in baixo) and (
                "usage" in baixo or "rate" in baixo or "reached" in baixo or "quota" in baixo or "exhausted" in baixo
            ):
                raise ErroProvedor("ia_limite_assinatura", "O limite de uso da conta foi atingido. Tente mais tarde.")
            raise ErroProvedor("ia_erro_provedor", f"O Gemini CLI devolveu erro: {_sem_chave(texto_erro, None)}")
        dados = None
        texto = resultado
        if esquema:
            dados = _json_da_resposta(resultado)
            if dados is None:
                raise ErroProvedor("ia_resposta_invalida", "A resposta do provedor não veio no formato pedido.")
        modelos = ((saida.get("stats") or {}).get("models") if isinstance(saida.get("stats"), dict) else None)
        modelo = (next(iter(modelos)) if isinstance(modelos, dict) and len(modelos) == 1
                  else saida.get("model") if isinstance(saida.get("model"), str) else None)
        return texto, dados, modelo


CLASSES = {"anthropic": ProvedorAnthropic, "claude_cli": ProvedorClaudeCLI,
           "gemini": ProvedorGemini, "gemini_cli": ProvedorGeminiCLI,
           "openai_compativel": ProvedorOpenAI}


def _extras(tipo, transporte, fabrica_cliente, executar):
    """Substitutos de rede/execução (só para testes) que cada tipo de provedor aceita."""
    return {"openai_compativel": {"transporte": transporte}, "gemini": {"transporte": transporte},
            "anthropic": {"fabrica_cliente": fabrica_cliente}, "claude_cli": {"executar": executar},
            "gemini_cli": {"executar": executar}}[tipo]


# --- catálogo de provedores (tela IA) ----------------------------------------

def provedores():
    """Catálogo `{id: {nome, tipo, endereco, modelo, ...}}`, sem chaves (config.json, `ia_provedores`)."""
    try:  # lê o config.json direto (o exemplo nunca traz provedores)
        cfg = comum.load_json(comum.CONFIG_FILE, {})
        catalogo = cfg.get(CHAVE_CONFIG, {}) if isinstance(cfg, dict) else {}
    except (OSError, ValueError):
        return {}
    return {k: v for k, v in catalogo.items() if isinstance(v, dict) and v.get("tipo") in CLASSES} \
        if isinstance(catalogo, dict) else {}


def _salvar_catalogo(catalogo):
    cfg = comum.load_json(comum.CONFIG_FILE, None) if Path(comum.CONFIG_FILE).exists() else None
    cfg = cfg if isinstance(cfg, dict) else dict(comum.load_json(comum.RAIZ / "config.exemplo.json", {}))
    cfg[CHAVE_CONFIG] = catalogo
    comum.save_json(comum.CONFIG_FILE, cfg)


def chave_configurada(nome):
    return bool(acesso.obter(PREFIXO_CHAVE + comum.slug(nome)))


def _endereco_ok(endereco):
    u = urllib.parse.urlparse(endereco)
    if u.scheme not in ("http", "https") or not u.hostname:
        return "O endereço precisa começar com https:// (ou http:// para um serviço neste computador)."
    if u.scheme == "http" and u.hostname not in ("localhost", "127.0.0.1", "::1"):
        return "Endereço sem https: a chave e o texto viajariam sem proteção. Use https://."
    return None


def cadastrar(nome, tipo, modelo, endereco="", chave=None, **opcoes):
    """Cadastra ou atualiza um provedor. Devolve lista de avisos; **vazia = salvo**. Chave vazia/None
    mantém a que já está no cofre. `opcoes` aceitas: `fallback_servidor` (bool, Anthropic), `esforco`
    (Anthropic, Claude Code e Gemini), `formato_json` (compatível com OpenAI), `max_tokens`, `executavel`
    (Claude Code e Gemini CLI). Os tipos `claude_cli` e `gemini_cli` não têm chave nem endereço, e o
    modelo é opcional (vazio = o padrão da conta)."""
    nome = (nome or "").strip()
    chave_id = comum.slug(nome)
    erro = None
    if not nome or chave_id in ("sem-nome", "local"):
        erro = "Dê um nome ao provedor (o nome \"local\" é reservado)."
    elif tipo not in CLASSES:
        erro = "Tipo de provedor desconhecido."
    elif not (modelo or "").strip() and tipo not in TIPOS_CLI:
        erro = "Informe o modelo."
    elif tipo == "openai_compativel" and not (endereco or "").strip():
        erro = "Informe o endereço da API (ex.: https://api.exemplo.com/v1)."
    elif (endereco or "").strip() and tipo not in TIPOS_CLI:
        erro = _endereco_ok(endereco.strip())
    if erro:
        return [aviso("ia_cadastro_invalido", erro, "erro")]
    registro = {"nome": nome, "tipo": tipo, "modelo": (modelo or "").strip(),
                "endereco": "" if tipo in TIPOS_CLI else (endereco or "").strip()}
    for k in ("fallback_servidor", "esforco", "formato_json", "max_tokens", "executavel"):
        if opcoes.get(k) not in (None, ""):
            registro[k] = opcoes[k]
    if chave and tipo not in TIPOS_CLI:
        try:
            acesso.guardar(PREFIXO_CHAVE + chave_id, chave.strip())
        except Exception:
            return [aviso("ia_cofre_indisponivel", "Não foi possível guardar a chave no cofre do sistema; nada foi salvo.",
                          "erro")]
    catalogo = dict(provedores())
    catalogo[chave_id] = registro
    _salvar_catalogo(catalogo)
    return []


def remover(nome):
    """Tira o provedor do catálogo e esvazia a chave no cofre."""
    chave_id = comum.slug(nome)
    catalogo = dict(provedores())
    if chave_id not in catalogo:
        return False
    del catalogo[chave_id]
    _salvar_catalogo(catalogo)
    try:
        acesso.guardar(PREFIXO_CHAVE + chave_id, "")
    except Exception:
        pass
    return True


# --- escolha do provedor -----------------------------------------------------

def _resolver(perfil, cliente):
    """(id do provedor externo | None, config | None, avisos de por que não)."""
    try:
        escolhido = perfil["ia"]["provedor"]
    except Exception:
        return None, None, []
    if not isinstance(escolhido, str) or comum.slug(escolhido) in ("sem-nome", "local"):
        return None, None, []
    chave_id = comum.slug(escolhido)
    config = provedores().get(chave_id)
    if config is None:
        return None, None, [aviso("ia_provedor_desconhecido", f"O provedor '{escolhido}' não está cadastrado (tela IA): "
                                                               "usando o motor local.")]
    permitido, motivo = consentimento(perfil, cliente, chave_id)
    if not permitido:
        return None, None, [aviso("ia_externa_sem_consentimento", motivo + " Usando o motor local.")]
    return chave_id, config, []


def provedor(perfil, cliente, *, projeto=None, local=None, transporte=None, fabrica_cliente=None, executar=None):
    """O provedor a usar para este relatório e cliente: o externo escolhido **só com consentimento
    explícito**; em qualquer outro caso, o local (com o aviso de por quê, devolvido no `gerar`).

    `projeto`: pasta do relatório (`Path`), slug ou None (o ativo), onde ficam registro e mapa.
    `local`: `ProvedorLocal` a usar (padrão: Ollama). `transporte`/`fabrica_cliente`: substitutos de
    rede para testes (ver cabeçalho)."""
    local = local or ProvedorLocal()
    chave_id, config, avisos = _resolver(perfil, cliente)
    if chave_id is None:
        return local.com_avisos(avisos) if avisos else local
    extra = _extras(config["tipo"], transporte, fabrica_cliente, executar)
    return CLASSES[config["tipo"]](chave_id, config, perfil=perfil, projeto=projeto, local=local, **extra)


def testar(nome, *, projeto=None, transporte=None, fabrica_cliente=None, executar=None):
    """Botão Testar: manda uma frase fixa (nenhum dado de cliente) ao provedor, **sem** cair no local.
    -> {"ok", "motor", "resposta", "avisos"}. Fica no registro de envios, como qualquer envio."""
    chave_id = comum.slug(nome)
    config = provedores().get(chave_id)
    if config is None:
        return {"ok": False, "motor": None, "resposta": "", "avisos": [aviso("ia_provedor_desconhecido",
                                                                           "Provedor não cadastrado.", "erro")]}
    perfil = {"ia": {"provedor": chave_id, "consentimento_externo": True, "pseudonimizar": False}}
    extra = _extras(config["tipo"], transporte, fabrica_cliente, executar)
    prov = CLASSES[config["tipo"]](chave_id, config, perfil=perfil, projeto=projeto, **extra)
    resultado, avisos = prov._enviar("Responda somente com a palavra: ok", "Teste de conexão.", None,
                                     CLIENTE_TESTE, (), False)
    if resultado is None:
        return {"ok": False, "motor": None, "resposta": "", "avisos": avisos}
    return {"ok": True, "motor": resultado["motor"], "resposta": resultado["texto"].strip()[:80], "avisos": []}


# --- selo --------------------------------------------------------------------

def selo(motor):
    """Rótulo para as telas: "local" ou "externa: <provedor>". Sem motor (evento da Fase 1) = local."""
    motor = (motor or "").strip()
    if not motor or motor == "nenhum" or motor.split(":", 1)[0] == "local":
        return "local"
    partes = motor.split(":", 2)
    return f"externa: {partes[1] if partes[0] == 'externo' and len(partes) > 1 else motor}"


def selo_para(perfil, cliente):
    """O selo do que **seria** usado agora para este cliente (para mostrar antes de gerar)."""
    chave_id, _, _ = _resolver(perfil, cliente)
    return f"externa: {chave_id}" if chave_id else "local"
