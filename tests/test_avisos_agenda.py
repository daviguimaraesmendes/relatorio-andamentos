"""Diário como reserva e alerta, Agenda, pastas novas, planilha externa, avisos e as três telas. Dados fictícios, sem rede.

    python3 -m unittest tests/test_avisos_agenda.py -v
"""
import datetime
import io
import socket
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from isolamento import TMP  # noqa: E402  (antes de tudo)
import agenda  # noqa: E402
import avisos  # noqa: E402
import comum  # noqa: E402
import diario  # noqa: E402
import ficha as fch  # noqa: E402
import pastas  # noqa: E402
import pdpj  # noqa: E402
import planilha_externa as externa  # noqa: E402
from ficticio import numero_ficticio  # noqa: E402

GLOBAIS = ("PROJETOS_DIR", "ATUAL_FILE", "CONFIG_FILE", "PROJETO", "PROJETO_DIR", "PROJETO_FILE", "DATA",
           "CARTEIRA_FILE", "CLIENTES_FILE", "EVENTOS_FILE", "ESTADO_FILE", "DOCS_DIR", "TEXTOS_DIR",
           "RELATORIOS_DIR", "DIAG_DIR", "PRINTS_DIR")
N1, N2, N3 = numero_ficticio(1), numero_ficticio(2), numero_ficticio(3)
CLIENTE = "Cliente Exemplo 01 Ltda"
HOJE = datetime.date.today()
TOKEN = "token-de-teste"


def dia(n):
    return HOJE + datetime.timedelta(days=n)


def br(d):
    return d.strftime("%d/%m/%Y")


def item(texto, data=None, **kw):
    """Uma publicação no formato da API do Diário."""
    base = {"data_disponibilizacao": (data or dia(-2)).isoformat(), "siglaTribunal": "TRT7", "tipoComunicacao": "Intimação",
            "tipoDocumento": "Notificação", "nomeOrgao": "Vara Fictícia", "texto": f"<p>{texto}</p>", "link": "https://exemplo.test/doc",
            "destinatarioadvogados": [], "data_cancelamento": None, "motivo_cancelamento": None}
    return {**base, **kw}


def advogado(nome, oab, uf="CE"):
    return {"advogado": {"nome": nome, "numero_oab": oab, "uf_oab": uf}}


def respostas(mapa):
    return lambda **p: mapa.get(p["numeroProcesso"], [])


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.salvo = {n: getattr(comum, n) for n in GLOBAIS}

    @classmethod
    def tearDownClass(cls):
        for n, v in cls.salvo.items():
            setattr(comum, n, v)

    def setUp(self):
        self.raiz = TMP / "projetos-avisos" / f"{type(self).__name__}-{self._testMethodName}"
        self.raiz.mkdir(parents=True, exist_ok=True)
        comum.PROJETOS_DIR, comum.ATUAL_FILE = self.raiz, self.raiz / ".projeto_atual"
        comum.CONFIG_FILE = self.raiz / ".config.json"
        for alvo in (mock.patch("urllib.request.urlopen", side_effect=AssertionError("rede usada")),
                     mock.patch.object(socket.socket, "connect", side_effect=AssertionError("rede usada"))):
            alvo.start()
            self.addCleanup(alvo.stop)
        self.slug = comum.criar_projeto("Grupo Exemplo")
        comum.usar_projeto(self.slug)
        fch.salvar([fch.nova_ficha(N1, cliente=CLIENTE), fch.nova_ficha(N2, cliente=CLIENTE)])
        comum.save_json(comum.CLIENTES_FILE, {"clientes": [{"nome": CLIENTE}]})
        comum.salvar_eventos([])


