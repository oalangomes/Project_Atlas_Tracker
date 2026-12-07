# Auditoria de UX e análise funcional do Atlas · 27/11/2026

> **Leitura em 01/12/2026:** os achados iniciais abaixo são históricos. As cinco entregas têm registros de implementação e validação nas seções finais, de 28 a 30/11. A fila restante e as ampliações de homologação estão no [backlog consolidado](backlog-consolidado.md); não reabrir a proposta inicial inteira como trabalho pendente.

**Decisão proposta.** Organizar o Atlas em torno de três momentos da carreira no FC26. Antes de jogar, abrir o próximo compromisso e consultar o elenco salvo. Depois de jogar, ler o resultado e as atuações. Ao fechar o mês, entender o que mudou e voltar aos jogos que explicam a mudança. O produto já tem os três pontos de partida. A prioridade é conectá-los e garantir que todos mostrem a mesma carreira, data e origem dos dados.

O escopo é o Atlas que está no workspace, incluindo alterações locais sobre a revisão `3856036`. A referência histórica é a [auditoria de 26/11](auditoria-ux-funcional-2026-11-26.md). O plano utiliza apenas informações que o próprio Atlas lê ou calcula automaticamente. O papel do jogador é consultar, filtrar, comparar e, se quiser, pedir uma interpretação. A configuração inicial da captura é operacional.

## O que mudou desde a primeira auditoria

| Em 26/11 | O que foi verificado agora | Consequência para o plano |
| --- | --- | --- |
| A posse estava liberada e havia um vínculo comprovado para Stevenage. | Quatro partidas têm percentuais persistidos. A ficha de partida lê mandante e visitante e já oferece a comparação. A Rotação ainda devolve cobertura fixa de zero. | Aproveitar a ficha existente. Corrigir a divergência nas agregações e exibir os jogos cobertos. |
| O serviço mensal existia, mas faltava encontrá-lo na navegação. | Relatórios abre o painel temporal. Há mês, semestre, temporada e intervalo de meses, seletor de corte, busca por atleta, linhas expansíveis e exportação Markdown do recorte. Também há proteção contra resposta tardia nessa página. | A próxima entrega é ligar o relatório à ficha de origem e manter o filtro na volta. |
| A proposta para a base era avaliar a posição na própria lista. | A linha do jovem já abre o relatório de desenvolvimento e oferece a análise de posição. | Preservar esse fluxo e apresentar a trajetória importada antes de pedir uma leitura da IA. |
| A reconstrução da partida e o elenco concentravam os dados esportivos. | Há novos detalhes de passes, participação e feed do save. O Elenco tem escalação salva e suporte a predefinições táticas. A existência de cada família no banco varia. | Dar a cada bloco seu próprio estado e distinguir plano salvo, escalação observada e formação estimada. |

O histórico de implementação inclui a integração de detalhes do save e feed em `167ed29`, predefinições em `405b888` e relatórios temporais em `3856036`. A leitura inclui também o que está no código local em revisão. [Ficha e competições](../frontend/src/views_matches.ts) · [Elenco e escalação](../frontend/src/views_overview.ts) · [Base e jogador](../frontend/src/views_people.ts) · [Relatório temporal](../frontend/src/views_temporal_report.ts)

## O que a carreira sustenta hoje

Workspace **ARGILA**, Plymouth Argyle, carreira 1, temporada 2025/26. Corte **119**, importação sequencial **118**, data no jogo **29/03/2026**. O corte anterior de comparação é o **113**, de **20/03**. As contagens abaixo vêm da leitura do banco ativo e dos serviços do Atlas. O alerta de importação no 119 trata de 78 valores de lucratividade de clubes fora da faixa esperada. A cobertura esportiva foi apurada separadamente.

| Fonte e unidade | Leitura no corte 119 | Uso esportivo que ela permite |
| --- | --- | --- |
| Calendário do clube | **58 concluídos e 10 agendados**. No 113 eram 55 e 12. Em 01/04 vem Bolton pela liga, em 05/04 Sunderland pela FA Cup e em 12/04 Luton pelo Vertu Trophy. | Mostrar adversário, mando, data e competição. Novos compromissos podem entrar no calendário entre dois cortes. |
| Estatísticas detalhadas do jogo | **53/58** com MatchStats completo e cinco sem detalhe elegível. Nove indicadores coletivos do contrato têm cobertura de 53 jogos, incluindo finalizações, NPK-xG, xG derivado, xA e passes. | Placar nos 58. Produção e concessão de chances nos jogos elegíveis. Exibir a amostra de cada indicador. O xG total depende do tratamento de pênaltis. |
| Posse do save | **4/58**. Em ordem mandante–visitante, Plymouth × Stevenage **46–54**, Plymouth × Huddersfield **44–56**, Wycombe × Plymouth **42–58**, Bradford × Plymouth **59–41**. | Publicar a posse de cada jogo e, ao resumir um recorte, identificar a equipe pelo ID e informar o denominador. |
| Passes e participação do save | **3 jogos** com registro de passes coletivos, **2** com passes de jogadores, **2** com participação de uma equipe. A tabela específica de comparação de fontes de passes tem **0** registros. A cobertura também varia entre os tipos de passe. | Expandir detalhes por jogo e por lado. Tentativa, acerto, ausência de leitura e atleta sem informação são estados distintos. |
| Elenco, contratos e base | **32** vínculos profissionais, **36** linhas de contrato associadas ao clube e **14** jovens. No 113 eram 30, 34 e 16. O elenco salvo tem **11** posições do XI, **7** no banco e **14** nas reservas. | Mostrar quem compõe a equipe no corte e comparar vínculos por ID. A diferença de totais, sozinha, não identifica promoção nem transferência. O banco consultado tem zero eventos em `transfer_market_events`. |
| Predefinições táticas | O leitor e a exibição por folha, predefinição e jogadores existem. A tabela `fc26_save_career_setup` ainda não existia no banco ativo examinado. A escalação por posições do elenco estava gravada. | O XI salvo já sustenta uma consulta completa neste corte. Nomes de predefinições só aparecem quando houver registro importado. |
| Rotação | **53/58** com XI inicial identificável, **48/58** comparáveis ao jogo imediatamente anterior e **10** excluídos. No 113 eram 45 comparáveis. Contexto de força pré-jogo disponível nos 58. | Comparar resultados do jogo inteiro nos grupos de 8–11 e 0–7 titulares mantidos. Mostrar jogos excluídos e o motivo. O contrato exige três por grupo antes da comparação. |
| Relatório temporal | **58 jogos**, **nove meses**, **61 atletas** no universo histórico do relatório. Março até dia 29 tem **seis vitórias**, **15 gols a favor**, **dois contra**, seis detalhes e **12 pontos de liga**. No dia 20 o relatório de março tinha três jogos. | Dar uma resposta curta sobre o mês e abrir a lista completa, inclusive quem saiu do clube. Os resultados incluem copas. Os pontos de liga usam apenas partidas de liga. |
| Feed da carreira | Uma captura vinculada ao 119 contém **86 registros** de códigos agrupados, sendo 61 de conversas, 17 sociais e oito de notícias. Os registros trazem categoria, chave e contagem. | Exibir como atividade registrada naquele corte. O save não fornece neste material o texto integral de 86 notícias datadas. |

Notas, minutos e posição de atuação usam os registros por jogador e partida com procedência identificada. Acumulados oficiais por competição servem à temporada. Uma variação entre dois acumulados só pode ser atribuída a um jogo quando o vínculo for inequívoco. Taxas por 90 usam os minutos da mesma amostra do numerador. Para goleiros, incluir finalizações no alvo do adversário apenas quando correspondem à mesma partida e à atuação elegível. [Contrato por partida e métrica](../atlas/metric_evidence.py) · [Rotação](../atlas/rotation_analysis.py) · [Relatório mensal](../atlas/monthly_reports.py) · [Predefinições do save](../atlas/fc26_save_career_setup.py) · [Mapa do banco](database_map.md)

**Uma partida pode chegar ao Atlas em etapas.** Há um resultado automático do pós-jogo do próprio FC26 para Bradford no corte 118. A observação original daquele corte ainda mostrava o jogo agendado. O código local oferece o resultado imediato apenas enquanto aquele snapshot é o mais recente. Com o 119 importado, o placar definitivo vem do novo snapshot, e a consulta histórica do 118 preserva o calendário original. No desenho proposto, o estado intermediário diz **Resultado recebido**, com o horário da captura quando disponível. O selo **Estatísticas disponíveis** depende do vínculo específico das estatísticas. Essa distinção evita prometer detalhes só porque já chegou um placar. [Importação de pós-jogo](../atlas/match_stats_importer.py) · [Consulta de resultados](../atlas/server_query_matches.py) · [Estrutura dos estados](../atlas/db.py)

## Mapa das telas e decisões de UX

O menu tem **21 entradas** e as listas abrem **cinco fichas adicionais**. A tabela cobre as 26 rotas. Ações compartilhadas incluem busca por nome ou ID, seleção de carreira e de snapshot, navegação de volta, filtros, ordenação e abertura de entidades. O relógio do jogo pode estar à frente da captura que alimenta uma tela. Ambas as datas precisam ter nome e finalidade. [Menu](../atlas/static/index.html) · [Navegação](../frontend/src/shell.ts) · [Ações e busca](../frontend/src/bindings.ts)

| Tela atual | O que a pessoa consulta ou faz | Destino e melhoria proposta |
| --- | --- | --- |
| Visão geral | Clube, força do elenco, sequência, agenda, competições e destaques. | **Início** com duas ações principais, preparar Bolton e rever Bradford no corte atual. O restante é secundário. |
| Linha do tempo | Filtra eventos e abre jogador, clube, jogo ou competição. O feed do save tem apresentação própria. | **Temporada › Histórico**. Organizar por data observada e oferecer filtro de origem. Manter códigos do feed no detalhe. |
| Dados históricos | Cadastro e edição de temporadas, competições, movimentações e estatísticas. | Retirar do menu esportivo. Excluir essa origem de totais, recordes, relatórios e contexto automático. Preservar o acervo legado. |
| Central de partidas | Últimos resultados, próximos jogos, forma e acesso às fichas. | **Partidas** como entrada única para Agenda e Resultados. Reutilizar os mesmos cartões no Início. |
| Calendário | Lista e filtra compromissos, abre a partida. | **Partidas › Agenda**. Abrir pré-jogo com data de referência e confrontos anteriores elegíveis. |
| Resultados | Filtra placares e abre o pós-jogo. | **Partidas › Resultados**. Oferecer filtros por competição, mando e detalhe, preservados na volta. |
| Competições | Alterna competições detalhadas do FC26 e ligas simuladas pelo Atlas. | **Temporada › Competições**. Identificar a origem em cada lista e ao abrir um clube. |
| Elenco | Busca, ordenação e filtros, prévia rápida, elenco salvo, predefinições quando disponíveis e ficha individual. | **Elenco › Profissional**. Primeira leitura por posição, minutos e disponibilidade dos dados. Salários e estimativas em segundo plano. |
| Contratos | Vencimento, salário, folha, concentração e distribuição por posição. | **Elenco › Contratos**. Ordenar por vencimento e entrar na ficha. Manter valores importados e período visíveis. |
| Transferências | Movimentações por temporada, com origens observada, derivada e legada. | **Elenco › Movimentações**. Mostrar data da primeira observação e clubes identificados. Valor, motivo e data da negociação dependem de evidência própria. |
| Empréstimos | Entradas, saídas, prazos e histórico. | Na mesma área de movimentações, com filtro específico. Abrir o atleta mantendo o recorte. |
| Base FC26 | Lista de academia, idade, posição, GER, potencial, estimativas e relatório expansível de posição. | **Elenco › Base**. Abrir a linha com duas observações datadas de evolução quando houver. Em primeira observação, mostrar somente o cadastro. |
| Comissão técnica | Indicadores, forma recente, diagnósticos, pares por função, estúdio de relatórios e rotinas retroativas. | **Desempenho › Equipe** para os números. Distribuir cada leitura de IA na ficha correspondente. Manter a fila retroativa em Dados. |
| Análises | Resumo, dados das partidas, rotação, comissão, análise de elenco e comparação de temporadas. | **Desempenho** com Equipe, Jogadores e Rotação. Unificar a entrada duplicada da Comissão e compartilhar amostra e filtros. |
| Recordes | Marcas, sequências e líderes. | **Temporada › Recordes**. Abrir a partida ou os jogos que compõem a marca. Indicar o universo coberto. |
| Relatórios | Evolução temporal, visão geral, competições, elenco, transferências, prêmios e qualidade. O modo temporal exporta Markdown, a visão consolidada dispõe de impressão e exportações de resumo. | **Temporada › Relatórios**. Manter o seletor temporal como entrada. Levar à origem de cada resultado e abrir o atleta no mesmo período. Usar somente destaques calculados. |
| Comparar snapshots | Compara dois estados do elenco, evolução, estatísticas e resultados. | **Temporada › Comparar datas**. Mostrar as duas datas e a sequência de importação quando coincidirem. Abrir as mudanças identificadas. |
| Snapshots | Histórico de estados, arquivos e cobertura. | **Dados › Cobertura**. Abrir no indicador e jogo de origem quando o acesso vier da ficha. |
| Importações | Captura, pacotes, pulsos, vínculos, log e ações de manutenção. | **Dados › Importações**. Diferenciar aguardando pacote, parcial e sem vínculo. Manutenção administrativa fica fora da jornada de pós-jogo. |
| Mídia | Catálogo, indexação, associações e imagens de identidade. | **Dados › Aparência**. Escudos e imagens são opcionais à consulta esportiva. |
| Configurações | Workspace, diretórios, referência, preferências e provedores de IA. | **Dados › Configurações**. Tornar visíveis idioma, provedor efetivamente usado e estado da captura. |
| Ficha de partida | Placar, estatísticas por lado, eventos, participantes, formação estimada, participação do save, comparação de fontes, Comissão e diário. | Diferenciar **Antes do jogo** e **Resultado**. Colocar placar e números primeiro, depois escalações e atuações. Retirar o diário e abrir a interpretação por ação explícita. |
| Ficha de jogador | Resumo, temporada, jogos, evolução, análise, Comissão, atributos e contrato/histórico. Links genéricos de jogador abrem a Comissão. | Abrir em **Resumo**. Um clique numa atuação deve abrir aquele jogo. Concentrar a leitura assistida em um local e identificar a posição observada por partida. |
| Ficha de clube | Resumo, elenco, partidas, competições, liga/desenvolvimento, mídia e nome. Pode combinar dados observados e simulados. | Ao vir de um pré-jogo, abrir o rival no mesmo corte com confrontos disponíveis. Oferecer simulações em bloco identificado. |
| Ficha de competição | Classificação ou fase reconstruída, resultados, agenda, clubes e líderes conforme formato. | Respeitar liga, copa e competição híbrida. Identificar tabela parcial e abrir o jogo com retorno à fase. |
| Ficha de liga simulada | Classificação e estatísticas do mundo calculado pelo Atlas. | Manter o rótulo **Simulação Atlas** na ficha e nos links de saída. Contexto observado da carreira continua com sua origem própria. |

