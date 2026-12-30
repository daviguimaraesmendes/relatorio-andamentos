# Relatório de Andamentos — versão 2.0.0-beta15

Esta é a versão de teste da **Fase 2**. Ela acrescenta, ao que você já usa, a montagem e a atualização de relatórios completos (texto, planilha e dashboard). O acesso ao jus.br e aos TRTs é o mesmo que já funciona; a aba **Atualizar** da versão anterior continua no painel, como plano B.

## 00000000000000. Novo no beta15 (aviso do jus.br que ainda passava por documento)

**Abra o painel de novo depois de atualizar.**

1. **Aviso de erro junto com a lista de documentos.** A correção da beta13 não reconhecia o aviso "não pôde ser carregado" quando o jus.br o mostrava ao lado da lista de documentos do processo, e o programa guardava a tela inteira como se fosse a peça. Agora fica só a imagem da tela, e ele tenta de novo nas próximas coletas. Os que já estavam guardados assim também são baixados de novo. **Confira** os resumos em revisão feitos a partir desses documentos: o programa não mexe neles.

## 0000000000000. Novo no beta14 (Avisos, Agenda e Comparar planilha)

**Abra o painel de novo depois de atualizar.** Há três telas novas no menu.

1. **Diário de Justiça como reserva.** Quando o site do tribunal não responde, a coleta procura esses processos no Diário de Justiça e leva as publicações novas para **Revisar**. Eles continuam na lista de conferir à mão, porque o Diário mostra só o que foi publicado. Não usa senha.
2. **Alertas do Diário.** Em **Avisos**, o botão **Procurar no Diário agora** separa as publicações que parecem ordem de pagamento, penhora, audiência, perícia, sessão de julgamento ou prazo. Cada uma fica na lista até você clicar em **Já conferi**. É uma ajuda por regra fixa: não substitui o acompanhamento oficial das intimações.
3. **Agenda.** Reúne as audiências, perícias e sessões com data futura escritas nos documentos, e baixa um arquivo para o Google Agenda, o Outlook ou o calendário do Mac. O programa **não calcula prazo**: "Conferir prazo" é só um lembrete. O arquivo sai sem o nome do cliente, a menos que você marque a opção.
4. **Pastas novas.** Em **Comparar planilha**, o programa compara a planilha de abertura de pastas com a carteira e mostra os processos dos seus clientes que ainda não estão nela. Você marca quais incluir. Se a planilha está no Google, guarde o endereço uma vez e use **Baixar do Google**.
5. **Atualizar a partir de outra planilha.** Na mesma tela, envie uma planilha ou um Word atualizado por outra pessoa. O programa mostra as diferenças lado a lado e só grava o que você marcar. Os andamentos vão para **Revisar**, e uma cópia da carteira é guardada antes. PDFs de peças não entram por aqui.
6. **Tribunal sem o seu cadastro.** Quando um TRT pede cadastro, o programa anota e deixa de tentar entrar lá até você clicar em **Já me cadastrei**, em **Avisos**.
7. **Advogado anterior ainda intimado.** Preencha as duas listas de advogados em **Avisos** e o programa mostra em quais processos o anterior ainda recebe as intimações.
8. **Administrativos parados.** **Avisos** lista os que estão há 180 dias ou mais sem notícia (o prazo pode ser mudado). **Conferi hoje** recomeça a contagem; se você escrever o que viu, o texto vai para **Revisar**.

## 000000000000. Novo no beta13 (documento que o jus.br não abriu)

**Abra o painel de novo depois de atualizar.**

1. **Aviso de erro não passa mais por documento.** Quando o jus.br responde que a peça "não pôde ser carregada", o programa guardava essa mensagem como se fosse o documento e não tentava de novo. Agora fica só a imagem da tela, e ele tenta outra vez nas próximas coletas. Os que já estavam guardados assim também são baixados de novo. **Confira** os resumos em revisão feitos antes da beta13 a partir desses documentos: o programa não mexe neles.

## 00000000000. Novo no beta12 (processos administrativos, planilha de outros sistemas e assinatura)

**Abra o painel de novo depois de atualizar.**

