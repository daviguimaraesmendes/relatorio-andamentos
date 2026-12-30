"""Processos administrativos (autos de infração, agências, fisco) e planilha exportada de sistema de escritório: leitura,
ficha, coleta (que os pula), as três entregas, o ciclo seguinte e a assinatura do escritório. Tudo fictício, sem rede.

    python3 -m unittest tests/test_administrativos.py -v
"""
import datetime
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolamento  # noqa: E402,F401  (antes de tudo)
import carteira  # noqa: E402
import consolidar  # noqa: E402
import ficha  # noqa: E402
import ficticio  # noqa: E402
import fila  # noqa: E402
import fluxos  # noqa: E402
import leitores  # noqa: E402
import planilha  # noqa: E402
import qualidade  # noqa: E402
from escritores import dashboard, docx_a, xlsx_b  # noqa: E402
from leitores import exportacao, grade  # noqa: E402
from painel import assistente, perfil  # noqa: E402

CLIENTE = "Cliente Exemplo 01 Ltda"
TRT = ficticio.numero_ficticio(1, j=5, tr=7)
TJ = ficticio.numero_ficticio(2)
ASSINATURA = "Escritório Exemplo Advocacia, OAB-XX 0000"
CABECALHO = ["Natureza", "Tipo", "Ação", "Resumo do Processo", "Cliente principal", "Contrário principal", "Órgão", "Número",
             "Processo", "Status", "Fase", "Comarca", "UF", "Data da distribuição", "Probabilidade", "Valor da causa",
             "Valor envolvido", "Garantias e Depósitos", "Responsável principal", "Envolvidos", "Objetos", "Pedidos",
             "Andamento", "Descrição", "Resultado"]


def linha(**campos):
    base = {"Natureza": "Trabalhista", "Tipo": "Judicial", "Ação": "RECLAMAÇÃO TRABALHISTA", "Resumo do Processo": "Pede verbas.",
            "Cliente principal": f"{CLIENTE} (Passivo)", "Contrário principal": "PESSOA FICTÍCIA 0001 (Ativo)",
            "Órgão": "1ª Vara do Trabalho de Exemplo - TRT7", "Número": TRT, "Processo": "Proc - 0000001", "Status": "Ativo",
            "Fase": "Instrução", "Comarca": "Fortaleza", "UF": "CE", "Data da distribuição": "10/02/2026",
            "Probabilidade": "Perda Possível", "Valor da causa": "R$ 20.000,00", "Valor envolvido": "R$ 5.000,00",
            "Objetos": "HORAS EXTRAS E FGTS", "Pedidos": "Horas extras", "Andamento": "08/09/2026",
            "Descrição": "A autora pediu verbas; a audiência foi marcada para 13/10/2026.", "Resultado": "Em fase de conhecimento"}
    base.update(campos)
    return [base.get(c) for c in CABECALHO]


def auto(numero, **campos):
    return linha(**{"Tipo": "Administrativo", "Ação": "AUTO DE INFRAÇÃO", "Natureza": "Regulatório", "Número": numero,
                    "Contrário principal": "AGÊNCIA EXEMPLO DE TRANSPORTES - AET (Ativo)", "Fase": "Inicial",
                    "Órgão": "Agência Exemplo de Transportes - AET", "Valor da causa": "R$ 0,00", "Valor envolvido": "R$ 0,00",
                    "Objetos": "FISCALIZAÇÃO", "Descrição": "A agência lavrou o auto e a defesa foi apresentada.", **campos})


class Base(unittest.TestCase):
    def setUp(self):
        self.pasta = Path(tempfile.mkdtemp(prefix="adm-", dir=isolamento.TMP))
        self.addCleanup(shutil.rmtree, self.pasta, ignore_errors=True)

    def xlsx(self, linhas, nome="exportada.xlsx", cabecalho=CABECALHO):
        import openpyxl
        wb = openpyxl.Workbook()
        wb.active.append(cabecalho)
        for x in linhas:
            wb.active.append(x)
        wb.save(self.pasta / nome)
        return self.pasta / nome

    def ler(self, linhas, **kw):
        return leitores.ler(self.xlsx(linhas, **kw))

    def fichas(self, linhas):
        return {f["numero"]: f for f in fluxos.fichas_do_relatorio(self.ler(linhas))[0]}