class Classificar(unittest.TestCase):
    def codigos(self, texto):
        return [a["codigo"] for a in diario.classificar(texto)]

    def test_ordem_de_pagamento_com_o_prazo_escrito(self):
        a = diario.classificar("Fica a reclamada INTIMADA para pagar o débito no prazo de 48 horas, sob pena de execução.")[0]
        self.assertEqual((a["codigo"], a["quanto"]), ("pagamento", "48 horas"))
        self.assertIn("INTIMADA", a["trecho"])

    def test_condenacao_nao_e_ordem_de_pagamento(self):
        self.assertNotIn("pagamento", self.codigos("Julgo procedente para condenar a reclamada a pagar horas extras no prazo legal."))

    def test_demais_alertas(self):
        for texto, codigo in (("Determino a penhora via SISBAJUD.", "penhora"),
                              ("Designada audiência de instrução para o dia 10/03/2027 às 09:00.", "audiencia"),
                              ("Data da perícia: dia 10/03/2027, às 14:30 horas.", "pericia"),
                              ("Processo incluído na pauta da sessão ordinária de julgamento.", "pauta"),
                              ("Manifeste-se no prazo de 5(cinco) dias.", "prazo"),
                              ("Junte o documento em até 2 (dois) dias úteis.", "prazo")):
            self.assertIn(codigo, self.codigos(texto), texto)
        self.assertEqual(self.codigos("Ciência da juntada de documento."), [])

    def test_plano_mantem_a_posicao(self):
        texto = "AÇÃO nº 1 – “São José” ﬁm ½"
        self.assertEqual(len(diario.plano(texto)), len(texto))


class Diario(Base):
    def test_consulta_guarda_uma_vez_e_junta_os_advogados(self):
        t = "Manifeste-se no prazo de 5 (cinco) dias."
        mapa = {N1: [item(t, destinatarioadvogados=[advogado("Fulana Um", "0011")]), item(t, destinatarioadvogados=[advogado("Beltrano Dois", "22")])]}
        r = diario.consultar(buscar=respostas(mapa))
        self.assertEqual((r["consultados"], len(r["novas"])), ([N1, N2], 1))
        p = diario.alertas()[0]
        self.assertEqual([a["oab"] for a in p["advogados"]], ["11", "22"])
        self.assertNotIn("<p>", p["texto"])
        self.assertTrue(diario.conferir(p["id"]))
        self.assertEqual(diario.consultar(buscar=respostas(mapa))["novas"], [])
        self.assertEqual(diario.alertas(), [])             # o "já conferi" sobrevive a nova consulta

    def test_cancelada_nao_alerta_e_link_estranho_nao_entra(self):
        diario.consultar(buscar=respostas({N1: [item("Prazo de 5 dias.", data_cancelamento="2026-01-01")],
                                           N2: [item("Prazo de 8 dias.", link="javascript:alert(1)")]}))
        self.assertEqual([(p["numero"], p["link"]) for p in diario.alertas()], [(N2, "")])

    def test_para_depois_de_duas_falhas_seguidas(self):
        chamadas = []

        def fora(**p):
            chamadas.append(p)
            raise OSError("fora")
        r = diario.consultar([N1, N2, N3], buscar=fora)
        self.assertEqual((len(chamadas), r["falharam"], r["fora_do_ar"]), (2, [N1, N2, N3], True))
        self.assertEqual(diario.carregar()["consultas"], {})
        self.assertEqual(diario.aviso_da_reserva({**r, "rascunhos": 0})["codigo"], "diario_fora_do_ar")

    def test_reserva_vira_rascunho_uma_vez(self):
        import fluxos
        mapa = {N1: [item("Intimado para se manifestar no prazo de 5 dias.", tipoDocumento="Despacho")]}
        r = diario.reserva([N1], buscar=respostas(mapa))
        self.assertEqual(r["rascunhos"], 1)
        self.assertEqual(diario.aviso_da_reserva(r)["codigo"], "diario_reserva")
        self.assertEqual(diario.reserva([N1], buscar=respostas(mapa))["rascunhos"], 0)
        fluxos.processar_eventos(resumos_ia=False)
        ev = comum.eventos()[0]
        self.assertEqual((ev["status"], ev["frase"]), ("rascunho", "Publicado despacho no Diário de Justiça."))
        self.assertIn(diario.ALERTA_RESERVA, ev["alertas"])

    def test_ciclo_consulta_so_o_que_o_tribunal_nao_leu(self):
        import fluxos
        vistos = []

        def falsa(numeros, **_):
            vistos.append(numeros)
            return {"consultados": numeros, "falharam": [], "rascunhos": 1}
        with mock.patch.object(diario, "reserva", falsa):
            a = fluxos._reserva_do_diario(self.slug, [{"numero": N1}, {"numero": "AUTO-123"}])
        self.assertEqual((vistos, a["codigo"]), ([[N1]], "diario_reserva"))
        with mock.patch.object(diario, "reserva", side_effect=RuntimeError("x")):
            self.assertEqual(fluxos._reserva_do_diario(self.slug, [{"numero": N1}])["codigo"], "diario_fora_do_ar")


