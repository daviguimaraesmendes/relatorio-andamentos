"""Comparar planilha (/comparar): pastas novas (planilha de abertura de pastas) e atualização a partir de outra planilha.

O arquivo vem do computador (enviado, ou lido de uma pasta sincronizada). Do Google, quem baixa é o navegador da pessoa, com a conta
dela: o programa não guarda acesso ao Drive."""
import html
import tempfile
from pathlib import Path

from flask import request

import pastas
import planilha_externa as externa
from painel.base import _ir, _msg, ajuda


def _e(texto):
    return html.escape(str(texto if texto is not None else ""), quote=True)


def registrar(app, TOKEN, cabecalho, token_ok):
    oculto = f"<input type='hidden' name='token' value='{TOKEN}'>"

    def bloco_pastas():
        dados, novos = pastas.guardado(), pastas.pendentes()
        r, link = dados.get("resultado") or {}, pastas.link_para_baixar()
        h = ["<div class='caixa' id='pastas'><h2>1. Pastas novas"
             + ajuda("Compara a planilha de abertura de pastas do escritório com a carteira deste relatório e mostra os processos dos seus clientes que ainda "
                     "não estão nela. Só lê a planilha.") + "</h2>"]
        if pastas.mudou():
            h.append("<div class='alerta'>A planilha foi salva de novo depois da última comparação. Clique em \"Comparar de novo\".</div>")
        if dados.get("caminho"):
            h.append(f"<form method='post' action='/comparar/pastas'>{oculto}<input type='hidden' name='reler' value='1'>"
                     f"<p>Planilha lembrada: <b>{_e(dados.get('arquivo'))}</b> <button class='principal'>Comparar de novo</button></p></form>")
        if link:
            h.append(f"<p>Planilha do Google: <a class='pilula' href='{_e(link)}' target='_blank' rel='noopener noreferrer'>Baixar do Google</a>"
                     + ajuda("O seu navegador baixa a planilha em Excel com a sua conta do Google. Depois escolha o arquivo baixado no campo abaixo. O programa "
                             "não acessa a sua conta, e a planilha não precisa ser aberta para outras pessoas.") + "</p>")
        h.append(f"<form method='post' action='/comparar/pastas' enctype='multipart/form-data'>{oculto}"
                 "<p><label>Escolher a planilha (.xlsx ou .csv) <input type='file' name='arquivo' accept='.xlsx,.csv'></label></p>"
                 "<details><summary>Outras formas</summary><p><label>Endereço da planilha no Google"
                 + ajuda("Cole o endereço da planilha. O programa guarda só o identificador e passa a mostrar o botão \"Baixar do Google\".")
                 + "<input type='text' name='link' size='60'></label></p><p><label>Caminho do arquivo neste computador"
                 + ajuda("Para planilha Excel numa pasta sincronizada (Google Drive para computador, OneDrive). O programa lembra o arquivo e avisa quando ele mudar. "
                         "Atalho do Google Planilhas (.gsheet) não serve: use o botão de baixar.")
                 + "<input type='text' name='caminho' size='60'></label></p></details>"
                 "<button class='principal'>Comparar com a carteira</button></form>")
        if r:
            h.append(f"<p>Na última comparação: <b>{len(novos)}</b> processo(s) novo(s), {r['ja_na_carteira']} já na carteira, "
                     f"{len(r['sem_numero'])} pasta(s) sem número e {r['outros_clientes']} linha(s) de outros clientes.</p>")
        if novos:
            h.append(f"<form method='post' action='/comparar/incluir'>{oculto}<table class='t'><tr><th></th><th>Processo</th><th>Cliente</th>"
                     "<th>Parte contrária</th><th>Área</th><th>Pasta</th></tr>")
            for p in novos:
                grafia = f"<br><span class='dica'>na planilha: {_e(p['na_planilha'])}</span>" if p["na_planilha"] != p["cliente"] else ""
                h.append(f"<tr><td><input type='checkbox' name='numero' value='{_e(p['numero'])}' aria-label='Escolher {_e(p['numero'])}'></td>"
                         f"<td>{_e(p['numero'])}<br><span class='dica'>{_e(p['tribunal'])}</span></td><td>{_e(p['cliente'])}{grafia}</td>"
                         f"<td>{_e(p['contraria'])}</td><td>{_e(p['area'])}</td><td>{_e(p['pasta'])}<br><span class='dica'>aba {_e(p['aba'])}</span></td></tr>")
            h.append("</table><button name='acao' value='incluir' class='principal'>Incluir os marcados</button>"
                     + ajuda("Põe os processos marcados na carteira, como novos (precisam de relatório inicial). Nada é buscado nos tribunais agora. Confira o cliente: o "
                             "nome da planilha costuma vir abreviado.")
                     + " <button name='acao' value='ignorar'>Não mostrar os marcados de novo</button>"
                     + ajuda("Para processo que não faz parte deste relatório. Ele deixa de aparecer nas próximas comparações.") + "</form>")
        for chave, titulo in (("invalidos", "Números com erro de digitação na planilha"), ("sem_numero", "Pastas abertas sem número de processo")):
            if r.get(chave):
                h.append(f"<details><summary>{titulo} ({len(r[chave])})</summary><ul>" + "".join(
                    f"<li>{_e(p['na_planilha'])} x {_e(p['contraria'] or '?')} · {_e(p['numero'] or 'em branco')} · pasta {_e(p['pasta'] or '?')} "
                    f"<span class='dica'>(aba {_e(p['aba'])}, linha {p['linha']})</span></li>" for p in r[chave][-200:]) + "</ul></details>")
        return "".join(h) + "</div>"

    def tabela_da_proposta(item):
        numero = item["numero"]
        h = [f"<div class='ev'><h3>{_e(numero)} <span class='dica'>{_e(item['cliente'])}</span></h3>"]
        if item["campos"]:
            h.append("<table class='t'><tr><th></th><th>Campo</th><th>No relatório</th><th>No arquivo</th></tr>")
            for c in item["campos"]:
                vazio = c["atual"] in (None, "")
                pessoa = " <span class='selo atencao'>escrito por uma pessoa</span>" if c["origem_atual"] == "humano" else ""
                h.append(f"<tr><td><input type='checkbox' name='m' value='{_e(externa.chave_do_campo(numero, c['campo']))}' {'checked' if vazio else ''} "
                         f"aria-label='Usar o valor do arquivo em {_e(c['rotulo'])}'></td><td>{_e(c['rotulo'])}</td>"
                         f"<td>{'<span class=dica>vazio</span>' if vazio else _e(externa.mostrar(c['campo'], c['atual'])) + pessoa}</td>"
                         f"<td>{_e(externa.mostrar(c['campo'], c['novo']))}</td></tr>")
            h.append("</table>")
        for a in item["andamentos"]:
            h.append(f"<p><label><input type='checkbox' name='m' value='{_e(externa.chave_do_andamento(numero, a))}' checked> "
                     f"<b>{a['data'][8:10]}/{a['data'][5:7]}/{a['data'][:4]}</b> {_e(a['texto'])}</label></p>")
        return "".join(h) + "</div>"

    def bloco_externa():
        h = ["<div class='caixa' id='externa'><h2>2. Atualizar a partir de outra planilha"
             + ajuda("Aproveita uma planilha ou um Word que outra pessoa atualizou (do cliente, de um colega, baixado do Drive). O programa mostra a diferença e você "
                     "escolhe o que entra. O arquivo não é alterado e o que você escreveu só muda se você marcar.") + "</h2>"]
        p = externa.aberta()
        if not p:
            h.append(f"<form method='post' action='/comparar/externa' enctype='multipart/form-data'>{oculto}"
                     "<p><label>Arquivo (.xlsx, .csv ou .docx) <input type='file' name='arquivo' accept='.xlsx,.csv,.docx' required></label></p>"
                     "<p class='dica'>Está no Google? Abra lá e use Arquivo &gt; Fazer download.</p>"
                     "<button class='principal'>Ver as diferenças</button>" + ajuda("Só compara. Nada muda no relatório nesta etapa.") + "</form></div>")
            return "".join(h)
        h.append(f"<p>Arquivo: <b>{_e(p['arquivo'])}</b>. {len(p['processos'])} processo(s) com diferença, {p['sem_diferenca']} sem diferença, "
                 f"{len(p['fora_da_carteira'])} fora da carteira.</p>")
        if p["fora_da_carteira"]:
            h.append(f"<details><summary>Fora da carteira ({len(p['fora_da_carteira'])})</summary><p>{_e(', '.join(p['fora_da_carteira']))}</p>"
                     "<p class='dica'>Para incluir, use <a href='/cadastro'>Clientes e processos</a>.</p></details>")
        if p["antigos"]:
            h.append(f"<p class='dica'>{p['antigos']} andamento(s) do arquivo são anteriores à data-base do relatório e diferentes do histórico escrito; foram deixados "
                     "de fora para não mexer no histórico.</p>")
        if p["texto_nao_comparado"]:
            h.append(f"<p class='alerta'>Em {len(p['texto_nao_comparado'])} processo(s) o texto dos andamentos não começa por data, e por isso não foi comparado. "
                     f"Confira à mão: {_e(', '.join(p['texto_nao_comparado'][:20]))}.</p>")
        if p["colunas_sem_destino"]:
            h.append(f"<p class='dica'>Colunas do arquivo que o programa não reconheceu e não comparou: {_e(', '.join(p['colunas_sem_destino'][:30]))}.</p>")
        h.append(f"<form method='post' action='/comparar/aplicar'>{oculto}<p class='dica'>Vem marcado o que está vazio no relatório e os andamentos novos. Onde os valores são "
                 "diferentes, vem desmarcado: marque só se o do arquivo for o certo.</p>")
        h += [tabela_da_proposta(i) for i in p["processos"]]
        if p["processos"]:
            h.append("<button name='acao' value='aplicar' class='principal'>Aplicar o que está marcado</button>"
                     + ajuda("Grava só os itens marcados. Os andamentos vão para Revisar como rascunho. Antes de gravar, o programa guarda uma cópia da carteira neste "
                             "computador, na pasta de dados do relatório."))
        h.append(" <button name='acao' value='descartar'>Fechar sem aplicar</button>" + ajuda("Descarta a comparação. Nada muda no relatório.") + "</form></div>")
        return "".join(h)

    @app.get("/comparar")
    def comparar_ver():
        return "".join([cabecalho("comparar", "Comparar planilha"), "<h1>Comparar planilha</h1>", _msg(), bloco_pastas(), bloco_externa()])

    def com_arquivo(extensoes, funcao):
        """Salva o envio numa pasta temporária, chama funcao(caminho, nome) e apaga. None se não veio arquivo."""
        enviado = request.files.get("arquivo")
        if not enviado or not enviado.filename:
            return None
        nome = Path(enviado.filename.replace("\\", "/")).name
        if Path(nome).suffix.lower() not in extensoes:
            return {"erro": f"Envie um arquivo {', '.join(extensoes)}."}
        with tempfile.TemporaryDirectory() as tmp:
            destino = Path(tmp) / ("enviado" + Path(nome).suffix.lower())
            enviado.save(destino)
            return funcao(destino, nome)

    @app.post("/comparar/pastas")
    def comparar_pastas():
        token_ok()
        f = request.form
        guardou = False
        if f.get("link", "").strip():
            guardou = pastas.guardar_link(f["link"])
            if not guardou:
                return _ir("/comparar", "Este endereço não parece ser de uma planilha do Google.")
        if f.get("reler"):
            r = pastas.verificar(pastas.guardado().get("caminho") or "", lembrar=True)
        elif f.get("caminho", "").strip():
            r = pastas.verificar(Path(f["caminho"].strip().strip("\"'")).expanduser(), lembrar=True)
        else:
            r = com_arquivo((".xlsx", ".csv"), lambda c, nome: pastas.verificar(c, nome=nome))
        if r is None:
            return _ir("/comparar", "Endereço guardado. Agora use \"Baixar do Google\" e escolha o arquivo baixado." if guardou else "Escolha a planilha primeiro.")
        return _ir("/comparar", r.get("erro") or f"Comparação feita: {len(pastas.pendentes())} processo(s) novo(s).")

    @app.post("/comparar/incluir")
    def comparar_incluir():
        token_ok()
        numeros = request.form.getlist("numero")
        if not numeros:
            return _ir("/comparar", "Marque pelo menos um processo.")
        if request.form.get("acao") == "ignorar":
            pastas.ignorar(numeros)
            return _ir("/comparar", f"{len(numeros)} processo(s) não aparecem mais aqui.")
        return _ir("/comparar", f"{pastas.incluir(numeros)} processo(s) incluído(s) na carteira. Complete o polo do cliente em Clientes e processos.")

    @app.post("/comparar/externa")
    def comparar_externa():
        token_ok()
        r = com_arquivo((".xlsx", ".csv", ".docx"), externa.propor)
        if r is None:
            return _ir("/comparar", "Escolha o arquivo primeiro.")
        return _ir("/comparar", r.get("erro") or "Comparação pronta. Confira abaixo e escolha o que entra.")

    @app.post("/comparar/aplicar")
    def comparar_aplicar():
        token_ok()
        if request.form.get("acao") == "descartar":
            externa.descartar()
            return _ir("/comparar", "Comparação fechada. Nada mudou no relatório.")
        r = externa.aplicar(request.form.getlist("m"))
        if r is None:
            return _ir("/comparar", "Não há comparação aberta.")
        return _ir("/comparar", f"{r['campos']} campo(s) gravado(s) e {r['andamentos']} andamento(s) levado(s) para Revisar."
                   + (f" {r['mudaram']} campo(s) tinham mudado no relatório depois da comparação e ficaram como estavam." if r["mudaram"] else ""))