class Numero(unittest.TestCase):
    def test_aceita_a_numeracao_de_cada_orgao(self):
        for n in ("AUTO01234562026", "ABC12345/2026", "00.111.222-3", "4821", "00000.000123/2026-10", "123456-P0001-2/25", "AI 4821"):
            self.assertEqual(carteira.numero_administrativo(f" {n} "), n)
        self.assertEqual(carteira.numero_administrativo(4821), "4821")

    def test_recusa_o_que_nao_e_numero_de_processo(self):
        quebrado = TRT[:-5]                                        # judicial incompleto não vira administrativo
        for t in (None, "", "Total", "a definir", "12", "000000", TRT, quebrado, "Ver os autos de 2026 no arquivo físico", "x" * 41):
            self.assertIsNone(carteira.numero_administrativo(t), t)

    def test_sigla_do_orgao(self):
        casos = {"Agência Exemplo de Transportes - AET": "AET", "Secretaria Exemplo (SEX/CE)": "SEX", "Conselho Exemplo (COE-ES)": "COE",
                 "AET - AGÊNCIA EXEMPLO": "AET", "Prefeitura de Exemplo": "", None: ""}
        for texto, sigla in casos.items():
            self.assertEqual(ficha.sigla_do_orgao(texto), sigla, texto)