1. **Processos administrativos entram no relatório.** Autos de infração, processos de agências, notificações do fisco e outros com numeração própria do órgão antes eram recusados na importação. Agora entram no Word, na planilha (coluna **Tipo de Processo**) e no painel (filtro **Natureza**). O programa **não os procura em tribunal nenhum**: quem acompanha e atualiza é você. Para serem aceitos, a planilha precisa dizer que são administrativos, numa coluna de tipo ou no nome da aba.
2. **Planilha exportada de sistema de escritório.** O programa reconhece as que trazem "Cliente principal", "Contrário principal" e "Envolvidos". Dela saem o lado do cliente, autores e réus, fase, situação, grau, histórico, valores, depósitos e custas. Antes, a data do último andamento era lida como se fosse o histórico, e várias colunas se perdiam. "Favorável" e "Desfavorável" viram Procedente ou Improcedente conforme o lado do cliente: **confira**.
3. **Assinatura do escritório.** Em **Perfil**, preencha **Assinatura do relatório** (nome e OAB). Ela fecha o relatório em Word e aparece no rodapé do painel.
4. **"Sem atualizações" só do que foi consultado.** O relatório deixa de escrever "Em (data), sem atualizações" nos processos administrativos e nos que a coleta não conseguiu ler. Neles, a frase antiga fica com a data antiga.
5. **Painel sem número inventado.** Quando o número de funcionários não foi informado, o cartão "Ativos por 100 empregados" não aparece mais (saía calculado sobre 100). Recuperação judicial em que o cliente é credor também deixa de somar na exposição, e o programa não sugere mais, nesses casos, o valor da causa (que é a dívida inteira) como valor estimado do cliente.
6. **Login do jus.br que falha para a coleta.** Antes, o processo seguinte tentava o login de novo. Agora a coleta pausa e espera uma pessoa. Quem quiser uma única tentativa automática pode pôr `"tentativas_login_jusbr": 1` em `coleta`, no `config.json`; e, para parar também na primeira falha do PDPJ, `"parar_na_falha_do_pdpj": true`.
   - Quando o tribunal ainda **não tem o seu cadastro** no PJe, o aviso agora diz isso, em vez de "não concluiu a tempo". O programa não preenche esse cadastro: ele é seu.
7. **Resumo do processo** é um campo novo da ficha e uma coluna da planilha, que aparece quando há o que mostrar.

## 0000000000. Novo no beta11 (uso no Windows e revisão que não se perde)

**Abra o painel de novo depois de atualizar.** No Windows, feche antes todas as janelas pretas do programa.

1. **O que você aprova não volta mais a rascunho.** Se você aprovasse ou corrigisse um andamento enquanto a ferramenta coletava ou resumia, a gravação dela desfazia a sua revisão. Agora vale sempre o que a pessoa fez. (Windows e Mac.)
2. **O painel não trava mais sozinho.** Uma conexão que o Chrome e o Edge deixam aberta de reserva podia parar a página inteira.
3. **Windows: um painel só.** Clicar duas vezes no atalho podia abrir dois painéis ao mesmo tempo, e os botões passavam a dar erro. Agora o segundo avisa e não abre. A janela também não some mais antes de você ler a mensagem.
4. **Windows: PDFs com acento.** Em alguns computadores a leitura dos documentos parava no primeiro PDF com acento.
5. **Windows: arquivo aberto no Excel ou no Word.** A ferramenta espera alguns segundos e, se o arquivo continuar preso, diz qual fechar.
6. **Windows: login com certificado.** A janela da senha do PJe Office é achada mesmo com título um pouco diferente ou repetida; a senha só é digitada se essa janela estiver na frente; o "Permitir" do navegador é clicado sozinho; e as orientações não falam mais em Mac.
7. **Windows: aviso de "Precisa de você".** A faixa vermelha não aparecia nas coletas do Assistente. Agora aparece, com som, e o navegador vem para a frente.
8. **Só processos trabalhistas? Não precisa do certificado.** Com a conta do PDPJ cadastrada, a coleta não pede mais o acesso do jus.br.
9. **Navegador de automação que faltou na instalação** é baixado na primeira coleta.
10. **Também no Windows:** "Mostrar no Explorador" abre a pasta certa em usuários com espaço no nome, a tela **IA** abre mais rápido com a IA local desligada e o Gemini CLI recebe a instrução completa.
11. **Erros em português:** página vencida ou erro inesperado mostram o que fazer, em vez de uma tela em inglês.
12. **Lista de processos em .csv** salva pelo Excel com acentos agora é aceita, e a planilha importada não fica mais presa pelo programa no Windows.
13. **Guia de instalação no Windows** refeito no `README.md`, com o que fazer nos problemas mais comuns.

## 000000000. Novo no beta10 (valor economizado nas planilhas de contingências)

**Abra o painel de novo depois de atualizar.**

