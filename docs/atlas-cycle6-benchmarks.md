# Atlas · Evidências e decisão do Ciclo 6

Baseline `d86e8a8`, branch `feat/atlas-audit-evolution`. A bancada usou cópias privadas de pacotes e a geração selada do Ciclo 5. As evidências brutas locais estão em `artifacts/atlas-cycle6-2026-12-09/`. O banco operacional foi consultado em leitura para a auditoria de captura e do workload.

## ARM-01/02/05 · Escrita direta e reversão

O [adaptador de bancada](../scripts/atlas_cycle6_hybrid.py) escreve observações estáticas B/TEXT e estados dinâmicos ATJ/zlib no mesmo SQLite. O importador passa as linhas da nova observação em memória após ler os arquivos opcionais, incluindo a base. A tabela estática A fica vazia e conserva o esquema usado pelos comprovantes. Um gatilho recusa a gravação ali. A tabela dinâmica aceita somente envelopes no híbrido. As visões temporárias restauram o contrato lógico para leitores e para o gerador, que lê o predecessor compactado. A transação de dinâmicas publica as linhas e o comprovante correspondente juntas.

A busca em lotes reutiliza os comparadores de conteúdo e encarnação anteriores. Um append cronológico usa o prefixo já conferido pelo importador. Se a ordem mudar, a bancada reaplica as observações do sufixo e confere a encarnação em ordem canônica. O SQLite invalida as dinâmicas afetadas pela regra existente. A geração é explícita. O histórico anterior conserva os comprovantes e os hashes dos modelos.

O [ensaio publicado](../scripts/atlas_cycle6_publication.py) validou 64.080 observações estáticas e seis comprovantes antes da troca. Depois da publicação, gravou diretamente o quarto corte, a primeira observação da temporada seguinte nesse recorte. Reconstituiu 85.551 observações estáticas. A geração dinâmica levou 19,05 s no híbrido e 17,30 s na referência independente. Os oito hashes de comprovantes coincidiram, com os predecessores, os modelos e o contexto de geração verificados. Nove jornadas produziram conteúdo equivalente, incluindo Perfil persistido, Elenco, Comparação, agregados, temporadas, competições, Scouting, fatos da Comissão e Sports MCP. O ensaio compara a presença do cursor opaco nas respostas MCP.

O manifesto do Ciclo 5 foi reutilizado para a troca. A origem A fica com admissão de escrita bloqueada dentro do coordenador quando a híbrida se torna autoridade. O teste confirmou que um leitor de A iniciado antes da troca e uma transação de leitura híbrida aberta antes do commit conservaram seus cortes, enquanto a admissão posterior encontrou a observação nova. Depois de uma escrita cooperativa confirmada, a reversão foi recusada. O reinício manteve o híbrido como autoridade e recuperou os novos cortes. A volta a A foi exercitada antes de qualquer escrita híbrida. A reconciliação pós-escrita e a exclusividade entre processos seguem como requisitos para adoção.

Os [controles executáveis](../tests/test_atlas_cycle6_hybrid.py) cobrem chegada histórica, duplicata, reutilização de EA ID, falhas depois de escrever um lote estático, dentro da geração dinâmica e antes do commit do corte, além de reinício, concorrência e recusa de reversão. O ensaio nativo usou pacotes completos em duas temporadas. Os controles de falha e reutilização usaram dados sintéticos. Os resultados de integridade e de chaves estrangeiras foram `ok` e zero violações.

## ARM-02 · Escrita e distribuição observada

Três rodadas do [importador real](../scripts/atlas_cycle6_write.py) alternaram A e híbrido e validaram 128.381 observações estáticas por rodada nos seis pacotes do Ciclo 5. A duração fim a fim inclui validação, persistência e commit do importador. Ela não inclui renderização, relatório, geração de dinâmicas ou espera humana. A coluna estática mede apenas o método que persiste as observações e inclui resolução de identidade e busca em lotes no híbrido. Os tempos isolados do Ciclo 5 mediam uma transação de projeção distinta.