class Leitura(Base):
    def test_todos_os_processos_entram(self):
        fs = self.fichas([linha(), auto("AUTO01234562026"), auto("4821")])
        self.assertEqual(set(fs), {TRT, "AUTO01234562026", "4821"})
        f = fs["4821"]
        self.assertTrue(ficha.eh_administrativo(f))
        self.assertEqual((f["tribunal"], ficha.obter(f, "area"), ficha.obter(f, "valor_causa")), ("AET", "Administrativo", None))
        self.assertEqual(ficha.validar(f), [])

    def test_colunas_da_exportacao(self):
        f = self.fichas([linha(Envolvidos="Cliente Exemplo 02 S.A. (Passivo)\nPessoa Fictícia 0009 (Terceiro Envolvido)")])[TRT]
        esperado = {"tipo_processo": "Judicial", "cliente": CLIENTE, "polo_cliente": "passivo", "autores": "PESSOA FICTÍCIA 0001",
                    "reus": f"{CLIENTE}; Cliente Exemplo 02 S.A.", "outras_partes": "Pessoa Fictícia 0009", "classe": "Reclamação trabalhista",
                    "materia_principal": "Horas extras e FGTS", "vara": "1ª Vara do Trabalho de Exemplo", "municipio": "Fortaleza",
                    "fase": "Conhecimento", "situacao": "Ativo", "probabilidade": "Possível", "valor_estimado": "5000.00",
                    "resumo": "Pede verbas.", "ultimo_andamento": "2026-09-08", "resultado": None}
        self.assertEqual({c: ficha.obter(f, c) for c in esperado}, esperado)
        # a data da coluna vale mais que a da audiência futura citada no texto
        self.assertEqual(f["linha_de_base"]["ultimo_andamento"], "2026-09-08")
        self.assertIn("a audiência foi marcada", f["linha_de_base"]["andamentos_texto"])

    def test_resultado_depende_do_lado_do_cliente(self):
        casos = [("Passivo", "Favorável", "Improcedente"), ("Passivo", "Desfavorável", "Procedente"), ("Ativo", "Favorável", "Procedente"),
                 ("Ativo", "Desfavorável", "Improcedente"), ("Ativo", "Parcialmente favorável", "Parcialmente procedente"),
                 ("Passivo", "Sem mérito/arquivado", "Extinto sem resolução de mérito")]
        for lado, texto, esperado in casos:
            f = self.fichas([linha(**{"Cliente principal": f"{CLIENTE} ({lado})", "Resultado": texto})])[TRT]
            self.assertEqual(ficha.obter(f, "resultado"), esperado, (lado, texto))
        sem_lado = self.fichas([linha(**{"Cliente principal": CLIENTE, "Resultado": "Favorável"})])[TRT]
        self.assertIsNone(ficha.obter(sem_lado, "resultado"))

    def test_fase_traz_situacao_e_grau(self):
        def campos(**c):
            f = self.fichas([linha(**c)])[TRT]
            return tuple(ficha.obter(f, x) for x in ("fase", "situacao", "grau_tramitacao", "momento_atual")) + (f["ativo"],)
        self.assertEqual(campos(Fase="Recursal"), ("Recurso", "Ativo", "2º grau", None, True))
        self.assertEqual(campos(Fase="Recursal Superior", **{"Órgão": "1ª Vara - TRT7; Tribunal Superior do Trabalho"}),
                         ("Recurso", "Ativo", "TST", None, True))
        self.assertEqual(campos(Fase="Arquivado"), (None, "Encerrado", None, "PROCESSO ARQUIVADO", False))
        self.assertEqual(campos(Fase="Suspenso"), (None, "Suspenso", None, "SUSPENSO", True))

    def test_garantias_repartidas_e_o_resto_em_observacoes(self):
        f = self.fichas([linha(**{"Garantias e Depósitos": "DEPÓSITO RECURSAL RECURSO ORDINÁRIO: R$ 1.000,10\nDEPÓSITO RECURSAL RECURSO "
                                                           "DE REVISTA: R$ 2.000,20\nCUSTAS PROCESSUAIS: R$ 30,00\nHONORÁRIOS PERICIAIS: R$ 500,00"})])[TRT]
        self.assertEqual((ficha.obter(f, "depositos_recursais"), ficha.obter(f, "custas")), ("3000.30", "30.00"))
        self.assertIn("Honorários periciais: R$ 500,00", ficha.obter(f, "observacoes"))

    def test_linha_judicial_sem_numero_ou_com_numero_torto_continua_avisada(self):
        rel = self.ler([linha(), linha(**{"Número": None}), linha(**{"Número": "AUTO01234562026"})])
        self.assertEqual(len(rel["processos"]), 1)
        self.assertEqual({a["codigo"] for a in rel["avisos"]} & {"linha_sem_numero", "numero_invalido"}, {"linha_sem_numero", "numero_invalido"})

    def test_tabela_comum_com_coluna_de_tipo_ou_aba_administrativa(self):
        cab = ["Processo", "Natureza", "Autor", "Andamentos"]
        rel = self.ler([[TJ, "Judicial", "Fulano", "x"], ["4821", "Administrativo", "Agência", "y"]], cabecalho=cab)
        self.assertEqual([p["numero"] for p in rel["processos"]], [TJ, "4821"])
        g = grade.Grade("Administrativos", [["Processo", "Autor", "Andamentos"], ["4821", "Agência Exemplo", "y"]])
        (_, i, regs), = grade.grades_de_processos([g])
        p, = grade.extrair_processos(g, i, regs)[0]
        self.assertEqual((p["numero"], p["campos"]["tipo_processo"]["valor"]), ("4821", "Administrativo"))

    def test_outras_planilhas_nao_sao_traduzidas(self):
        g = grade.Grade("P", [["Processo", "Cliente", "Andamento"], [TJ, CLIENTE, "x"]])
        self.assertIs(exportacao.traduzir(g), g)


class Conferencias(Base):
    def test_nem_consolidar_nem_qualidade_reclamam_do_numero(self):
        fs = list(self.fichas([auto("4821"), linha()]).values())
        novas, avisos = consolidar.consolidar(fs)
        self.assertNotIn("numero_invalido", {a["codigo"] for a in avisos})
        self.assertEqual(len(novas), 2)
        self.assertNotIn("numero_invalido", {a["codigo"] for a in qualidade.verificar(novas, {})})
        judicial_torto = ficha.nova_ficha("4821")                   # sem dizer que é administrativo, continua errado
        self.assertTrue(ficha.validar(judicial_torto))
        self.assertIn("numero_invalido", {a["codigo"] for a in qualidade.verificar([judicial_torto], {})})

    def test_coleta_pula_os_administrativos(self):
        fs = self.fichas([auto("4821"), linha()])
        self.assertEqual([f["numero"] for f in assistente.selecionar_processos(list(fs.values()))], [TRT])
        q = fila.Fila(self.pasta)
        q.enfileirar(["4821", TRT])                                 # se alguém o puser na fila à mão, não conta como falha
        self.assertEqual((q.item("4821")["estado"], q.item(TRT)["estado"]), ("manual", "pendente"))