1. **O valor economizado não some mais na migração de contingências.** A coluna **Valor Economizado** sempre calculava "valor da causa − valor estimado"; como a planilha de contingências não traz esses dois campos, a coluna ficava vazia e o indicador mostrava 0. Agora, nos processos encerrados em que falta um desses valores, ela usa **passivo atualizado − pagamento realizado** (sem pagamento lançado, conta como zero). Quando há valor da causa e valor estimado, nada muda.
2. **Valores calculados que saíam em branco:** em computador com LibreOffice, uma fórmula logo depois de uma célula vazia era gravada sem o resultado, e o painel com gráficos deixava de ver o número. Corrigido.
3. **Planilhas já geradas continuam com a conta antiga**, porque o programa nunca troca fórmula de um arquivo existente. Para corrigir uma planilha de contingências já convertida, use **Migrar de modelo** de novo, a partir do arquivo original.

## 00000000. Novo no beta9 (Gemini como IA na nuvem, esforço de raciocínio e melhorias gerais)

**Abra o painel de novo depois de atualizar.**

1. **Gemini como IA na nuvem (API do Google e Gemini CLI):** além do Claude, agora é possível ligar o **Gemini** na tela **IA** para fazer os resumos e tarefas de IA do projeto:
   - **Gemini (API do Google):** usa a sua chave do Google AI Studio (`gemini-2.5-pro` por padrão, ou `gemini-2.5-flash`), guardada no cofre do sistema e enviada apenas por cabeçalho seguro (`x-goog-api-key`), sem depender de pacote externo;
   - **Gemini pelo Gemini CLI deste computador (conta Google, sem chave de API):** usa o Gemini CLI instalado no computador com o login da sua conta Google, rodando isolado numa pasta temporária vazia. **Assim como o Claude Code, NÃO é IA local** (o texto autorizado vai ao Google).
   - Ambos passam pelas mesmas travas do projeto: consentimento explícito por relatório e por cliente, pseudonimização ligada por padrão, bloqueio de segredos do cofre, registro local de envios (`data/ia/envios.jsonl` sem o texto) e queda automática para o motor local se algo falhar.
2. **Nível de esforço de raciocínio na tela IA:** em "Opções avançadas" do cadastro do provedor, agora é possível escolher o esforço (`Padrão do modelo`, `Baixo`, `Médio` ou `Alto`) para Claude (API e Claude Code) e Gemini (API).
3. **Resumo em lote também respeita o provedor externo autorizado:** a etapa de resumo da coleta padrão (`resumir.py`) agora também usa o provedor externo (Claude ou Gemini) quando o relatório e o cliente têm consentimento registrado no perfil.
4. **Revisão geral de código e pacote Windows:** o script de montagem do instalador do Windows (`instalador/montar.ps1`) agora inclui `VERSAO` e `BETA-LEIAME.md`, e o fechamento de descritores de log e testes de navegador foram aprimorados.

## 0000000. Novo no beta8 (planilha de contingências, "o que falta" e dois modos de trabalho)

**Abra o painel de novo depois de atualizar.**

1. **Planilha "desformatada" de contingências entra no modelo melhorado:** o leitor reconhece passivo potencial e atualizado, ativo potencial, percentual de provisão, provisão, depósito judicial, CNPJ processado, pagamento realizado e a justificativa do grau de probabilidade, e leva tudo para colunas novas da planilha (modelo B) e para o dashboard (passivo por probabilidade, provisão x passivo, depósitos, encerrados com pagamento).
2. **Quadro "O que falta para a transição":** depois de ler o arquivo, o programa mostra campo a campo o que veio, o que ele busca nos tribunais, o que deduz pelas regras/IA (marcado "a confirmar") e o que só você sabe. O mesmo quadro vai para a aba **Faltas da migração** da planilha, também nas atualizações seguintes.
3. **Dois modos:** **Montagem completa** (coleta tudo, resume com IA, monta planilha, texto e painéis) e **Atualização leve** (só o que mudou). Há também o atalho **Atualizar planilha e painéis agora (sem coletar)**, que não usa tribunal, login nem IA.
4. **Situação (Ativo/Encerrado)** é deduzida do processo estar ativo ou na aba de arquivados, e o **momento atual** é deduzido pelas regras a partir do histórico quando o arquivo não o traz (origem "derivado": confira na revisão).
5. **Campo "Grau de tramitação"** (1º grau, 2º grau, TST): é o sinal para ler o 2º grau/TST. A coleta só vai lá quando há sinal de recurso (visto no 1º grau ou indicado nesse campo); a ferramenta atualiza o campo a cada coleta e nunca sobrescreve o que você escreveu.
6. **Sem IA, resumir depois:** documentos que ficaram só com a frase automática ganham o botão **"Resumir os que ficaram sem IA"** em Revisar (com estimativa antes de confirmar e respeito ao consentimento).
7. **Aprovar todas as atualizações de uma vez** na Triagem (mostra quantas têm alerta e exige marcar "li os alertas"; o que é bloqueado por regra continua de fora).
8. **Claude no projeto:** `docs/claude-no-projeto.md` traz a recomendação de modelo e esforço por tarefa (Haiku médio para mapear/normalizar/extrair; Sonnet médio para resumir documentos), e `CLAUDE.md` as regras para quem desenvolve com o Claude Code.