class Agenda(Base):
    def test_achar(self):
        a = agenda.achar(f"Fica redesignada a audiência de instrução para o dia {br(dia(10))} às 09:30.", HOJE)
        self.assertEqual([(x["tipo"], x["data"], x["hora"], x["duvida"]) for x in a], [("audiencia", dia(10).isoformat(), "09:30", True)])
        a = agenda.achar(f"Data da perícia: dia {br(dia(5))}, às 14:00 horas", HOJE)[0]
        self.assertEqual((a["tipo"], a["hora"], a["duvida"]), ("pericia", "14:00", False))
        self.assertEqual(agenda.achar(f"audiência realizada em {br(dia(-3))}", HOJE), [])
        self.assertEqual(agenda.achar(f"vencimento do boleto em {br(dia(3))}", HOJE), [])
        self.assertEqual(agenda.achar("audiência em 31/02/2099 e 45/13/2099", HOJE), [])
        self.assertEqual(agenda.achar("Audiência designada para 5 de março de 2099, às 8h", HOJE)[0]["data"], "2099-03-05")

    def test_prazo_e_so_lembrete_e_nao_volta_depois_de_tirado(self):
        diario.consultar(buscar=respostas({N1: [item("Manifeste-se no prazo de 5 (cinco) dias.")]}))
        c = agenda.compromissos()[0]
        self.assertEqual(c["tipo"], "prazo")
        self.assertIn("5 dias", c["descricao"])
        self.assertLessEqual(c["data"], dia(3).isoformat())            # dia de conferir, não o vencimento
        agenda.ocultar(c["id"])
        self.assertEqual(agenda.compromissos(), [])
        self.assertEqual(agenda.compromissos(dia(1)), [])

    def test_mesma_audiencia_em_duas_fontes_sai_uma_vez(self):
        frase = f"Designada audiência para {br(dia(7))}"
        diario.consultar(buscar=respostas({N1: [item(frase + " às 10:00.")]}))
        comum.salvar_eventos([{"id": "e1", "numero": N1, "tipo_evento": "movimento", "status": "rascunho", "titulo": frase, "data": br(HOJE)}])
        lista = [c for c in agenda.compromissos() if c["tipo"] == "audiencia"]
        self.assertEqual([c["hora"] for c in lista], ["10:00"])

    def test_ics(self):
        self.assertIsNone(agenda.acrescentar("99/99/2099", "x"))
        agenda.acrescentar(dia(2).isoformat(), "Reunião; com vírgula, e ç" * 5, hora="15:00", numero=N1)
        diario.consultar(buscar=respostas({N1: [item(f"Parte Sigilosa: audiência em {br(dia(9))}")]}))
        sem, com = (agenda.ics(agenda.compromissos(), com_cliente=v) for v in (False, True))
        self.assertNotIn(CLIENTE, sem)
        self.assertNotIn("Parte Sigilosa", sem)
        self.assertIn("Parte Sigilosa", com.replace("\r\n ", ""))
        self.assertIn("DTSTART;VALUE=DATE:", sem)
        self.assertIn("T150000", sem)
        self.assertIn("Reunião\\; com vírgula\\, e", sem.replace("\r\n ", ""))
        self.assertTrue(all(len(l.encode()) <= 75 for l in com.split("\r\n")))
        self.assertEqual(sem.count("BEGIN:VEVENT"), 2)