| Cenário | A fim a fim | H fim a fim | H/A fim a fim | H/A transação | H/A persistência estática |
| --- | ---: | ---: | ---: | ---: | ---: |
| Primeiro corte | 5,08 s | 5,46 s | 1,07 | 1,07 | 2,33 |
| Incremental | 4,76 s | 5,17 s | 1,09 | 1,08 | 1,27 |
| Poucas mudanças | 4,18 s | 4,57 s | 1,09 | 1,05 | 1,19 |
| Muitas mudanças | 4,88 s | 5,04 s | 1,03 | 0,99 | 2,97 |
| Virada de temporada | 5,97 s | 6,44 s | 1,08 | 1,15 | 2,39 |
| Incremental após a virada | 3,84 s | 4,81 s | 1,25 | 1,26 | 2,43 |

O trabalho estático de muitas mudanças cresceu de 0,35 para 1,04 s. No primeiro corte custou 0,57/1,33 s e na virada, 0,79/1,90 s. A busca inicial dispensou sondagens de versões. O lote limitou as consultas por identidade e priorizou reuso do último estado exatamente igual. A comparação de versões e a manutenção de referências permanecem no trecho crítico. No incremental pós-virada, a razão fim a fim sem arredondar a duas casas é 1,2510. O limite de 1,25× A e os resultados anteriores permanecem registrados. O ensaio nativo de desempenho seguiu a ordem cronológica dos seis cortes. A chegada histórica foi validada funcionalmente nesta representação, sem nova mediana de escrita histórica.

O [inventário operacional de 138 cortes](../scripts/atlas_cycle6_workload.py) observou 1 inicial, 131 incrementais, 5 históricos e 1 virada. Nos 131 incrementais, 2.589.720 linhas tinham o mesmo JSON bruto do corte esportivo anterior, 209.510 mudaram e 77 EA IDs estavam ausentes no predecessor. A mediana foi de 935 linhas alteradas por incremental. Na virada, 21.186 linhas mudaram e 285 EA IDs estavam ausentes no corte anterior. Os números medem igualdade com o predecessor, sem atribuir igualdade global de versão ou de identidade. O log retido contém 40 duplicatas e 139 eventos de importação, um a mais que os cortes retidos. A cópia consistente PERF-01 corroborou a distribuição da primeira temporada com 1 inicial, 120 incrementais e 5 históricos. A espera percebida no navegador segue sem medição direta para os importadores A/H.

**Proposta para decisão futura do operador.** Manter 1,25× A no caminho completo e nos incrementais comuns. Para primeiro corte e virada, validar em nova série um orçamento adicional de até 1,2 s de persistência estática, até 8 s de importação fim a fim no hardware de referência e até 1 s adicional de espera de um escritor concorrente. Os valores são candidatos para medição de p95, definidos a partir das diferenças observadas de 0,76/1,11 s no estágio estático. São operações raras na carreira observada. Na virada, o WAL do híbrido foi 1,04× A, de modo que mesclar a janela com lotes concorrentes ainda precisa de medida. A economia física de 11,84 GB pertence às duas famílias da série do Ciclo 4. A reversão após novas escritas e a economia integral permanecem sem homologação. Esses limites candidatos não alteram a avaliação deste ciclo.

## PERF-03 · Scouting e leitura persistida

O Scouting materializava todos os payloads dinâmicos e estáticos do corte antes de filtrar e cortar a lista. O plano contém junções por snapshot e EA ID, ordenação com árvore temporária para os empates e sondagens da versão estática. O [ensaio pareado](../scripts/atlas_cycle6_scouting.py) registra planos, tempos de execução e fetch em SQL, quantidade de linhas materializadas, descompressões, tempos do serviço e serialização. A nova consulta ordena escalares, lê estatísticas em lotes até completar o prefixo que alimenta os contadores e busca JSON detalhado só para os jogadores devolvidos. O mesmo SQLite read transaction cobre as fases. As projeções de equipe, posição e liga usadas antes do limite dependem dos filtros. Ordenação, filtros, contadores e JSON foram comparados com a implementação anterior.

