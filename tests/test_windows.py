"""Correções do beta11: uso no Windows e revisão feita durante um trabalho demorado.
O que é próprio do Windows é testado de verdade quando a suíte roda nele (job "testes" do GitHub); nos outros sistemas,
as partes que decidem são testadas com dados falsos."""
import isolamento  # noqa: F401  (primeiro: aponta tudo para a pasta temporária)

import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

import acesso
import atencao
import comum
import coletor
import extrair
import fila
import fluxos
import ia
import ia_local
import janelas_win
import resumir
from ficticio import numero_ficticio

SRC = Path(__file__).resolve().parent.parent / "src"
WINDOWS = sys.platform.startswith("win")


def evento(id_, status="rascunho", **extra):
    return dict(id=id_, tipo_evento="documento", numero="0", cliente="Cliente Exemplo", titulo=f"doc {id_}", tipo="Despacho",
                descricao="", detectado_em="2026-12-25", status=status, frase="rascunho da ferramenta", conteudo="",
                alertas=[], **extra)


def a_pessoa_aprova(id_="A"):
    """O que a tela Revisar faz: lê, muda e grava na hora."""
    lista = comum.eventos()
    for ev in lista:
        if ev["id"] == id_:
            ev.update(status="aprovado", frase="corrigida pela pessoa")
    comum.salvar_eventos(lista)


class RevisaoDuranteTrabalho(unittest.TestCase):
    """O que a pessoa aprovou ou corrigiu enquanto a ferramenta trabalhava nunca pode voltar a rascunho."""

    def setUp(self):
        comum.salvar_eventos([evento("A"), evento("B", "sem_arquivo")])
        self.addCleanup(comum.salvar_eventos, [])

    def conferir(self):
        a = next(e for e in comum.eventos() if e["id"] == "A")
        self.assertEqual((a["status"], a["frase"]), ("aprovado", "corrigida pela pessoa"))

    def test_resumo_em_lote(self):
        def demorado(ev, *a, **k):
            a_pessoa_aprova()
            ev.update(status="rascunho", conteudo="resumido")
        with mock.patch.object(resumir, "processar_documento", demorado):
            resumir.rodar()
        self.conferir()
        self.assertEqual(next(e for e in comum.eventos() if e["id"] == "B")["conteudo"], "resumido")

    def test_assistente(self):
        def demorado(ev, *a, **k):
            a_pessoa_aprova()
            ev.update(status="rascunho", conteudo="resumido", motor="regra")
        with mock.patch.object(fluxos, "_resumir_documento", demorado), mock.patch.object(fluxos, "_perfil", lambda s: {}), \
                mock.patch.object(fluxos, "_em", lambda s=None: mock.MagicMock()):
            fluxos.processar_eventos("x", resumos_ia=True, profundidade="padrao")
        self.conferir()

    def test_coleta_pela_fila(self):
        def coleta(context, proc, estado, lista, *a, **k):
            a_pessoa_aprova()
            lista.append(evento("C"))
            return 0
        c = fila.ColetorReal()
        c._contexto = object()
        with mock.patch.object(coletor, "coletar_processo", coleta):
            c.coletar({"numero": numero_ficticio(1)})
        self.conferir()
        self.assertEqual([e["id"] for e in comum.eventos()], ["A", "B", "C"])

    def test_evento_incluido_por_outro_no_meio_do_trabalho_e_mantido(self):
        trabalho = comum.EventosEmUso()
        comum.salvar_eventos(comum.eventos() + [evento("Z")])
        trabalho.lista.append(evento("C"))
        trabalho.gravar()
        self.assertEqual(sorted(e["id"] for e in comum.eventos()), ["A", "B", "C", "Z"])

    def test_gravar_varias_vezes(self):
        trabalho = comum.EventosEmUso()
        trabalho.lista[1]["conteudo"] = "1"
        trabalho.gravar()
        a_pessoa_aprova()
        trabalho.lista[1]["conteudo"] = "2"
        trabalho.gravar()
        trabalho.lista[1]["conteudo"] = "3"
        trabalho.gravar()
        self.conferir()
        self.assertEqual(comum.eventos()[1]["conteudo"], "3")


