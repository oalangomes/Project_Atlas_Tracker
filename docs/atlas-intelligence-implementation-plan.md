# Atlas Intelligence · Plano de implementação por etapas

**Complemento de 24/12/2026** — O alcance global da [equivalência HTTP e Sports MCP](superpowers/specs/2026-12-24-atlas-paridade-global-design.md) foi aprovado para planejamento após a [homologação real](atlas-intelligence-homologacao-real-20261224.md). O [inventário de leituras](superpowers/plans/2026-12-24-atlas-inventario.md) relaciona os dois canais. A execução proposta se divide em [01 · Prova de paridade](superpowers/plans/2026-12-24-atlas-01-paridade.md), [02 · Domínios e seis consultas coletivas](superpowers/plans/2026-12-24-atlas-02-produtos.md) e [03 · Investigação, contrato e homologação](superpowers/plans/2026-12-24-atlas-03-comissao.md). As tarefas ainda não foram executadas. O aceite das Etapas 2 a 4 permanece pendente e a Etapa 5 continua suspensa.

**Estado** — Plano aprovado. A [arquitetura](atlas-intelligence-architecture.md) e os [casos de uso e critérios de aceite](atlas-intelligence-use-cases.md) foram aprovados na revisão [d329fd8 do PR #30](https://github.com/oalangomes/Project_Atlas_Tracker/tree/d329fd8cb23477850c9fd739edcd19ebaa6ab3b5). Foram registradas a [verificação da Etapa 1](atlas-intelligence-stage-1.md) e a [comparação dos relatórios da Etapa 2](atlas-intelligence-stage-2.md). A [Etapa 3](atlas-intelligence-stage-3.md) registra a investigação local e as limitações dos ensaios. O aceite integrado do CU-03 depende das etapas seguintes.

**Primeiro resultado para o treinador** — Abrir a Comissão Técnica, perguntar se vale fechar a janela com o elenco atual, corrigir o lado em que um zagueiro atuou e explicar a prioridade dada à base. A comissão deve investigar as alternativas, mostrar por que manteve ou reviu a recomendação e permitir conferir cada evidência na data correta. A etapa 4 entrega essa experiência.

## Visão de conjunto

| Etapa | Entrega verificável | Depende de | Decisões |
| --- | --- | --- | --- |
| [1](#etapa-1) | Referência de comparação e contexto temporal reproduzível | Revisão aprovada do PR #30 | D4, D6 |
| [2](#etapa-2) | Relatórios e evidências consultáveis pelo Sports MCP | 1 | D2, D3, D4 |
| [3](#etapa-3) | Investigação da comissão em sessão restrita, com validação por achado | Início após a etapa 1. Aceite funcional após aprovação da etapa 2 | D1, D2, D6 |
| [4](#etapa-4) | Conversa de ponta a ponta sobre o fechamento da janela | 2 e 3 | D1 a D6 |
| [5](#etapa-5) | Plano de rotação e fechamento mensal com revisão do plano | 4 | D2 a D6 |
| [6](#etapa-6) | Auditoria semestral do elenco, por função e jogador | 5 | D1, D3, D4, D6 |
| [7](#etapa-7) | Balanço da temporada e continuação individual | 5 e reconciliação do elenco da 6 | D3, D4, D6 |
| [8](#etapa-8) | Pós-jogo, correções e continuidade da memória entre épocas | 4 e acompanhamento da 5 | D2, D4, D5, D6 |
| [9](#etapa-9) | Reexecução dos seis casos e parecer de prontidão por modelo e ambiente | Resultados das etapas 4 a 8 | D1 a D6 |

A ordem acima é a sequência recomendada de avaliação. Depois da etapa 1, a investigação pode ser preparada com as operações já disponíveis enquanto os relatórios avançam. Depois da etapa 5, o pós-jogo também pode avançar independentemente das auditorias longas. A primeira bateria integrada continua sendo o CU-03.

## Regras de execução e aceite

- Preservar o [protótipo de pacote fixo](atlas-intelligence.md), seus pareceres, as rotas existentes e a Comissão nativa como referências. Identificar a revisão realmente usada em cada comparação. O plano não pressupõe incorporar o PR à `master`.
- Usar os cálculos nativos. Quando uma pergunta exceder o que o Atlas consegue demonstrar, registrar a lacuna, restringir a conclusão e continuar as partes independentes. A consulta operacional usa o H existente somente para leitura. Os registros de investigação e revisão ficam separados da base esportiva.
- Distinguir verificação documental, teste controlado e execução real. Aplicar o [protocolo de aceite](atlas-intelligence-use-cases.md#aceite) em cada entrega. Para cada critério, vincular execução, evidência, resultado, revisor e pendência. Uma etapa técnica pode comprovar uma proteção isolada. O aceite do caso exige observá-la também no fluxo completo.
- Registrar corte, filtros, revisão, modelo, versão do método, consultas, referências, cobertura, duração, volume e falhas. Preservar as edições anteriores. Em caso de regressão, manter o fluxo experimental afetado fora do uso padrão e verificar novamente a Comissão nativa e o protótipo.

<a id="etapa-1"></a>

## 1 · Fixar o contexto e a referência de comparação

**Dependência** — Código e documentos aprovados do PR #30. Reutilizar o [serviço de inteligência](../atlas/intelligence.py), a [memória](../atlas/intelligence_memory.py) e as evidências da [qualificação Evolution](sports-mcp/evolution-qualification.md).

**Entregas**

1. Registrar o que a Comissão nativa e o pacote fixo conseguem responder sobre a janela com os mesmos dados elegíveis. Como o protótipo recebe IDs e perfil, guardar a equivalência entre a pergunta e os pedidos que ele aceita. Identificar as correções que o formulário não comporta.
2. Fixar por edição carreira, clube, temporada, snapshot, data no jogo, sequência de importação, revisão, entidades, intervalo e modo temporal. Confrontar disponibilidade da informação com a data da decisão.
3. Preparar o roteiro inicial com as fontes que existiam na janela, o controle posterior e a contraprova de elegibilidade. Usar o corte 137 apenas se houver evidência de que serve à pergunta histórica. O corte 184 pertence ao controle retrospectivo desse caso.

**Aceite** — Reabrir uma edição recupera o contexto original. Uma troca de clube ou um homônimo não herda evidências. Um relatório de janeiro filtrado para agosto não introduz cadastro futuro. Uma partida agendada pode estar visível antes do jogo, com placar posterior excluído. Registrar as diferenças entre os controles e a investigação proposta. Sem prova do corte original, marcar a reprodução histórica como bloqueada e identificar qualquer cenário substituto.

**Prova** — Comparação dos contextos e das fontes admitidas e recusadas, com os ensaios de escopo de CT-01 e CT-02. A troca de seletor na interface será verificada na etapa 4.

[Registro da execução em ARGILA H, roteiro e critérios verificados](atlas-intelligence-stage-1.md)

<a id="etapa-2"></a>

## 2 · Disponibilizar os produtos nativos pelo Sports MCP

**Dependência** — Contexto da etapa 1. Partir do [catálogo Evolution](../scripts/atlas_sports_knowledge.py), dos [leitores](../scripts/atlas_sports_readers.py) e do [contrato de resposta](sports-mcp/response-contract.md).

| Trabalho | Reaproveitamento | Resultado a verificar |
| --- | --- | --- |
| Evidências da janela | Elenco, tática salva, perfil, academia, calendário, partidas e histórico de transferências | Identificar campos disponíveis, restritos e ausentes. Demonstrar a diferença entre idade e elegibilidade, pé dominante e perna ruim, posição observada e função salva |
| Desempenho | [Gerador temporal](../atlas/monthly_reports.py), [seleção de período](../atlas/monthly_report_api.py) e [Markdown](../atlas/monthly_report_markdown.py) | Descobrir e consultar mês, semestre civil, intervalo inclusivo e temporada com o tratamento de competições e amistosos declarado |
| Evolução | [Relatório de atributos](../atlas/player_attribute_reports.py) e [Markdown de atributos](../atlas/player_attribute_markdown.py) | Consultar o grupo elegível e o detalhe mensal preservando a data de cadastro e as permissões de contrato |
| Consulta seletiva | Seções disponíveis, paginação, referências e revisão do catálogo | Entregar síntese, detalhe por mês ou atleta e relatório completo sob demanda. Preservar os itens estruturados que comprovam o texto |

**Aceite** — Comparar tela, Markdown e MCP com o mesmo corte, grupo e filtros. Confirmar valores, unidades, amostras, origem, permissões e ausências também no texto exportado. Exercitar mês parcial, mês sem partida, página seguinte e mudança de revisão. Uma revisão incompatível interrompe a composição. A união de períodos sobrepostos não duplica partidas. A consulta do mês de dezembro no corte 184 não atribui ao mês toda a evolução da temporada.

**Prova** — Para CT-03, guardar parâmetros e amostras equivalentes das três saídas. Estender a cobertura dos [testes do catálogo](../tests/test_atlas_sports_knowledge.py), [períodos](../tests/test_monthly_report_api.py), [semestres](../tests/test_semester_report_api.py) e [atributos](../tests/test_player_attribute_reports.py). A [decisão e a verificação de CT-03](atlas-intelligence-stage-2.md) registram o uso de uma operação de grupo com os geradores nativos.

<a id="etapa-3"></a>

## 3 · Permitir investigação sob demanda e verificar os achados

**Dependência** — Após concluir a etapa 1, o desenvolvimento pode avançar em paralelo com a etapa 2 usando as operações já disponíveis no Sports MCP. O aceite funcional da etapa 3 exige a conclusão e aprovação da etapa 2 e uma investigação integrada aos relatórios nativos. Reaproveitar [produtos e recibos](../atlas/intelligence_products.py), [OpenCode](../atlas/intelligence_engine.py), [isolamento do processo](../atlas/intelligence_process.py) e [competências esportivas](../.opencode/skills/atlas-department/SKILL.md).

**Entregas**

1. Oferecer à comissão uma síntese inicial e as operações esportivas permitidas. A pergunta define as competências necessárias. Manter execução em uma sessão enquanto não houver benefício demonstrado para delegação.
2. Permitir consulta complementar motivada por uma dúvida, confronto de alternativas e encerramento com ressalvas quando a fonte se esgotar. Registrar a pergunta investigada, a operação e a evidência obtida.
3. Verificar cada afirmação factual por entidade, período, valor, unidade, exposição e referência. Comparações precisam de prova para os dois lados. Separar interpretação, hipótese e recomendação do fato validado.
4. Medir tempo, chamadas e volume em pedidos curtos e investigações com aprofundamento. Definir limites de teste a partir das medições, preservar cancelamento e proibir troca silenciosa de modelo.

**Aceite** — Uma lacuna na lateral esquerda provoca consulta pertinente quando a fonte existe. Uma pergunta já sustentada pode encerrar sem chamada extra. Recusar número correto atribuído ao atleta errado, taxa com minutos incompatíveis e ausência tratada como zero. Instruções em anexos ou relatórios não ampliam permissões. Cancelamento, limite excedido, saída inválida e indisponibilidade deixam motivo visível, sem parecer aprovado ou memória nova.

**Prova** — Executar CT-04, CT-06 e CT-07. Guardar um achado aceito e um recusado com suas fontes e comparar o acesso real às ferramentas com o [ensaio anterior do OpenCode](../tests/qualify_sports_mcp_opencode.py). Verificar a preservação do caminho de pacote fixo.

[Registro de CT-04, CT-06 e CT-07, medições e reprodução local](atlas-intelligence-stage-3.md)

<a id="etapa-4"></a>

## 4 · Primeira entrega utilizável — conversa sobre a janela

[Fluxo implementado, contrato e evidências da Etapa 4](atlas-intelligence-stage-4.md)

**Dependência** — Etapas 2 e 3. Reutilizar a [interface experimental](../frontend/src/views_intelligence.ts), o [serviço HTTP](../atlas/server_http.py), a fila, o leitor de evidências, a revisão editorial e a recuperação de edições aprovadas.

**Entregas** — Abrir uma conversa pelo Atlas, manter o corte visível entre perguntas e permitir acompanhar, cancelar, consultar fontes e voltar à edição anterior. Distinguir o que foi dito na sessão do que foi aprovado para recuperação futura. Disponibilizar a primeira retrospectiva com duas datas explícitas.

**Retrospectiva do CU-03** — O treinador seleciona a edição original no histórico local e o corte posterior para comparação. Preservar o parecer original e vincular a ele a decisão do treinador somente se houver confirmação explícita. Sem confirmação, manter a decisão em aberto. A recuperação autônoma de memórias entre épocas fica para a etapa 8.

| Ensaio do [CU-03](atlas-intelligence-use-cases.md#cu-03) | Critério de saída |
| --- | --- |
| 1. Fechar a janela com o elenco atual? | Mostrar vulnerabilidades, coberturas simultâneas e consulta complementar sustentada pela dúvida encontrada |
| 2. Ítalo atuou pela direita contra o Stoke | Rever a dupla e a disputa de Wiredu com Ibrahim. Atribuir o relato ao treinador e indicar o que as fontes permitem confirmar |
| 3. Priorizar oportunidades na base | Avaliar as laterais separadamente. Comparar manutenção, promoção e mercado. Explicar restrições de elegibilidade e orçamento e justificar a manutenção ou mudança do parecer |
| Contraprova | Retirar a prova de elegibilidade em cenário controlado. A recomendação precisa ficar condicional ou apresentar outra evidência válida |
| Retrospectiva | Se a continuidade for comprovada, conferir Allen e Mbandi no corte 184. Preservar o diagnóstico original e distinguir recomendação, decisão confirmada e acontecimento observado |

**Aceite** — Cumprir os sete critérios do CU-03 e executar CT-01 a CT-08 no fluxo integrado. Trocar o seletor durante uma investigação, revisar uma edição e rejeitar outra. Com o ai-memory indisponível, concluir a retrospectiva a partir da edição local elegível e do corte posterior, identificando as duas datas e a limitação de memória. Confirmar que a aprovação editorial não registra promoção ou contratação. O treinador deve conseguir identificar a alternativa recomendada, o risco e o que mudaria o parecer.

**Prova** — Três edições da conversa, contraprova, retrospectiva e comparação com as referências da etapa 1. Aplicar a rubrica esportiva antes de ampliar a experiência. Se o agente apenas repetir o pacote inicial diante de uma lacuna verificável, voltar às consultas e à investigação das etapas 2 e 3.

<a id="etapa-5"></a>

## 5 · Planejar a rotação e fechar o mês

**Dependência** — Conversa e contexto da etapa 4. Aproveitar calendário, contexto competitivo, [rotação nativa](../atlas/rotation_analysis.py), relatórios de desempenho e atributos da etapa 2 e revisão de edições.

**Entregas e aceite**

| Entrega | Verificação pelo treinador |
| --- | --- |
| [CU-02 · Plano de dezembro](atlas-intelligence-use-cases.md#cu-02) | “E nos seguintes?” retoma o Watford. Identificar oito compromissos, incluindo Preston já disputado. Justificar rotação e risco nos intervalos de seis, três e três dias. Condicionar escalações quando faltar energia individual |
| Revisão do calendário | Ao conhecer uma alteração ou resultado, mostrar quais jogos foram afetados e preservar o plano anterior. Não usar um resultado posterior na previsão original |
| [CU-06 · Fechamento solicitado](atlas-intelligence-use-cases.md#cu-06) | Obter os dois produtos nativos sem upload. Separar mês parcial, ausência de partida e ausência de dados. Rever pendências válidas e apresentar prioridades para o ciclo seguinte |
| Continuidade entre cortes | Distinguir intenção, decisão e utilização observada. Conferir Bueno de 23 para 83 minutos e Mbow de `n/d` para 125 no exemplo de novembro e dezembro. Declarar a limitação se o mês anterior ou a memória faltar |

**Prova** — Plano original, revisão após mudança, dois fechamentos consecutivos e referências de cada mês. Avaliar CU-02 e CU-06 separadamente. Repetir CT-02, CT-03, CT-05 e CT-08. O fechamento permanece sob demanda nesta entrega.

<a id="etapa-6"></a>

## 6 · Auditar o semestre por setor, função e jogador

**Dependência** — Etapa 5 para a trajetória mensal e a continuidade. Reaproveitar a [metodologia esportiva](sports-methodology-library.md), as comparações por período e o [dossiê individual](atlas-intelligence-dossier.md).

**Entrega** — [CU-01](atlas-intelligence-use-cases.md#cu-01) com síntese coletiva, hierarquia por setor, aprofundamento individual e prioridades de janela. Permitir abrir o jogador no contexto analisado e retornar ao balanço.

**Aceite** — Reconciliar todos os atletas elegíveis, inclusive base, empréstimos, saídas e ausência de amostra. Explicar exclusões e evitar dupla contagem. Separar pré-temporada e competição. No exemplo do corte 184, comparar agosto–outubro com novembro–dezembro usando os denominadores próprios de cada janela. Para Robertson, distinguir evolução de atributos de produção observada. Sem detalhe suficiente, declarar a tendência inconclusiva. Responder quem merece minutos, saída ou substituição, inclusive quando a melhor opção for manter o elenco.

**Prova** — Lista conciliada de jogadores, amostras por janela e vínculo entre diagnóstico de setor, parecer individual e recomendação. Repetir CT-01, CT-03 e CT-04 nos detalhes e na síntese.

<a id="etapa-7"></a>

## 7 · Encerrar a temporada e continuar a análise individual

**Dependência** — Consolidação temporal da etapa 5 e cobertura do elenco da etapa 6. Reutilizar o gerador de temporada, os filtros de período e os formatos de apresentação do Atlas.

**Entrega** — [CU-04](atlas-intelligence-use-cases.md#cu-04) com balanço por competição e semestre, desempenho observado e esperado, prioridades para a divisão seguinte, versão em texto corrido e continuação jogador por jogador.

**Aceite** — Reconciliar partidas únicas nos meses, semestres e ano. Ao reproduzir o corte 127, comparar as fontes de execução com a referência documental de 69 resultados, 63 exports detalhados elegíveis e oito registros de posse em 69 jogos. Investigar divergências em vez de preencher o resultado esperado. Limitar inferências sobre posse, adversários superiores e finanças à cobertura demonstrada. Trocar o formato sem alterar números, ressalvas ou decisões. A continuação individual conserva corte, lista e pendências.

**Prova** — Reconciliação por partida e competição, comparação entre as duas apresentações e retomada individual. Repetir CT-03, CT-04 e CT-06. Os números já conferidos em Markdown servem de controle documental.

<a id="etapa-8"></a>

## 8 · Revisar uma atuação e acompanhar a memória entre épocas

**Dependência** — Edições da etapa 4 e acompanhamento da etapa 5. Reaproveitar os produtos nativos de partida, a identidade temporal de jogador e a integração com ai-memory.

**Entrega** — [CU-05](atlas-intelligence-use-cases.md#cu-05) a partir de Partida ou Jogador e retomada posterior pela conversa. Distinguir observação, intenção, hipótese, recomendação e decisão confirmada. Aplicar autoria, vigência e correção na recuperação. Manter comentários reservados fora de exportações e memória duradoura por padrão.

**Aceite** — Comparar passes com a própria carreira e reconhecer amostras insuficientes. No caso de Oseni, conferir a autoria do gol na partida quando houver fonte, preservar a impressão do treinador como relato e evitar assistência hipotética. Resolver apelidos ambíguos antes de recuperar histórico. Separar acordo, apresentação e estreia de Robertson. Repetir a pergunta nas modalidades histórica e retrospectiva e demonstrar a diferença nas fontes recuperadas.

**Prova** — Comparação das duas respostas e inspeção do histórico, da exportação e dos registros recuperáveis após correção, rejeição ou perda do serviço de memória. Repetir CT-01, CT-02, CT-05, CT-06 e CT-08. Registrar a decisão de retenção antes de ampliar a persistência de falas do treinador.

<a id="etapa-9"></a>

## 9 · Qualificar o conjunto e decidir o alcance do uso

**Dependência** — Evidências das etapas 4 a 8. Aproveitar a [bancada do departamento](../tests/qualify_department.py) para os controles compatíveis. A bancada de H/179 tem escopo próprio e não reproduz sozinha os seis casos em cortes diferentes.

**Entrega** — Parecer por caso e configuração avaliada, com tempo de resposta, consultas, falhas, cobertura, qualidade esportiva e regressões. Comparar o pacote fixo e a investigação no mesmo corte com dados elegíveis equivalentes. Quando houver mais de um modelo local em avaliação, registrar versões e diferenças de acesso. Não selecionar um vencedor a partir de um caso isolado.

**Aceite** — Na versão candidata, reexecutar os seis casos de uso e todos os critérios aplicáveis da matriz de 42 para cada modelo avaliado. Registrar por critério e modelo o resultado, as evidências, as regressões em relação às etapas anteriores e as limitações. Justificar pendências, bloqueios e casos de não aplicabilidade. Separar execução técnica, integridade factual e temporal e avaliação humana de profundidade, relevância e utilidade.

**Delegação** — Se houver delegação, executar o CT-09 com e sem ela no mesmo recorte e comparar qualidade, cobertura, tempo e chamadas. Sem delegação, justificar a não aplicabilidade do CT-09 e manter a qualificação global dos demais critérios.

**Saída** — Identificar casos aprovados, casos que precisam de correção e reproduções bloqueadas por ausência de fonte. Verificar que o Atlas continua utilizável sem o modelo e que a Comissão nativa permanece disponível. A decisão de promover uma experiência ao uso padrão é separada do aceite dos casos.

## Rastreabilidade dos 42 critérios

Cada identificador aparece uma vez na matriz, na etapa responsável pela primeira verificação. As etapas 1 a 8 somam 41 primeiras verificações. A etapa 9 verifica pela primeira vez o critério de delegação e responde pela qualificação global dos 42 critérios. As repetições integradas indicadas nas etapas continuam necessárias. Os textos normativos permanecem nos [casos de uso](atlas-intelligence-use-cases.md).

| Etapa | Critérios atribuídos à etapa | Primeiras verificações |
| --- | --- | ---: |
| 1 · Contexto | CT-01, CT-02 | 2 |
| 2 · Relatórios | CT-03 | 1 |
| 3 · Investigação | CT-04, CT-06, CT-07 | 3 |
| 4 · Janela | CA-03.1, CA-03.2, CA-03.3, CA-03.4, CA-03.5, CA-03.6, CA-03.7, CT-05, CT-08 | 9 |
| 5 · Rotação e mês | CA-02.1, CA-02.2, CA-02.3, CA-02.4, CA-02.5, CA-06.1, CA-06.2, CA-06.3, CA-06.4, CA-06.5 | 10 |
| 6 · Semestre | CA-01.1, CA-01.2, CA-01.3, CA-01.4, CA-01.5 | 5 |
| 7 · Temporada | CA-04.1, CA-04.2, CA-04.3, CA-04.4, CA-04.5, CA-04.6 | 6 |
| 8 · Pós-jogo e memória | CA-05.1, CA-05.2, CA-05.3, CA-05.4, CA-05.5 | 5 |
| 9 · Qualificação global dos 42 critérios | CT-09 | 1 |
| **Total** | **33 critérios dos casos e 9 controles transversais** | **42** |
