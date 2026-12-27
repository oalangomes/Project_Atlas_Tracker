# Atlas Intelligence · Estabilização no Luna

Rodada de 24/12/2026. O [roteiro das Etapas 2–4](atlas-intelligence-homologacao-luna-etapas-2-3-4.md#atlas-ativo-no-luna) aponta para o [executor online](../tests/qualify_intelligence_live.py).

## Parecer

**Leitura online aprovada no cenário observado. Comissão ainda em homologação.** A revisão original sobreviveu a duas varreduras de mídia sem trabalho. O Atlas entregou evidências às ferramentas e aos modelos. As perguntas abertas e a conversa de janela ainda não demonstraram uma investigação completa e útil. Recomenda-se resolver a finalização da resposta e o uso das consultas antes de avançar para a Etapa 5.

## Ambiente e escopo

- ARGILA, carreira 1, Plymouth Argyle, temporada 2, H publicado na época 2. A API e a leitura do H coincidiram no snapshot 187 de 10/01/2027, sequência 186. SHA-256 `81e6046609d42635e5e3ede7411d79af9008e4e5ae69a0e5bf88f51c82a240d6`. Revisão MatchStats `ada4cf8119441dfe5dff521761559cb32ccfea78fb6b6873958948b9a7b91f63`.
- Importação `degraded` por 78 valores de Profitability fora da faixa, retidos na fonte. A auditoria esportiva não usou esses valores. A cobertura parcial dos jogos é uma ressalva independente.
- Código local ainda sem commit, com os componentes da Etapa 4 do PR #30 e alterações paralelas no checkout. Atlas 1.2.7, OpenCode 2.4.6 e Ollama 0.40.8 no Windows. Inferência local, teto de 120 s por edição no ensaio, até 8 consultas adicionais, 32 páginas, 512 KiB de fontes e 16 KiB de evidências compactas. Os limites do produto foram preservados.
- Um reinício autorizado pelo encerramento normal e reabertura com `run.py --desktop`. Mesmo workspace, caminho, hash, revisão MatchStats e watcher ativo. A Comissão rodou via `Department` em diretório temporário, sem publicar memória ou decisões no histórico operacional. As consultas esportivas usaram o H publicado em leitura, sem cópia, checkpoint forçado ou abertura imutável.
- Rodadas em série com `qwen3.5:9b` (`6488c96fa5faab64bb65cbd30d4289e20e6130ef535a93ef9a49f42eda893ea7`) e `gpt-oss:20b` (`17052f91a42e97930aa6e28a6c6c06a983e6a58dbb00434885a0cf5313e376f7`). Temperatura do cache e consumo exato de tokens por turno não foram medidos.

## Diagnóstico e correção

| Observação | Evidência | Tratamento |
| --- | --- | --- |
| Ambiente de leitura restrito | Oito leituras consecutivas do mesmo observador retornaram oito valores diferentes com WAL vazio e contador H estável. Houve também falha de abertura da autoridade. A conta normal completou 12 consultas curtas. | Executar com o usuário do Atlas. O [observador](../scripts/atlas_sports_knowledge.py) recusa variação contínua como `revision_unstable`. Esse sinal também pode ocorrer sob escrita intensa. Não foi provada uma causa específica de permissão no Windows. |
| Escrita periódica sem trabalho | A cada minuto avançavam `data_version` e `hybrid_writes.epoch`. Na amostra dos cabeçalhos do WAL só apareceu a página 197, de `hybrid_writes`. A varredura de mídia tinha zero arquivos. | A [reconciliação de mídia](../atlas/media_sources.py) sai quando não há candidatos e abre a transação somente na primeira alteração. O contador do adaptador e as proteções de geração, cursor e revisão permanecem ativos. |
| Antes do reinício | A sessão de 67,8 s atravessou uma varredura. O observador passou de 2 para 3. A nova consulta com a revisão original falhou corretamente. Qwen teve recusas de revisão em C02 e H/137. GPT-OSS teve uma em C03. | As recusas anteriores continuam registradas. Não se aproveitou uma resposta de outra revisão. |
| Depois do reinício | A mesma sequência durou 130,9 s. Varreduras às 00h35 e 00h36, revisão estável no mesmo observador, de 2 para 2. A última consulta foi aceita com a revisão inicial. | A prova cobre o indexador ocioso. Uma gravação real continua invalidando a sessão. Os valores de `data_version` de conexões diferentes não são comparáveis. |
| Executor | O roteiro anterior montava julho de 2027 até janeiro de 2027 e exigia `ok` mesmo para cobertura parcial. Na primeira sondagem do novo executor, `mode=exact` explícito divergiu da consulta normalizada com versão estável. | Usa o primeiro snapshot da temporada do clube, 05/07/2026, e o fim do corte. Preserva `partial` com linhas. O [consumidor](../atlas/intelligence_products.py) normaliza o modo exato e distingue resposta incompatível de mudança de revisão. Uma nova sessão só é automática no diagnóstico curto, no máximo uma vez. |

## Etapa 2 e controles dirigidos

| Produto | Evidência e limites |
| --- | --- |
| Desempenho | Dezembro teve 8 partidas e 7 exports. Janeiro até dia 10 teve 2 partidas e 2 exports. Partidas e campos dos 57 jogadores de cada mês conferidos contra a rota nativa. Os dois Markdown coincidiram. |
| Temporada | 35 partidas. A união julho–dezembro com dezembro–janeiro coincidiu com a temporada e com a rota do intervalo, sem duplicação. |
| Evolução | 57 atletas conferidos na projeção pública. Robertson teve +1 no geral mensal e +3 acumulado. Markdown individual conferido após exclusão da seção privada de contrato. |
| Paginação | 76 páginas em nove consultas de relatório, com conferência dos vínculos das linhas e revalidação independente do último recibo de cada consulta. |
| Comissão | As 16 operações retornaram fatos em três investigações dirigidas. Exemplos incluem cadastro profissional de MacKenzie, pé esquerdo, perna ruim 5, função no preset, posição observada e taxas. Para Robertson, NPK-xG de 0,57 por 90 min usou 1.729 minutos pareados em 27 jogos no H/187. |
| Discordância | A rota nativa registrou Jack MacKenzie com 367 minutos em 4 jogos de dezembro antes do teste. A pergunta usou o nome, sem ID. O Qwen buscou o atleta e o desempenho correto com cobertura parcial. A resposta foi recusada. |
| Controle histórico | H/137 de 30/08/2026 é substituto, sem prova do instante original. Mbandi constava na academia em H/137 e H/184 com a mesma identidade temporal. Allen constava no profissional em H/184 de 01/01/2027. Nenhum desses registros comprova elegibilidade, termos ou motivação. |
| Denominador | Em H/184, 2,68 passes-chave por 90 de Robertson usavam 1.680 minutos pareados e 26 jogos. A tentativa de substituir a amostra por 402 minutos foi recusada com `claim_mismatch`. A contraprova alterou apenas o objeto em memória. |

## Etapas 3 e 4

Os números entre parênteses indicam consultas adicionais registradas pelo host. As duas leituras da síntese inicial ficam fora da contagem. Uma recusa de formato não permite inferir o conteúdo do parecer.

| Sessão | Qwen | GPT-OSS |
| --- | --- | --- |
| Controle | `unsupported_narrative` (0) | `invalid_narrative_references` (0) |
| C01 · diagnóstico | `invalid_investigation` (7) | Concluída, sem diagnóstico suficiente (0) |
| C02 · prioridades | `call_budget_exceeded` (8) | `invalid_investigation` (0) |
| C03 · descoberta | `invalid_investigation` (8) | `incompatible_comparison` (4) |
| C01 · repetição | `invalid_investigation` (0) | `invalid_reference` (0) |
| Janela atual · turno 1 | `call_budget_exceeded` (8) | `invalid_narrative_references` (0) |
| Discordância | `invalid_investigation` (2) | `invalid_reference` (0) |
| CU-03 · turno 1 | `invalid_investigation` (8) | `invalid_investigation` (8) |

**Estabilidade.** As 16 edições foram iniciadas e encerradas sem `revision_changed` ou `revision_unstable`. O Qwen fez 41 consultas adicionais em 244,2 s acumulados. O GPT-OSS fez 12 em 331,6 s. A consulta C03 do GPT-OSS durou 78,9 s com quatro leituras adicionais. O modelo tentou uma comparação incompatível. A rejeição foi mantida.

**Autonomia e investigação.** O Qwen buscou dados por iniciativa própria, mas em dois casos esgotou o orçamento. Na janela atual fez oito consultas de elenco. O GPT-OSS concluiu tecnicamente uma de oito edições. Em C01, reproduziu clube, data e 32 inscritos e sugeriu investigar cobertura e tática sem consultar essas fontes. A repetição falhou. Os demais 15 pareceres foram recusados, sem avaliação de conteúdo oculto.

**Rubrica da única resposta pública.** Profundidade 0/2 pela ausência de investigação, relevância 1/2 por identificar o grupo e uma frente a explorar, utilidade 0/2 por faltar uma ação fundamentada. Total 1/6, avaliação técnica do revisor automatizado. Avaliação humana pendente. Os outros resultados não recebem nota esportiva.

## Critérios e limites da avaliação

| Critério | Resultado | Alcance |
| --- | --- | --- |
| CT-01 | Parcial | Interface local em ARGILA, Plymouth, snapshot 187. Acesso por Desempenho, modelo local, histórico e retorno com a data preservada. Sem troca de seletor durante uma edição real. |
| CT-02 | Parcial | Histórico isolado e registros conferidos em cada corte. A retrospectiva conversacional não chegou a ser executada. |
| CT-03 | Aprovado na amostra | Rotas, Markdown, MCP, revisões e paginação conferidos. Os testes sintéticos preservam a recusa de versão e geração divergentes. |
| CT-04 | Parcial | Denominador adulterado recusado e unidades conferidas. O modelo não entregou uma comparação esportiva completa validada. |
| CT-05 | Não validado no Luna | A correção sobre Ítalo depende do primeiro parecer. Há cobertura sintética. |
| CT-06 | Parcial | Ferramentas restritas e filtragem de atributos verificadas. Testes adversariais restritos à suíte. |
| CT-07 | Parcial | Recusas e orçamento observados no serviço. Cancelamento e timeout cobertos em testes, sem manipular trabalhos operacionais. |
| CT-08 | Parcial | Serviço com memória externa desligada, persistência e decisões distintas em testes sintéticos. Sem aprovação editorial, confirmação de decisão ou publicação no ambiente do treinador. |

**CU-03.** CA-03.1 parcial pelas consultas sem parecer validado. CA-03.2 a CA-03.6 não demonstrados na conversa real. CA-03.7 parcial pela confirmação dirigida das inscrições posteriores. Os turnos dependentes ficaram bloqueados, inclusive a contraprova de elegibilidade. A referência histórica substituta não comprova a data original da conversa.

**Regressão.** Na homologação local, passaram 79 testes Python e 198 do frontend. Na validação isolada do PR #30, passaram os mesmos 79 testes Python e os 197 do frontend presentes na branch. O teste adicional de reconexão da web privada pertence a outra frente e ficou fora da entrega. O navegador do Playwright não estava instalado. A conferência da janela do Atlas foi feita no Edge pela acessibilidade do Windows. A tela operacional manteve as mesmas oito edições anteriores. As edições da bateria pertenciam apenas ao serviço isolado.

**Próximo teste recomendado.** No mesmo corte, instrumentar os motivos de rejeição do contrato final por campo e tipo, sem guardar a saída bruta nem relaxar as regras de evidência. Repetir controle, C01 e discordância e exigir uma conclusão sustentada. Só então refazer as cadeias de quatro turnos. Nenhum modelo está qualificado para uso padrão.