class Entregas(Base):
    def setUp(self):
        super().setUp()
        self.lista = list(self.fichas([linha(), auto("4821"), auto("AUTO01234562026")]).values())

    def estado(self, **perfil_extra):
        return {"cliente": CLIENTE, "data_base": "2026-09-24", "fichas": self.lista, "eventos": [],
                "perfil": {"assinatura": ASSINATURA, **perfil_extra}, "parametros": {}}

    def evento(self, numero):
        return {"id": "e1", "numero": numero, "data": "2026-10-20", "status": "aprovado", "categoria": "outro", "titulo": "Decisão",
                "frase": "Foi proferida decisão sobre a defesa.", "grau": None}

    def test_planilha_e_ciclo_seguinte(self):
        import openpyxl
        um, dois = self.pasta / "1.xlsx", self.pasta / "2.xlsx"
        res = xlsx_b.gravar(None, self.estado(), um)
        self.assertEqual([a for a in res["avisos"] if a["nivel"] == "erro"], [])
        ws = openpyxl.load_workbook(um)["Processos"]
        cab = [c.value for c in ws[1]]
        ocultas = {c for c, d in ws.column_dimensions.items() if d.hidden}
        for nome in ("Tipo de Processo", "Resumo do Processo"):
            self.assertNotIn(xlsx_b.col_letra(cab.index(nome) + 1), ocultas)
        tipos = {str(ws.cell(r, 1).value): ws.cell(r, cab.index("Tipo de Processo") + 1).value for r in range(2, ws.max_row + 1)}
        self.assertEqual(tipos, {TRT: "Judicial", "4821": "Administrativo", "AUTO01234562026": "Administrativo"})
        self.assertEqual(set(planilha.linhas_da_aba(um)), set(tipos))
        # com a própria planilha de molde, as linhas são reencontradas (nada duplica) e a releitura devolve os três
        res = xlsx_b.gravar(um, self.estado(), dois)
        self.assertEqual(res["processos_novos"], [])
        self.assertEqual({p["numero"] for p in leitores.ler(dois)["processos"]}, set(tipos))

    def test_painel_conta_o_numero_curto(self):
        xlsx_b.gravar(None, self.estado(), self.pasta / "1.xlsx")
        res = dashboard.gravar(self.pasta / "1.xlsx", self.pasta / "p.html", {"assinatura": ASSINATURA + " <b>"}, modo="embutido")
        self.assertEqual(res["processos_no_painel"], 3)
        html = (self.pasta / "p.html").read_text(encoding="utf-8")
        self.assertIn(f'<p class="assinatura">{ASSINATURA} &lt;b&gt;</p>', html)
        dashboard.gravar(self.pasta / "1.xlsx", self.pasta / "q.html", {}, modo="embutido")
        self.assertNotIn('class="assinatura"', (self.pasta / "q.html").read_text(encoding="utf-8"))

    def paragrafos(self, caminho):
        import docx
        return [p.text for p in docx.Document(caminho).paragraphs if p.text.strip()]

    def test_texto_ciclo_seguinte_e_assinatura(self):
        um, dois, tres = (self.pasta / f"{n}.docx" for n in "123")
        res = docx_a.gravar(None, self.estado(), um)
        self.assertEqual([a for a in res["avisos"] if a["nivel"] != "info"], [])
        self.assertEqual(self.paragrafos(um)[-1], ASSINATURA)
        rel = leitores.ler(um)
        self.assertEqual({p["numero"] for p in rel["processos"]}, {TRT, "4821", "AUTO01234562026"})
        self.assertEqual({p["numero"]: (p["campos"].get("tipo_processo") or {}).get("valor") for p in rel["processos"]}["4821"], "Administrativo")
        # ciclo seguinte: um auto a mais; nada duplica e a assinatura continua uma só, no fim
        self.lista += self.fichas([auto("9977")]).values()
        res = docx_a.gravar(um, self.estado(), dois)
        self.assertEqual(res["processos_novos"], ["9977"])
        self.assertEqual(self.paragrafos(dois).count(ASSINATURA), 1)
        self.assertEqual(self.paragrafos(dois)[-1], ASSINATURA)
        self.assertEqual(docx_a.verificar_coerencia(dois, fechos=False, ultimo=False), [])
        estado = self.estado()
        estado["perfil"] = {}
        docx_a.gravar(None, estado, tres)
        self.assertNotIn(ASSINATURA, self.paragrafos(tres))

    def textos(self, caminho):
        import openpyxl
        if caminho.suffix == ".docx":
            return {p["numero"]: p.get("fecho") for p in leitores.ler(caminho)["processos"]}
        ws = openpyxl.load_workbook(caminho)["Processos"]
        col = [c.value for c in ws[1]].index("Andamentos") + 1
        return {str(ws.cell(r, 1).value): ws.cell(r, col).value for r in range(2, ws.max_row + 1)}

    def test_nao_diz_sem_atualizacoes_do_que_ninguem_consultou(self):
        """Administrativo e processo que a coleta não leu ficam sem o fecho (e o fecho antigo não muda de data)."""
        for escritor, ext in ((xlsx_b, "xlsx"), (docx_a, "docx")):
            um, dois = self.pasta / f"c1.{ext}", self.pasta / f"c2.{ext}"
            escritor.gravar(None, self.estado(), um)
            fechos = self.textos(um)
            self.assertIn("2026", str(fechos[TRT]))
            self.assertNotIn("sem atualiza", str(fechos["4821"]))
            if ext == "docx":
                self.assertIsNone(fechos["4821"])
            depois = self.estado()
            depois["data_base"] = "2026-10-31"
            depois["fichas"] = [dict(f, sem_consulta=f["numero"] == TRT) for f in self.lista]
            res = escritor.gravar(um, depois, dois)
            self.assertEqual(self.textos(dois), fechos)
            self.assertEqual([a for a in res["avisos"] if a["nivel"] == "erro"], [])

    def test_falha_da_coleta_marca_a_ficha_da_entrega(self):
        f = self.lista[0]
        self.assertTrue(ficha.sem_consulta(fluxos._view(f, "docx_a", {f["numero"]})))
        self.assertFalse(ficha.sem_consulta(fluxos._view(f, "docx_a", set())))
        self.assertNotIn("sem_consulta", f)                         # a marca é da cópia, nunca da ficha gravada

    def test_assinatura_no_perfil(self):
        from werkzeug.datastructures import MultiDict
        novo, erros = perfil.aplicar_formulario(perfil._completar({}), MultiDict({"assinatura": f"  {ASSINATURA} "}), parcial=True)
        self.assertEqual((novo["assinatura"], erros), (ASSINATURA, []))
        self.assertEqual(perfil._completar({})["assinatura"], "")


