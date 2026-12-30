"""Painel local do Relatório de Andamentos: uma aba por relatório (projeto
autônomo, com clientes, processos, andamentos e planilha próprios) e, dentro
de cada uma: Atualizar, Revisar, Planilha, Clientes e processos, Configuração.

Roda só em 127.0.0.1, sem modo debug, um pedido por vez (o relatório ativo é
estado global; ver UmPedidoPorVez). Cada formulário leva um token gerado na inicialização, para
que outra página aberta no navegador não consiga agir por conta própria.

Este arquivo só monta o painel: cria o app, gera o token e chama o registrar() de
cada tela (pacote painel/, mais cadastro.py) e sobe o servidor."""
import secrets
import socket
import sys
import threading

from flask import Flask

import cadastro
import comum
from comum import config
from painel import (acesso_tela, agenda_tela, assistente, atualizar, avisos_tela, base, comparar, configuracao, configurar, documentos, entregas, ia,
                    inicio, migracao, pedidos, perfil, planilha_mes, processo, projetos, relatorio_html, revisao_eventos,
                    revisao_lote, revisao_resumir)

app = Flask(__name__)
TOKEN = secrets.token_urlsafe(24)
token_ok = base.criar_token_ok(TOKEN)
cabecalho = base.cabecalho

# `inicio` vem ANTES de `base`: sem relatório criado, /inicio e /busca precisam responder antes do desvio para /novo

@app.errorhandler(403)
def pagina_vencida(_erro):
    return base.pagina_de_erro("Esta página ficou desatualizada", "O painel foi reiniciado depois que ela foi aberta, por isso o botão não "
                               "valeu e nada foi alterado. Volte, recarregue a página (tecla F5) e tente de novo."), 403


@app.errorhandler(500)
def erro_inesperado(erro):
    original = getattr(erro, "original_exception", None)
    motivo = str(original) if isinstance(original, comum.ArquivoEmUso) else ""
    return base.pagina_de_erro("Algo deu errado", motivo or "O programa encontrou um erro que não esperava. O que já estava salvo continua "
                               "salvo. Volte e tente de novo; se repetir, copie o texto da janela preta do painel (no Mac, a do Terminal) e "
                               "envie a quem dá suporte ao programa."), 500


for tela in (inicio, base, projetos, revisao_eventos, atualizar, planilha_mes, relatorio_html, configuracao,
             documentos, acesso_tela, configurar, cadastro, revisao_lote, processo, pedidos, ia, assistente, migracao,
             entregas, perfil, revisao_resumir, avisos_tela, agenda_tela, comparar):
    tela.registrar(app, TOKEN, cabecalho, token_ok)


class UmPedidoPorVez:
    """Cada conexão tem a sua thread, mas só um pedido é atendido por vez. Com uma thread só, uma conexão que o navegador
    abre de reserva e não usa (o Chrome e o Edge fazem isso) travava o painel inteiro: a tela não carregava mais."""

    def __init__(self, wsgi):
        self.wsgi, self.trava = wsgi, threading.Lock()

    def __call__(self, ambiente, iniciar):
        with self.trava:
            return self.wsgi(ambiente, iniciar)


def porta_ocupada(porta):
    try:
        socket.create_connection(("127.0.0.1", porta), timeout=1).close()
        return True
    except OSError:
        return False


if __name__ == "__main__":
    porta = config().get("porta_revisao", 5072)
    if porta_ocupada(porta):
        print(f"Já há um painel (ou outro programa) usando a porta {porta}. Feche a janela dele e abra de novo.", flush=True)
        sys.exit(1)
    if base.WINDOWS:
        # sem isto o Windows deixa DOIS painéis na mesma porta, e cada clique cai num deles (formulários recusados)
        from werkzeug import serving
        serving.BaseWSGIServer.allow_reuse_address = False
    app.wsgi_app = UmPedidoPorVez(app.wsgi_app)
    print(f"Painel em http://127.0.0.1:{porta}  (feche esta janela para encerrar)")
    if "--abrir" in sys.argv:
        import webbrowser
        threading.Timer(1.5, lambda: webbrowser.open(f"http://127.0.0.1:{porta}/")).start()
    app.run(host="127.0.0.1", port=porta, debug=False, threaded=True)