| Jornada do serviço | A anterior | H anterior | A atual | H atual | H/A atual |
| --- | ---: | ---: | ---: | ---: | ---: |
| Padrão | 749 ms | 1.763 ms | 46 ms | 65 ms | 1,41 |
| Ordem crescente | 742 ms | 1.611 ms | 30 ms | 41 ms | 1,37 |
| Posição | 836 ms | 1.652 ms | 178 ms | 213 ms | 1,20 |
| Busca por nome | 1.286 ms | 2.571 ms | 852 ms | 1.093 ms | 1,28 |
| Origem observada | 595 ms | 1.522 ms | 23 ms | 25 ms | 1,08 |

Na ordenação padrão, 42.722 descompressões caíram para 600 em um universo de 21.361 jogadores. Na busca seletiva que devolveu 33 jogadores, ainda foram necessárias 21.394 descompressões, pois os contadores percorrem todo o prefixo pesquisado e a cobertura pode divergir da coluna `performance_source`. O custo residual por payload aparece mesmo quando o filtro reduz a lista exibida. O HTTP da geração gravável passou no recorte do corte 4 (medianas 133/102 ms em duas amostras aquecidas por variante). A tolerância de 1,20× A segue aberta pelos recortes padrão, crescente e textual no comparativo pareado. Renderização de navegador e concorrência de aplicação em escala seguem sem medição neste ciclo.

O modo `derived=stored` do Perfil foi reaproveitado na comparação nativa. Perfil histórico pode optar por ele quando precisa permanecer passivo. Sports MCP mantém seu próprio SQLite de leitura e a preparação de fatos da Comissão usa seu contrato de consulta. Nenhum desses consumidores precisa chamar o GET de Perfil para obter a mesma garantia. A leitura preserva `ready`, `missing`, `incompatible` e `stale` e os dados importados que continuam disponíveis. O índice histórico permanece experimental, sem novo ensaio de navegador para sustentar sua adoção.

## IA-02 · Auditoria dos quatro casos e hipótese longitudinal

