# Comissão Técnica e inteligência de partidas no Atlas

A Comissão Técnica é uma camada do Project Atlas Tracker existente. Ela usa a carreira e o snapshot selecionados, preserva os cálculos estatísticos canônicos e não escreve no save EA FC. MatchStats, histórico, posição cadastrada e posição observada mantêm a proveniência própria.

## Cobertura entre módulos do Atlas

| Módulo | Dados e cálculos canônicos | Apresentação preservada | Evolução desta entrega | Lacuna atual |
|---|---|---|---|---|
| Match Center | Fixtures, placar, MatchStats, eventos exportados, rating/minutos | Cabeçalho, comparação estatística, eventos e tabela de atuações diretamente visíveis | Diagnóstico contextual aparece junto das estatísticas; relatório salvo acessível na partida | Eventos não têm minuto confiável; não há coordenadas espaciais |
| Estatísticas detalhadas de partidas | `atlas/match_stats.py`: xG de equipe derivado quando penalidades permitem, NPK-xG, xA, chutes, passe, duelos, defesa, goleiro e taxas | Indicadores de equipe e métricas individuais completas permanecem acessíveis | Leituras de relatório selecionam a exportação da carreira e do snapshot, com corte temporal | Cobertura incompleta; campos ausentes continuam N/D |
| Analysis / Match Intelligence | Agregados, divisões casa/fora/competição, séries por jogo e médias móveis já existentes | Gráficos, líderes e tabela jogo a jogo permanecem como base | Comissão recebe referências pré-partida e pode contextualizar a partida contra temporada e últimas cinco exportações anteriores | Não há cronologia de xG por evento nem métricas táticas não exportadas |
| Player Analysis | Radar, atributos, perfis de função, percentis, OVR/POT, histórico individual e estatísticas detalhadas | Análise determinística e comparações de clube/liga são preservadas | Relatório individual acrescenta peer group do elenco, amostra, minutos, forma e contribuição MatchStats | Comparações por posição observada ainda dependem de captura com proveniência confiável |
| Comparações de elenco, posição e grupo | `server_query_entities.py` e `atlas/commission.py` | Comparações cadastrais continuam nas telas existentes; tabelas detalhadas não viram o painel principal | Relatório contextual pode mencionar concorrentes de grupo nominal, com minutos e amostra | Grupo posicional nominal não comprova função tática equivalente |
| Evolução individual | Rating/minutos por atuação, MatchStats ligados e histórico OVR/POT | Abas de partidas e desenvolvimento mantidas | O relatório de partida individual compara a atuação com até cinco aparições MatchStats anteriores | Sem granularidade por período em campo ou função |
| Technical Commission | Política de amostra e notas ponderadas da Comissão; tendências coletivas existentes | Painel coletivo e ferramentas de elenco permanecem integrados ao Atlas | Diagnóstico determinístico separado de interpretação Ollama e comparação histórica | Qualidade esportiva ainda requer avaliação humana contra partidas reais |
| Relatórios da Comissão | Fatos do Atlas com entidade, equipe, período e métrica | Partida, atuação, perfil e Comissão | O botão consulta o relatório salvo ou solicita uma leitura para o escopo selecionado | As fichas exibem referências, origem do resumo e estado de revisão |

## Fontes e limites das afirmações

- **Extraído:** valores presentes em snapshot, fixture, exportação MatchStats completa ligada, histórico de rating/minutos ou atributo cadastrado.
- **Derivado:** taxas e médias produzidas pelos cálculos de `atlas/match_stats.py`, contexto pré-partida agregado e métricas da Comissão Técnica. O contexto de partida exclui datas iguais/posteriores ao jogo analisado e exports posteriores ao snapshot selecionado.
- O painel da Comissão consulta o snapshot selecionado no cabeçalho. A posse média do clube usa o lado registrado para seu ID em cada jogo coberto pelo save FC26 até esse corte. O painel informa jogos com posse sobre os jogos concluídos.
- **Indisponível:** pressão coletiva, altura de linha, evento com minuto, coordenadas, disponibilidade física, hierarquia formal e funções táticas quando não há fonte específica. Nenhum valor ausente é tratado como zero.
- A posição observada é aceita somente quando `actual_position_source` é `career_playermatchratinghistory_position` ou `career_playerlastmatchhistory_latest_match` (histórico de rating com slot de escalação, ou posição da última partida comprovada pelo histórico de partidas do jogador). Ela não confirma titularidade, função ou movimentação.
- Dados profissionais e futebol jovem 5x5 permanecem separados. O save EA FC segue somente leitura e nenhuma mudança de exportador Lua foi necessária.

