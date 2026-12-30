"""Aviso do visualizador no lugar da peça: não vale como documento e a peça volta para a fila. Só dados fictícios."""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from isolamento import TMP  # noqa: E402  (antes de tudo)

import coletor  # noqa: E402
import ficticio  # noqa: E402

NUM, OUTRO = ficticio.numero_ficticio(0), ficticio.numero_ficticio(1)
AVISO = "<div><p>O documento n&atilde;o p&ocirc;de ser carregado neste momento.</p> Tente novamente mais tarde.</div>"


class PaginaDeErro(unittest.TestCase):
    def test_reconhece_o_aviso(self):
        self.assertTrue(coletor.pagina_de_erro(AVISO))
        self.assertTrue(coletor.pagina_de_erro("Não foi possível carregar o documento."))

    def test_peca_de_verdade_nao_e_aviso(self):
        self.assertFalse(coletor.pagina_de_erro(""))
        self.assertFalse(coletor.pagina_de_erro("<p>Intime-se a parte autora para manifestação em 15 dias.</p>"))
        self.assertFalse(coletor.pagina_de_erro("O arquivo não pôde ser carregado. " + "Alega a parte autora que pagou. " * 40))


LISTA = '<div id="selecao_documento" class="col-xl-4">' + "<a class='documento-nome'>Petição</a>" * 300 + "</div>"
TELA_A = LISTA + ('<div id="documento_selecionado"><div class="msg-documento-sem-visualizacao pt-5"><p>O arquivo Petição não pôde '
                  'ser carregado neste momento. Tente novamente mais tarde.</p></div></div>')
TELA_B = LISTA + ('<div id="documento_selecionado"><div class="msg-sem-documento pl-5"><p>O arquivo Petição não pôde ser carregado '
                  'neste momento. Tente novamente mais tarde.</p></div></div>')
DESPACHO = "<p>" + "Intime-se a parte autora para se manifestar em quinze dias. " * 3 + "</p>"


class TelaInteiraGuardada(unittest.TestCase):
    """O jus.br usa a mesma classe na tela toda: o aviso vinha junto com a lista de documentos, em texto longo."""

    def test_tela_com_a_lista_nao_e_peca(self):
        self.assertTrue(coletor.pagina_de_erro(TELA_A))
        self.assertTrue(coletor.pagina_de_erro(TELA_B))

    def test_palavra_solta_no_texto_nao_conta(self):
        self.assertFalse(coletor.pagina_de_erro("<p>O campo selecao_documento do sistema foi citado na petição.</p>"))

    def test_so_o_quadro_do_documento_e_aproveitado(self):
        self.assertIsNone(coletor._peca_na_tela(TelaFalsa(TELA_A, TELA_A.split("</div>", 1)[1])))
        self.assertEqual(coletor._peca_na_tela(TelaFalsa(LISTA + DESPACHO, DESPACHO)), DESPACHO)

    def test_peca_sem_a_tela_em_volta(self):
        self.assertEqual(coletor._peca_na_tela(TelaFalsa(DESPACHO)), DESPACHO)
        self.assertIsNone(coletor._peca_na_tela(TelaFalsa(None)))
        self.assertIsNone(coletor._peca_na_tela(TelaFalsa("<p>curto</p>")))


class TelaFalsa:
    def __init__(self, conteudo, quadro=None):
        self.partes = {coletor.SEL_CONTEUDO_HTML: conteudo, coletor.SEL_DOCUMENTO_ABERTO: quadro}

    def locator(self, seletor):
        return ElementoFalso(self.partes[seletor])


class ElementoFalso:
    def __init__(self, conteudo):
        self.conteudo, self.first = conteudo, self

    def count(self):
        return int(self.conteudo is not None)

    def inner_html(self):
        return self.conteudo

    def inner_text(self):
        return re.sub(r"<[^>]+>", " ", self.conteudo)


class ReabrirDocumentos(unittest.TestCase):
    def evento(self, titulo, conteudo, status, numero=NUM):
        arq = Path(TMP) / f"{titulo}.html"
        arq.write_text(conteudo, encoding="utf-8")
        return {"numero": numero, "tipo_evento": "documento", "titulo": titulo, "arquivo": str(arq), "status": status,
                "texto_arquivo": "x.txt", "conteudo": "texto da pessoa"}

    def test_so_o_que_guardou_o_aviso_volta(self):
        ruim, bom = self.evento("ruim", AVISO, "extraido"), self.evento("bom", "<p>Cite-se.</p>", "extraido")
        alheio = self.evento("alheio", AVISO, "extraido", OUTRO)
        conhecidos = {"ruim", "bom", "alheio"}
        self.assertEqual(coletor.reabrir_documentos_com_erro(NUM, [ruim, bom, alheio], conhecidos), 1)
        self.assertEqual(conhecidos, {"bom", "alheio"})
        self.assertEqual((ruim["arquivo"], ruim["status"]), (None, "coletado"))
        self.assertNotIn("texto_arquivo", ruim)
        self.assertTrue(bom["arquivo"] and alheio["arquivo"])

    def test_tela_inteira_guardada_tambem_volta(self):
        ev = self.evento("tela", TELA_A, "extraido")
        self.assertEqual(coletor.reabrir_documentos_com_erro(NUM, [ev], {"tela"}), 1)

    def test_texto_ja_em_revisao_nao_muda(self):
        ev = self.evento("revisao", AVISO, "rascunho")
        coletor.reabrir_documentos_com_erro(NUM, [ev], set())
        self.assertEqual((ev["status"], ev["conteudo"]), ("rascunho", "texto da pessoa"))


if __name__ == "__main__":
    unittest.main()
