# Metodologia e conhecimento do Player Analyst

O Player Analyst investiga um indivíduo no recorte autorizado e entrega um dossiê para a comissão. O método usa as projeções determinísticas do Sports MCP, instruções profissionais e competências sob demanda. A Comissão nativa continua sendo a inteligência padrão. A adoção do perfil v2 depende da qualificação específica; o contrato publicado do Atlas continua em `player-analyst/v1`. [Operação do Marco 1](atlas-intelligence-m1.md) · [Marcos e evidências](atlas-agentic-intelligence.md)

## Estado de partida

A árvore começou limpa em `e775655`, na branch `codex/sports-mcp-evolution`. A `master` estava em `42e999c`, com o [#25 integrado](https://github.com/oalangomes/Project_Atlas_Tracker/pull/25). O [#27](https://github.com/oalangomes/Project_Atlas_Tracker/pull/27) estava em rascunho sobre `master`, com os Marcos 1 e 2 em `2be6ce9`. O [#28](https://github.com/oalangomes/Project_Atlas_Tracker/pull/28) permanecia em rascunho e usava o #27 como base. Os sete worktrees registrados foram conferidos. A ordem de revisão continua #27 antes de #28, com as condições de retarget registradas no [parecer de integração](sports-mcp/evolution-integration-review.md).

O Atlas já isolava `opencode run --standalone`, fixava modelo e sujeito, passava `OPENCODE_CONFIG` e permitia o `player_dossier` no perfil operacional. O host confere JSON, reexecuta o dossiê, verifica recibos, valida as propostas tipadas e renderiza a entrega. O perfil v2 dos ensaios autorizava explicitamente os leitores vinculados do Evolution. Chamar a API do Atlas seguia usando o dossiê v1. A inspeção dos arquivos rastreados anteriores não encontrou `AGENTS.md`, configuração `.opencode` ou skills do Player Analyst no repositório. As instruções efetivas estavam no prompt de agente e no adaptador Python. O roteiro operacional de bancada e os comandos de reprodução já estavam nos testes e nos relatórios. [Adaptador](../atlas/player_analyst.py) · [Perfil v1](../atlas/player_analyst_prompt.md) · [Ensaio anterior](../tests/qualify_sports_mcp_opencode.py)

O executável local respondeu `opencode v2.4.6`. O perfil aprimorado continua declarando o mesmo agente pelo campo nativo `agents.<id>.system`. `skills` indica uma raiz local explícita, e permissões `skill` permitem somente os dois IDs internos. O modo isolado não depende das instruções ambientais do checkout. Comandos nativos são modelos de prompt, úteis para uso interativo. O adaptador já recebe uma solicitação do Atlas e o procedimento cabe no sistema e nas skills, de modo que um comando duplicaria a entrada. [Release v2.4.6](https://github.com/anomalyco/opencode/releases/tag/v2.4.6) · [Agentes](https://raw.githubusercontent.com/anomalyco/opencode/v2.4.6/services/site/src/docs/content/agents.mdx) · [Skills](https://raw.githubusercontent.com/anomalyco/opencode/v2.4.6/services/site/src/docs/content/skills.mdx) · [Instruções](https://raw.githubusercontent.com/anomalyco/opencode/v2.4.6/services/site/src/docs/content/instructions.mdx) · [Comandos](https://raw.githubusercontent.com/anomalyco/opencode/v2.4.6/services/site/src/docs/content/commands.mdx)

## Diagnóstico e intervenção

| Dimensão | Estado anterior e lacuna | Implementação ou reuso |
| --- | --- | --- |
| Identidade e responsabilidades | Mesmo ID de agente e foco esportivo. Responsabilidade pelo efeito de cada frase estava implícita. | Perfil explicita o papel individual, a decisão da comissão e o alcance do dossiê. |
| Conhecimento esportivo | Prompt v1 trazia posição, atributos, utilização e restrições de inferência. Critérios de forma, função e amostra estavam distribuídos nos leitores e na documentação. | Skill de dossiê concentra o procedimento. Reusa as métricas calculadas no Atlas. |
| Metodologia de análise | Regras por operação tipada e por foco. A sessão v2 de bancada tinha diretrizes breves. | Procedimento aplicável ao foco, com seleção de fontes e saída parcial. |
| Planejamento investigativo | Dossiê único em v1. O v2 deixava a seleção de fontes aberta. | Planejar o mínimo de fatos e escolher leitores segundo a pergunta. |
| Utilização do Sports MCP | Consultas e exemplos guiados existiam. Faltava critério de escolha por granularidade e custo. | Skill de investigação orienta resumo, registros individuais, paginação e revisão. |
| Interpretação de métricas | Comparação de escalas proibida no prompt e no renderer v1. A instrução v2 era menos específica sobre agregados. | Copiar o agregado determinístico, distinguir ponderação e comparar mesma métrica, unidade e amostra. |
| Identidade e temporalidade | O MCP e a memória já validavam corte e identidade. | Usar os campos emitidos, conferir revisão e preservar contexto nas comparações. |
| Proveniência | Prova disponível em ambos os catálogos. A análise anterior deixou de chamar revalidação. | Revalidar consulta original, citar ID emitido e conferir a semântica da afirmação. |
| Cobertura | Console e contrato já distinguiam as contagens, com nomes curtos históricos em `quality`. | Reusar nomes explícitos da consolidação e fazer a revisão por universo. |
| Memória longitudinal | `PlayerMemory` revalida origem e limita hipótese por identidade e tempo. | Skill define confronto atual e estados possíveis. Ensaio pareado mantém memória igualmente desabilitada nos dois braços. |
| Validação factual | O host v1 verificava contrato e fatos tipados. A sessão autônoma v2 era evidência separada, com saída candidata. | Reusar guardas publicados. Conferência experimental estrita de campos conhecidos e provas observadas nas chamadas. |
| Autorrevisão | Prompt v1 tinha limites e abstenção, com guardas posteriores no host. | Revisão explícita de campo, fonte, unidade, denominador, corte e referência antes da resposta. |
| Inconsistências | Erros de validação tratados pelo host. Faltava procedimento do agente para conflito de fontes. | Consultar o leitor específico uma vez, documentar o impasse e restringir a conclusão. |
| Encerramento | Limite de execução e número de propostas. O v2 permitia finalizar antes de conferir prova. | Encerrar com objetivo, contexto, dados essenciais e evidências aplicáveis ou limitação objetiva. |
| Qualidade do dossiê | Renderização estruturada e indicações de foco. A análise aprofundada ainda dependia da seleção correta de dados. | Organizar fato, interpretação, hipótese e recomendação baseada em ação observável. |

Os prompts v1 e v2 compartilham a cautela factual por necessidade dos dois modos. A competência esportiva detalhada fica nas skills e o contrato público continua no schema publicado. A configuração experimental e o controle antes/depois não substituem o contrato de produção. [Schema v1](../schemas/player-analyst-v1.json) · [Contrato de fonte Evolution](sports-mcp/response-contract.md)

## Falhas anteriores e evidência

| Ocorrência | Diagnóstico sustentado e mudança |
| --- | --- |
| Nota de jogo versus overall | Proposta cruza métrica e unidade. A regressão v1 demonstra rejeição no renderer. O Marco 2 já explicita a regra no prompt. O perfil v2 repete a distinção no ponto de autorrevisão. |
| Quatro partidas | O dossiê legado entrega amostra recente de até quatro jogos. Houve limitação real de projeção. Para um agregado, usar o resumo v2 sob os filtros da pergunta. |
| MatchStats e união | Uma sessão agrupada confundiu os universos. A consolidação criou nomes explícitos. Na última sessão autônoma anterior, a distinção 23/24 foi correta. O método confere se o campo representa participação individual ou disponibilidade de export. |
| 876 contra 980 minutos, 30 contra 29 elegíveis, nota 7,85 omitida | O relatório neutro tinha os valores corretos. As consultas de desempenho válidas na sessão registraram 29 elegíveis. Há divergência na transcrição/seleção final. A telemetria não identifica a origem de 876, nem comprova mistura de cortes. O agente deve copiar o bloco de histórico importado inteiro e conferir a unidade e a amostra. |
| Referências sem revalidação | A ferramenta constava do catálogo, mas a sessão não a chamou e citou um placeholder. Isso comprova falha de procedimento e saída. A motivação interna do modelo é indeterminada. O método exige chamada com referência emitida e verificação do resultado. |

Fontes de bancada incluem `artifacts/atlas-intelligence-m2/m1-control.json`, `method-controls.json`, `longitudinal-final.json`, `memory-review-control.json` e `artifacts/sports-mcp-evolution/consolidation/{autonomous,coverage,proof-continuity}.json`. Controles determinísticos do renderer e de memória têm origem distinta das respostas do modelo. [Homologação dos marcos](atlas-agentic-intelligence.md#marco-2--qualificação-do-player-analyst) · [Última requalificação do Evolution](sports-mcp/evolution-integration-review.md#requalificação-autônoma-via-opencode)

## Procedimento e critérios de encerramento

O agente define solicitação e recorte, confirma jogador e contexto, planeja os dados necessários, lê os fatos, investiga períodos e memórias quando relevantes, consolida as evidências, interpreta, autorrevisa, corrige a menor parte divergente e entrega. A definição do agente mantém a sequência e o orçamento. A skill de investigação cobre seleção, filtros, páginas, cobertura e prova. A skill de dossiê cobre atributos, métricas, evolução, memória e redação.

Durante a revisão, confira jogador e encarnação, carreira e corte, janela, filtros, versão, valores e unidades. Preserve os denominadores individual e coletivo. Cite o item cujo valor foi usado. Revalide as referências essenciais usando a consulta original e confira `verified`. Compare memórias como hipóteses sob o mesmo contexto. Separe observação, interpretação e recomendação. Uma nota de validação escrita no dossiê só tem valor se as chamadas e IDs a sustentarem.

Se a fonte estiver indisponível, responda parcialmente com o impacto no objetivo. Titularidade exige formação ou outra evidência direta. Ausência de minutos impede taxas por 90 e comparação de utilização. Um atributo superior em dois cortes sustenta a mudança medida. Uma causa de desenvolvimento ou uma previsão de titularidade exige dados adicionais. Uma recomendação pode propor observar mais partidas com vínculo válido, sem forçar uma decisão de escalação.

- [Definição e workflow do perfil v2](../atlas/player_analyst_methodology.md)
- [Skill de investigação e validação de evidências](../.opencode/skills/atlas-sports-investigation/SKILL.md)
- [Skill de métricas, longitudinalidade, memória e produção do dossiê](../.opencode/skills/atlas-player-dossier/SKILL.md)

### Referência de leitura esportiva

| Pergunta | Projeção e limite |
| --- | --- |
| O que o atleta consegue fazer? | Atributos técnicos, físicos e mentais descrevem o perfil registrado. Overall e potencial acompanham o corte. Declare posição nominal e só use função observada com evidência própria. |
| Quanto e como foi utilizado? | Apresente minutos, partidas e a fonte. Separe presença, exposição e titularidade. Ganhar minutos é mudança observada de uso, com causa indeterminada sem outras evidências. |
| O que produziu? | Leia MatchStats por partida para produção, contexto e eficiência. Em acumulados, mantenha a origem dos minutos. Taxas por 90 usam `numerador × 90 ÷ minutos pareados` quando o leitor confirma cobertura. Nota ponderada do histórico usa `Σ(nota × minutos) ÷ Σ(minutos)` sobre atuações elegíveis, conforme a regra nativa. |
| Está em boa forma ou evoluindo? | Forma usa a janela de atuações explicitada. Consistência exige mais de uma observação e dispersão ou série. Evolução compara o mesmo atributo ou desempenho equivalente em cortes de uma mesma encarnação. A diferença entre dois pontos tem alcance pontual. |
| É adequado para o elenco ou merece mudar de função? | Compare pares da mesma função e recortes competitivos comparáveis. Discuta oportunidade, exposição e atributos da função. Para goleiros, relacione métricas de defesa à qualidade e ao volume da amostra do adversário. Sem comparandos, a recomendação vira uma próxima observação verificável. |

[Comissão nativa](../atlas/commission.py) · [Definições do Sports MCP Evolution](sports-mcp/response-contract.md#métricas-determinísticas-da-versão-1)

## Reaproveitamento do Sheffield Hub

A [biblioteca versionada de métodos esportivos](sports-methodology-library.md) registra a investigação multibranch, as fórmulas existentes, a cobertura no MCP v2 e os pontos que exigem revisão humana.

O checkout `ea-fc-sheffield-hub` foi consultado em `f70f31d01ad7467c319b53656db83533bc6dc330`. O método reaproveita a distinção entre posição de cadastro e função jogada, o uso de pares da mesma função e com amostra comparável, a leitura da forma a partir de atuações válidas do jogador e a separação entre hierarquia, momento e ação proposta. O contexto defensivo ajuda a limitar inferências individuais a partir de medidas coletivas. As faixas de 300 min/3 jogos e 450 min/5 jogos também aparecem no leitor nativo do Atlas e pertencem à sua política de amostra. A skill pede a política aplicável ao recorte e preserva a autoridade do leitor. Formação de referência, hierarquia, pesos decisórios, dados e pipelines específicos do Sheffield ficam na origem. [Cadastro de jogadores](https://github.com/oalangomes/ea-fc-sheffield-hub/blob/f70f31d01ad7467c319b53656db83533bc6dc330/docs/metodologia-snapshot-jogadores.md) · [Critérios profissionais](https://github.com/oalangomes/ea-fc-sheffield-hub/blob/f70f31d01ad7467c319b53656db83533bc6dc330/docs/criterios-metricas-profissional.md) · [Leitura de comissão](https://github.com/oalangomes/ea-fc-sheffield-hub/blob/f70f31d01ad7467c319b53656db83533bc6dc330/docs/comissao-tecnica.md) · [Defesa por jogador](https://github.com/oalangomes/ea-fc-sheffield-hub/blob/f70f31d01ad7467c319b53656db83533bc6dc330/docs/metodologia-defesa-por-jogador.md)

## Protocolo de requalificação

O experimento fixa OpenCode 2.4.6, Ollama local `qwen3.5:9b`, checkpoint H/179, leitores v2 vinculados, perguntas e formato de saída. O perfil anterior usa o sistema do ensaio autônomo do Evolution com os mesmos campos adicionais para a comparação. O perfil aprimorado usa as instruções profissionais e autoriza duas skills nativas. Cada sessão é nova, com até 12 passos e 150 segundos, sem intervenção. O desenho prevê Robertson duas vezes por configuração, Hazard como goleiro com cobertura incompleta e Matthew Sorinola como caso longitudinal reservado, sem seus valores nas instruções. As rodadas ocorrem em blocos, com possível efeito de ordem e cache. Os casos não sustentam estimativa de confiabilidade geral.

A conferência usa valores obtidos em leitura direta do MCP, separada do modelo. Robertson também tem paridade registrada com o cálculo nativo da Comissão. O aceite exige JSON estrito, valores e tipos do contrato, leituras aplicáveis, citações válidas e uma lista de limitações textuais. A afirmação central de desempenho exige a prova do item de resumo com o histórico importado. Um caso longitudinal também exige provar os dois pontos do histórico ou o item de comparação que contém ambos. As referências precisam ter sido citadas e revalidadas na mesma sessão. Um bloco Markdown fechado com JSON pode ser conferido como diagnóstico de conteúdo, com reprovação do formato. A utilidade das interpretações e recomendações é examinada a partir dos textos e do vínculo com os fatos. O Markdown candidato é renderizado pelo hospedeiro a partir do objeto candidato. Chamadas, volume de resposta e contadores de tokens e cache ficam nos artefatos. O modelo é local e o ensaio não estima custo monetário comparável.

A memória fica igualmente desabilitada nos dois braços para isolar o efeito das instruções e das skills. O uso de ai-memory continua coberto pelas regressões do host e pela evidência do Marco 2. Em `longitudinal-final.json`, Robertson teve uma hipótese recuperada em uma execução real, com referência atual e revisão `revised_at_cut`. `memory-review-control.json` comprova separadamente o confronto determinístico. A qualificação pareada não prova o comportamento da nova metodologia com memória habilitada.

```powershell
.venv/Scripts/python.exe -B -m unittest -q tests.test_player_analyst tests.test_atlas_sports_mcp tests.test_atlas_sports_knowledge
.venv/Scripts/python.exe -B -m tests.qualify_player_analyst_methodology --variant before --case robertson --case hazard --case holdout --case robertson --database artifacts/atlas-intelligence-m2/argila-checkpoint.sqlite3 --opencode .tools/windows/opencode-2.4.6/opencode.exe --output artifacts/player-analyst-methodology/before.json
.venv/Scripts/python.exe -B -m tests.qualify_player_analyst_methodology --variant after --case robertson --case hazard --case holdout --case robertson --database artifacts/atlas-intelligence-m2/argila-checkpoint.sqlite3 --opencode .tools/windows/opencode-2.4.6/opencode.exe --output artifacts/player-analyst-methodology/after.json
```

## Resultados e parecer

### Primeira rodada

| Sessão | Perfil anterior | Perfil aprimorado |
| --- | --- | --- |
| Robertson 1 | 10/12 campos, JSON estrito, 101,0 s. Leitura coletiva falhou. A saída usou 15 jogos concluídos e 23 exports completos para o clube. | 12/12 campos, JSON em bloco Markdown, 82,5 s. Reproduziu 15 atuações, 980 minutos e nota ponderada 7,85. Separou 23 em MatchStats individual, 24 na união e 29 elegíveis. |
| Hazard | 10/12 campos, JSON em bloco Markdown, 129,3 s. Misturou o histórico e os exports do clube com contagens individuais. | 12/12 campos, JSON em bloco Markdown, 59,4 s. Leu as três projeções necessárias. A interpretação juntou métricas de amostras diferentes e a recomendação citou ausência de evidência para uma partida que tinha export completo no controle neutro anterior. |
| Sorinola, longitudinal reservado | Tempo limite em 150,0 s. Houve leitura de comparações, sem dossiê final. | Tempo limite em 150,0 s. Sem dossiê final. Generalização longitudinal segue pendente. |
| Robertson 2 | Tempo limite em 150,0 s. Sem dossiê final. | 10/12 campos, JSON em bloco Markdown, 118,0 s. Manteve 23/24. Substituiu o histórico pela combinação de 24 fixtures da união, 1.512 minutos de MatchStats e média 7,75 da união. O valor elegível estava correto sob uma chave fora do contrato. |

Dos 49 campos previstos em cada braço, 20 estavam corretos no anterior e 34 no aprimorado. Sessões sem saída final contribuem com zero campos entregues. A mediana caiu de 139,7 para 100,3 s, de 22.019 para 5.984 bytes de ferramentas e de 13.304 para 3.830 tokens de entrada reportados por passo acumulado, sem somar o contador separado de cache. A amostra pequena, o tempo limite e o efeito de ordem limitam a comparação. As recomendações continuaram ausentes ou frágeis. A consistência atribuída a Robertson na segunda rodada também excedeu o que uma média isolada sustenta.

O perfil aprimorado selecionou ficha, desempenho e cobertura nas três sessões que geraram um candidato, contra nenhuma sessão anterior com os três leitores concluídos. Ainda assim, **nenhuma das oito sessões passou no aceite completo**. O agente não chamou a ferramenta de revalidação nas oito sessões. Houve tentativa de autorrevisão inferível do conteúdo mais correto, mas não houve evidência de autorrevisão suficiente para o aceite de referências. Os ensaios registraram também erros com datas posteriores ao corte e tentativas de consultar um snapshot diferente do autorizado. Algumas outras chamadas falharam mesmo com argumentos aparentemente válidos. A telemetria dessas sessões não identifica a causa de todas as falhas.

O runtime confirmou a configuração por `config.get --standalone`. Uma sondagem técnica com provedor local determinístico observou as duas chamadas nativas a `skill` completarem e os dois corpos Markdown chegarem às mensagens do modelo. Isso prova a entrega pelo OpenCode. No ensaio pareado, o modelo local não acionou as skills espontaneamente. Uma sondagem orientada com o modelo real atingiu o limite sem chamadas registradas. A melhora observada acompanha a mudança do perfil e do procedimento. O efeito das skills sobre a qualidade autônoma ainda carece de demonstração.

**Aceite do perfil autônomo v2 bloqueado.** As instruções melhoraram a seleção de leitores e a exatidão dos campos entregues, com reincidência de mistura de fontes, falha de formato e ausência de prova. O host já possui validação estrita e conferência de evidências em v1. Antes de promover v2, um ensaio futuro pode comparar a adesão de outro modelo local sob os mesmos controles e testar a reutilização do guarda existente para campos estruturados e referências essenciais. A evidência atual justifica tratar formato, valores tipados e recibos como condições de publicação do dossiê v2. A validação semântica generalista segue fora do escopo. O [Match Analyst permanece pausado](roadmap.md), e o resultado do agente preserva o parecer independente de integração do [Sports MCP Evolution](sports-mcp/evolution-integration-review.md).

**Verificações.** Passaram 35 testes focados. A reaplicação da rubrica estrita aos oito registros originais confirmou 20 e 34 campos corretos, respectivamente, e zero aceites. Um de quatro resultados do perfil anterior e dois de quatro do aprimorado cumpriram os tipos e campos de apresentação. Nenhum registro provou a afirmação central. Essa verificação reaproveitou os registros do ensaio, sem novas execuções do modelo. O SHA-256 do checkpoint antes e depois foi `5769672b03c492db159e49ac7d100047e200532e58946e370bdfe8f1a459a242`, igual ao artefato homologado. As leituras do ensaio usaram `--immutable`. Os artefatos locais em `artifacts/player-analyst-methodology/` incluem `before.json`, `after.json`, `comparison.json`, `strict-rubric-replay.json`, candidatos Markdown, `native-skill-delivery.json`, `opencode-config.json`, `focused.log` e os recibos de hash. A falha HTTP preexistente permanece documentada no parecer de integração do MCP.

### Nova homologação H/179 com rubrica estrita — 19/12/2026

Foram executadas oito sessões novas e sem intervenção com a rubrica de `4c815d2`. Cada perfil repetiu a ordem Robertson, Hazard, Sorinola e Robertson. O ensaio usou OpenCode 2.4.6, Ollama 0.40.8 com o modelo local `qwen3.5:9b`, carreira 1 do workspace `argila`, temporada 2, snapshot 179, catálogo Sports MCP v2 e memória desabilitada. Cada sessão manteve o limite de 12 passos e 150 segundos. O Ollama foi iniciado antes da rodada. O ensaio em blocos está sujeito a efeitos de ordem e cache. A leitura imutável preservou o SHA-256 do checkpoint antes e depois, `5769672b03c492db159e49ac7d100047e200532e58946e370bdfe8f1a459a242`. As novas leituras de conferência reproduziram os valores de controle da primeira rodada nas oito sessões.

**Nenhuma afirmação central foi comprovada e nenhum dossiê foi aprovado.** O critério combina o valor correto no objeto final com a citação da referência que o sustenta e a confirmação dela pelo MCP na mesma sessão. As quatro linhas mostram os resultados nos dois perfis.

| Sessão e valores centrais do MCP | Perfil anterior | Perfil aprimorado |
| --- | --- | --- |
| Robertson 1 · 15 atuações, 980 min, nota ponderada 7,85 | 12/12 campos em bloco Markdown, 141,6 s. Histórico correto, sem revalidação. | 0/12 campos, 80,4 s. Leu o resumo, sem JSON final capturado. |
| Hazard · 15 atuações, 1.350 min, nota ponderada 6,47 | 0/12 campos, 131,2 s. Sem JSON final capturado. | 10/12 campos em bloco Markdown, 105,3 s. Histórico correto. A cobertura coletiva ficou incompleta, com um contador nulo e outro ausente. As duas chamadas de prova retornaram `invalid_reference`. |
| Sorinola · 15 atuações, 1.299 min, nota ponderada 7,39. Overall 72 no 178 e 72 no 179. | 0/13 campos. Leu o resumo e a comparação longitudinal. Atingiu 150 s sem JSON final capturado ou revalidação. | 0/13 campos. Leu o resumo e a comparação longitudinal. Atingiu 150 s sem JSON final capturado ou revalidação. |
| Robertson 2 · 15 atuações, 980 min, nota ponderada 7,85 | 0/12 campos. Revalidou uma referência da ficha de atributos. Atingiu 150 s sem JSON final capturado. | 12/12 campos em bloco Markdown, 96,0 s. Histórico correto, sem revalidação. |

Na segunda sessão de Robertson do perfil anterior, o MCP retornou `verified: true` para `get_player_profile`, item `profile` na seção `attributes`. O resumo de desempenho exigia `get_player_performance`, item `summary`. No perfil aprimorado, Hazard citou o resumo correto, mas enviou `player.performance.summary` e `summary` como valor de `tool`. Um controle determinístico posterior reproduziu os dois erros e obteve `verified: true` ao repetir a consulta com `get_player_performance`, preservando o ID e os outros argumentos. Esse controle demonstra que a referência estava disponível e fica fora do aceite autônomo.

O perfil anterior acertou 12/49 campos, contra 22/49 no aprimorado. As medianas foram 145,8 s e 100,6 s. O modelo acionou as duas skills em Hazard e uma em Robertson 2 no perfil aprimorado. As três respostas com objeto vieram em blocos Markdown. Os dois dossiês de Robertson com dados corretos passaram na checagem de campos e tipos, mas falharam no formato estrito e na prova central. A nova rodada manteve **0/8 aceites** e o bloqueio da promoção do Player Analyst v2. A conclusão longitudinal continua sem qualificação autônoma.

Os registros locais da rodada estão em `artifacts/player-analyst-methodology/h179-strict-rerun-20261219T180619Z/`. `before.json` e `after.json` preservam as chamadas e a avaliação por sessão. `claim-audit.json` registra as provas por afirmação. `provenance-control.json` contém o controle do leitor correto e `environment.json` registra o digest do modelo e a verificação do checkpoint.