Fontes das superfícies de gestão e esporte. [Visão geral e elenco](../frontend/src/views_overview.ts) · [Partidas](../frontend/src/views_matches.ts) · [Pessoas e clubes](../frontend/src/views_people.ts) · [Análises e relatórios](../frontend/src/views_analysis.ts) · [Histórico](../frontend/src/views_history.ts) · [Dados históricos](../frontend/src/views_manual.ts) · [Mídia e configuração](../frontend/src/views_media.ts)

### Relatórios especializados e limites de interpretação

| Pergunta de jogo | Aproveitar no Atlas | Como apresentar |
| --- | --- | --- |
| Criamos mais chances contra o Bradford? | Na ordem Bradford/Plymouth, o contrato traz **2 × 7 finalizações**, **1 × 3 no alvo**, **0,29 × 2,17 NPK-xG** e **59% × 41% de posse**. | Uma frase apoiada nesses dados seria “O Plymouth finalizou sete vezes, três no alvo, mesmo com 41% da posse”. Colocar chances e posse lado a lado. O jogo não mede a intenção tática do treinador. |
| Quem defendeu e em que contexto? | A análise defensiva já distingue ações individuais, contexto coletivo estimado, setores e pares presentes no mesmo jogo. Há consulta específica para goleiros. | Começar por desarmes, interceptações ou defesas com cobertura. Manter xGA estimado por setor em detalhe. O limite superior de minutos de uma dupla não estabelece quanto tempo os dois estiveram juntos. |
| Quem começou, saiu ou entrou? | Para Bradford e Wycombe há participação do Plymouth no save. O leitor distingue titular que terminou, titular substituído e reserva que entrou. Pode vincular uma troca única pela posição e minuto interno. | Mostrar papel e fonte por atleta. Um par ambíguo fica em aberto. Minuto interno precisa de rótulo próprio. Confirmar o lado antes de apresentar a participação do rival. |
| Mudou a forma do atleta ou apenas a amostra? | Comissão já apresenta forma recente, posição registrada e comparação por função observada. O relatório temporal já expande os meses do atleta. | Exibir a sequência de jogos com nota, minutos e amostra do período de referência. Separar evolução observada de GER/POT, variação de nota e projeções de valor, salário e dinâmica do Atlas. |
| Como foi a campanha numa copa? | Jogos, confrontos, fases disponíveis e classificação reconstruída pela competição. O fechamento de temporada também oferece recordes e destaques calculados. | Abrir a sequência dos jogos da copa. Manter pontos e aproveitamento de liga em seu próprio escopo. Quando faltar o resultado de uma fase, deixar a colocação em aberto. |

As fontes destes recortes já fazem parte da ficha ou dos serviços de desempenho. [Participação do save](../atlas/fc26_save_participation.py) · [Análises de equipe e defesa](../frontend/src/views_analysis.ts) · [Ficha e contexto de goleiro](../frontend/src/views_people.ts)

### Problemas de contexto reproduzidos entre telas

- **A mesma posse tem três apresentações.** A ficha lê a posse validada por partida. A Rotação informa cobertura zero e o cálculo coletivo da Comissão fixa tanto a posse ausente quanto zero jogos cobertos. Proposta para o corte 119: na temporada, exibir os quatro jogos com a posse orientada ao Plymouth. Na Rotação, contar a interseção desses quatro com o grupo e filtros selecionados. Uma média, se exibida, recebe o rótulo “nos jogos com posse registrada”. O recorte 113 permite testar o outro extremo, com **1/55**. [Cobertura por fixture](../atlas/metric_evidence.py) · [Rotação](../atlas/rotation_analysis.py) · [Comissão](../atlas/commission.py)
- **Histórico e compromissos futuros disputam o topo da linha do tempo.** Na navegação do corte de março, a linha do tempo abriu em julho de 2026, com o término previsto do empréstimo de Tegan Finn. O Atlas já conhece a data contratual. A proposta é abrir em **Últimos acontecimentos** até 29/03 e colocar o término em **Compromissos previstos**. Assim o jogador pode consultar ambas as informações sem tomar um vencimento futuro por uma saída já ocorrida. [Eventos da carreira](../atlas/server_query_history.py)
- **Uma consulta atrasada pode substituir a tela aberta.** Na cópia da carreira, a consulta de Dados históricos levou **115,7 s** no servidor. Saí da tela durante a espera. Mais tarde, ao abrir Transferências, apareceu o cabeçalho “Historical data”. Ao abrir Empréstimos, apareceu “Transfer history”. O tempo é uma observação dessa execução. O problema de UX é que o menu e o conteúdo podem apontar para lugares diferentes. As guardas de contexto já presentes em Elenco, Análises e Relatórios dão uma solução reutilizável. O aceite precisa abranger toda tela que conclui uma consulta e altera o conteúdo principal. [Navegação](../frontend/src/shell.ts) · [Histórico legado](../frontend/src/views_manual.ts) · [Movimentações](../frontend/src/views_people.ts)
- **O pós-jogo precisa caber em uma janela estreita.** Em uma janela de **390 px**, o documento mediu 390 px, mas a área de conteúdo da ficha de Bradford mediu **806 px**. Na reformulação, placar, equipes, posse e seletor de atuações devem caber na largura da janela. Tabelas extensas podem rolar dentro do próprio bloco. Conferir também a ordem de leitura e o retorno do foco ao fechar uma atuação.

## Comissão e IA · onde a experiência precisa mudar

O Atlas monta um catálogo de fatos, seleciona o modelo, verifica referências e contradições e guarda a leitura por carreira, corte, escopo e modelo, com versão e assinatura dos fatos. Há execução local via Ollama e opções Gemini/Groq com autorização própria para serviço externo e alternância. A tela deve informar o provedor que efetivamente produziu a leitura. Hoje há rótulos fixos de Ollama mesmo em superfícies que admitem outro provedor.

**O que existe no histórico da carreira.** São **1.668 registros** no cache principal. A unidade é uma leitura gravada em determinado escopo, corte e modelo. Reprocessamento e múltiplas versões impedem usar esse total como contagem de partidas ou atletas. A distribuição abaixo orienta onde o esforço de UX terá efeito.

| Interação e modo | Registros | Comportamento atual e destino proposto |
| --- | ---: | --- |
| Pós-jogo · `match` | 87 | A ficha concluída consulta o texto salvo antes de apresentar o conteúdo e agenda análises. Entregar o placar de imediato. A leitura compara a partida com jogos anteriores elegíveis e liga cada observação à estatística. |
| Atuação individual · `match_player` | 1.310 | Há agendamento de leituras dos participantes e consulta ao expandir a atuação. Mostrar minutos, nota e posição primeiro. Gerar sob demanda para o atleta aberto e identificar clube e jogo em cada comparação. |
| Pré-jogo · `next_match` | 1 | Existe no estúdio da Comissão. Levar a ação para o compromisso na Agenda. Incluir mando, confrontos diretos e forma anterior disponível, com os dois históricos identificados. |
| Identidade da equipe · `team_identity` | 38 | Indicadores de equipe e leitura por temporada. Exibir evolução entre dois períodos com amostras visíveis. Fixar o corte na consulta inicial da Comissão. |
| Perfil do jogador · `player` | 230 | Entrar pela lista normalmente abre a aba Comissão. Na aba Comissão ou Análise, falta ou desatualização do cache pode iniciar uma tarefa. Inverter a prioridade da ficha e reutilizar uma leitura elegível quando pedida. |
| Forma · `player_form` e temporada · `player_season` | 1 + 1 | O motor distingue desempenho recente e da temporada. Propor duas escolhas na mesma ficha, com datas e jogos usados ao lado do título. |
| Base · `youth_development` | 0 | Modo implementado e acionável na linha da base. Mostrar posição registrada e trajetória GER/POT. A fonte disponível não registra partidas, minutos nem desempenho competitivo da academia. |

Na versão **37**, todos os **165 registros** gravados tinham `review_required`. Esse sinal significa que o validador rejeitou pelo menos uma afirmação. O relatório ainda pode conter fatos aceitos. Em **154** deles, o resumo trazia `model_generated=false`. Entre os motivos gravados há **147 ocorrências** de conflito com métrica do jogador selecionado e **47** de uso de métrica da equipe errada. Uma rejeição pode ter vários motivos. Esses números descrevem o material armazenado e o validador atual. A qualidade de todas as frases aceitas não foi julgada individualmente.

Há um exemplo concreto no fixture **1723**. A leitura gravada para Bradford resume corretamente a vitória por 1 a 0, tem revisão sinalizada e resumo identificado como não gerado pelo modelo. A interface pode mostrar o resultado como **resumo pelos dados do jogo** e reservar o selo de interpretação para uma frase aceita com evidência. No caminho que atualiza o cartão depois de concluir uma tarefa, o conteúdo é recomposto com menos indicação de proveniência do que na carga inicial. As duas apresentações precisam usar as mesmas regras. [Validação, cache e modos](../atlas/commission.py) · [Ficha e atualização do cartão](../frontend/src/views_matches.ts) · [Configuração dos provedores](../atlas/llm_credentials.py)

**Contrato de interação proposto.**

1. Ao abrir uma tela, apresentar os fatos importados e os cálculos disponíveis. Um texto já pronto pode aparecer depois. Gerar uma nova interpretação requer uma ação esportiva explícita, como **Comparar esta atuação com as anteriores**. A preferência de provedor e o consentimento continuam em Configurações.
2. Montar o contexto pela carreira, temporada, corte, equipe, partida, atleta e lado aplicáveis. Manter em campos distintos o jogo selecionado, confrontos anteriores com o mesmo rival, jogos anteriores do clube contra outros adversários e temporada até a data. Uma atribuição a jogador precisa de ID, equipe e métrica individual. A falta de amostra produz uma resposta curta com o que está disponível.
3. Apresentar cada conclusão com **fato observado**, **comparação calculada** ou **interpretação**, data e link para a evidência. Exibir apenas afirmações aceitas. Se restar somente o placar, apresentar o placar. Evitar um cartão de aparência idêntica para resumo automático e conclusão do modelo.
4. A versão automática deve excluir diário, notas, prêmios atribuídos e respostas do treinador em todas as etapas, inclusive reutilização do histórico. Há pelo menos um registro `match` com contexto do treinador e o leitor de cache procura variações `:coach:`. O formulário de complementação e o pedido de informações qualitativas fazem parte do fluxo atual. Retirá-los da interface esportiva **e** do contexto, usando uma assinatura de fatos compatível com essa regra.
5. Expor no próprio cartão **disponível**, **em preparação**, **desatualizado** ou **indisponível**. Uma leitura ligada a outro corte mantém a data original. Reprocessamento retroativo permanece em segundo plano, com progresso, reutilização de resultados válidos e escopo explícito. Trocar de carreira, tela ou período descarta a apresentação de qualquer resposta atrasada.

## Quatro jornadas para o novo desenho