## 000000. Novo no beta7 (2º grau e TST pelo PJe, "Configurar tudo", login só quando precisa)

**Abra o painel de novo depois de atualizar.**

1. **Processos trabalhistas lidos nos três níveis, sem captcha:** com as credenciais do PDPJ cadastradas, a coleta lê o processo no **1º grau**, no **2º grau** e no **TST** pelo PJe do advogado (mesma conta, mesmo caminho; o endereço de entrada muda). Cada andamento e documento sai marcado com o nível ("1º grau", "2º grau", "TST"). O 2º grau e o TST só são consultados quando o processo tem sinal de recurso (andamentos de recurso e remessa, ou o aviso do PJe). Se um nível não puder ser lido, a coleta avisa para conferir à mão.
2. **Botão "Configurar tudo":** uma tela guiada (menu lateral e tela Início) para cadastrar, num só lugar, seus dados, a conta do PDPJ (CPF, senha e autenticador), o certificado do jus.br, a IA e os testes. O autenticador do PDPJ é independente do do jus.br.
3. **Estadual e Federal pelo jus.br com certificado, Trabalhista pelo PJe próprio:** o login com certificado só acontece quando algum processo precisa dele.
4. **Mais segurança no login do PDPJ:** a trava contra repetição de tentativa é gravada **antes** de qualquer credencial ser enviada; nunca há segunda tentativa na mesma rodada, mesmo se o navegador for reaberto; o código do autenticador não é reutilizado na mesma janela de 30 segundos; mensagens e diagnósticos nunca guardam o que foi digitado.
5. **Os testes automáticos não tocam mais no cofre real do computador.**
6. **Capa dos processos trabalhistas vem do PJe:** vara, classe, autor, réu, data de ajuizamento e município entram na ficha e na planilha sem digitação.
7. **Texto do Assistente:** o aviso sobre o PJe Office agora vale só para processos fora da Justiça do Trabalho.

## 00000. Novo no beta6 (visual novo, login próprio no PJe do TRT e Claude pelo Claude Code)

**Abra o painel de novo depois de atualizar** (o `Abrir painel` já reinicia sozinho um painel de versão antiga, se não houver coleta em andamento).

1. **Visual novo do painel:** menu lateral de ícones, barra superior com busca, tela **Início** (radar de pendências, próximas ações), cartões e botões na identidade do escritório, modo escuro e celular. Um botão **(i)** ao lado de cada botão, campo e seção explica o que ele faz e o que sai do computador.
2. **Login próprio no PJe do TRT (PDPJ), sem captcha:** a Consulta Processual pública passou a pedir captcha. Agora, se você cadastrar o CPF, a senha e o autenticador do PDPJ na tela **Acesso e escritório** (ficam só no cofre do seu computador), a coleta entra no PJe do advogado e lê os autos dos processos da carteira por lá. **O login é feito uma única vez por rodada e nunca é repetido:** se falhar depois de enviar as credenciais, o programa trava e só tenta de novo depois que você liberar na tela Acesso (para não bloquear a sua conta). Sem credenciais ou se algo falhar, a coleta segue pela consulta pública como antes. O autenticador do PDPJ é independente do do jus.br.
3. **Instância do processo automática:** o PJe informa se o processo também está em outra instância; nesse caso a coleta avisa que o 2º grau deve ser conferido.
4. **Claude pelo Claude Code (sem chave de API):** novo tipo de provedor de IA externa, que usa o login da sua assinatura. Não é IA local: o texto vai à Anthropic. Mesmo consentimento por cliente, pseudonimização e registro de envios.
5. **IA local sob demanda e instalador do Windows**, vindos da outra linha de trabalho.

**Ainda não feito (era do beta6):** ler o 2º grau e o TST e o botão "Configurar tudo" (feitos no beta7).

## 0000. Novo no beta5 (a partir dos logs reais da sua rodada de 08/10/2026)

Desta vez li os logs e os arquivos de `diagnosticos/` da sua rodada. **Ela rodou o programa da versão inicial (1.0.0), não o beta3 nem o beta4**: por isso nenhuma melhoria anterior apareceu. A pasta instalada agora está no beta5. **Feche o painel e abra de novo.** O que os logs mostraram, e o que foi corrigido:

1. **TRT 7 e TRT 22: "Os autos não chegaram" em todo processo com 2º grau ou TST.** A consulta do TRT devolve uma tela "N processos encontrados: 1º Grau / 2º Grau / TST" e o programa esperava os autos sem clicar em nenhum botão. Agora ele clica no 1º grau, lê o 2º quando a lista o oferece (sem depender de adivinhar recurso pelos andamentos) e marca "no TST" quando o TST está na lista.
2. **Login automático.** A ferramenta antiga (jusbr-autologin) clicava em **Permitir** no aviso nativo do Chrome "Acessar outros apps e serviços neste dispositivo"; o programa novo não, e sem esse clique o PJe Office nunca é chamado (o diálogo da senha não aparece). Agora ele clica, só no navegador da automação (nunca no seu Chrome). O diálogo da senha também é achado por parte do título, e, se não aparecer, o `login_jusbr_t*.json` lista os títulos das janelas do PJe Office.
3. **Documentos que "não foram baixados".** Três causas: (a) a aba **Atualizar** antiga, sem data, só registrava o que existia e baixava zero; agora ela baixa os 5 mais recentes de cada processo (campo ajustável; 0 = só registrar); (b) na primeira leitura, o que passava da cota por processo era marcado como "já conhecido" e nunca vinha; agora volta na rodada seguinte; (c) documento cujo arquivo não veio ficava só com print para sempre; agora é tentado de novo (até 3 rodadas) e o mesmo registro é atualizado.
4. **Aviso de captcha.** Além da notificação, há um bipe do sistema que não depende da permissão de notificações do Mac, e a janela que vem para a frente é a do navegador da automação (antes podia ser o seu Chrome).
5. **Erros passageiros do jus.br** ("Internal Server Error", "Erro inesperado ao manusear pedido de autenticação"): o programa espera e tenta de novo até 3 vezes em vez de desistir do processo. **Processo que já está no STJ/STF** (Recurso Especial) vai direto para "conferir manualmente", com a explicação, sem repetir.
6. **Abrir painel (Mac e Windows).** O `Abrir painel` só reaproveitava um painel já aberto, mesmo de versão antiga (foi o que aconteceu: havia um servidor de 3 de outubro rodando). Agora ele detecta o painel desatualizado e o reinicia sozinho; se houver coleta em andamento, não reinicia e avisa. No Windows o login por certificado continua como antes (o clique em "Permitir" do navegador é só do Mac); **o Windows segue não testado**.
7. **Windows: instalador de verdade.** Entrou na linha principal o trabalho do branch `cool-keller` (3 de outubro), que não tinha sido incorporado: instalador `.exe` com Python embutido (Inno Setup, gerado pelo GitHub Actions), ícone e o botão **IA local → Instalar** (Ollama + modelo sob demanda). O módulo de instalação da IA local passou a se chamar `ia_local.py` (o `ia.py` é o dos provedores) e o botão está agora na tela **IA**. **O Windows segue não testado por mim.**
8. **Planilha do mês** com uma planilha fora do modelo (como a de contingências) dava erro 500; agora explica e aponta para **Atualizar por arquivo** ou **Migrar de modelo**. A navegação ganhou a aba **Migrar de modelo** (converte relatórios atuais para texto simplificado, planilha e painel).

**Ainda depende do seu Mac** (nunca testado com o tribunal real): o clique em "Permitir", o clique no botão do grau no TRT 7 e 22, o bipe e o navegador à frente. Se algum falhar, o `*-assistente.log` e `diagnosticos/` dizem onde parou.

## 000. Novo no beta4 (a partir do teste com a planilha de contingências)

**ANTES DE TESTAR: feche o painel e abra de novo.** Depois de copiar um pacote novo por cima, o painel que já estava aberto continua rodando o programa **antigo**, e o número da versão no topo (lido do arquivo) engana. No beta2 e no beta3 isso explicaria "o aviso de captcha não apareceu" e "o login automático falhou de novo" se o painel não foi reaberto. A partir do beta4, se o arquivo da versão mudar com o painel aberto, aparece uma **faixa vermelha**: "Reinicie o painel". Para conferir que o código novo está rodando: o log da coleta do Assistente (`projetos/<relatório>/data/logs/AAAAMMDD-HHMMSS-assistente.log`, novo) começa com "Relatório de Andamentos 2.0.0-beta4".