class ArquivoEmUso(unittest.TestCase):
    def setUp(self):
        self.pasta = Path(tempfile.mkdtemp())
        self.origem, self.destino = self.pasta / "x.tmp", self.pasta / "Planilha.xlsx"
        self.origem.write_text("novo")
        self.destino.write_text("velho")

    def test_espera_soltarem_e_troca(self):
        original, vezes = os.replace, []

        def preso(a, b):
            vezes.append(1)
            if len(vezes) < 3:
                raise PermissionError(13, "em uso")
            original(a, b)
        with mock.patch.object(comum.os, "replace", preso), mock.patch.object(comum.time, "sleep"):
            comum.trocar_arquivo(self.origem, self.destino)
        self.assertEqual(self.destino.read_text(), "novo")

    def test_preso_de_vez_da_mensagem_compreensivel_e_nao_deixa_sobra(self):
        with mock.patch.object(comum.os, "replace", side_effect=PermissionError(13, "em uso")), mock.patch.object(comum.time, "sleep"):
            with self.assertRaises(comum.ArquivoEmUso) as erro:
                comum.trocar_arquivo(self.origem, self.destino)
        self.assertIn("Planilha.xlsx", str(erro.exception))
        self.assertIn("Feche-o", str(erro.exception))
        self.assertEqual((self.origem.exists(), self.destino.read_text()), (False, "velho"))

    @unittest.skipUnless(WINDOWS, "a trava de arquivo aberto só existe no Windows")
    def test_no_windows_com_o_arquivo_aberto_de_verdade(self):
        aberto = open(self.destino)
        threading.Timer(0.5, aberto.close).start()
        comum.trocar_arquivo(self.origem, self.destino)
        self.assertEqual(self.destino.read_text(), "novo")


class ListaDeProcessos(unittest.TestCase):
    def test_csv_salvo_pelo_excel_brasileiro_e_planilha_solta_depois_de_lida(self):
        import carteira
        from openpyxl import Workbook
        pasta, numero = Path(tempfile.mkdtemp()), numero_ficticio(1)
        lista = pasta / "lista.csv"
        lista.write_bytes(f"Número;Cliente;Responsável\n{numero};Cliente Exemplo;Conceição\n".encode("cp1252"))
        registros, _ = carteira.ler_lista(str(lista))
        self.assertEqual((registros[0]["numero"], registros[0]["responsavel"]), (numero, "Conceição"))
        wb = Workbook()
        wb.active.append(["Número"])
        wb.active.append([numero])
        wb.save(pasta / "lista.xlsx")
        self.assertEqual(len(carteira.ler_lista(str(pasta / "lista.xlsx"))[0]), 1)
        (pasta / "lista.xlsx").unlink()          # no Windows falharia se o programa ainda segurasse a planilha


class ProgramaVivo(unittest.TestCase):
    def test_este_programa_esta_vivo_e_o_que_terminou_nao(self):
        self.assertTrue(comum.pid_vivo(os.getpid()))
        p = subprocess.Popen([sys.executable, "-c", "pass"])
        p.wait()
        self.assertFalse(comum.pid_vivo(p.pid))
        self.assertFalse(comum.pid_vivo(None))

    def test_faixa_vermelha_e_fila_usam_a_mesma_conferencia(self):
        self.assertIs(atencao._pid_vivo, comum.pid_vivo)
        self.assertIs(fila._pid_vivo, comum.pid_vivo)