**Preparar Bolton.** No Início em 29/03, escolher **Plymouth × Bolton · 01/04 · EFL League One**. O pré-jogo pode abrir os confrontos conhecidos de **09/08/2025** (Bolton 0 × 7 Plymouth) e **12/11/2025** (Plymouth 5 × 2 Bolton). São dois atalhos para partidas reais. Em bloco separado, mostrar a sequência recente do Plymouth e o XI salvo em 29/03. O jogador decide a escalação no FC26. Se consultar um rival pela primeira vez, a agenda, o mando e a data continuam úteis.

**Rever Bradford.** Resultados → Bradford 0 × 1 Plymouth → **Posse 59% × 41%**, com nomes dos dois clubes. Expandir **Plymouth › Matthew Sorinola** mostra **90 min, nota 8,0, lateral-direito** na atuação de 28/03. Conor Hazard tem **90 min, nota 7,0, goleiro**. Esses fatos permitem chegar a duas leituras distintas sem atribuir o volume coletivo a um jogador. Abrir uma partida básica deve preservar placar e eventuais notas mesmo com os detalhes indisponíveis. Na tabela atual, atuações sem equipe reconhecida podem ser anexadas ao grupo principal. No novo desenho ganham grupo **Equipe não identificada** e ficam fora das comparações por clube.

**Entender março.** Temporada → Relatórios → Março. Em 20/03 aparecem três jogos. Em 29/03 aparecem seis. O resumo do dia 29 pode dizer **6 vitórias · 15 a favor · 2 contra**, seguido de **6/6 com MatchStats · 4/6 com posse**. A lista dos seis resultados explica o total. Selecionar Wycombe abre o jogo de 25/03. Voltar recupera março, o corte e a posição na lista. O Markdown exportado usa exatamente essa seleção.

**Decidir entre dois jogadores.** Elenco → posição → selecionar dois atletas → escolher o mesmo período. Apresentar primeiro minutos, jogos com nota e posição de atuação confiável. Comparar produção por 90 somente nas partidas em que ambos os componentes da taxa têm cobertura. O contrato de pares funcionais da Comissão já usa pelo menos cinco jogos e 450 minutos na função. Se um atleta não atingir a regra, suas atuações seguem consultáveis e a comparação explica a lacuna. Para um jovem da base, abrir a trajetória datada de GER/POT na linha. A primeira atuação profissional só entra quando houver vínculo verificável.

## Plano de melhoria e critérios de aceite

| Ordem | Entrega | Evidência de aceite |
| --- | --- | --- |
| **1 · Coerência do corte e das fontes** | Passar o snapshot selecionado para a consulta inicial de Comissão. Aplicar a elegibilidade por origem a cache, cronologia e recordes. Reusar o contrato por métrica em Partida, Comissão, Rotação e Relatórios. Proteger a tela de destino contra respostas de consultas anteriores. | Alternar 113 → 119 → 113. A Comissão acompanha o corte. A posse na temporada passa de **1/55** para **4/58**, com **4/6** em março no 119. Trocar de Dados históricos para Transferências preserva o cabeçalho e as linhas de Transferências após a conclusão das duas consultas. Um relato legado do treinador fica fora do conjunto automático. |
| **2 · Pós-jogo e jogador sem dependência de IA** | Carregar placar, estatísticas e perfil antes do cache de interpretação. Abrir jogador em Resumo. Usar o mesmo cartão de evidência para texto salvo e recém-concluído. Tirar diário e perguntas do percurso esportivo. | Com provedor indisponível, abrir Bradford e Sorinola e ler os valores descritos acima. Abrir uma ficha não dispara geração em lote. Um resultado básico continua navegável. Uma linha sem equipe mantém atribuição desconhecida. A IA nunca apresenta conteúdo rejeitado como conclusão. |
| **3 · Histórico navegável** | Ligar período → jogo → atuação → jogador e pré-jogo → confronto anterior. Guardar carreira, corte, filtros e ponto de retorno. Integrar as novas fontes às telas existentes. | Percorrer março → Wycombe → atleta → voltar e reencontrar a seleção. Abrir Bolton e localizar os dois confrontos anteriores. O XI salvo do dia 29 aparece com data. Um preset ausente, um feed sem texto e uma participação de um só lado têm estados próprios. |
| **4 · Simplificação do menu e das comparações** | Agrupar o menu em Início, Partidas, Elenco, Desempenho e Temporada, com Dados como área secundária. Reduzir duplicação entre Comissão, Análises e ficha do jogador. Reaproveitar o expansível da base. | Encontrar o próximo jogo, a última partida, a comparação de dois atletas e o mês sem acessar ferramentas técnicas. Navegação por teclado, foco após voltar e seleção em tela estreita funcionam. As ações principais e os estados aparecem em português quando esse idioma estiver selecionado. |
| **5 · Medir a utilidade da leitura assistida** | Rever primeiro os conflitos de atleta/equipe da versão 37, reutilizando o validador e o catálogo atuais. Ligar as frases à ficha, mostrar cobertura e limitar as leituras individuais à demanda. | Reaplicar o validador a uma amostra fixa com mando invertido, goleiro, pouca minutagem, partida básica e base. Registrar motivos de rejeição e se as referências abrem o fato certo. Em ausência de interpretação aceita, o resumo pelos dados continua disponível. |

As entregas 1 e 2 resolvem divergências que o jogador já encontra hoje. A reorganização do menu pode vir depois. Para medir a evolução, comparar o tempo até aparecer **o primeiro dado esportivo** na primeira abertura e na reabertura, o número de gerações iniciadas apenas por navegar, quantas conclusões têm evidência acessível e quantas jornadas retornam ao filtro original. São medidas para homologação futura. A linha de base de qualidade da IA é a amostra identificada por versão acima.

## Como conferir o diagnóstico em outra carreira

1. Identificar o workspace ativo e registrar carreira, temporada, data no jogo, ID e sequência do snapshot. Contar jogos do clube por estado. Para placar recebido pelo hub de pós-jogo, verificar também a visão de resultados do corte atual.
2. Usar o contrato de evidência por fixture e contar por time, campo e estado disponível. A chave para cobertura é a partida distinta. Conferir posse pelo lado de mando, passes e participação por família de origem.
3. Rodar o consolidado de temporada e a rotação com o mesmo corte. Conferir totais do mês abrindo os jogos e só então comparar com outro snapshot. Para repetir esta amostra, usar `build_season_report`, `rotation_continuity` e `snapshot_fixture_evidence` nos cortes 113 e 119 da carreira 1.
4. Agrupar os registros de `technical_commission_report_cache` por carreira, modo e versão presente no conteúdo salvo. Verificar o sinal de revisão, a origem do resumo e os motivos de rejeição. O verificador estrutural existente também pode examinar o conteúdo salvo sem chamar o modelo. [Auditoria dos relatórios da Comissão](../scripts/audit_commission_reports.py)

**Verificação desta edição.** O banco ativo foi aberto para leitura. A navegação usou a interface do Atlas e uma cópia temporária integral da carreira, com o monitor de captura parado e os pedidos de gravação e geração bloqueados durante a visita. O mês de março abriu com **61 linhas de atletas** no relatório. A suíte do repositório passou com **243 testes**. A interpretação de IA foi avaliada nos registros gravados e nas regras atuais. Uma nova partida no FC26, uma nova geração de texto por provedor e a execução das ações administrativas de escrita ficam fora desta verificação. As entregas propostas acima são alterações futuras de produto.

Foram percorridas as **21 entradas do menu** e abertas as fichas de Bradford × Plymouth, Conor Hazard, Plymouth Argyle, EFL League One e da liga simulada 1A Pro League. Em nova abertura isolada, Transferências e Empréstimos exibiram os próprios conteúdos. Também foram conferidas as abas de dados de jogo, rotação, análise de elenco e comparação de temporadas. Em Bradford, o navegador exibiu ambos os percentuais de posse, Sorinola na ficha e o diário ainda presente. As funções de edição foram inventariadas pelo código e pelos controles disponíveis.

## Homologação da prioridade 1 · 28/11/2026

A Comissão abre no snapshot do cabeçalho e informa o ID e a data do corte. A navegação confere carreira, snapshot e versão da renderização antes de aplicar respostas ou erros. Recordes e cronologia usam fontes automáticas disponíveis até o corte. O cache automático da Comissão exige escopo esportivo e rejeita entradas com diário ou respostas do treinador.

A verificação usou a carreira 1 do Plymouth no workspace ARGILA. O banco ativo foi aberto em modo de leitura para obter a cópia temporária usada pelo servidor e pelo Chrome headless. O monitor de captura ficou parado e os pedidos HTTP de escrita foram bloqueados.

| Corte | Posse média do Plymouth | Jogos cobertos na temporada | Jogos cobertos em março |
| --- | ---: | ---: | ---: |
| 113 · 20/03/2026 | 46,00% | 1/55 | 1/3 |
| 119 · 29/03/2026 | 47,25% | 4/58 | 4/6 |

- Na sequência 113 → 119 → 113, o ID, a média e a cobertura exibidos pela Comissão acompanharam as três seleções. Na Rotação do 119, a leitura por clube foi 46% contra Stevenage, 44% contra Huddersfield, 58% fora contra Wycombe e 41% fora contra Bradford.
- O relatório temporal e a visão consolidada mostraram 4/58 na temporada. O Markdown de março no 119 registrou 47,25% em 4/6. No 113, o CSV e o PNG do consolidado trouxeram 46% em 1/55.
- Com a consulta de Dados históricos pendente, abriu-se Transferências. Depois de entregar a resposta pendente, o título, o caminho de navegação e as listas de entradas e saídas permaneceram os de Transferências.
- O relato com contexto do treinador do fixture 206344 permaneceu no cache do snapshot 65. A consulta automática desse escopo retornou `missing`. A cronologia do 119 tinha 256 eventos automáticos, incluindo 58 partidas.

Para reproduzir as regressões, execute `python -m unittest discover -s tests` e `node --test frontend/tests/selection.test.cjs` na raiz. As regras de posse por recorte estão nos [relatórios](monthly-reports.md) e na [Rotação](plano-evolucao-2026-11-10/p08-rotacao-modelo-jogo.md).

### Navegação entre as quatro telas · 29/11/2026

O seletor de corte dentro de Relatórios agora atualiza o cabeçalho. A temporada do relatório vem do snapshot da carreira ativa, e escolher outra temporada no painel seleciona o snapshot mais recente dela. A posse na ficha de partida identifica o arquivo da carreira como origem.

No Chrome, com uma cópia do Plymouth, a seleção 119 → 113 dentro de Relatórios abriu março com 1/3 e permitiu abrir Stevenage pelo próprio mês. A ficha exibiu 46% para o Plymouth e 54% para o Stevenage. A Comissão e a Rotação abriram no 113 com 1/55. O link da Rotação também abriu Stevenage no 113 com a origem da posse identificada. Ao voltar a Relatórios, março continuava selecionado. Escolher o 119 no painel e abrir Bradford exibiu 59% para o Bradford e 41% para o Plymouth, com 4/6 no relatório de março.

### Entrega 2 · Abrir pelo futebol · 29/11/2026

A ficha da partida abre com o placar, os indicadores e as atuações. O jogador abre em **Resumo**, com a última atuação registrada quando disponível. O histórico comparável da equipe vem dos jogos anteriores ao confronto no corte selecionado. Atuações sem vínculo com uma das equipes ficam no grupo **Equipe não identificada**.

No Chrome, em cópia da carreira com o provedor desligado, abrir Bradford 0 × 1 Plymouth e expandir Matthew Sorinola gerou **zero consultas à Comissão**. A ficha distingue o histórico da carreira (**90 min, nota 8,0, lateral-direito**) do MatchStats (**91 min, nota 8,1**). Pedir a análise individual consultou apenas o escopo dessa atuação. O link do atleta abriu em Resumo. A ficha básica do jogo 305786 apresentou o placar de 4 × 0 e 16 atuações.

Os botões de análise reutilizam o relatório compatível ou solicitam uma leitura do escopo escolhido. Diário e perguntas saíram das fichas esportivas. O lote retroativo continua disponível por ação explícita na Comissão. [Funcionamento dos relatórios](comissao-tecnica-atlas.md) · [Testes de navegação e leitura sob demanda](../frontend/tests/selection.test.cjs)

### Entrega 3 · Conectar o histórico · 29/11/2026

Em **Relatórios**, escolha um mês e abra um adversário na lista de partidas. Na ficha do jogo, expanda uma atuação e clique no nome do atleta para abrir o **Resumo**. O primeiro **Voltar** recupera a equipe, a atuação expandida e a posição na ficha. O segundo recupera o período, a busca por atleta, os painéis abertos e a posição no relatório. As setas do Atlas guardam o corte de cada visita enquanto a carreira está aberta. Trocar de carreira inicia outro histórico.

Na **Agenda**, a ficha de um jogo futuro traz os confrontos já concluídos entre os dois clubes que constam no calendário do corte. Para jogos do clube gerenciado, mostra também os últimos cinco resultados disponíveis e a escalação gravada com a data do save. A escalação pode ser consultada antes de jogar. A participação individual observada pertence ao pós-jogo, com a cobertura identificada separadamente para cada clube.

