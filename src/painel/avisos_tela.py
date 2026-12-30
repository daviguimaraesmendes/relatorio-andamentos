"""Avisos (/avisos): Diário de Justiça, tribunais sem cadastro, advogado anterior ainda intimado e administrativos parados.

Só mostra o que já está no computador; a consulta ao Diário roda como tarefa (painel/atualizar.py, tipos `diario` e
`diario_faltantes`)."""
import html
from urllib.parse import quote

from flask import request

import avisos
import comum
import diario
import ficha
from painel.base import _ir, _msg, _tarefa_rodando, ajuda, coleta_em_andamento_em

MAXIMO = 60          # publicações por tela: o resto aparece conforme a pessoa confere
CONSULTA_ANTT = "https://www.gov.br/antt/pt-br/consulta-multas"


def _e(texto):
    return html.escape(str(texto if texto is not None else ""), quote=True)


def _processo(numero):
    return f"<a href='/processo?numero={quote(numero)}'>{_e(numero)}</a>"


def registrar(app, TOKEN, cabecalho, token_ok):
    oculto = f"<input type='hidden' name='token' value='{TOKEN}'>"

    def botao_diario(tipo, rotulo, principal, texto_ajuda, bloqueado):
        return (f"<form style='display:inline' method='post' action='/tarefa'>{oculto}<input type='hidden' name='tipo' value='{tipo}'>"
                f"<button class='{'principal' if principal else ''}' {bloqueado}>{rotulo}</button>{ajuda(texto_ajuda)}</form>")

    def bloco_diario():
        dados, lista = diario.carregar(), diario.alertas()
        try:
            faltam = len(diario.nao_lidos_no_tribunal())
        except Exception:  # noqa: BLE001 - sem fila ainda
            faltam = 0
        bloqueado = "disabled" if _tarefa_rodando() or coleta_em_andamento_em() else ""
        ultima = max(dados["consultas"].values(), default=None)
        clientes = {n: ficha.obter(f, "cliente") or "" for f in ficha.carregar(todas=True) for n in ficha.todos_os_numeros(f)}
        h = ["<div class='caixa' id='diario'><h2>Diário de Justiça"
             + ajuda("O Diário de Justiça Eletrônico Nacional é público e não pede login. O programa procura por número de processo e aponta, por "
                     "regra fixa, o que parece pedir providência. Para fora do computador vão só os números dos processos, para o site do "
                     "CNJ. Pode falhar: não substitui o acompanhamento oficial das intimações.") + "</h2>",
             f"<p class='dica'>Última consulta: {ficha.data_br(ultima) if ultima else 'nenhuma ainda'}."
             + (f" Na última vez, {dados['falha']['processos']} processo(s) ficaram sem resposta do Diário." if dados["falha"] else "") + "</p><p>",
             botao_diario("diario", "Procurar no Diário agora", True, "Consulta todos os processos judiciais ativos, um de cada vez, a cerca de 3 "
                          "segundos cada. Não faz login e não mexe no relatório: só atualiza esta lista e a Agenda.", bloqueado)]
        if faltam:
            h.append(botao_diario("diario_faltantes", f"Usar o Diário nos {faltam} que o tribunal não respondeu", False,
                                  "Para quando o site do tribunal cai: procura só os processos que a última coleta não leu e leva as publicações novas "
                                  "para Revisar. Eles continuam na lista de conferir à mão, porque o Diário não mostra tudo.", bloqueado))
        h.append("</p>")
        if not lista:
            h.append("<p class='vazio'>Nenhuma publicação para conferir." + ("" if ultima else " Clique no botão acima para a primeira consulta.") + "</p>")
        for p in lista[:MAXIMO]:
            selos = " ".join(f"<span class='selo {'erro' if a['codigo'] in ('pagamento', 'penhora') else 'atencao'}'>{_e(a['rotulo'])}"
                             f"{' · ' + _e(a['quanto']) if a['quanto'] else ''}</span>" for a in p["alertas"])
            h.append(f"<div class='ev'><div class='meta'>{ficha.data_br(p['data'])} · {_processo(p['numero'])} · {_e(clientes.get(p['numero']))} · "
                     f"{_e(p['orgao'])}</div><p>{selos}</p><blockquote>{_e(p['alertas'][0]['trecho'])}</blockquote>"
                     f"<details><summary>Ler a publicação inteira</summary><p>{_e(p['texto'])}</p></details>"
                     f"<form method='post' action='/avisos/publicacao'>{oculto}<input type='hidden' name='id' value='{_e(p['id'])}'>"
                     "<button name='acao' value='conferir' class='principal'>Já conferi</button>"
                     + ajuda("Tira a publicação desta lista e da Agenda. Ela continua guardada no computador.")
                     + ("<span class='dica'>Já está em Revisar.</span>" if p.get("evento") else
                        " <button name='acao' value='revisar'>Levar para Revisar</button>"
                        + ajuda("Cria um rascunho com esta publicação, para entrar no relatório depois da sua aprovação. Confira se o mesmo ato já não "
                                "veio do tribunal."))
                     + (f" <a class='pilula' href='{_e(p['link'])}' target='_blank' rel='noopener noreferrer'>Abrir no site</a>" if p["link"] else "")
                     + "</form></div>")
        if len(lista) > MAXIMO:
            h.append(f"<p class='dica'>Há mais {len(lista) - MAXIMO}. Elas aparecem conforme você confere as primeiras.</p>")
        return "".join(h) + "</div>"

    def bloco_tribunais():
        lista = avisos.tribunais()
        if not lista:
            return ""
        h = ["<div class='caixa' id='tribunais'><h2>Cadastro nos tribunais do trabalho"
             + ajuda("A senha do PDPJ é uma só, mas cada tribunal tem o seu cadastro de usuário. Se ele não existe, o programa não consegue ler os autos "
                     "lá. O cadastro é você quem faz, no site do tribunal.") + "</h2>",
             "<table class='t'><tr><th>Tribunal</th><th>Processos</th><th>Situação</th><th></th></tr>"]
        for t in lista:
            quando = ficha.data_br(t["em"])
            if t["situacao"] == "sem_cadastro":
                situacao = f"<span class='selo erro'>falta o cadastro</span> <span class='dica'>visto em {quando}</span>"
                acao = (f"<form method='post' action='/avisos/cadastro'>{oculto}<input type='hidden' name='tribunal' value='{_e(t['tribunal'])}'>"
                        "<button>Já me cadastrei</button>"
                        + ajuda("Use depois de entrar uma vez no PJe deste tribunal pelo navegador e preencher o cadastro. A próxima coleta tenta entrar "
                                "de novo, uma única vez. Enquanto isso, o programa não envia a sua senha para lá.") + "</form>")
            elif t["situacao"] == "ok":
                situacao, acao = f"<span class='selo ok'>entrou</span> <span class='dica'>em {quando}</span>", ""
            else:
                situacao, acao = "<span class='selo'>ainda não testado</span>", ""
            h.append(f"<tr><td>{_e(t['tribunal'])}</td><td>{t['processos']}</td><td>{situacao}</td><td>{acao}</td></tr>")
        return "".join(h) + "</table></div>"

    def bloco_advogados():
        proj = comum.projeto()
        lista = avisos.intimacoes_a_conferir()
        h = ["<div class='caixa' id='advogados'><h2>Quem está sendo intimado"
             + ajuda("Compara os advogados da intimação mais recente de cada processo no Diário (até 120 dias atrás) com as duas listas abaixo. Serve para "
                     "achar processo em que falta juntar procuração ou pedir a troca do advogado.") + "</h2>"]
        if lista:
            h.append("<table class='t'><tr><th>Processo</th><th>Cliente</th><th>Intimação</th><th>O que conferir</th></tr>")
            for i in lista:
                if i["codigo"] == "advogado_anterior":
                    texto = (f"<span class='selo erro'>advogado anterior</span> {_e(', '.join(i['nomes']))} ainda foi intimado"
                             + (", junto com o escritório." if i["escritorio_tambem"] else "; ninguém do escritório apareceu."))
                else:
                    texto = ("<span class='selo atencao'>escritório não apareceu</span> <span class='dica'>Pode ter sido intimada só a outra parte.</span>")
                h.append(f"<tr><td>{_processo(i['numero'])}</td><td>{_e(i['cliente'])}</td><td>{ficha.data_br(i['data'])}</td><td>{texto}</td></tr>")
            h.append("</table>")
        elif avisos.advogados("anteriores") or avisos.advogados("escritorio"):
            h.append("<p class='dica'>Nada a conferir nas intimações já lidas do Diário.</p>")
        else:
            h.append("<p class='dica'>Preencha as listas abaixo para receber este aviso.</p>")
        aberto = "" if proj.get("advogados_anteriores") or proj.get("advogados_escritorio") else "open"
        h.append(f"<details {aberto}><summary>Listas de advogados</summary><form method='post' action='/avisos/advogados'>{oculto}"
                 "<p><label>Advogados do escritório, um por linha"
                 + ajuda("Nome completo e OAB, por exemplo: Nome Sobrenome, OAB/CE 12345. Com a OAB a comparação é mais segura.")
                 + f"<textarea name='escritorio' rows='3'>{_e(chr(10).join(proj.get('advogados_escritorio') or []))}</textarea></label></p>"
                 "<p><label>Advogados anteriores do cliente, um por linha"
                 + ajuda("Quem cuidava dos processos antes. O programa avisa se algum deles ainda recebe as intimações.")
                 + f"<textarea name='anteriores' rows='3'>{_e(chr(10).join(proj.get('advogados_anteriores') or []))}</textarea></label></p>"
                 "<button class='principal'>Salvar listas</button>" + ajuda("Guarda as listas só neste relatório, neste computador.") + "</form></details>")
        return "".join(h) + "</div>"

    def bloco_administrativos():
        try:
            dias = max(30, min(int(request.args.get("dias", avisos.DIAS_ADMINISTRATIVO)), 3650))
        except ValueError:
            dias = avisos.DIAS_ADMINISTRATIVO
        if not any(ficha.eh_administrativo(f) for f in ficha.carregar()):
            return ""
        lista = avisos.administrativos_parados(dias)
        h = ["<div class='caixa' id='administrativos'><h2>Processos administrativos parados"
             + ajuda("O programa não consulta os órgãos administrativos (ANTT, Secretaria da Fazenda e outros). Este lembrete mostra os que estão há muito "
                     "tempo sem notícia, para uma pessoa olhar.") + "</h2>",
             "<form method='get' action='/avisos'><label>Sem notícia há pelo menos "
             f"<input type='number' name='dias' value='{dias}' min='30' max='3650' style='width:6em'> dias</label> <button>Mostrar</button>"
             + ajuda("Muda só o que aparece agora nesta tela.") + "</form>",
             f"<p class='dica'>{len(lista)} processo(s). Nos da ANTT, a consulta é pelo número do auto: "
             f"<a href='{CONSULTA_ANTT}' target='_blank' rel='noopener noreferrer'>consulta de multas da ANTT</a>.</p>"]
        if lista:
            h.append("<table class='t'><tr><th>Número</th><th>Órgão</th><th>Assunto</th><th>Última notícia</th><th>Conferência</th></tr>")
            for p in lista:
                quando = f"{ficha.data_br(p['ultima'])}<br><span class='dica'>há {p['dias']} dias</span>" if p["ultima"] else "sem data"
                h.append(f"<tr><td>{_processo(p['numero'])}<br><span class='dica'>{_e(p['cliente'])}</span></td><td>{_e(p['orgao'])}</td>"
                         f"<td>{_e(p['objeto'][:160])}</td><td>{quando}</td><td><form method='post' action='/avisos/administrativo'>{oculto}"
                         f"<input type='hidden' name='numero' value='{_e(p['numero'])}'>"
                         f"<input type='text' name='nota' maxlength='600' placeholder='O que você viu (opcional)' aria-label='O que você viu no processo {_e(p['numero'])}'>"
                         "<button>Conferi hoje</button></form></td></tr>")
            h.append("</table><p class='dica'>\"Conferi hoje\" recomeça a contagem. Se você escrever o que viu, o texto vai para Revisar como rascunho, com a "
                     "data de hoje.</p>")
        return "".join(h) + "</div>"

    @app.get("/avisos")
    def avisos_ver():
        return "".join([cabecalho("avisos", "Avisos"), "<h1>Avisos</h1>", _msg(),
                        "<p class='dica'>O que vale conferir, mesmo sem coleta nova. As indicações vêm de regras fixas, sem IA, e podem errar: confira nos autos "
                        "antes de agir.</p>", bloco_diario(), bloco_tribunais(), bloco_advogados(), bloco_administrativos()])

    @app.post("/avisos/publicacao")
    def avisos_publicacao():
        token_ok()
        chave = request.form.get("id", "")
        if request.form.get("acao") == "revisar":
            if not diario.para_revisao([chave]):
                return _ir("/avisos", "Esta publicação já está em Revisar.")
            import fluxos
            fluxos.processar_eventos(resumos_ia=False)       # na tela, sem esperar a IA; o resumo pode ser pedido depois, em Revisar
            return _ir("/avisos", "Rascunho criado em Revisar. Se quiser o resumo por IA, use \"Resumir os que ficaram sem IA\" lá.")
        return _ir("/avisos", "Publicação conferida." if diario.conferir(chave) else "Publicação não encontrada.")

    @app.post("/avisos/cadastro")
    def avisos_cadastro():
        token_ok()
        import pdpj
        tribunal = request.form.get("tribunal", "")
        feito = pdpj.cadastro_feito(tribunal)
        return _ir("/avisos", f"{tribunal}: a próxima coleta volta a tentar, uma única vez." if feito else "Nada a mudar neste tribunal.")

    @app.post("/avisos/advogados")
    def avisos_advogados():
        token_ok()
        avisos.guardar_advogados(request.form.get("escritorio", ""), request.form.get("anteriores", ""))
        return _ir("/avisos", "Listas de advogados salvas.")

    @app.post("/avisos/administrativo")
    def avisos_administrativo():
        token_ok()
        numero, nota = request.form.get("numero", ""), request.form.get("nota", "")
        if not avisos.registrar_conferencia(numero, nota):
            return _ir("/avisos", "Processo administrativo não encontrado.")
        return _ir("/avisos", f"{numero}: conferência de hoje registrada." + (" O texto está em Revisar." if nota.strip() else ""))