class PainelNoAr(unittest.TestCase):
    """O servidor de verdade, numa porta livre, com a pasta de dados temporária."""

    def setUp(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.porta = s.getsockname()[1]
        self.env = dict(os.environ, PYTHONIOENCODING="utf-8")
        self.comando = [sys.executable, "-c",
                        f"import sys, runpy; sys.path.insert(0, {str(SRC)!r}); import comum; c = comum.config; "
                        f"comum.config = lambda: dict(c(), porta_revisao={self.porta}); "
                        f"runpy.run_path({str(SRC / 'revisao.py')!r}, run_name='__main__')"]
        self.p = subprocess.Popen(self.comando, cwd=SRC, env=self.env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(self.p.wait)
        self.addCleanup(self.p.kill)
        for _ in range(100):
            try:
                return self.versao()
            except OSError:
                time.sleep(0.2)
        self.fail("o painel não abriu")

    def versao(self):
        with urllib.request.urlopen(f"http://127.0.0.1:{self.porta}/versao.json", timeout=5) as r:
            return json.loads(r.read())

    def test_conexao_de_reserva_do_navegador_nao_trava_o_painel(self):
        with socket.create_connection(("127.0.0.1", self.porta)):      # aberta e sem enviar nada, como o Chrome faz
            time.sleep(0.3)
            self.assertIn("carregada", self.versao())

    def test_segundo_painel_na_mesma_porta_recusa_com_explicacao(self):
        r = subprocess.run(self.comando, cwd=SRC, env=self.env, capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(r.returncode, 1)
        self.assertIn("Já há um painel", r.stdout)


class UmPedidoPorVez(unittest.TestCase):
    def test_pedidos_simultaneos_nao_se_misturam(self):
        import revisao
        dentro, maximo = [], []

        def app(ambiente, iniciar):
            dentro.append(1)
            maximo.append(len(dentro))
            time.sleep(0.02)
            dentro.pop()
            return []
        um = revisao.UmPedidoPorVez(app)
        fios = [threading.Thread(target=um, args=({}, None)) for _ in range(5)]
        [f.start() for f in fios]
        [f.join() for f in fios]
        self.assertEqual(maximo, [1] * 5)

    def test_erro_inesperado_vira_pagina_em_portugues(self):
        import revisao
        with revisao.app.test_request_context("/"):
            pagina, codigo = revisao.erro_inesperado(mock.Mock(original_exception=comum.ArquivoEmUso("O arquivo \"R.xlsx\" está em uso")))
            self.assertEqual(codigo, 500)
            self.assertIn("R.xlsx", pagina)
            pagina, _ = revisao.erro_inesperado(mock.Mock(original_exception=ValueError("detalhe interno")))
        self.assertNotIn("detalhe interno", pagina)


class JanelasDoWindows(unittest.TestCase):
    def j(self, titulo, classe="SunAwtDialog", exe=r"C:\Program Files\PJeOffice Pro\jre\bin\javaw.exe", hwnd=1):
        return dict(titulo=titulo, classe=classe, exe=exe, hwnd=hwnd)

    def test_dialogo_com_o_titulo_de_sempre_ou_parecido(self):
        self.assertEqual(janelas_win.escolher_dialogo([self.j("Outra"), self.j("Informe a senha", hwnd=7)])["hwnd"], 7)
        self.assertEqual(janelas_win.escolher_dialogo([self.j("Senha do certificado", hwnd=8)])["hwnd"], 8)

    def test_duas_janelas_iguais_vale_a_da_frente(self):
        self.assertEqual(janelas_win.escolher_dialogo([self.j("Informe a senha", hwnd=3), self.j("Informe a senha", hwnd=4)])["hwnd"], 3)

    def test_janela_de_outro_programa_com_a_palavra_senha_nao_serve(self):
        chrome = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
        self.assertIsNone(janelas_win.escolher_dialogo([
            self.j("Informe a senha - Google Chrome", "Chrome_WidgetWin_1", chrome),
            self.j("troca de senha.txt - Bloco de Notas", "Notepad", r"C:\Windows\notepad.exe")]))

    def test_so_o_navegador_da_automacao(self):
        auto = self.j("jus.br", "Chrome_WidgetWin_1", r"C:\Users\fulano\AppData\Local\ms-playwright\chromium-1\chrome-win\chrome.exe", 5)
        pessoal = self.j("E-mail", "Chrome_WidgetWin_1", r"C:\Program Files\Google\Chrome\Application\chrome.exe", 6)
        self.assertEqual([x["hwnd"] for x in janelas_win.escolher_navegadores([pessoal, auto])], [5])

    def test_nao_digita_a_senha_se_o_dialogo_nao_estiver_na_frente(self):
        teclado = mock.Mock()
        with mock.patch.dict(sys.modules, {"pywinauto": mock.Mock(), "pywinauto.keyboard": teclado}), \
                mock.patch.object(janelas_win, "janelas", return_value=[self.j("Informe a senha")]), \
                mock.patch.object(janelas_win, "trazer_para_frente", return_value=False) as frente:
            self.assertFalse(janelas_win.digitar_senha("x"))
            teclado.send_keys.assert_not_called()
            frente.return_value = True
            self.assertTrue(janelas_win.digitar_senha("a+b"))
            teclado.send_keys.assert_called_once_with("a{+}b{ENTER}", with_spaces=True, pause=0.02)

    def test_pje_office_rodando_pelo_java_fica_em_duvida(self):
        for lista, esperado in (("PJeOffice.exe 12", True), ("javaw.exe 12", None), ("explorer.exe 9", False)):
            with mock.patch.object(acesso, "MAC", False), mock.patch.object(acesso, "WINDOWS", True), \
                    mock.patch.object(acesso.subprocess, "run", return_value=mock.Mock(stdout=lista)):
                self.assertIs(acesso.pje_office_aberto(), esperado, lista)

    @unittest.skipUnless(WINDOWS, "consulta as janelas do Windows")
    def test_no_windows_lista_as_janelas(self):
        self.assertIsInstance(janelas_win.janelas(), list)


class CertificadoSoQuandoPrecisa(unittest.TestCase):
    def carteira(self, *justicas):
        return {numero_ficticio(i, 2024, int(j[0]), int(j[2:])): {} for i, j in enumerate(justicas, 1)}

    def coletor_pronto(self, carteira, pdpj):
        from painel import assistente
        with mock.patch.object(comum, "carteira", return_value=carteira), \
                mock.patch.object(acesso, "situacao", return_value={"pin": False, "totp": False}), \
                mock.patch.object(acesso, "situacao_pdpj", return_value={"cpf": pdpj, "senha": pdpj}):
            return assistente._so_trabalhista_com_pdpj()

    def test_so_trabalhista_com_pdpj_dispensa(self):
        self.assertTrue(self.coletor_pronto(self.carteira("5.07", "5.02"), True))
        self.assertFalse(self.coletor_pronto(self.carteira("5.07"), False))
        self.assertFalse(self.coletor_pronto(self.carteira("5.07", "8.06"), True))
        self.assertFalse(self.coletor_pronto({}, True))


class ProgramasExternos(unittest.TestCase):
    def test_texto_do_pdf_com_acento_e_sem_saida(self):
        with mock.patch.object(extrair.shutil, "which", return_value="pdftotext"), \
                mock.patch.object(extrair.subprocess, "run", return_value=mock.Mock(stdout=None)) as run:
            try:
                extrair.texto_pdf(Path("x.pdf"))
            except AttributeError as e:
                self.fail(f"saída vazia derrubou a extração: {e}")
            except Exception:
                pass                              # sem PDF de verdade, o plano B pode reclamar: não é o que se testa
        for chamada in run.call_args_list:
            self.assertEqual(chamada.kwargs.get("encoding"), "utf-8")

    def test_atalho_do_npm_nao_recebe_quebra_de_linha(self):
        gemini = ia.ProvedorGeminiCLI("teste", {}, perfil={})
        cmd = gemini._comando(r"C:\npm\gemini.cmd", "linha 1\nlinha 2", {"type": "object"})
        self.assertFalse([a for a in cmd if "\n" in a])
        self.assertIn("linha 1\nlinha 2", " ".join(gemini._comando("/usr/bin/gemini", "linha 1\nlinha 2", None)))
        self.assertIn("linha 2", gemini._instrucao("linha 1\nlinha 2", None))

    def test_ollama_desligado_responde_logo(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            porta = s.getsockname()[1]
        with mock.patch.object(ia_local, "_url", return_value=f"http://127.0.0.1:{porta}"):
            inicio = time.time()
            self.assertFalse(ia_local.servidor_no_ar())
            self.assertIn("não está rodando", resumir.ollama_pronto("qualquer"))
        self.assertLess(time.time() - inicio, 1)

    def test_navegador_que_faltou_e_baixado_uma_vez(self):
        import janela
        p = mock.Mock()
        p.chromium.launch.side_effect = [Exception("Executable doesn't exist at C:\\x"), RuntimeError("parou aqui")]
        with mock.patch.object(janela.subprocess, "run", return_value=mock.Mock(returncode=0)) as run:
            with self.assertRaisesRegex(RuntimeError, "parou aqui"):
                janela.abrir_navegador(p)
        self.assertEqual(sum("playwright" in c.args[0] for c in run.call_args_list), 1)


if __name__ == "__main__":
    unittest.main()