1. **Planilha fora do modelo (como a de contingências).** Ao importar ou atualizar com uma planilha assim, o programa avisa no alto da conferência e abre **"Conferir e corrigir o mapeamento das colunas"**: você escolhe, coluna por coluna, o campo que ela alimenta (proposta já marcada). Melhorias de leitura: `AUTOR/RECLAMANTE` e `RÉU/RECLAMADO` viram autores e réus; `BREVE RESUMO DO CASO` vira o objeto; a coluna cujo **conteúdo** é um histórico datado (a sua `OBSERVAÇÃO`) é lida como **andamentos**; abas "Arquivados" entram como processos inativos; colunas próprias (passivo, provisão, depósito) **não se perdem**: vão para "Campos não migrados". Sem coluna de momento atual, o momento é deduzido pelas regras do último andamento (origem "derivado", conferir).
2. **Data-base.** Se o arquivo não traz, o programa usa a maior data do fecho "Em DD/MM/AAAA, sem atualizações." dos textos e **mostra um campo para você confirmar ou corrigir** antes de coletar.
3. **Correção importante na coleta.** Processo visto pela primeira vez **sem data-base** voltava **vazio** na coleta real (era tratado como "linha de base"). Agora traz o histórico completo. Isso pode explicar autos acessíveis que "não foram baixados" no relatório inicial e na atualização de processos sem data-base.
4. **Converter relatórios atuais para os modelos novos.** Está em **Assistente → Migrar de modelo** (e num link na própria conferência de importar/atualizar): você escolhe **texto simplificado (.docx)**, **planilha (.xlsx)** e/ou **painel com gráficos (.html)** (novo como destino; o painel lê a planilha, que sai junto). O arquivo original não é alterado; o que não tem destino fica em "Campos não migrados".

**O que eu não consegui ver** (os logs ficam no seu Mac): por que o login automático e o aviso de captcha não funcionaram. Se depois de **reabrir o painel** ainda falhar, me mande (sem nomes): a primeira linha do `*-assistente.log`, o conteúdo de `diagnosticos/login_jusbr_t1.json` e a saída de `python src/diagnostico_rodada.py --projeto <pasta>`.

## 00. Novo no beta3 (corrigido a partir do seu teste com 92 processos)

**O que mudou**

1. **Login do jus.br que explica o que deu errado.** Se o login automático não concluir, o programa grava a tela e o **motivo por passo** em `projetos/<relatório>/data/diagnosticos/` (arquivos `login_jusbr_t1…`), mostra a **faixa vermelha** no topo do painel dizendo o que fazer (por exemplo, abrir o PJe Office) e **pausa a coleta**: antes, cada processo repetia o login inteiro. Depois de resolver, clique em **Retomar** (o processo que estava na vez volta para a fila sem perder tentativa).
2. **Captcha do TRT: uma vez por TRT, não por processo.** A consulta de cada TRT fica aberta durante toda a rodada e o número seguinte é pesquisado pelo próprio formulário; os documentos abrem em outra aba. No fim da rodada o log diz: `captchas pedidos nesta rodada: N no TRT X`.
3. **Aviso de captcha que chama a atenção (Mac).** Notificação do sistema com som, o navegador vem para a frente **em tela cheia**, repete a cada 60 s e o painel mostra a faixa vermelha fixa ("Precisa de você: captcha do TRT 7 aguardando"). Se ninguém resolver em **10 minutos** (`coleta.captcha_espera_min` no `config.json`), o processo é **pulado**, a coleta segue com os demais tribunais e volta ao captcha **no fim da rodada**. No Windows o aviso é só o sinal sonoro do terminal (não testado).
4. **Processo físico.** Quando o processo não é achado no tribunal **e** o DJEN não tem publicação **e** o DataJud não o conhece, ele é marcado como **físico** (sem autos eletrônicos): aparece à parte, não conta como falha e a **taxa de sucesso é calculada só sobre os eletrônicos**. Na dúvida (DataJud desligado ou fora do ar), continua em "conferir à mão". O relatório do físico segue com as publicações do DJEN e o que você lançar à mão.
5. **Graus.** O 2º grau só é lido quando há sinal de recurso (andamento de remessa, recurso ordinário, distribuição ao relator, acórdão, ou o DataJud indicando grau 2), na mesma página, e **a falha nunca mais passa em silêncio** (aviso `grau_nao_lido` na entrega). O **TST** é reconhecido pelo DataJud (mesmo número CNJ): os andamentos do TST entram marcados "TST" e o momento vira "Aguardando julgamento do recurso de revista". Os **documentos** do TST ainda não são coletados (falta ver o acesso real; peço no fim).
6. **Textos dos resumos mais completos.** O modelo local agora é orientado a explicar **o que foi decidido, por quê, o que muda e os valores/prazos** (até 80 palavras, em vez de 40) e o programa avisa quando o resumo vem curto demais. Para imitar o seu jeito de escrever, crie o arquivo `projetos/<relatório>/estilo.md` com 3 a 5 parágrafos de relatórios seus (ou a chave `estilo_redacao` no `config.json`): eles vão junto de cada pedido. Os textos ficam no seu computador. Se a máquina tiver memória, um modelo maior melhora muito o resultado: no `config.json`, `"modelo": "gemma3:12b"` (depois `ollama pull gemma3:12b`).
7. **Estilo colhido do seu relatório modelo.** Medi os andamentos do relatório que você enviou (24 processos): mediana de 87 palavras, uns 5 atos datados por processo, abertura sem data, atos em ordem cronológica, juízo e partes no particípio e **o escritório na primeira pessoa do plural**, valores em R$, prazos e processos relacionados quando existem, fecho "Em <data-base>, sem atualizações.". O pedido à IA local segue esse padrão; `python src/estilo_andamentos.py --avaliar "texto"` aponta o que foge dele, e `--colher relatório.docx` mede outro relatório. Detalhes em `docs/fase2/estilo-andamentos.md`. O leitor de `.docx` leu esse relatório real sem erro (os avisos foram divergências entre o quadro-resumo e o texto).
8. **Diagnóstico da rodada.** `src/diagnostico_rodada.py` lê os logs e o estado e escreve as contagens **sem nomes nem números de processo** (veja `docs/fase2/diagnostico-rodada1.md`).