def planilha_de_pastas(destino):
    import openpyxl
    livro = openpyxl.Workbook()
    a = livro.active
    a.title = "2026"
    a.append(["DATA", "PASTA", "CLIENTES", "PARTE CONTRARIA", "NÚMERO", "ÁREA"])
    for linha in ((1, "Cliente Exemplo 01", "Fulano Fictício", N1, "Trabalhista"), (2, "Cliente Exemplo 01", "Beltrano Fictício", N3, "Trabalhista"),
                  (3, "Outra Pessoa Fictícia", "X", numero_ficticio(9), "Cível"), (4, "Cliente Exemplo 01", "Sicrano Fictício", "INICIAL", "Cível")):
        a.append([None, *linha])
    b = livro.create_sheet("2022")
    b.append(["CLIENTE", "PARTE CONTRARIA", "NUMERO "])
    b.append(["Cliente Exemplo 01", "Beltrano Fictício", N3])
    livro.create_sheet("Rascunho").append(["nada", "aqui"])
    livro.save(destino)
    return destino


class Pastas(Base):
    def test_compara_inclui_e_ignora(self):
        r = pastas.verificar(planilha_de_pastas(self.raiz / "pastas.xlsx"), lembrar=True)
        self.assertEqual(([p["numero"] for p in r["novos"]], r["ja_na_carteira"], r["outros_clientes"], len(r["sem_numero"])), ([N3], 1, 1, 1))
        self.assertEqual(r["abas_lidas"], ["2026", "2022"])
        self.assertFalse(pastas.mudou())
        self.assertEqual(pastas.incluir([N3, "inexistente"]), 1)
        f = next(x for x in fch.carregar() if x["numero"] == N3)
        self.assertEqual((fch.obter(f, "cliente"), fch.obter(f, "parte_contraria"), f["precisa_relatorio_inicial"]), (CLIENTE, "Beltrano Fictício", True))
        self.assertEqual(pastas.pendentes(), [])

    def test_ignorado_nao_volta(self):
        caminho = planilha_de_pastas(self.raiz / "pastas.xlsx")
        pastas.verificar(caminho)
        pastas.ignorar([N3])
        self.assertEqual(pastas.verificar(caminho)["novos"], [])

    def test_link(self):
        self.assertFalse(pastas.guardar_link("https://exemplo.test/x"))
        self.assertTrue(pastas.guardar_link("https://docs.google.com/spreadsheets/d/" + "a" * 30 + "/edit#gid=0"))
        self.assertEqual(pastas.link_para_baixar(), "https://docs.google.com/spreadsheets/d/" + "a" * 30 + "/export?format=xlsx")


class PlanilhaExterna(Base):
    def setUp(self):
        super().setUp()
        import openpyxl
        fichas = fch.carregar()
        fch.definir(fichas[0], "parte_contraria", "Escrito Pela Pessoa", "humano", "")
        fch.salvar(fichas)
        livro = openpyxl.Workbook()
        livro.active.append(["Cliente", "Processo", "Parte contrária", "Comarca", "Andamentos"])
        livro.active.append([CLIENTE, N1, "Outro Nome Fictício", "Fortaleza", f"{br(dia(-1))}: Juntada petição fictícia de acordo."])
        livro.active.append([CLIENTE, N3, "Alguém", "Fortaleza", ""])
        self.arquivo = self.raiz / "externa.xlsx"
        livro.save(self.arquivo)

    def test_so_aplica_o_marcado_e_guarda_copia(self):
        p = externa.propor(self.arquivo)
        self.assertNotIn("erro", p)
        self.assertEqual(p["fora_da_carteira"], [N3])
        campos = {c["campo"]: c for c in p["processos"][0]["campos"]}
        self.assertEqual((campos["parte_contraria"]["atual"], campos["parte_contraria"]["origem_atual"]), ("Escrito Pela Pessoa", "humano"))
        self.assertEqual(len(p["processos"][0]["andamentos"]), 1)
        vazios = [externa.chave_do_campo(N1, c) for c, v in campos.items() if v["atual"] in (None, "")]
        self.assertTrue(vazios)
        r = externa.aplicar(vazios + [externa.chave_do_andamento(N1, p["processos"][0]["andamentos"][0])])
        self.assertEqual((r["campos"], r["andamentos"]), (len(vazios), 1))
        self.assertTrue((comum.DATA / "copias" / r["copia"]).is_file())
        f = next(x for x in fch.carregar() if x["numero"] == N1)
        self.assertEqual(fch.obter(f, "parte_contraria"), "Escrito Pela Pessoa")
        self.assertEqual([(e["status"], e["data"]) for e in comum.eventos()], [("rascunho", br(dia(-1)))])
        self.assertIsNone(externa.aberta())
        p = externa.propor(self.arquivo)                               # de novo: nada além do que a pessoa recusou
        self.assertEqual([(c["campo"]) for c in p["processos"][0]["campos"]], ["parte_contraria"])
        self.assertEqual(p["processos"][0]["andamentos"], [])

    def test_troca_so_se_marcada_e_se_nada_mudou_no_meio(self):
        chave = externa.chave_do_campo(N1, "parte_contraria")
        externa.propor(self.arquivo)
        fichas = fch.carregar()
        fch.definir(fichas[0], "parte_contraria", "Mudou No Meio", "humano", "")
        fch.salvar(fichas)
        self.assertEqual({k: v for k, v in externa.aplicar([chave]).items() if k in ("campos", "mudaram")}, {"campos": 0, "mudaram": 1})
        externa.propor(self.arquivo)
        self.assertEqual(externa.aplicar([chave])["campos"], 1)
        self.assertEqual((fch.obter(fch.carregar()[0], "parte_contraria"), fch.origem(fch.carregar()[0], "parte_contraria")), ("Outro Nome Fictício", "humano"))


