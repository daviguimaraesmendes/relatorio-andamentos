"""Aviso do visualizador no lugar da peça: não vale como documento e a peça volta para a fila. Só dados fictícios."""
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

    def test_texto_ja_em_revisao_nao_muda(self):
        ev = self.evento("revisao", AVISO, "rascunho")
        coletor.reabrir_documentos_com_erro(NUM, [ev], set())
        self.assertEqual((ev["status"], ev["conteudo"]), ("rascunho", "texto da pessoa"))


if __name__ == "__main__":
    unittest.main()
