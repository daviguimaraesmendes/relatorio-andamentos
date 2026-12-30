"""Agenda (/agenda): audiências, perícias, sessões e prazos a conferir; baixa o arquivo .ics para o calendário."""
import datetime
import html
from urllib.parse import quote

from flask import Response, request

import agenda
import ficha
from painel.base import _ir, _msg, ajuda

_DIAS = ("segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo")


def _e(texto):
    return html.escape(str(texto if texto is not None else ""), quote=True)


def registrar(app, TOKEN, cabecalho, token_ok):
    oculto = f"<input type='hidden' name='token' value='{TOKEN}'>"

    @app.get("/agenda")
    def agenda_ver():
        lista = agenda.compromissos()
        h = [cabecalho("agenda", "Agenda"), "<h1>Agenda</h1>", _msg(),
             "<div class='caixa'><b>De onde vêm estas datas</b>"
             + ajuda("O programa lê o que já está no computador (documentos coletados, Diário de Justiça e o relatório anterior) e separa as datas futuras "
                     "escritas perto de \"audiência\", \"perícia\" ou \"sessão de julgamento\". Nada é buscado na internet nesta tela.")
             + "<p>São datas lidas dos textos por regra fixa. <b>Confira nos autos</b>: pode ter havido mudança depois. O programa não calcula prazo: "
             "\"Conferir prazo\" é só um lembrete, no primeiro dia de semana depois da publicação, para uma pessoa contar.</p></div>"]
        if lista:
            h.append("<form class='caixa' method='get' action='/agenda.ics'><b>Levar para o calendário</b>"
                     + ajuda("Baixa um arquivo .ics, que o Google Agenda, o Outlook e o Calendário do Mac sabem abrir. Se você o importar num calendário da "
                             "internet, o que estiver no arquivo sai do computador. Importar de novo atualiza os compromissos em vez de repetir.")
                     + "<p><label><input type='checkbox' name='cliente' value='1'> incluir o nome do cliente e o trecho do documento</label>"
                     + ajuda("Desmarcado, o arquivo leva só o tipo do compromisso e o número do processo.")
                     + "</p><button class='principal'>Baixar arquivo do calendário</button></form>")
            h.append("<table class='t'><tr><th>Quando</th><th>O quê</th><th>Processo</th><th>Trecho</th><th></th></tr>")
            for c in lista:
                d = ficha.data(c["data"])
                quando = f"<b>{ficha.data_br(c['data'])}</b><br><span class='dica'>{_DIAS[d.weekday()]}{', ' + c['hora'] if c['hora'] else ''}</span>"
                duvida = "<br><span class='selo atencao'>confirmar a data</span>" if c["duvida"] else ""
                processo = f"<a href='/processo?numero={quote(c['numero'])}'>{_e(c['numero'])}</a>" if c["numero"] else ""
                h.append(f"<tr><td>{quando}</td><td>{_e(c['rotulo'])}{duvida}</td><td>{processo}<br><span class='dica'>{_e(c['cliente'])}</span></td>"
                         f"<td>{_e(c['descricao'])}<br><span class='dica'>{_e(c['fonte'])}</span></td><td><form method='post' action='/agenda/conferir'>{oculto}"
                         f"<input type='hidden' name='id' value='{_e(c['id'])}'><button>Tirar da lista</button></form></td></tr>")
            h.append("</table><p class='dica'>\"Tirar da lista\" serve para o que você já conferiu ou já cumpriu. Não apaga nada do processo.</p>")
        else:
            h.append("<p class='vazio'>Nenhuma data futura encontrada. Ela se enche sozinha quando você coleta os processos ou procura no Diário, em "
                     "<a href='/avisos'>Avisos</a>.</p>")
        hoje = datetime.date.today().isoformat()
        opcoes = "".join(f"<option value='{k}'>{_e('Prazo' if k == 'prazo' else r)}</option>" for k, r in agenda.ROTULOS.items())
        h.append(f"<form class='caixa' method='post' action='/agenda/novo'>{oculto}<b>Acrescentar à mão</b>"
                 + ajuda("Para o que o programa não achou. Fica guardado só neste relatório, neste computador.")
                 + f"<p><label>Data <input type='date' name='data' min='{hoje}' required></label> <label>Hora <input type='time' name='hora'></label> "
                 f"<label>Tipo <select name='tipo'>{opcoes}</select></label> "
                 "<label>Processo (opcional) <input type='text' name='numero' maxlength='40'></label></p>"
                 "<p><label>Descrição <input type='text' name='descricao' maxlength='300' size='60' required></label></p><button>Acrescentar</button></form>")
        return "".join(h)

    @app.get("/agenda.ics")
    def agenda_ics():
        corpo = agenda.ics(agenda.compromissos(), com_cliente=request.args.get("cliente") == "1")
        return Response(corpo, content_type="text/calendar; charset=utf-8",
                        headers={"Content-Disposition": f"attachment; filename=agenda-{datetime.date.today().isoformat()}.ics"})

    @app.post("/agenda/novo")
    def agenda_novo():
        token_ok()
        f = request.form
        novo = agenda.acrescentar(f.get("data"), f.get("descricao"), hora=f.get("hora"), numero=f.get("numero", ""), tipo=f.get("tipo", "outro"))
        return _ir("/agenda", "Compromisso acrescentado." if novo else "Informe uma data válida e a descrição.")

    @app.post("/agenda/conferir")
    def agenda_conferir():
        token_ok()
        agenda.ocultar(request.form.get("id", ""))
        return _ir("/agenda", "Tirado da agenda.")