class PainelNoNavegador(Base):
    def test_natureza_e_numero_curto(self):
        """O navegador reconhece os administrativos (filtro Natureza), inclusive o de número curto."""
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("sem Playwright")
        rj = linha(**{"Número": TJ, "Natureza": "Cível", "Valor da causa": "R$ 90.000.000,00", "Valor envolvido": ""})
        fs = list(self.fichas([linha(), auto("4821"), auto("AUTO01234562026"), rj]).values())
        ficha.definir(fs[-1], "materia_principal", "Recuperação judicial", "humano", forcar=True)
        xlsx_b.gravar(None, {"cliente": CLIENTE, "data_base": "2026-09-24", "fichas": fs, "eventos": [], "perfil": {}, "parametros": {}},
                      self.pasta / "1.xlsx")
        dashboard.gravar(self.pasta / "1.xlsx", self.pasta / "p.html", {"parametros": {"empresas_do_grupo": [CLIENTE]}}, modo="embutido")
        with sync_playwright() as p:
            try:
                nav = p.chromium.launch()
            except Exception as erro:  # noqa: BLE001
                self.skipTest(f"sem navegador: {type(erro).__name__}")
            pag = nav.new_page()
            pag.goto((self.pasta / "p.html").as_uri())
            texto = pag.inner_text("#kpis-carteira")
            nav.close()
        self.assertIn("2 judiciais · 2 administrativos", texto)
        self.assertIn("1 com o cliente no polo ativo fora", texto)      # recuperação judicial: credor, não risco
        self.assertNotIn("100 empregados", texto.lower())     # nº de funcionários vazio: a explicação ao lado não vira o número


if __name__ == "__main__":
    unittest.main()