**O que olhar no teste (o que eu não consigo ver daqui)**

| Onde | O que você deve ver |
| --- | --- |
| Terminar de uma rodada com TRT | no log (Terminal ou aba Atualizar), a linha `captchas pedidos nesta rodada: …` com número bem menor que o de processos de TRT; compare com a rodada anterior |
| Forçar um captcha | notificação do Mac com som, navegador em tela cheia, faixa vermelha no painel; repete a cada minuto até resolver |
| Deixar o PJe Office fechado e iniciar a coleta | faixa vermelha com o motivo ("O diálogo do PJe Office não apareceu…"), coleta em pausa, e `diagnosticos/login_jusbr_t1.json`; abra o PJe Office e clique em **Retomar** |
| Assistente → andamento da coleta | cartão "físicos (sem autos eletrônicos)" e "Taxa de sucesso (só processos eletrônicos)" |
| Entregas → Conferir manualmente | físicos numa lista à parte |
| Processo com recurso | linha `graus lidos: 1º, 2º` no log; se o 2º grau falhar, `2º grau NÃO lido (…)` e um aviso na entrega |
| Resumos | mais completos; os curtos aparecem com o alerta "curto demais" na revisão |

**Limites conhecidos do beta3**: login, captcha, notificação/tela cheia no Mac e a navegação da consulta do TRT (voltar à pesquisa sem recarregar) **só se validam na sua máquina**; foram testados com simulações. Se a consulta do TRT recarregar mesmo assim, o log mostra `consulta recarregada do zero: Nx` e me diga o TRT.

## 0. Novo no beta2: clientes em lote

Importar um relatório de dezenas de processos não pede mais o cliente processo a processo.
- Na **conferência da importação** há o bloco **"Quem é o cliente?"**: o programa lista as partes que mais se repetem (a empresa, ou várias empresas do mesmo grupo, já agrupando as grafias) e deixa **marcado** o candidato óbvio. Um clique em "Confirmar" define, em todos os processos, o **cliente**, o **polo** (autor ou réu) e a **parte contrária**. Há também um campo de **cliente padrão** para o que sobrar.
- Em **Clientes e processos**, quando houver processos sem cliente, aparecem dois botões: **"Identificar os clientes pelas partes dos processos"** (usa os clientes que você cadastrou, com as variações de nome) e **"Aplicar a todos os sem cliente"**.
- Correção: o cliente, o polo e a parte contrária editados à mão em **Clientes e processos** agora valem para os relatórios novos (antes, a edição podia ficar escondida atrás do valor importado).

## 1. O que há de novo

Na aba **Assistente**, quatro caminhos:

1. **Importar relatórios existentes**: você arrasta o relatório em texto (`.docx`) e/ou a planilha (`.xlsx`), ou uma lista de números de processo. O programa mostra o que entendeu (processos, vinculados, números inválidos, duplicados) e, se você confirmar, cria o relatório sem recoletar o histórico que já está escrito.
2. **Elaborar relatório inicial**: gera os três entregáveis (texto `.docx`, planilha `.xlsx` e dashboard `.html`), com profundidade rápida, padrão ou completa. Pode rodar na hora (com aviso de quanto deve demorar) ou nas horas que você escolher.
3. **Atualizar relatório**: você envia o `.docx` e/ou a planilha mais recente; o programa coleta só o que veio depois da data-base, leva à revisão e devolve arquivos novos (o `.html` se alimenta da planilha).
4. **Migrar de modelo**: converte um relatório que está em outro formato para os modelos do programa, mostrando antes o mapeamento das colunas e guardando em uma aba à parte o que não tem destino.

Também há: **Triagem** da revisão (aprovar em lote o que não tem alerta), **Pedidos** (kit para extrair os pedidos das iniciais com uma IA melhor), **IA** (escolha do motor e do consentimento por cliente), **Entregas** (baixar os arquivos e ver o que conferir) e **Perfil** do relatório.

## 2. Como instalar sobre a versão que você já tem (Mac)

Seus dados ficam na pasta `projetos/` e a sua configuração em `config.json`. O pacote **não** contém nenhum dos dois, então não há risco de sobrescrevê-los.

1. **Faça uma cópia de segurança** da pasta inteira do programa atual (botão direito → Duplicar). Isso é o seu caminho de volta.
2. Descompacte `relatorio-andamentos.zip` e copie o conteúdo **por cima** da pasta do programa, escolhendo "Substituir". (Se preferir, descompacte numa pasta nova e copie para ela a sua `projetos/` e o seu `config.json`.)
3. Dois cliques em **`Instalar (Mac).command`** e responda `s`. Ele reaproveita o que já está instalado e só acrescenta o que falta (por exemplo, a biblioteca de Word).
4. **Opcional, recomendado**: instale o LibreOffice. Com ele, as fórmulas da planilha saem já calculadas (sem ele, abrem calculadas no Excel, mas o dashboard embutido perde alguns indicadores).
5. Dois cliques em **`Abrir painel.command`**. No topo da tela deve aparecer "versão 2.0.0-beta4".

**DataJud (opcional)**: a fonte de capa do processo (vara, município, data de ajuizamento, classe) vem ligada, mas precisa da chave pública do CNJ, que está na página "Acesso" da wiki do DataJud. Cole-a em `config.json` (`fontes_externas` → `datajud` → `chave`) ou na variável `DATAJUD_CHAVE`. Sem a chave, o programa segue sem ela.

**Voltar à versão anterior**: feche o painel, apague a pasta nova e use a cópia de segurança.

## 3. Roteiro curto de teste (uns 40 minutos)

Use **um cliente pequeno** (10 a 20 processos) que já tenha relatório em texto e planilha. O roteiro completo, com o que anotar, está em `docs/fase2/piloto.md`. O mínimo:

1. **Assistente → Importar**: arraste o `.docx` e a `.xlsx` do cliente. Veja se a conferência bate com o que você sabe do relatório.
2. **Assistente → Atualizar**: envie os mesmos arquivos, modo **imediato**, e leia o aviso de duração. Revise pela **Triagem**.
3. **Entregas**: baixe os arquivos e abra o `.docx` no Word (ou no Google Docs), a planilha no Excel (ou no Google Planilhas) e o `.html` no navegador. Siga as listas `docs/fase2/conferencia-docx.md` e `docs/fase2/conferencia-xlsx.md`.
4. Confira se **nada sumiu, nada duplicou e o que você escreveu à mão continua lá**.
5. Anote o tempo por processo e tudo que parecer estranho.

## 4. O que ainda não foi testado com casos reais (é para isso que serve o beta)

- A coleta pela **fila** (a aba Atualizar antiga continua sendo o caminho já validado).
- Os arquivos gerados no Word, no Excel e no Google; a leitura de relatórios reais exportados do Google Docs.
- A qualidade do momento atual, do último andamento e das sugestões de julgamento com texto real.
- A IA externa (Claude ou outro serviço) e o prompt dos pedidos das iniciais.
- Windows.

## 5. Como me mandar o resultado do teste

Preencha a planilha de registro de `docs/fase2/piloto.md` e envie **sem nomes de cliente nem números de processo** (use "Cliente A", "Proc 07"). Prints de tela de erro: tape nomes e números. Quando algo falhar, anote a tela, o que você clicou e a mensagem exata.

**Segurança**: nada de cliente sai do seu computador, a menos que você ligue IA externa para aquele cliente na aba IA. Mantenha o disco criptografado (FileVault) e nunca envie a pasta `projetos/`.