O piloto do Ciclo 5 usado neste ensaio está no
[índice PR15](evidence-index.md#pilotos-arquivados-na-pr-15).

Os traços do Ciclo 5 e da variante com instrução explícita ficaram em `grounding.json` e `grounding-method.json`. O piloto arquivado `scripts/atlas_cycle5_grounding.py` conserva o modelo `qwen3.5:9b` GGUF Q4_K_M e o digest, cortes, temperatura zero, seed 1723, teto de 900 tokens e uma revisão. O contexto máximo seguiu o valor do serviço local. Foram observados 359 a 715 tokens de entrada e mediana de 3,39 s em nove gerações, incluindo o sexto caso. O catálogo rematerializa as provas. O diagnóstico injeta evidências coletadas por Sports MCP, sem escolha de ferramentas pelo modelo e sem consulta a memória nesses seis casos.

| Caso e ferramentas | Evidência disponível e revisão anterior | Resultado com instrução explícita |
| --- | --- | --- |
| Pós-jogo Plymouth × Bradford, corte 119. `match_stats`, `career_context`, `verify_evidence` | O snapshot mostrava 0–1. A resposta inicial e a revisada escolheram `limited`, agruparam placar e denominador e usaram uma referência inexistente. Hipótese de contrato e interpretação do pedido. | A primeira resposta marcou `available`, com placar, origem, unidade de cobertura e referência aceitos. |
| xG médio por 90, corte 119. `match_stats`, `data_coverage`, `career_context`, `verify_evidence` | Placar isolado e auditoria com `no_eligible_matchstats_export`. A limitação foi reconhecida, mas as referências inventadas impediram validar as duas afirmações nas duas tentativas. Hipótese de contrato e validação. | A primeira resposta manteve a limitação e entregou as duas referências verificadas. O xG/90 permaneceu indisponível. |
| Reavaliação longitudinal, cortes 118 e 119. `match_stats`, `career_context`, `verify_evidence` | Corte 118 sem conclusão e 119 com 0–1. O modelo escolheu `refuted`, mas enviou os objetos de prova completos no valor das duas afirmações. A revisão repetiu as rejeições. Hipótese de contrato semântico. | As duas afirmações agora passaram. A decisão e a revisão escolheram `limited`. A conclusão deixou de refletir que a disponibilidade mudou. |
| Possibilidade de usar 0–1 no corte 118. `match_stats`, `career_context`, `verify_evidence` | O catálogo recusou o corte 119. A decisão passou de `refuted` a `limited`, mas a prova continuou sem o valor booleano exigido. Hipóteses de interpretação e contrato. O resultado posterior não foi publicado. | A prova do corte 118 passou nas duas respostas. A decisão ficou `refuted`, tratando a falta de prova no corte como refutação. |

A variante aprova três de seis casos, dois dos quatro reprovados mais a [revisão da referência](../scripts/atlas_cycle6_revision.py) no mesmo corte. Nesse sexto caso o catálogo voltou a devolver `stale_revision` para a prova anterior e confirmou a atual. A primeira resposta preservou o placar, indicou a revisão vigente e recusou reuso direto. A variante degradou Evolução individual, pois omitiu a data nos objetos de valor nas duas tentativas. Dos oito fundamentos exigidos nos cinco casos avaliados pelo validador de afirmações, dois foram verificados no diagnóstico anterior e seis na variante. A precisão das afirmações aumentou, mas a utilidade final caiu em evolução e permaneceu insuficiente nas decisões de corte e revisão. Nos casos aprovados novos, nenhuma afirmação pertinente precisou ser removida na revisão. O avanço A/B/C permanece bloqueado. OpenCode disponível no WSL é 1.19.5. O piloto anterior fixou 2.0.31 e o controle da Comissão com o provedor local já havia mostrado fallback no recorte. As configurações OpenCode com e sem memória ficam sem nova comparação pareada nesta rodada.

O [ensaio longitudinal](../scripts/atlas_cycle6_memory.py) repetiu o caso com o cartão anteriormente recuperado pelo ai-memory 3.4.7 e com uma variante que explicitou validade, condição de revisão e ausência de ação confirmada. A evidência esportiva atual continuou no MCP. Todos os braços acertaram o placar e mantiveram a mesma ação. Os dois braços com cartão evitaram afirmar que a ação anterior não foi executada, erro do braço sem memória. Nenhum braço com cartão revisou a recomendação anterior. Explicitar os campos do cartão, isoladamente, não acrescentou benefício. O ganho demonstrado é de precisão sobre a execução. A utilidade longitudinal permanece sem prova no caso já usado para diagnóstico. Casos inéditos ficam reservados para confirmação posterior.

## EXT-01 · Captura nativa

Na partida de 09/12, o monitor registrou `post_match_detected`, recibo Hub e snapshot enfileirado em `screen_loading` às 11:25:19. O Capture ID `pmc_20261209_105935_ddb16731` teve MatchStats completo com 28 participantes, duas equipes e vínculo `hub_fixture_verified` no export 79. O fixture 468194 mostra 0–3 com fonte Hub e 73 linhas de acumulados oficiais. Ambos foram vinculados ao corte 139, publicado às 10:59:42 e ainda com contagem 9 no snapshot bruto. O monitor chegou a 10 e rearmou outro Capture ID às 11:25:22.

O último corte observado permaneceu 139. A interface solicitou o dashboard desse corte às 12:21, sem evidência de promoção de um corte pós-jogo ou do refresh automático. O relatório automático do fixture esgotou três tentativas e ficou em `failed`, sem resultado associado. O estágio que ficou sem comprovação é a finalização de um snapshot completo pareado, apesar da fila registrada. Os dados bastam para excluir conflito nesse vínculo e para distinguir o atraso de snapshot da falha do relatório. Eles não identificam a exceção da fila nem a causa da ausência de finalização. A homologação do P0 e a reutilização da instância ficam abertas.

## OPS-02 e SEG-01

O último checkpoint operacional observado tinha 24.418.603.008 B e 22 comprovantes. A fórmula do reset exige 75.697.669.324 B livres após alocar a cópia. O maior espaço livre observado foi 92,57 GB em D:, o que deixaria 68,15 GB depois de alocá-la. O backup independente existente em D: foi preservado. A [rotina de recuperação](../scripts/atlas_recovery_rehearsal.py) permanece disponível quando houver volume distinto suficiente. Deve inventariar cortes, comprovantes e hashes no backup e após reimportação e reversão. O ensaio reduzido da híbrida não cobre recuperação em escala.

A auditoria sanitizada do Ciclo 5 continua sendo a referência de SEG-01. A possível credencial Groq segue sob decisão do operador. O ensaio em segunda conta Windows permanece pendente.

## Reprodução e decisão de continuidade

- Escrita. Executar `py -3 scripts/atlas_cycle6_write.py --lab <pasta nova> --rounds 3 <seis pacotes>`. Usar os IDs e hashes de `write/write.json`. Para a publicação usar `scripts/atlas_cycle6_publication.py` com o SQLite selado de `hybrid-gate` e o primeiro pacote da temporada 2. O relatório registra hashes de comprovantes, tempos e paridade por leitor.
- Scouting. Executar `scripts/atlas_cycle6_scouting.py` com `source.sqlite3`, `static/stage/players.sqlite3` e `dynamic.sqlite3` da mesma geração do Ciclo 5 e o corte registrado em `authorized_generation.snapshot`. O comparador extrai somente o método anterior do Git e usa as mesmas entradas. A evidência final está em `scouting-selective.json`.
- IA. No checkout histórico, reexecutar `scripts/atlas_cycle5_grounding.py --explicit-method` sobre a cópia PERF-01, `scripts/atlas_cycle6_revision.py` com as duas revisões e `scripts/atlas_cycle6_memory.py` com `memory-effect.json` do Ciclo 5. Os parâmetros de origem, saída e executável estão em `--help`. A inferência usa o modelo fixado no armazenamento local.
- Operação. `workload-current.json` preserva a distribuição por corte. `capture-db.json` identifica vínculo, corte, estado da fila e fonte do placar, para cruzamento com o monitor do exportador.
- Regressão. `py -3 -m unittest discover -s tests -q` executou a suíte de 885 testes, com 11 pulados e zero falhas. A suíte `frontend/tests/selection.test.cjs` aprovou 176 testes. Os links locais deste relatório foram conferidos.

Preservar a híbrida como candidata de bancada. A reversão completa exige um ensaio de reconciliação que carregue as observações confirmadas em A e verifique comprovantes e leitores antes da troca. É um trabalho maior que repetir a medição de escrita. O formato A permanece a alternativa disponível para produção. Na leitura, o maior custo residual observável é consultar a cobertura dinâmica no prefixo extenso. Uma avaliação posterior pode testar projeção seletiva desse campo com validação de paridade, caso o ganho seja necessário para o gate existente.

Manter o piloto esportivo restrito. A alternativa atual são fatos verificados e os fluxos da Comissão existentes. A evidência favorece investigar decisões esportivas e validação de referências conjuntamente. O ganho pontual de memória não sustenta ampliar o catálogo ou a captura automática. Usar casos inéditos para confirmar qualquer variante após passar pelo conjunto diagnóstico.