Na carreira do Plymouth, o corte de 29/03/2026 liga o pré-jogo de 01/04 a **Bolton 0 × 7 Plymouth** (09/08/2025) e **Plymouth 5 × 2 Bolton** (12/11/2025). O save de 29/03 registra 11 titulares, sete jogadores no banco e 14 reservas. Em Wycombe e Bradford, há participação de 16 atletas do Plymouth em cada partida. O outro lado aparece como **Sem registro**.

No **Elenco**, a ausência de predefinição no corte, uma folha sem predefinições e um XI incompleto têm indicações próprias. Na **Linha do tempo**, o feed informa a data da captura, a categoria, o código e a contagem que o save fornece. No corte de 20/03, não havia feed nem predefinições. Com os dados disponíveis nesta verificação para 29/03, havia dez predefinições e 135 ocorrências no feed, agrupadas por código.

No Chrome, em cópia da carreira ARGILA e com escritas HTTP bloqueadas, a jornada **março → Wycombe → Matthew Sorinola** recuperou a atuação aberta e o foco no atleta na primeira volta. A segunda recuperou a busca por Sorinola, a linha filtrada e o foco em Wycombe. A posição de rolagem coincidiu nas duas voltas. O confronto de novembro contra o Bolton abriu no mesmo corte 119. Esses percursos fizeram zero consultas à Comissão.

As regressões cobrem os dois mandos, a exclusão de jogos posteriores ao corte, os estados de cobertura e o percurso de ida e volta. [Pré-jogo](../tests/test_pre_match_history.py) · [Navegação e fontes](../frontend/tests/selection.test.cjs)

### Entrega 4 · Simplificar o menu e as comparações · 30/11/2026

O menu exibe **Início**, **Partidas**, **Elenco**, **Desempenho** e **Temporada**. A área ativa mostra seus próprios destinos. **Dados** agrupa importações, snapshots, arquivos e configuração. Em janela estreita, o botão **Menu** abre a navegação e Esc devolve o foco a ele. O Início abre diretamente o próximo jogo, a última partida e o relatório do mês do corte.

Em **Elenco → Comparar jogadores**, a comparação reúne perfil no corte, estatísticas por fundamento, indicadores derivados e regularidade de notas. O padrão inclui todas as atuações e valores por 90 minutos, com opção Total. Amostras pequenas ficam sinalizadas e continuam visíveis. Mês e competição definem o resumo geral; posição observada, utilização e divisão do adversário definem as atuações filtradas.

O cabeçalho concentra a cobertura padrão de cada jogador; o painel completo mantém componentes, partidas e limitações de cada métrica. Diferenças são neutras, calculadas antes do arredondamento, com percentuais em pontos percentuais e relativas somente quando válidas. Perfil financeiro e evolução respeitam o corte. Filtros, modo, painéis e seleção são preservados na navegação. As regras de agregação, fontes e campos indisponíveis estão em [Comparação de jogadores](player-comparison.md).

A ficha individual oferece a leitura assistida na aba **Análise**. A Comissão coletiva fica em **Desempenho**, com os relatórios sob demanda. O expansível da **Base** mostra até duas observações datadas de GER/POT e liga a primeira atuação profissional registrada quando os minutos e o vínculo de partida estão disponíveis. A leitura assistida pode ser pedida abaixo dessa trajetória.

No corte de 13/04 do Plymouth, Lorent Tolaj e Bim Pepple tiveram amostra na mesma posição de centroavante ao comparar a temporada. Ao selecionar abril, as atuações continuaram abertas para consulta e as taxas ficaram sem valor, com um jogo elegível de cada lado. O Chrome confirmou os atalhos, a navegação estreita, a volta ao ponto da atuação e a preservação do mês. [Regras da comparação](../atlas/player_comparison.py) · [Regressões de cobertura](../tests/test_player_comparison.py)

### Entrega 5 · Medir a utilidade da leitura assistida · 30/11/2026

Na carreira do Plymouth, a amostra reúne cinco relatórios salvos da versão 37 e um jogo com placar e sem MatchStats. Cada relatório foi revalidado com as mesmas fontes que recebeu na geração. A revisão de utilidade conferiu se a frase põe uma métrica em perspectiva, se essa comparação já aparece na ficha e se a amostra sustenta a conclusão.

| Caso | Corte | Frases de IA aceitas na revalidação | O que a leitura acrescenta |
| --- | ---: | ---: | --- |
| Bradford 0 × 1 Plymouth, fora | 119 | 4/4 | Destaca 3 finalizações no alvo ante 7,4 nas cinco anteriores. É uma boa chamada para a tabela já disponível. O volume de desarmes, por si só, tem alcance descritivo. |
| Plymouth 1 × 0 Stevenage, em casa | 113 | 2/2 | Coloca o xG de 0,932 em perspectiva diante de 4,537 nas cinco anteriores. A posição do rival já é fornecida pelo contexto de competição. |
| Conor Hazard contra o Bradford | 119 | 3/3 | Reúne 1 chute do rival no alvo, 1 defesa e 0 gols sofridos. A comparação de passe usa quatro tentativas, e o relatório repete esse dado em outra frase. |
| Jamie Paterson contra o Reading, 24 min | 77 | 2/3 | O passe sob pressão tem duas tentativas. Atribuir ações ao terço final excede o que o jogo exportou e passou a ser filtrado. |
| Ibraim Bucuane, Base | 121 | 2/2 | O relatório repete os limites de cobertura e sugere um teste genérico. Posição cadastrada, GER e POT já estão no resumo automático. |
| Plymouth 4 × 0 Huddersfield, Vertu Trophy | 119 | Resumo automático | O placar resolve a leitura básica. O jogo carece de MatchStats elegível para comparar desempenho. |

Das 14 frases de IA preservadas no cache, 13 passaram pelas checagens atuais. O relatório de origem rotulou 11 delas como fatos e duas como interpretações. Esse resultado mede a validação das fontes da amostra. A revisão qualitativa encontrou valor principalmente em destacar desvios já calculados pelo Atlas e reunir as métricas do goleiro e do adversário. Cobertura de poucos minutos ou da Base pede uma leitura mais curta. Outras 14 frases já tinham sido filtradas na geração original. O cache antigo guardou seus textos e motivos, sem as referências originais necessárias para revalidá-las. Novas rejeições guardam esse vínculo quando a referência vem na resposta.

No cartão da Comissão, fontes com seção correspondente abrem o placar, os indicadores, a comparação histórica, a cobertura, a atuação do atleta ou a trajetória na Base. A identificação da fonte e o corte acompanham a consulta. **Cobertura e validação** reúne as limitações e os números disponíveis. Se o provedor estiver indisponível, o pedido mostra o resumo calculado pelo Atlas quando há dados para ele.

No Chrome, abrir Bradford e expandir Hazard fez zero consultas à Comissão. Depois de pedir a leitura salva, as referências abriram a atuação do próprio Hazard e a comparação da partida no corte 119. Com o provedor simulado como indisponível, pedir a leitura de Huddersfield mostrou o 4 × 0 pelo resumo automático e o link voltou ao placar no mesmo corte. A verificação usou um servidor de teste local e abriu o banco em modo de leitura.

Para reproduzir a amostra, execute `python -m scripts.audit_commission_reports --db <banco-do-workspace> --career-id 1 --plymouth-sample` na raiz. O comando usa a base em leitura. Se o cache substituir um relatório, identifica o registro faltante pelo hash. A medição usa a carreira e o cache disponíveis, sem nova geração. [Auditoria reproduzível](../scripts/audit_commission_reports.py) · [Regras da Comissão](comissao-tecnica-atlas.md)

### UX-03 · Manutenção de movimentos em Dados · 03/12/2026

O inventário dos acessos legados encontrou editores duplicados em Transferências
e Empréstimos, além da administração já existente em Dados → Dados históricos.
As duas jornadas de leitura deixam de oferecer inclusão/edição/exclusão manual
e não consultam `/manual-data` para abrir um editor. A manutenção de movimentos
permanece no painel existente **Transfers & loans**, sem novo formulário,
alteração de API ou exclusão de registros. Foram removidos o editor duplicado,
seus handlers e o estado que não era mais utilizado.

Os históricos continuam apresentando movimentos manuais com o rótulo Manual,
além dos importados/derivados; valores conhecidos e desconhecidos conservam a
mesma agregação de histórico. Esta mudança de navegação não redefine fontes ou
totais. As análises esportivas automáticas continuam com sua exclusão explícita
de contexto manual. A regressão existente de Recordes/Cronologia injeta 100 gols
manuais contra dois importados e mantém dois no recorde, nenhuma transferência
manual e apenas o snapshot na cronologia; o registro legado continua no banco.
Isso comprova esse contrato, não paridade universal de todos os consumidores.

| Acesso identificado | Estado neste recorte | Diferença restante |
| --- | --- | --- |
| Dados → Dados históricos | Administração existente de temporadas, competições, estatísticas, movimentos, classificação e backup preservada | Não excluir tabelas ou acervo; contratos manuais continuam disponíveis |
| Transferências / Empréstimos | Leitura dos históricos e filtros preservada; manutenção removida dessas rotas | Percurso real até Dados e volta conferido no corte 120; a espera dos GETs permanece em PERF-03 |
| Perfil → Estatísticas / Evolução | Leitura de séries/fontes preservada; manutenção deslocada para Dados no recorte de 03/12 | Estatísticas no editor existente; evolução com temporadas importadas/manuais e vínculo explícito do jogador |
| Relatórios → Prêmios / nota da temporada | Leitura preservada; manutenção deslocada para Dados no recorte de 04/12 | Temporada administrativa explícita, bloqueio de prêmios e avaliações automáticas separadas |
| Clube → Mídia e nome | Leitura do alias, nome original e nota preservada; formulário deslocado para Dados no recorte abaixo | Manutenção em Dados → Dados históricos → Club names; APIs e fatos importados preservados |

Três regressões novas verificam os movimentos ainda visíveis sem controles de
manutenção, ausência de consulta manual mesmo com estado de editor antigo e
continuidade do editor em Dados. Passaram 49 testes frontend, build TypeScript
estrito e paridade do bundle. Os testes usam ambiente simulado.

Na cópia real ARGILA, carreira 1, corte 120 (29/03/2026, opção `#2`),
Transferências mostrou 13 entradas e três saídas e Empréstimos mostrou três
entradas/cinco saídas do clube. Nenhuma das páginas exibiu Add historical,
Edit ou Delete. Dados → Dados históricos abriu a temporada existente; sua aba
Transfers & loans manteve o botão Add transfer or loan. O formulário existente
foi aberto e cancelado, sem preenchimento/submissão; o banco manteve zero
transações manuais. Voltar retornou ao Início com a carreira e o corte 120
preservados. Console sem erros; a aba temporária foi encerrada.