class Avisos(Base):
    def test_advogados(self):
        self.assertEqual(avisos.ler_advogado("Fulana de Tal, OAB/CE 12.345"), {"nome": "Fulana de Tal", "oab": "12345", "uf": "CE"})
        self.assertEqual(avisos.ler_advogado("Fulana de Tal - OAB 12345/CE")["uf"], "CE")
        self.assertIsNone(avisos.ler_advogado("  "))
        self.assertEqual(avisos.intimacoes_a_conferir(), [])
        avisos.guardar_advogados("Nossa Advogada, OAB/CE 100", "Antigo Advogado, OAB/CE 200")
        diario.consultar(buscar=respostas({
            N1: [item("a", dia(-20), destinatarioadvogados=[advogado("Antigo Advogado", "200")]), item("b", dia(-2), destinatarioadvogados=[advogado("Nossa Advogada", "100")])],
            N2: [item("c", dia(-2), destinatarioadvogados=[advogado("ANTIGO ADVOGADO", "0200")])]}))
        self.assertEqual([(i["numero"], i["codigo"]) for i in avisos.intimacoes_a_conferir()], [(N2, "advogado_anterior")])

    def test_administrativo_parado_e_conferencia(self):
        f = fch.nova_ficha("ABCDE00012345678", cliente=CLIENTE)
        fch.definir(f, "tipo_processo", "Administrativo", "humano", "")
        fch.salvar(fch.carregar() + [f])
        self.assertEqual([p["numero"] for p in avisos.administrativos_parados()], [f["numero"]])
        self.assertFalse(avisos.registrar_conferencia(N1, "judicial não entra aqui"))
        self.assertTrue(avisos.registrar_conferencia(f["numero"], "Aguardando julgamento da defesa."))
        self.assertEqual(avisos.administrativos_parados(), [])
        self.assertEqual([(e["status"], e["frase"]) for e in comum.eventos()], [("rascunho", "Aguardando julgamento da defesa.")])

    def test_tribunal_sem_cadastro_nao_recebe_a_senha_de_novo(self):
        import pje_trt
        pdpj.anotar_cadastro(20, 1, "sem_cadastro")
        self.assertIn(("TRT20", "sem_cadastro"), [(t["tribunal"], t["situacao"]) for t in avisos.tribunais()])
        numero, chamadas = numero_ficticio(5, 2025, 5, 20, 1), []
        pje_trt._TENTADOS.clear()
        pje_trt._SESSOES.clear()
        self.addCleanup(pje_trt._TENTADOS.clear)
        self.addCleanup(pje_trt._SESSOES.clear)
        with mock.patch.object(pje_trt, "credenciais_ok", return_value=True):
            self.assertIsNone(pje_trt.sessao_da_rodada(object(), numero, abrir_pagina=lambda c: chamadas.append(c), entrar=lambda *a, **k: chamadas.append(a)))
        self.assertEqual(chamadas, [])
        self.assertIn(20, [int(c[0]) if isinstance(c, tuple) else int(c) for c in pje_trt._TENTADOS])
        self.assertTrue(pdpj.cadastro_feito("TRT20"))
        self.assertFalse(pdpj.sem_cadastro(20))