## Política de amostra e comparação temporal

- Os cortes do Hub continuam: utilizável com pelo menos 300 minutos e 3 atuações válidas; confiável com 450 minutos e 5 atuações. São rótulos de amostra, não regras universais para relevância esportiva.
- Forma individual mantém até cinco atuações válidas, ponderadas por minutos.
- Referência coletiva pré-partida contém médias da temporada até a data e médias das últimas cinco partidas detalhadas elegíveis, além de divisão casa/fora quando há amostra. Cada métrica leva a própria contagem de jogos não ausentes.
- A partida recebe também um resumo `match_comparisons`: valor atual, média da temporada, média das últimas cinco, diferenças e contagens de referência, com unidade e identidade da equipe explícitas. Gols por partida são derivados dos placares históricos elegíveis; o relatório não deve comparar totais de gols com médias por jogo.
- A referência `against` descreve o conjunto de adversários enfrentados antes da partida; ela não mede a forma histórica do adversário nomeado no jogo atual. O contexto marca a história específica desse adversário como indisponível quando não existe essa fonte.
- Referência individual usa até cinco atuações MatchStats anteriores elegíveis; posição observada só entra com proveniência confiável. Não se atribuem ações de uma partida a posições por intervalo.
- Contextos são filtrados por `career_id`, time gerenciado e `import_sequence` selecionado. Plymouth Argyle e Sheffield United não são cruzados.

## Relatórios estruturados

### Sugestão de XI no pré-jogo

O **Pré-jogo** apresenta competição, mando, data, a classificação de cada clube em sua própria liga, os compromissos anterior e seguinte e até cinco resultados por equipe. Os links de calendário e confrontos abrem cada partida no mesmo corte. A classificação requer cobertura suficiente dos clubes e desempate verificável. Quando o corte do pré-jogo tem cobertura incompleta, o Atlas procura uma tabela válida nos 14 dias anteriores da mesma temporada e exibe sua data. Os campos importados de posição com zero partidas não sustentam a classificação. Quando falta rodada oficial de liga, a tela mostra a ordem no calendário da carreira. Rivalidade aparece como **Sem registro**.

Em **Preparar o XI**, o Atlas calcula a sugestão mesmo com a IA desligada. A escalação gravada pode ser expandida abaixo para comparação. O cálculo preserva mais titulares em fase eliminatória identificada, em FA Cup e Carabao Cup, ou no confronto de dois clubes do G6 da mesma liga. Nos demais jogos, um intervalo de até três dias antes ou depois do compromisso dá mais peso à rotação. O critério aplicado aparece no contexto da partida.

O cálculo combina encaixe de posição, GER, nota média ponderada por minutos e XI gravado. A forma pesa a partir de três atuações somando pelo menos 180 minutos com nota, nas últimas cinco atuações registradas do atleta. A carga usa a minutagem registrada nos últimos cinco jogos do clube. A falta de minutos registrados não dá vantagem de rotação. As indicações de banco ou reserva no XI sugerido incluem a evidência individual. Quando a justificativa é carga ou forma comparável, a ficha aponta o titular de referência da posição.

O botão **Revisar escalação com IA** usa o mesmo recorte e a sugestão inicial como referência. A revisão precisa trazer 11 IDs distintos do elenco em vagas compatíveis. A interface mostra os números do banco do Atlas, com o modelo separado do XI calculado. A sugestão é para consulta. As alterações de escalação e a checagem de disponibilidade acontecem no FC26.

A regra de comparar a mesma vaga com amostra suficiente foi inspirada em `gerar_contexto_tatico_funcional.py` do Sheffield Hub. O leitor `fc26_match_context.py` do Hub identifica rodada e fase a partir de partidas já concluídas. O pré-jogo do Atlas usa somente os campos ligados ao jogo futuro. [Regressões da escalação](../tests/test_pre_match_selection.py)