Essa conferência encontrou esperas reais de 110,028 s em Transferências,
57,146 s em Empréstimos e 184,330 s no painel histórico. [PERF-03](atlas-read-performance.md#perf-03--movimentos-e-referências-administrativas)
registra os limites, as diferenças restantes e o ajuste das referências, após
o qual o painel abriu em 3,478 s no mesmo corte. Não foi aplicado cache novo.
Os arquivos baixados pelo coletor e conferidos estão em
`artifacts/perf01-2026-12-03/isolated/ux03-browser-before-reference-fix.json` e
`ux03-browser-after-reference-fix.json`, privados e ignorados pelo Git.

UX-03 continua na fila pelas diferenças do perfil, prêmios/nota e alias do
clube acima; não reabrir o editor duplicado nos movimentos.

## UX-02 — Totais dos movimentos e visibilidade · 03/12/2026

O filtro de visibilidade já removia registros das listas na apresentação HTTP,
após a consulta calcular o resumo. Assim, Empréstimos mostrava 1.775 importados
ao lado de uma lista global com 1.709 registros. O desvio também atingia o total
global da API de Transferências: 813 na origem e 764 apresentados.

Nas rotas `/api/snapshots/{id}/loans` e `/transfers`, `summary` passa a contar
as listas efetivamente apresentadas; `sourceSummary` conserva as contagens da
consulta antes do filtro e `summaryScope` declara `visible_records`. As duas
etapas reutilizam as mesmas fórmulas em `server_query_management.py`. A captura
do resumo de origem ocorre antes do filtro existente, que modifica as listas
em memória; não há uma segunda consulta de visibilidade. Nas demais rotas, o
contrato de apresentação não muda.

Entrada/saída usa o universo do clube. Totais por origem usam todo o histórico
global visível da temporada até o corte; a página de Empréstimos explica essa
diferença em PT/EN/ES, independentemente da aba selecionada. `hasComparisonBasis`
continua dependendo dos snapshots observados. Taxa zero continua conhecida e
taxa ausente permanece desconhecida. A alteração não redefine detecção de
movimentos, importação, vínculos ou exclusão de contexto manual das análises
esportivas automáticas.

Na cópia real isolada de ARGILA, carreira 1, corte 120, temporada 2025/26:

| Histórico | Total visível com filtro ligado | Total de origem | Entradas/saídas do clube |
| --- | --- | --- | --- |
| Empréstimos | 1.709 | 1.775 | 3 / 5 |
| Transferências | 764 | 813 | 13 / 3 |

As respostas foram comparadas às anteriores: todos os campos fora de `summary`
e dos dois metadados adicionados permaneceram iguais, incluindo todas as listas
de eventos. No navegador real, o cartão Imported mostrou 1.709, a explicação de
alcance apareceu e All loans concluiu com 1.710 linhas DOM incluindo cabeçalho;
console sem erros. As preferências e o banco de produção não foram alterados.
Com o filtro desligado apenas na cópia, as APIs retornaram 1.775 empréstimos e
813 transferências, com `summary` igual a `sourceSummary` e todos os eventos
antes visíveis preservados. A preferência da cópia foi restaurada byte a byte
em `finally`; não foi acionado o fluxo de gravação que invalida simulações.

Três regressões Python exercitam o apresentador e o filtro real com IDs
controlados: ligado/desligado, registro sem ID, equipes parcialmente ocultas,
taxa zero/ausente, contagem de origem, reapresentação e isolamento de outras
rotas/erros. Três regressões de renderização conferem PT/EN/ES; essas verificações
usam fixtures, separadamente da conferência real acima. Passaram 395 testes
Windows e 395 descobertos no Linux (389 passaram, seis skips esperados), 52
testes frontend e build TypeScript estrito com paridade do bundle.

As respostas reais estão nos arquivos privados e ignorados pelo Git
`artifacts/perf01-2026-12-03/isolated/ux02-{loans,transfers}-{visible,unfiltered}.json`.
UX-02 permanece em homologação pelas demais superfícies do backlog.

## UX-02 — Taxas ausentes, zero e saldo parcial · 03/12/2026

A apresentação de Transferências somava taxas ausentes como zero e mostrava
€0 nas entradas/saídas e +€0 no saldo, mesmo sem nenhuma taxa registrada.
A API já distinguia esses estados: no corte 120 havia 16 movimentações do
clube, com **zero taxas conhecidas e 16 ausentes**. A correção reutiliza os
eventos apresentados de `own`; não altera detecção, fonte, taxas ou resposta
HTTP, nem usa as contagens globais de `sourceSummary` no resumo do clube.

| Evidência apresentada | Valor e estado do resumo |
| --- | --- |
| Nenhuma movimentação registrada | Traço e mensagem específica de ausência de entradas/saídas; saldo sem valor. Não mostra €0 nem cobertura 0/0. |
| Movimentações com todas as taxas ausentes | `Sem registro` nas entradas/saídas e `Indisponível` no saldo, com quantidade de taxas registradas sobre o total. |
| Taxa zero registrada | Continua conhecida: €0 na taxa/subtotal; saldo zero completo pode mostrar +€0. |
| Parte das taxas conhecida | Subtotal identificado como parcial e cobertura explícita; `Saldo parcial` é receita conhecida menos gasto conhecido. Não recebe cor de saldo positivo confirmado. |
| Todas as taxas conhecidas | Total e saldo assinados; zero e saldo negativo preservados. Um lado sem movimentos não impede o saldo das taxas conhecidas do outro. |

Os rótulos, a cobertura, a explicação do saldo e a ausência nas células têm
PT/EN/ES. As notas contam **movimentações**, sem presumir jogadores distintos
quando há mais de um evento da mesma pessoa. A ordenação, as linhas, os clubes,
o seletor de temporada e a manutenção legada em Dados permanecem existentes.
Essa mudança não declara a tradução completa da página; os demais rótulos
continuam na matriz de UX-01.

Na instância isolada real, carreira 1/corte 120, a interface mostrou **13
entradas · 0/13 taxas**, **três saídas · 0/3** e **saldo indisponível · 0/16**.
As células sem taxa mostraram `Sem registro`, com console sem erros. As APIs
dos cortes 120 e 127 foram comparadas integralmente às referências anteriores,
mantendo os hashes canônicos
`bd51063053a9fac6773ed32b49db923e9120ad11d72c666e435ade5a06c8d504` e
`5e85ba7cd3f700654091535712e1568ed7886181d09d827f126cd916c5ac39c4`.
No 127 permanecem 17 taxas ausentes. Banco e preferências de produção não
foram alterados; não se adicionou taxa fictícia à cópia para testar a interface.

Três regressões de renderização integram a resposta ao componente real, uma
por idioma, com seis cenários cada: vazio, totalmente ausente, zeros
registrados, parcial, saldo negativo e apenas um lado com movimentos.
Conservam nomes/linhas e conferem cobertura sobre o universo exibido. Esses
18 cenários usam fixtures; o acervo real dessa conferência só comprova o
caso sem taxas. Passaram **60 testes frontend**, build TypeScript estrito,
paridade do bundle implantado, sintaxe JavaScript e `git diff --check`.

Artefatos privados: `artifacts/ux02-fees-2026-12-03/transfers-{120,127}.json`,
`api-parity-{120,127}.json` e `artifacts/ux02-fees-tests.log`.
A conferência inicial em 390 px também reproduziu conteúdo de 627 px dentro
da área de 390 px, com cartões fora do limite visível. O recorte de UX-01 abaixo
corrige essa contenção. UX-02 mantém as demais superfícies, fontes e provedores
do backlog em homologação.

## UX-01 — Transferências em 390 px · 03/12/2026

A conferência real do resumo de taxas encontrou a página de Transferências
mais larga que a área visível. Com viewport de 390 px, o `main` media 390 px,
mas a coluna de conteúdo tinha 627 px; os cartões tinham 577 px e a parte
direita do cabeçalho ficava fora da tela. As tabelas já possuíam contêiner
de rolagem horizontal, portanto diminuir/remover suas colunas não resolveria
o tamanho da coluna principal.

O CSS passa a aplicar a Transferências o mesmo cabeçalho responsivo que já
existia no relatório de atributos, até 720 px: duas linhas no topo, seletores
flexíveis com largura mínima zero e altura reservada de 110 px. O seletor
anterior de atributos permanece no mesmo grupo. Não muda a navegação, o corte,
os campos ou a largura mínima das tabelas. O conteúdo deixa de herdar a largura
excedente do cabeçalho; apenas a tabela rola quando suas colunas não cabem.

Após recarregar os assets e retornar à carreira 1/corte 120:

| Viewport | Conteúdo visível / largura de rolagem | Resultado observado |
| --- | --- | --- |
| 390 px | 375 / 375 px | Os 15 px restantes são a barra vertical. Seletor do corte, filtro de temporada e três cartões inteiros dentro da largura visível. |
| 720 px | 705 / 705 px | Conteúdo contido também no limite do breakpoint. |
| 1280 px, largura padrão restaurada | 1050 / 1050 px | Layout normal preservado, sem excesso horizontal do conteúdo. |

Em 390 px, as tabelas mantiveram 980 px de colunas em um contêiner de 325 px.
A rolagem horizontal real da primeira tabela mudou `scrollLeft` de zero para
655 px, sem alargar o conteúdo principal. O resumo conservou 13 entradas,
três saídas e zero taxas conhecidas sobre 16; mensagens e células de ausência
continuaram visíveis. Console sem erros. A medição usa geometria DOM e inspeção
visual do navegador real; não é um tempo de renderização nem teste de todas
as páginas. O override de viewport foi restaurado e a aba temporária fechada.

Este recorte entrega a contenção de Transferências. UX-01 permanece aberto
para a matriz das demais rotas, foco/teclado, estados de erro e idiomas. A
tradução completa do cabeçalho/tabelas dessa página também não foi declarada
concluída pela correção dos estados financeiros de UX-02.


### UX-03 · Manutenção do perfil em Dados · 03/12/2026

As abas Estatísticas e Evolução do perfil passam a apresentar os históricos sem formulários de manutenção. Estatísticas manuais continuam administradas pelo editor existente em **Dados → Dados históricos → Player statistics**. O formulário de evolução foi deslocado para **Dados → Dados históricos → Development**, disponível também quando ainda não há temporada manual. Nenhum registro ou tabela foi apagado; fontes e séries de leitura do perfil permanecem separadas e preservadas.

O mesmo resolvedor de temporadas do antigo editor do perfil fornece `developmentSeasons` no GET de Dados, reunindo temporadas importadas e manuais. A leitura não cria overlay. O POST existente conserva as seleções `snapshot:<índice>:<ano>` e `manual:<id>` e cria overlay somente ao salvar, conforme o contrato anterior. A administração de evolução abrange toda a carreira e declara essa abrangência; não representa o corte global como filtro das entradas manuais. O seletor lateral de temporada fica restrito às demais abas para não sugerir uma filtragem inexistente.

Foram reutilizados formulário, edição, exclusão confirmada, atalhos e preferências; a busca de jogadores foi reaproveitada para escolher explicitamente o atleta. O ID é obrigatório antes do POST, os valores GER/POT começam vazios e Limpar retira jogador, ID e valores. Editar repõe o ID original e a temporada do registro. Jogadores presentes somente em pontos manuais de evolução também ficam pesquisáveis por nome/ID, com a mesma fonte Manual; o alias `player_ea_id` legado é preservado e `ea_player_id` permite ao seletor usar o vínculo. Nomes sem vínculo continuam aceitos nas outras famílias que já os suportam, mas não em evolução.

A conferência real identificou uma dependência: a busca administrativa demorou mais de 30 s na cópia de 22,26 GB. Ela ordenava metadados de todas as observações. O ajuste reaproveita o padrão já existente de referências compactas: ordenar snapshot/ID pelo `import_sequence`, escolher a observação mais recente por jogador e somente então ler nome/posição/clube/GER e aplicar a pesquisa. Mantém atletas que saíram do clube, impede nomes antigos de ressurgirem por filtro antecipado e não adiciona índice ou cache.

Testes executáveis em `test_manual_development_admin.py`, `test_data_history_reconciliation.py` e `selection.test.cjs` cobrem temporadas importadas antes de overlay, histórico manual, edição/exclusão e isolamento de carreira, busca por observação mais recente, perfil sem manutenção e reuso do POST com ID selecionado. Os ensaios de persistência usam bancos temporários; a cópia real permanece sem submissão de dados manuais.

Passaram **480 testes Windows**, **474 Linux e seis skips esperados**, **78 frontend**, build TypeScript estrito/paridade e sintaxe do bundle. O primeiro commit da dependência de busca, `63a2b6b`, foi conferido separadamente em árvore candidata com os seis testes de reconciliação. [Método e quatro pesquisas reais](atlas-read-performance.md#ux-03--busca-administrativa-por-referências-compactas--03122026): uma leitura anterior de 119,607 s versus 2,236 s na nova consulta; demais cenários anteriores de 15,515–15,843 s versus 2,199–2,252 s. Os resultados foram preservados integralmente nos quatro casos; não são amostras frias controladas.

Na cópia isolada real, os campos anteriores de `overview` são idênticos aos de `5a6d9e9`; a resposta HTTP conserva esses campos após os mesmos filtros de apresentação, excluída somente a lista operacional de backups da comparação. A adição `developmentSeasons` é igual às escolhas do editor antigo. Mantiveram-se 126 snapshots, uma temporada manual, zero estatísticas/pontos manuais e duas entradas no log de alterações. Os **1.695 caches** da Comissão conservam o SHA-256 `868a1761b8cc38c03c040b0746c0bf29b4caeb9ef348f8e8a97b4885d3197297` antes/depois.

No Chrome real, o perfil de Miloš Stepanović no corte 1 (01/07/2025) manteve Estatísticas, gráficos de Evolução e trajetória da academia sem editores. Em Dados, Development mostrou a escolha 2025/26 importada/manual, a busca por `460006` retornou o atleta, a seleção confirmou o ID e Limpar retirou jogador e valores sem salvar. A busca administrativa usa o histórico da carreira e retornou GER 64, enquanto o perfil no corte inicial possui GER 60; esse contexto administrativo está declarado, sem aplicar o resultado de busca aos fatos históricos. Voltar recuperou a aba Evolução no corte 1. Não houve geração de IA nem submissão de formulários na cópia. A aba temporária e o servidor isolado foram encerrados; não foi coletada nova verificação de console. Artefatos privados em `artifacts/ux03-profile-2026-12-03/` registram respostas, comparação de consultas e hashes.

UX-03 continua aberto para prêmios/nota de temporada e alias do clube. Os formulários legados desta página ainda têm rótulos em inglês; a matriz geral de idiomas permanece em UX-01. Esta entrega não altera a regra de exclusão de contexto manual das análises automáticas nem afirma paridade universal de todos os consumidores.

### UX-03 · Nome do clube em Dados · 03/12/2026

O formulário existente de nome de exibição foi deslocado de **Clube → Media & name** para **Dados → Dados históricos → Club names**. O perfil conserva a mídia, o nome aplicado, o nome original do snapshot, o sinal de personalização e a nota, sem formulário de manutenção. A aplicação global dos aliases permanece nos mesmos contratos; nenhum dado importado foi reescrito.

A administração reutiliza `GET /api/careers/{id}/club-names`, `POST .../save` e `POST .../delete`, preservando campos, payloads e esquema do banco. Somente a seção Club names faz a consulta adicional em Dados. O seletor explícito escolhe o clube, prioriza o clube do corte ao abrir e preserva sua identidade durante a edição; trocar de carreira limpa a seleção. O escopo de personalização é a carreira inteira, informado na própria página, independentemente do snapshot escolhido. As seções Historical seasons e Development continuam acessíveis na navegação existente da administração.

O GET passa a conservar também clubes observados antes e ausentes do último export, com seu último nome/clube de liga observado pelo `import_sequence`. Isso preserva o acesso administrativo a aliases históricos após a retirada do formulário do perfil. A consulta ordena chaves compactas antes dos metadados, sem novo índice/cache. Três regressões com schema real cobrem clube ausente do export mais recente, IDs de snapshots fora da cronologia, outra carreira, salvar/restaurar alias e nota de clube antigo sem mudar `team_states`, e rejeição de clube desconhecido. Persistência real foi exercitada em bancos temporários, não na carreira do usuário.

Salvar mantém `eaTeamId`, `displayName` e `note`; restaurar mantém a confirmação e o payload `eaTeamId`. Os handlers reaproveitados ficam junto da administração, mostram falhas e permitem nova tentativa. Uma resposta atrasada não substitui outra tela nem recarrega outra carreira. A atualização de nomes e seletores após sucesso conserva o comportamento anterior.

Quatro regressões frontend adicionais verificam leitura do alias/nota/mídia no perfil, escolha explícita com escape de HTML, payloads de salvar/restaurar, cancelamento, falha/retry e respostas tardias. **483 testes Windows**, **477 Linux e seis skips esperados**, **82 frontend**, build TypeScript estrito/paridade e sintaxe do bundle aprovados. Os POSTs frontend foram exercitados com respostas controladas nos testes; não se alega gravação/restauração de alias na cópia grande nesta rodada. Os contratos de persistência não foram alterados.

Na cópia isolada real, a API forneceu **724 clubes visíveis**, zero overrides e Plymouth no ID **1929**. Após ampliar a cobertura histórica, o GET completo permaneceu idêntico nesse acervo, com 724 itens e 0,598 s na conferência pontual; não é benchmark controlado nem nova alegação de ganho. No Chrome, corte 1 (01/07/2025), o perfil de Plymouth conservou mídia e nome original sem editor. Dados abriu o formulário para Plymouth; selecionar Pogoń Szczecin atualizou seletor e campo para o ID **110746**. Voltar recuperou a aba de mídia de Plymouth no mesmo corte. Nenhum formulário foi submetido, nenhuma personalização foi criada e nenhuma geração de IA foi acionada. A aba temporária e o servidor isolado foram encerrados. Console e matriz de idiomas/viewport não foram novamente homologados; os rótulos legados em inglês permanecem em UX-01.

Contagens e hashes de `team_name_overrides` (zero), `manual_change_log` (duas entradas), `manual_player_development` (zero) e cache da Comissão (**1.695 entradas**, SHA-256 `868a1761b8cc38c03c040b0746c0bf29b4caeb9ef348f8e8a97b4885d3197297`) permaneceram iguais antes/depois. Evidências privadas em `artifacts/ux03-club-names-2026-12-03/` e log frontend `artifacts/ux03-club-names-frontend.log`.

**Diferença restante de UX-03:** prêmios e nota da temporada. O editor de nomes não precisa ser reconstruído nem recolocado no perfil.

### UX-03 · Contrato administrativo de prêmios e nota · 04/12/2026

O GET existente `/api/careers/{id}/manual-data` acrescenta quatro campos para reutilizar a manutenção de prêmios e nota: `reportSeasons`, `seasonAwards`, `seasonReports` e `awardCategories`. Os campos anteriores permanecem iguais. A leitura é da carreira inteira, independente do corte global; não cria temporada manual ou overlay, não altera snapshot e não gera IA.

`reportSeasons` reaproveita o resolvedor de temporadas importadas/manuais e preserva todos os IDs manuais legados, inclusive temporadas distintas com o mesmo ano. Cada opção tem `selection_value` (`snapshot:<índice>:<ano>` ou `manual:<id>`), `awardsAllowed` e `awardsReason`. O sinal de bloqueio chama a mesma regra `_season_awards_allowed` usada pelo POST de prêmios, considerando as observações atuais da carreira. Essa mudança não amplia a homologação de fechamento em formatos distintos de FUT-04.

`seasonAwards` conserva ID, categoria, nome, jogador, vínculo de transferência e motivo, com identificação de fonte manual e campos da transferência relacionada; `seasonReports` conserva a nota por `manual_season_id`. Categorias continuam definidas pela mesma tabela de opções do serviço. Registros de outras carreiras ficam fora da resposta. A manutenção usa os POSTs já existentes: `manual-data/awards/save`, `awards/delete` e `season-report/save`, com `seasonId` para uma temporada manual explícita ou `seasonIndex` para uma importada sem overlay. O esquema de persistência e os payloads antigos continuam disponíveis.

Quatro testes dirigidos em `tests/test_manual_season_review.py` verificam leitura sem criar overlay, bloqueio da temporada atual com rollback, nota editável antes do fechamento, editar/excluir prêmio preservando a nota, isolamento de carreira e temporadas legadas distintas do mesmo ano. Os ensaios usam bancos temporários com o schema real e gravações efetivas; não são gravações na carreira do usuário. A interface é reconciliada no recorte seguinte.

### UX-03 · Prêmios e nota em Dados — entrega do recorte · 04/12/2026

**Dados → Dados históricos → Season review & awards** reúne o formulário de prêmio existente e a nota da temporada. Relatórios mantém a nota para leitura e os cartões de prêmio manual separados da avaliação automática, sem formulários, botões de edição/exclusão ou conversão para prêmio manual. O antigo botão de cópia automática não tinha handler; sua retirada não elimina um fluxo de gravação implementado. Não foram alterados cálculos esportivos, prêmios automáticos, exportações ou a exclusão de contexto manual das análises.

O editor administrativo declara o escopo da carreira inteira e exige escolher a temporada. Cada POST usa o `seasonId`/`seasonIndex` dessa escolha, capturado ao vincular o formulário, em vez da temporada do snapshot global usada pelo handler antigo. Após criar um overlay, a escolha importada é reconciliada pelo índice/ano e não salta para a temporada do corte. Trocar de carreira limpa a seleção; uma resposta tardia não renderiza o resultado sobre outra carreira.

Foram reaproveitados formulário, categorias, escolha de transferência, motivo, confirmação de exclusão e persistência. A busca de jogadores já existente substitui o seletor limitado e conserva a possibilidade contratual de nome manual. Editar repõe ID, categoria personalizada, jogador, vínculo e motivo; Limpar retira esses valores. Um vínculo legado com transferência de outra temporada da mesma carreira permanece nas opções. Prêmios ficam sem controles de criação/edição quando a mesma regra do servidor informa bloqueio; registros legados continuam legíveis na administração. A nota permanece editável antes do fechamento. Falha de API mostra mensagem e permite nova tentativa; Ctrl+Enter reutiliza o atalho existente. Seletor e campos usam as classes de formulário já distribuídas.

**Validação observada:** 487 testes Windows, 481 Linux e seis skips esperados, 86 frontend, build TypeScript estrito/paridade, sintaxe JavaScript e whitespace. Quatro regressões frontend novas cobrem relatórios sem manutenção, prêmio/nota antigos com escape e quebras de linha, vínculo legado, temporada diferente do corte, reconciliação de overlay, bloqueio, editar/limpar/salvar/excluir, cancelamento, erro/retry e resposta tardia. Os quatro testes de persistência do contrato usam bancos temporários; não são substitutos de uma gravação na cópia grande.

Na cópia real Plymouth, a leitura bruta e a resposta HTTP de Dados conservaram todos os campos anteriores após retirar somente as quatro adições; na comparação HTTP, a lista operacional de backups foi excluída como campo de ambiente. O **relatório de temporada do corte 127 permaneceu integralmente idêntico** à resposta conferida em FUT-04, sem exclusão de campos. A nota já existente tem 84 caracteres; não havia prêmio manual. No Chrome, a nota apareceu somente para leitura no relatório e com o mesmo texto no editor de Dados. Os seis prêmios automáticos permaneceram separados, incluindo Tolaj com 64 gols e Velupillay com 26 assistências. A busca vinculou Tolaj ao ID 266886; Limpar retirou a seleção e preservou a nota. Voltar recuperou Prêmios no corte 127 (28/06/2026). Os controles finais de temporada/nota foram inspecionados com os estilos existentes.

Nenhum formulário foi submetido na cópia real e nenhuma geração de IA foi acionada. Permaneceram iguais as contagens e hashes de temporadas manuais (uma), prêmios (zero), notas (uma), log manual (duas entradas), aliases (zero) e **1.695 caches da Comissão**, SHA-256 `868a1761b8cc38c03c040b0746c0bf29b4caeb9ef348f8e8a97b4885d3197297`. A aba temporária e o servidor isolado foram encerrados. Evidências privadas em `artifacts/ux03-season-review-2026-12-04/` e log `artifacts/ux03-season-review-frontend.log`.

UX-03 fica **entregue neste recorte**, somando movimentos, perfil, nomes de clubes, prêmios e nota em Dados, com contratos e acervo preservados. Tradução completa dos rótulos legados, matriz de largura, teclado/foco e estados gerais continuam em UX-01/02. Outros formatos de fechamento seguem em FUT-04; esta entrega não libera geração histórica, importa dados nem homologa gravações de prêmio na carreira do usuário.


### UX-02 · Importações, instantes e estados indisponíveis · 04/12/2026

Na cópia isolada Plymouth, **Dados → Importações** foi inspecionada no Chrome
em português, carreira 1/corte 127. O corpo ainda mostrava `Import log`,
`Career date` e outros rótulos em inglês. O horário do primeiro evento aparecia
como `2026-12-01T21:46:59Z`. Essa é a reprodução visual **anterior** à correção;
a recarga para conferir o resultado foi interrompida pelo usuário com Esc.
A verificação visual posterior continua pendente.

A página existente em [views_history.ts](../frontend/src/views_history.ts) agora
localiza seus textos em PT/EN/ES, incluindo contagens, notas de escopo e os
rótulos dos controles administrativos. Códigos, mensagens de eventos, IDs e
pastas continuam sendo dados de origem, com escape, sem tradução inventada.
São preservados os seletores e handlers de verificar arquivos, diagnosticar
capturas e redefinir a carreira. Esses controles não foram acionados nesta
validação; a tradução da página não homologa diálogos destrutivos ou seus
fluxos. Não houve mudança de endpoints, importação ou lógica de reset.

O escopo fica explícito: a página mostra a **operação atual do workspace**, não
um histórico limitado ao snapshot selecionado. A data da carreira conserva
seu produtor e sua origem (`snapshot`/`transfer_pulse`). Uma resposta tardia
não substitui outra tela nem seu relógio, e a renderização não altera os IDs
de carreira/snapshot selecionados.

A formatação separa datas de calendário de instantes operacionais:

- `dateText` continua tratando datas da carreira sem deslocar o dia.
- `timestampDate`, `dateTimeText` e `dateTimeCell`, em
  [core.ts](../frontend/src/core.ts), reconhecem instantes com `Z` ou offset
  explícito e exibem data, hora, segundos e **fuso local**.
- O ISO original permanece em `datetime`/`title`, e a ordenação usa o instante
  numérico, inclusive época zero, sem ordenar pelo texto localizado.
- Valor sem fuso, ano isolado ou data inválida permanece original e escapado;
  não recebe uma zona presumida nem normalização de fevereiro para março.
- Contagens indisponíveis mostram `–` e informação indisponível; zero registrado
  continua zero. A ausência do relógio ou da contagem não afirma que não houve
  pulsos, exports ou partidas pendentes.

### Evidência automatizada do recorte de Importações

A candidata foi construída sobre HEAD com somente os fontes da etapa e o bundle
correspondente. Passaram **93 testes frontend**, build TypeScript estrito,
paridade do bundle e sintaxe JavaScript, com o Node Windows existente. Sete
regressões novas cobrem instantes/calendário em `America/Sao_Paulo`, UTC e
`Pacific/Kiritimati`, virada do ano, offsets e frações, calendário inválido,
escape, ordenação numérica, três idiomas, zero/ausência, seletores existentes
e resposta atrasada. Os cenários usam DOM controlado, não um navegador real.

As respostas integrais de `/api/imports` e `/api/careers/1/clock` foram iguais
antes/depois. São **165 eventos**, nenhum pulso, relógio do snapshot 127 e,
no status da mesma cópia, 68 exports MatchStats, 64 vinculados e quatro sem
vínculo. Não interpretar a contagem de vínculo como garantia de detalhe
completo. Na VM mínima, os 165 horários foram reconhecidos em cada idioma;
com carreira 1/snapshot **120** selecionado, o relógio operacional continuou
identificado como **127**, sem alterar a seleção.

Para o instante real `2026-12-01T21:46:59Z`, com o fuso da VM fixado em
`America/Sao_Paulo`, as saídas foram:

| Idioma | Saída da VM, não inspeção visual |
| --- | --- |
| PT | `01/12/2026, 18:46:59 BRT` |
| EN | `01/12/2026, 18:46:59 GMT-3` |
| ES | `01/12/2026, 18:46:59 GMT-3` |

A VM preservou mensagens/IDs dos 165 registros e fez somente os dois GETs
esperados. O widget de diagnóstico não foi exercitado nesse DOM mínimo;
conserva as regressões existentes e a consulta sob demanda. Permaneceram os
126 snapshots e **1.695 caches da Comissão**, com SHA-256 integral
`868a1761b8cc38c03c040b0746c0bf29b4caeb9ef348f8e8a97b4885d3197297`.
O servidor isolado foi encerrado graciosamente. Não houve novos comandos
na interface após Esc nem fechamento automatizado da aba nesse momento.

Artefatos privados em `artifacts/ux-imports-2026-12-04/`: JSONs antes/depois,
HTMLs renderizados em memória, `real-render-validation.json`, estado da
validação visual, preservação e log da bateria. **UX-01/02 continuam em
homologação:** faltam a inspeção visual pós-ajuste, larguras, foco/teclado,
ordenação real e percursos de ida/volta nos idiomas. Não contabilizar esses
HTMLs como nova visita de interface ou validação de layout. Estados/fontes
nas demais superfícies e diálogos legados continuam no backlog.


### UX-02 · Linha do tempo, datas e precisão · 04/12/2026

A Linha do tempo fixava os nomes dos meses em inglês e tratava qualquer precisão
fora de `estimated`, `snapshot` e `manual` como `exact`, com selo positivo. A
superfície agora traduz cabeçalho, filtros, tipos, links, fontes derivadas e
precisão em PT/EN/ES. Os títulos e descrições recebidos permanecem literais;
nomes de arquivos e fontes desconhecidas são preservados, com o valor original
no `title`. Não há tradução inferida de conteúdo do jogo.

Em [views_history.ts](../frontend/src/views_history.ts), os dias da carreira
reutilizam o validador existente `timestampDate` com UTC explícito e formatação
no mesmo fuso. Só `YYYY-MM-DD` válido gera `<time datetime>` ou grupo mensal;
data inválida/ausente gera “Data indisponível”, sem normalização de 29/02 em ano
não bissexto nem transformação de instante operacional em dia da carreira.
Precisão ausente ou desconhecida permanece “Precisão indisponível”; `exact`
requer também dia válido para o selo de data registrada. Observação entre
snapshots, estimativa e legado manual mantêm seus rótulos próprios. O resumo
continua usando as contagens da API, sem recálculo de fatos no navegador.

A busca aceita também o tipo traduzido. Os códigos dos filtros, o endpoint,
a ordem dos eventos, os vínculos e a seleção de carreira/corte são mantidos.
Os controles recebem nome acessível, e uma resposta tardia continua impedida
de substituir a tela atual.

Validação na árvore candidata isolada:

- **109 testes frontend aprovados**, seis novos cenários: três idiomas,
  ausências/valores inválidos/escape, três fusos e filtros/resposta tardia.
- **TypeScript estrito e paridade do bundle aprovados**. O bundle versionado
  acompanha a fonte, sem dependência nova.
- **Seis respostas HTTP completas estáveis**: duas leituras em cada corte
  7/120/127 da cópia consistente, com 55/257/279 eventos. Somente leitura,
  sem geração; servidor temporário encerrado. Backend e contrato JSON iguais.
- **18 renderizações em VM**: três cortes × três idiomas × dois fusos
  (`America/Sao_Paulo` e `Pacific/Kiritimati`), todos os eventos/títulos/fontes
  presentes, controles vinculados e carreira/corte preservados.
- Tamanho/mtime do banco original, 1.695 relatórios em cache, 24 marcadores,
  vínculos de mídia e preferências preservados por hashes.

Evidências locais em `artifacts/ux02-chronology-2026-12-04/`, especialmente
`real-api-validation.json`, `real-render-validation.json`,
`candidate-frontend-tests.log` e `candidate-build-check.log`. Dados privados e
HTMLs do ensaio não integram o commit.

A VM não valida layout, teclado ou navegação real; a homologação visual segue
pendente após o Esc. Os rótulos respeitam a precisão recebida; a correção do
fallback no backend está registrada no recorte seguinte. A localização dos
títulos/descrições gerados está registrada em “Textos estruturados dos eventos”. Nenhuma ação de interface,
reinício ou alteração do banco ativo foi realizada.


### UX-02 · Data ausente na origem da cronologia · 04/12/2026

O produtor `_chronology` substituía qualquer data vazia pelo dia do snapshot
selecionado, preservando `precision="exact"` em empréstimos, partidas e marcas.
A estimativa de entrada na base também tratava meses ausentes como zero. A
correção mantém o evento e seus vínculos, mas não atribui um dia não comprovado.

Contrato implementado em
[server_query_history.py](../atlas/server_query_history.py):

- `date` contém somente um dia `YYYY-MM-DD` válido ou `null`. Data vazia,
  impossível, semana ISO ou instante operacional resulta em `null`, sem usar
  o dia da captura como data do evento.
- `precision` é `unknown` quando não há dia válido. `exact`, `snapshot` e
  `estimated` continuam distintos quando há data. `summary.unknown` conta
  esses eventos; as contagens anteriores permanecem com seus nomes e regras.
- Estimativa da base exige meses registrados, inteiros e não negativos,
  reutilizando `nonnegative_integer`. Zero é conhecido; ausência não é zero.
  Calendário/intervalo impossível mantém data desconhecida, sem exceção que
  interrompa os demais eventos. O número registrado permanece em `data`.
- Um contrato sem data de assinatura continua sem gerar evento de assinatura.
  Uma data de contrato presente, mas inválida, mantém o evento com data
  desconhecida. Não se infere assinatura a partir da mera presença do contrato.
- Datas futuras de fim de empréstimo permanecem compromissos registrados,
  sem serem trocadas pelo dia atual. Carreira, corte e ordem conhecida são
  preservados; os eventos sem data ficam no grupo final “Data indisponível”.

O frontend anterior já reconhece `unknown` sem selo positivo. Agora o resumo
mostra a contagem de datas indisponíveis quando `summary.unknown > 0`, em
PT/EN/ES. Respostas legadas sem o campo permanecem neutras; nenhum zero é
inferido para elas. A busca e os links não acrescentam requisições ou geração.

As regressões de [test_chronology_dates.py](../tests/test_chronology_dates.py)
usam o esquema completo: partida/maior vitória/nota sem data, empréstimos com
data ausente ou inválida, ano bissexto e compromisso futuro, zero/ausência/fração/
negativo/intervalo impossível na base, contrato inválido e isolamento de corte/
carreira. A bateria frontend verifica contagem, ausência legada e idiomas.


Evidência desta correção na árvore candidata isolada:

- **684 testes backend Windows aprovados; Linux: 678 aprovados e seis skips**.
  Seis regressões backend novas e nove testes direcionados aprovados antes da
  bateria completa.
- **110 testes frontend aprovados**, incluindo o novo caso de contagem de
  datas desconhecidas e resumo legado nos três idiomas; TypeScript estrito e
  paridade do bundle aprovados.
- **Seis respostas HTTP reais**, duas por corte 7/120/127, comparadas com o
  baseline anterior: os 55/257/279 eventos e todos os campos anteriores são
  integrais iguais; apenas `summary.unknown=0` foi acrescentado. Esses cortes
  não têm data ausente, portanto a correção da ausência é comprovada pelas
  fixtures de regressão, sem alegar ocorrência real desse caso no acervo.
- **18 renderizações em VM** com as respostas novas, três idiomas/dois fusos,
  preservam eventos, títulos, fontes, carreira e corte. Não é homologação visual.
- Origem, 1.695 caches, 24 marcadores, mídia e preferências preservados; conexão
  `mode=ro`/`query_only`, nenhuma geração e servidor temporário encerrado.

Artefatos locais: `artifacts/chronology-dates-2026-12-04/`, com logs Windows/
Linux/frontend/build, `real-api-validation.json` e `real-render-validation.json`.
Não há migração, reparo do banco ou reinício do Atlas. A homologação de layout,
teclado e navegação após o Esc continuam no backlog; a localização dos textos
gerados está registrada no recorte seguinte.


### UX-02 · Textos estruturados dos eventos · 04/12/2026

Os títulos e descrições de eventos produzidos pelo Atlas misturavam alemão e
inglês mesmo com a interface em português. O produtor agora acrescenta
`presentation: {key, values}` a cada evento. O frontend traduz os rótulos e
formata os valores na língua selecionada, sem tentar interpretar frases prontas
ou traduzir nomes capturados. `title` e `description` anteriores continuam na
API; consumidores legados e formatos desconhecidos permanecem compatíveis.

O contrato cobre os onze modelos emitidos por `_chronology`: `snapshot`,
`match`, `contract`, `loan_end`, `youth`, `award`, `squad_arrival`,
`squad_departure`, `development`, `biggest_win` e `best_rating`. Seus valores
vêm das mesmas linhas/variáveis já usadas pelo produtor; não há consulta extra,
cache, geração, migração ou biblioteca nova. Carreira/corte, datas, precisão,
fontes, ordem, vínculos e contagens mantêm o contrato anterior.

Em [views_history.ts](../frontend/src/views_history.ts),
`chronologyEventText` apresenta PT/EN/ES e retorna texto simples: o renderizador
aplica escape uma vez, inclusive em nomes e identificadores. Formato ausente,
desconhecido ou inválido usa os textos legados. A busca considera o texto
traduzido e o anterior, preservando consultas existentes ao mudar de idioma.

Regras observáveis:

- Zero de salário/duração/atributo/placar continua zero; ausência fica “–” ou
  “Não registrado”. Não se usa o `or` dos textos legados para apagar zero.
- Placar parcial mantém resultado genérico; não vira empate. O resultado
  localizado utiliza os gols do clube e do rival já orientados pelo produtor.
- Papéis contratuais seguem o vocabulário do relatório de atributos. O código
  original é preservado; desconhecido não é truncado para papel válido e não
  cria promessa de minutos.
- Empréstimo de entrada/saída usa o vínculo registrado. Entrada/saída do elenco
  não é rebatizada como transferência ou promoção.
- Prêmio mostra o código e a contagem capturados; não se inventa o significado
  do código. Maior vitória/nota são qualificadas pelo recorte capturado, sem
  alegação de recorde absoluto ou de estreia.

Evidências locais em `artifacts/chronology-text-2026-12-04/`: comparação HTTP,
renderizações em VM, logs de testes e conferência do bundle. A homologação
visual após o Esc permanece pendente. O Atlas ativo não foi reiniciado; a
apresentação nova depende do backend atualizado na próxima execução normal.


Validação na candidata isolada deste recorte:

- **685 testes backend Windows aprovados; Linux: 679 aprovados e seis skips**.
  Dez testes direcionados passaram; a regressão nova preserva nomes, zero,
  ausência, códigos de prêmio e todos os dados dos modelos, junto às asserções
  de chegada/saída/evolução no teste de escopo existente.
- **115 testes frontend aprovados**, cinco cenários novos: os onze modelos
  nos três idiomas, formato legado/desconhecido e busca/escape de nomes.
  Cobrem também salário/duração/atributo zero, placar parcial, papel desconhecido
  sem truncamento e resumo neutro para valores ausentes.
- TypeScript estrito, paridade do bundle e matriz de indicadores aprovados.
- **Seis respostas HTTP reais**, duas por corte 7/120/127: ao remover somente
  `presentation`, o JSON inteiro é igual ao baseline da correção de datas,
  com 55/257/279 eventos. Dez modelos aparecem no acervo; `award` foi validado
  com fixture controlada, sem alegar prêmio real nesses cortes.
- **18 renderizações em VM**, três cortes/três idiomas/dois fusos: título e
  descrição localizados, fontes, controles e carreira/corte conferidos.
- Banco de origem somente leitura, tamanho/mtime, 1.695 relatórios, 24 marcadores,
  mídia e preferências preservados; nenhum provedor ou geração acionado e
  servidor temporário encerrado.


### UX-01 · Busca local e retorno na Linha do tempo · 04/12/2026

O campo de busca chamava `render(false)` a cada tecla, refazendo a requisição
de cronologia e substituindo o conteúdo completo. Uma digitação de três etapas
foi reproduzida com **quatro requisições** (carga inicial + três buscas). O
renderizador geral não restaurava o campo/seleção nessa substituição. Além disso,
o histórico guardava corte/rolagem, mas não a consulta e o tipo de evento de
cada visita à Linha do tempo.

[views_history.ts](../frontend/src/views_history.ts) reutiliza a estratégia dos
relatórios temporal e de atributos: renderiza os eventos recebidos uma vez e
filtra localmente com `hidden`, mantendo controles e links montados. A busca
usa os textos traduzidos e legados já existentes, com normalização de acentos;
nenhum dado da fonte é alterado. Eventos, meses sem resultado e estado vazio
são atualizados juntos; o contador visível tem `role=status`/`aria-live=polite`.
O feed da carreira continua separado dos eventos datados.

As regras específicas de `[hidden]` em
[styles.css](../atlas/static/styles.css) mantêm a ocultação mesmo no contêiner
com `display:grid`, sem modificar o comportamento das outras telas. Não há
reconstrução de DOM, chamada de foco, alteração de seleção ou novo GET durante
busca/tipo. Uma ação pertencente a uma renderização superada não muda o estado
da tela atual. Um tipo selecionado permanece no seletor com contagem zero se
não existir nesse corte; o navegador não troca silenciosamente para “Todos”.

[shell.ts](../frontend/src/shell.ts) guarda uma cópia de `{query, type}` na
entrada de histórico, junto ao contexto já existente. Voltar/avançar recupera
os filtros da visita correspondente, corte, rolagem e botão de retorno. Entrada
legada sem filtros usa consulta vazia/todos, sem herdar o filtro de outra visita.
O estado permanece em memória; não se adicionou persistência ou dependência.

Validação na candidata isolada:

- **119 testes frontend aprovados**, quatro novos cenários de interação:
  digitação/acentos/seleção e DOM estável; tipo com zero ocorrências; ação de
  tela superada; duas visitas com filtros/cortes diferentes e voltar/avançar,
  inclusive entrada legada. O teste de filtragem anterior agora confere
  ocultação do card, preservando a fonte carregada.
- **TypeScript estrito e paridade do bundle aprovados**. Backend não alterado
  neste recorte; não se repetiu a suíte de modelos sem mudança correspondente.
- Seis leituras HTTP reais em cortes 7/120/127 e JSON completo igual ao baseline
  anterior, inclusive `presentation`, com **55/257/279 eventos**.
- **18 renderizações em VM**, três cortes × três idiomas × dois fusos:
  contagem por tipo igual à API, busca sem resultado, nome capturado sem acentos
  e limpeza do filtro. Cada percurso manteve uma requisição e uma montagem;
  objetos de controles/seleção e carreira/corte preservados. API e fonte intactas.
- Origem, 1.695 relatórios, 24 marcadores, mídia e preferências preservados por
  hashes; servidor temporário encerrado. Nenhum relatório ou derivado gerado.

Evidências locais: `artifacts/ux01-chronology-filter-2026-12-04/`, com teste de
reprodução anterior, `candidate-tests.log`, `build-check.log`,
`real-api-validation.json`, `prior-api-parity.json` e `real-render-validation.json`.
A VM prova o fluxo e a estabilidade dos objetos, não o comportamento físico de
teclado/IME, foco nativo ou layout. A homologação visual permanece pendente após
o Esc; não houve nova ação de navegador, reinício ou alteração do banco ativo.

## UX-02 — placares parciais e pênaltis nas partidas · 04/12/2026

A tabela da competição usava `Number` diretamente na comparação de placares.
Assim, `2:null` podia destacar o mandante como vencedor, tratando ausência como
zero. A formatação também arredondava um placar fracionário como `1.5` para `2`.
Dois testes reproduziram essas falhas e o estado legado `is_completed="0"`, que
era tratado como concluído por ser uma string não vazia.

A apresentação reutiliza `fixtureScoreValue`, `fixtureResult` e
`fixtureScoreText` em Dashboard, cartões de partidas, lista de resultados/agenda,
detalhe e tabela da competição. Os valores numéricos devem ser inteiros seguros
e não negativos; strings decimais inteiras legadas continuam aceitas, sem coerção
de campos vazios, booleanos, frações, valores não finitos ou notação hexadecimal.
Um componente ausente/inválido permanece `–`; zero válido continua `0`.

Só os estados explícitos `1`/`true`/`"1"` mostram resultado. `0`/`false`/`"0"`
indicam pendência e não exibem placar, agregado ou classificação eliminatória,
mesmo que o payload contenha esses campos. Estado ausente/desconhecido não é
convertido em resultado ou partida agendada: o detalhe mostra indisponibilidade
e não abre a prévia com sugestão de XI. Rótulos existentes de agenda e ausência
são reaproveitados em PT/EN/ES. Corte, identidade, links e resultado do clube
registrado na origem permanecem; não se calcula uma vitória a partir de um par
parcial de placares. Decisão eliminatória explicitamente registrada em jogo
concluído permanece separada do destaque calculado de vencedor pelo placar.

A tabela da competição também lia apenas `penalty_home_score`/`penalty_away_score`,
enquanto a API real entrega `home_penalties`/`away_penalties`. Passa a priorizar
os campos da API, com compatibilidade para os nomes legados. Pênaltis ficam em
nota própria; não são somados ao placar nem geram classificação por inferência.
Zero é preservado e componente ausente não vira zero. O detalhe usa a mesma
validação numérica para a nota de disputa por pênaltis.

Evidência na árvore isolada:

- **129 testes frontend aprovados**, sete novos: vencedor com placar inválido,
  pendência legada com dados contraditórios, valores inválidos/zero, campos de
  pênaltis atuais/legados e decisão registrada, detalhe parcial, estado de
  conclusão ausente e consumidores Dashboard/lista. Os dois primeiros foram
  executados antes da implementação e falharam, como esperado.
- TypeScript estrito, bundle e matriz do catálogo aprovados. Backend, definições
  de indicadores e persistência não mudaram; a suíte Python do passo anterior
  não foi repetida como se fosse nova evidência deste recorte.
- **15 respostas HTTP reais integralmente iguais** antes/depois: competições,
  Dashboard e partidas nos cortes 7/120/127, com cinco detalhes cobrindo
  concluídas e pendentes. As quatro respostas de competição também coincidem
  com o baseline da entrega de participantes de FUT-04.
- **75 renderizações em VM**, três idiomas, abas resultados/calendário e Central
  de partidas: uma requisição por tela, corte preservado e HTML anterior igual
  nas superfícies fora da competição. **10.410 conferências de fixtures**
  validaram placar/pendência. A copa real contém **sete disputas por pênaltis**,
  agora exibidas; foram verificadas 42 vezes entre idiomas e abas, sem alterar
  o placar do jogo. Não havia placar inválido na amostra real: os cenários de
  ausência/fração foram validados nas regressões controladas.
- Origem somente leitura de 22.270.554.112 B, mtime, quatro vínculos de mídia,
  preferências e hash integral dos 1.695 relatórios da Comissão preservados.
  Servidores temporários encerrados, sem geração, migração ou reinício do Atlas.

Evidências privadas em `artifacts/ux02-fixture-scores-2026-12-04/`: árvore
candidata, testes/build, respostas antes/depois, verificação de preservação e
renderizações. A reprodução vermelha e a primeira rodada dos testes foram
registradas em `artifacts/fut04-pending-teams-2026-12-04/ux02-*-tests.log`.
VM não homologa layout, teclado ou foco nativos; essa validação segue pendente
após o Esc. A exibição de pênaltis não comprova a semântica de xG de DAD-02,
que continua dependendo dos pares reais de save/MatchStats faltantes.


## UX-02 — origem, datas e indisponibilidade no Atlas World · 07/12/2026

A reprodução com o renderer real e resposta controlada demonstrou três falsas
leituras: progresso ausente aparecia como 0%; data de atualização ausente virava
“temporada não iniciada”; competição explicitamente ambígua ainda anunciava
“FC26 table + Atlas player statistics”. A lista também rotulava a tabela FC26
como simulação e mostrava o rótulo legado alemão `FC26-Tabelle`.

Lista e detalhe World agora compartilham `world_presentation.ts`, incluído no
build existente. O contrato de exibição é:

| Entrada | Comportamento |
| --- | --- |
| `tableSource=fc_aggregate` | Tabela capturada FC26; data descrita como data da tabela capturada. A origem das parcelas individuais continua separada nos líderes. |
| `tableSource=atlas_simulation` | Tabela estimada Atlas; data descrita como estado da estimativa, sem alegar partidas individuais capturadas. |
| Origem sem metadados reconhecidos | Origem indisponível; rótulo original de origem, quando fornecido, é preservado e escapado. O código interno do modelo não vira um rótulo de origem. |
| Progresso ausente, não finito ou fora de 0–1; contador ausente/inválido | “–”, sem zero, arredondamento de contador fracionário ou início de temporada presumido. Zero conhecido continua 0 nos contadores e 0% no progresso. |
| Dia ausente/inválido | Data de atualização indisponível; não se desloca o dia nem se normaliza 30/02 para março. |
| Camada individual indisponível | Motivo específico da ambiguidade, ou indisponibilidade genérica, no lugar dos líderes. Linhas eventualmente obsoletas do payload não são exibidas como disponíveis. |

Textos, tabelas de casa/fora, cabeçalhos, métricas, fontes e mensagens vazias
World usam PT/EN/ES. Os rótulos de métricas dos líderes compartilhados também
acompanham o idioma; clubes/fontes, contagens e ranking são preservados. Avisos
estáticos conhecidos são apresentados pelo contexto estruturado; avisos
adicionais/desconhecidos conservam o texto original escapado. Não há inferência
de modelo/calibração a partir de um rótulo de mídia ou nome de liga.

O validador de dia civil já usado pela Linha do tempo foi movido para o núcleo
compartilhado, conservando sua regra e o formato UTC. A API de descritores World
também deixa de converter metadados de rodadas ausentes em zero: `null` para
quantidades ausentes, booleanas, negativas ou fracionárias; zero inteiro continua
zero. Isso é leitura de metadados, sem migração ou alteração dos fatos/modelos,
sementes, entradas v4 ou comprovantes já armazenados.

Evidência na candidata isolada:

- **749 testes Windows**, **749 Linux com seis skips**, **144 frontend**, build
  TypeScript estrito, paridade do bundle e matriz do catálogo aprovados. Uma
  regressão backend nova confere descritores legados e ausência de escrita;
  nove frontend novas cobrem os três idiomas, zeros/ausência, origem, datas,
  legado escapado e recusa de líderes obsoletos. As regressões existentes da
  Linha do tempo continuam aprovadas após o reuso do validador.
- **Quatro cenários HTTP reais** de competições capturadas, cortes 7/120/127,
  mantêm JSON integral igual entre referência e candidata. **Oito detalhes e
  duas listas World** no prefixo real preparado, cortes 1/4, também permanecem
  integralmente iguais. Esses metadados reais são válidos; ausência/ambiguidade
  e data inválida são casos controlados, não novos defeitos alegados no save.
- **51 renderizações em VM**: 14 payloads reais e três controles, nos três
  idiomas. Uma requisição por tela, corte conservado, fontes localizadas,
  ausência sem 0% falso e líderes ambíguos bloqueados. Não é homologação de
  layout, foco, teclado ou navegação nativos.
- Origem de 22.270.554.112 B, tamanho/mtime, configurações, mídia e hash das
  **1.695** entradas da Comissão preservados. Prefixo existente de 678.789.120 B
  reutilizado somente leitura, com tamanho/mtime e hash dos oito comprovantes
  iguais; sem nova geração. Servidores HTTP temporários encerrados, sem watcher,
  provedor, jogo, navegador ou reinício do Atlas ativo.

Evidências privadas em `artifacts/ux02-world-provenance-2026-12-07/`: reprodução
anterior, candidata, testes, respostas antes/depois e renderizações. UX-01/02
mantêm homologação visual nativa após o Esc e demais superfícies/datas; FUT-04
mantém formatos/regras/calibração e PERF-04 mantém as demais fontes/guardas.

### UX-02 · Cartão salvo e atualização da Comissão · 07/12/2026

A reprodução com resposta controlada confirmou que a falha do GET de cache
virava `missing`, oferecendo geração sem ausência confirmada. O cartão coletivo
também mantinha badge e ação antigos depois de gerar ou falhar na atualização.

O [contrato do cartão salvo](comissao-tecnica-atlas.md#cartão-salvo-e-atualização--ux-02--07122026)
define os estados, ações e limites. A implementação reutiliza leitor, jobs,
renderizador de relatórios e versão de tela existentes. Recuperação consulta
somente por GET; atualização reconcilia o cartão, e respostas de contexto
superado são ignoradas. Narrativa desatualizada permanece oculta e as
estatísticas continuam disponíveis quando o relatório não puder ser conferido.

Candidata isolada aprovada com 166 testes frontend, 41 focados Python, tipos,
bundle e sintaxe. Sete respostas salvas reais passaram por 21 apresentações em
VM e três templates coletivos em PT/EN/ES; banco/configuração/1.695 entradas
intactos, sem geração ou provedor. Este recorte cobre estados e transições;
homologação visual, foco e teclado nativos após o Esc e demais superfícies
continuam pendentes. Artefatos: `artifacts/ux02-saved-cards-2026-12-07/`.