class Telas(Base):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        from flask import Flask
        from painel import agenda_tela, avisos_tela, base, comparar, inicio
        cls.app = Flask(__name__)
        cls.app.config["TESTING"] = True
        for tela in (inicio, avisos_tela, agenda_tela, comparar, base):
            tela.registrar(cls.app, TOKEN, base.cabecalho, base.criar_token_ok(TOKEN))

    def setUp(self):
        super().setUp()
        self.c = self.app.test_client()
        self.c.set_cookie("projeto", self.slug)

    def pagina(self, caminho):
        r = self.c.get(caminho)
        self.assertEqual(r.status_code, 200, caminho)
        return r.get_data(as_text=True)

    def enviar(self, caminho, **dados):
        r = self.c.post(caminho, data={"token": TOKEN, **dados}, content_type="multipart/form-data")
        self.assertIn(r.status_code, (302, 303), caminho)

    def test_vazias(self):
        self.assertIn("Nenhuma publicação para conferir", self.pagina("/avisos"))
        self.assertIn("Nenhuma data futura encontrada", self.pagina("/agenda"))
        self.assertIn("Pastas novas", self.pagina("/comparar"))
        self.assertNotIn("Ver avisos", self.pagina("/inicio"))

    def test_todo_post_exige_token(self):
        for regra in self.app.url_map.iter_rules():
            if "POST" in regra.methods and regra.rule.startswith(("/avisos", "/agenda", "/comparar")):
                self.assertEqual(self.c.post(regra.rule, data={}).status_code, 403, regra.rule)

    def test_avisos_escapa_e_resolve(self):
        diario.consultar(buscar=respostas({N1: [item("&lt;script&gt;alert(1)&lt;/script&gt; Pague no prazo de 5 dias."), item(f"Audiência em {br(dia(3))}")]}))
        t = self.pagina("/avisos")
        self.assertNotIn("<script>alert(1)", t)
        self.assertIn("publicações do Diário para conferir", self.pagina("/inicio"))
        um, dois = [p["id"] for p in diario.alertas()]
        self.enviar("/avisos/publicacao", id=um, acao="conferir")
        self.enviar("/avisos/publicacao", id=dois, acao="revisar")
        self.assertEqual([p["id"] for p in diario.alertas()], [dois])
        self.assertEqual([e["status"] for e in comum.eventos()], ["rascunho"])
        self.assertIn("Já está em Revisar", self.pagina("/avisos"))

    def test_agenda(self):
        self.enviar("/agenda/novo", data=dia(4).isoformat(), hora="10:00", tipo="audiencia", descricao="Compromisso <b>x</b>", numero=N1)
        t = self.pagina("/agenda")
        self.assertIn("Compromisso &lt;b&gt;x&lt;/b&gt;", t)
        r = self.c.get("/agenda.ics")
        self.assertEqual(r.mimetype, "text/calendar")
        self.assertIn(b"BEGIN:VEVENT", r.data)
        self.enviar("/agenda/conferir", id=agenda.compromissos()[0]["id"])
        self.assertEqual(agenda.compromissos(), [])

    def test_comparar_pastas_e_externa(self):
        dados = planilha_de_pastas(self.raiz / "p.xlsx").read_bytes()
        self.enviar("/comparar/pastas", arquivo=(io.BytesIO(dados), "pastas.xlsx"))
        self.assertIn(N3, self.pagina("/comparar"))
        self.enviar("/comparar/incluir", numero=N3, acao="incluir")
        self.assertEqual(len(fch.carregar()), 3)
        self.enviar("/comparar/externa", arquivo=(io.BytesIO(dados), "pastas.xlsx"))
        self.enviar("/comparar/externa", arquivo=(io.BytesIO(b"x"), "x.exe"))
        self.pagina("/comparar")
        self.enviar("/comparar/aplicar", acao="descartar")
        self.assertIsNone(externa.aberta())


if __name__ == "__main__":
    unittest.main()