Cada resumo e conclusão tem `kind`: `fact`, `inference` ou `hypothesis`. Hipóteses exigem campo `limitations`. Todas citam IDs de fatos presentes no contexto. A validação local verifica JSON, IDs de fontes citadas, números contidos nos valores dessas fontes, limites de fonte e contradições objetivas conhecidas; ela não mede qualidade esportiva nem usa o mesmo LLM como único avaliador. O prompt orienta o modelo a usar comparações pré-calculadas e evitar misturar equipes, unidades ou recortes temporais.

As fichas de partida e jogador abrem pelos dados do jogo. O botão de análise escolhe o escopo da partida, da atuação ou do perfil e reutiliza a leitura compatível antes de consultar o provedor. A captura, o vínculo do MatchStats e a navegação não iniciam geração de relatórios. O processamento retroativo continua disponível por ação explícita na Comissão. O cartão mostra a origem do resumo e abre as fontes que têm uma seção correspondente na ficha. O painel **Cobertura e validação** exibe a cobertura disponível e o número de frases filtradas. Quando o provedor está indisponível, o cartão usa o resumo calculado pelos dados do jogo, se houver. O diário legado e as perguntas ao treinador ficam fora das fichas esportivas.


A validação informa a cobertura e as frases filtradas. A utilidade esportiva do texto é avaliada separadamente. O cache usa a versão geral do relatório (v37), versões de contrato por modo, carreira, snapshot, modelo, escopo de continuação e hash das fontes.

Antes de reutilizar um relatório da versão atual, o Atlas revalida suas afirmações
do modelo contra o catálogo de fatos original e as regras atuais. Isso também
impede a reutilização de textos que ficaram incompatíveis após uma correção das
regras sem mudança de versão. Resumos calculados pelo Atlas não passam pelo
validador de frases do modelo. A consulta não altera nem apaga o cache e não chama
o provedor. Um relatório incompatível é ignorado; a geração continua dependente
de ação explícita. A [auditoria de 01/12/2026](auditoria-comparacao-relatorios-2026-12-01.md)
documenta três casos reais e as regressões em `tests/test_commission_cache_coherence.py`.

O Ollama é opcional. Sem serviço local, as estatísticas, gráficos e comparações do Atlas continuam disponíveis. Relatórios existentes podem ser lidos do cache; uma chamada falha não grava uma análise nova. O piloto Windows com `qwen3.5:9b` foi executado em uma cópia do workspace Plymouth, nos checkpoints inicial (22/07/2025), intermediário (20/09/2025) e recente (25/10/2025): 12 chamadas reais v30 e três revalidações individuais v31 responderam sem cache e sem falha de conexão. O piloto encontrou uma falha de proveniência no modo individual (o modelo citava `matchstats`, mas os valores pertenciam à linha do jogador), corrigida no v31. Mesmo após a correção, as três revalidações individuais mantiveram `review_required` e rejeitaram de quatro a sete afirmações por relatório. Algumas recomendações continuaram genéricas ou não suficientemente ligadas a uma comparação histórica. Portanto, o piloto confirma conectividade, persistência na cópia e a correção da referência individual; **não demonstra qualidade esportiva suficiente para liberar o replay cronológico completo**. O replay completo permanece pendente até nova avaliação aprovar os relatórios coletivos e individuais sem falsos positivos relevantes.

## Avaliação reproduzível e alcance da evidência

Nos relatórios de partida e de atuação, **Estatísticas individuais** mostra as
métricas do participante diretamente das fontes do Atlas. No relatório coletivo
é possível selecionar um participante do export vinculado. A tabela também está
disponível em resumos automáticos e no cache compatível. O texto da Comissão usa
seu próprio catálogo de fatos, com o mesmo recorte da partida. [Relatórios por período](monthly-reports.md)

`tests/fixtures/commission_intelligence_cases.json` contém doze casos sintéticos de contrato, incluindo contradição entre placar e desempenho, conversão, defesa, comparação individual, posições, amostra pequena, divergência de fonte e hipótese não comprovada. Os testes adicionais validam o pacote de comparações, pedido de contexto, sanitização e reenvio das respostas e cache separado. A amostra da carreira do Plymouth na Entrega 5 usa os relatórios salvos para medir a validação das fontes e discutir a utilidade do texto em cada caso. [Resultado da Entrega 5](auditoria-ux-funcional-2026-11-27.md#entrega-5--medir-a-utilidade-da-leitura-assistida--30112026)
