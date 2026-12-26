# Atlas Intelligence · Matriz de verificação das Etapas 2 a 4

**Estado** — Paridade global inconclusiva. Os Planos 01 e 02 acrescentaram controles sintéticos, pares tipados e seis produtos coletivos. O aceite depende de uma execução operacional com build, corte e política comparáveis.

Referências do projeto — [Plano vigente](atlas-intelligence-implementation-plan.md), [CU-03 e CT-01 a CT-08](atlas-intelligence-use-cases.md), [contrato do Sports MCP](sports-mcp/response-contract.md), [relatórios temporais](monthly-reports.md) e [homologação de 24/12](atlas-intelligence-homologacao-real-20261224.md).

## Execução do Plano 01

| Camada | Evidência observada | Estado |
| --- | --- | --- |
| Inventário HTTP e MCP | O catálogo por perfil e variante passou pela revisão independente. A prova percorre o despacho real em casos selecionados e verifica deriva do restante da superfície descoberta. | Disponível para detectar alterações e acompanhar lacunas |
| Identidade de código | Os três pontos de entrada em subprocessos sintéticos publicaram o mesmo build. Um inicializador ou manifesto antigo deixou o build inconclusivo. | Prova sintética aprovada |
| Identidade do par de desempenho | H33 `view=snapshot` local e Evolution emitiram a mesma identidade em fixture H. Uma alteração de MatchStats do mesmo comprimento mudou o testemunho no mesmo corte. O validador interrompe ao encontrar identidade incompleta ou divergente. | Prova sintética disponível. Validação operacional `blocked` |
| Comparador | A revisão independente percorreu o fluxo com Stdio e cursores reais, fixtures sintéticas e HTTP controlado. Os controles rejeitaram mudança de revisão, recibos inválidos, ordem invertida, fragmentos do mês errado e identidade mensal incompatível. | Prova sintética aprovada |
| Limite Evolution | `tools/call` e `tools/list` respeitaram 61.440 bytes no envelope completo, inclusive com ID longo. A revisão recuperou os 37 descritores do perfil privado na ordem original e recusou cursores alterados e de outra instância. | Prova sintética aprovada |
| Relatórios | Fixtures comparam os oito fundamentos, quatro fontes, quatro escopos de atributos, três idiomas, semestre e união de períodos. Três atuações com MatchStats somaram 34 passes em 277 minutos, com 75% de cobertura. O oráculo rejeitou um minuto indevido mesmo quando os canais produziram a mesma taxa. | Prova sintética aprovada |
| Partidas | Fixtures cobrem resumo, calendário, export completo e parcial, supersessão, ausência, placar Hub, posse e comparação pelos dois adaptadores. A revisão confirmou preservação do export histórico e consultas tipadas somente leitura no desktop. | Provas sintéticas aprovadas. Perfil remoto e homologação H pendentes |
| Processo HTTP ativo | A consulta estática do catálogo em `127.0.0.1:8765` retornou HTTP 500 por `ImportError` ao importar `rating_distribution`. Um processo Python novo importou a função da árvore local com sucesso. A sonda não selecionou um corte esportivo. | `blocked` |
| Aceite global | O manifesto mantém `verified_pairs` vazio. O aceite exige as entregas do Plano 02 e os testes operacionais no mesmo corte e build. | Inconclusivo |

O catálogo executável está em `tests/fixtures/sports_read_capabilities.json`. `tests.sports_surface_inventory.inventory_rows` fornece os registros por domínio, canal, perfil e variante. `candidate_targets` fornece candidatos para investigação. Um candidato identificado continua pendente de prova funcional. [Plano 01](superpowers/plans/2026-12-24-atlas-01-paridade.md) · [Plano 02](superpowers/plans/2026-12-24-atlas-02-produtos.md)

As sondas em subprocessos das três entradas com `--help` emitiram o build `6d9d98bbafe805757410b1703112a220a3e1e37183a0204bf527cb6cfcf5e8f1`. A prova HTTP/MCP do desempenho usou uma fixture H e hashes de build injetados para testar concordância e divergência. O teste de bootstrap verifica a identificação do código executado separadamente.

A suíte de 18 módulos passou com 220 testes na `.venv`. Na suíte ampla, 1.148 passaram e 28 foram ignorados, sem falhas. A suíte ampla usou Python 3.12 com as dependências da `.venv` no `PYTHONPATH`, pois o teste de reinício confere o PID do interpretador, que difere do PID do lançador da `.venv` no Windows.

### Cobertura operacional pendente

O inventário local contém **2.124 entradas**. Há 2.099 variantes esportivas e 25 exclusões operacionais justificadas. Entre as esportivas, 1.831 têm candidato sem prova operacional registrada (`unexecuted`) e 268 carecem de candidato concreto no perfil (`missing_peer`). Nenhuma entrada tem aceite operacional. O processo ativo não informou o build e nenhum corte H foi consultado nesta execução.

As contagens derivam de `inventory_rows` e `candidate_targets`. Uma entrada `pending` com candidatos conta em `unexecuted`, e uma entrada `pending` sem candidatos conta em `missing_peer`. O estado `excluded` fica fora do denominador de variantes esportivas.

| Domínio | HTTP `unexecuted` | HTTP `missing_peer` | MCP `unexecuted` | MCP `missing_peer` |
| --- | ---: | ---: | ---: | ---: |
| A · Contexto, histórico e qualidade | 26 | 2 | 83 | 184 |
| B · Relatórios e partidas | 628 | 0 | 921 | 3 |
| C · Jogadores, clubes e elenco | 20 | 0 | 42 | 40 |
| D · Painel, análise e Comissão | 38 | 0 | 29 | 3 |
| E · Competições, transferências e base | 14 | 2 | 26 | 0 |
| F · Leituras privadas, mistas e editoriais | 2 | 34 | 2 | 0 |

| Perfil | `unexecuted` | `missing_peer` | Exclusões |
| --- | ---: | ---: | ---: |
| HTTP `desktop.local` | 370 | 19 | 14 |
| HTTP `remote.owner` | 358 | 19 | 11 |
| MCP `commission.agent` | 41 | 0 | 0 |
| MCP `evolution.managed.private` | 532 | 40 | 0 |
| MCP `evolution.managed.read` | 530 | 38 | 0 |
| MCP `evolution.player.private` | 0 | 70 | 0 |
| MCP `evolution.player.read` | 0 | 70 | 0 |
| MCP `legacy.managed` | 0 | 10 | 0 |
| MCP `legacy.player` | 0 | 2 | 0 |

## Execução do Plano 02

O conjunto de pares disponível e seus filtros estão no [inventário bidirecional](superpowers/plans/2026-12-24-atlas-inventario.md) e no [contrato dos transportes](sports-mcp/response-contract.md#consultas-coletivas-por-snapshot). Após as correções de corte, identidade e denominadores, a revisão independente verificou os casos sintéticos em ambos os canais e executou 112 testes dirigidos.

| Frente | Entrega verificada com fixtures | Pendência de equivalência |
| --- | --- | --- |
| A · Contexto, histórico e qualidade | Contexto explícito, catálogo global, seleção de cortes, diagnóstico de captura e resumo de disponibilidade do MatchStats. | Relógio vivo, aliases, comparação geral de snapshots e cronologia com datas incertas. Auditoria por indicador e recibos de origem fora das projeções assinadas. |
| C · Jogadores, clubes e elenco | Pesquisa registrada e prospecção, ficha esportiva, histórico, atuações, opções de comparação, elenco, táticas gravadas e comparações por atleta, corte ou período. | Busca histórica e multientidade, ficha armazenada integral, filtros avançados da comparação de tela e variantes de apresentação e finanças do elenco. |
| D · Painel, análise e Comissão | Tendência com meses vazios, dois períodos, comparação de equipes, rotação por adversário e notas ponderadas sem persistência. | Projeções completas do painel, análise multitemporada por área, filtro de setor e Comissão integral. |
| E · Competições, movimentações e base | Catálogo e etapas observadas, classificação de liga e objeto, líderes em páginas, base, empréstimos e transferências com origem. | Atlas World misto precisa de leitura de geração armazenada com origem por linha. Retornos, taxas protegidas e variantes integrais de gestão permanecem pendentes. |
| F · Financeiro e editorial | Contrato observado e cobertura salarial no desktop local e no Evolution gerido privado, com recusa e reuso de recibo testados em perfis sem acesso. | Finanças de período, comercial, contratos integrais, dados manuais, diário e edições pedem política equivalente e disponibilidade histórica. O resultado esportivo de uma fila depende do documento autorizado que a fila referencia. |
| Produtos coletivos | Ranking, comparação, dossiê, constância, evolução e oposição com os dois canais, referências, valores esperados independentes e casos de indisponibilidade. | Identidade e evidência em execução H com o mesmo build. As ferramentas da Comissão dependem dessa prova. |

No histórico de empréstimos, o recibo distingue o corte da primeira observação, o da última e a origem da data de término. Uma observação posterior sem data preserva a data e a origem anteriores. Ausência da data permanece nula.

| Perfil | Leituras privadas desta etapa |
| --- | --- |
| HTTP desktop e proprietário remoto | O desktop tem as duas projeções tipadas no corte explícito. O adaptador remoto conserva Bearer e as rotas preexistentes de proprietário. |
| Evolution gerido com `--private-fields` | Campos de contrato observado e cobertura salarial autorizados pelo host. Os recibos são vinculados a essa política. |
| Evolution gerido padrão, Evolution vinculado a atleta, legado e ponte da Comissão | As duas operações financeiras acima ficam fora do catálogo. |

As exclusões operacionais cobrem administração de workspace, configuração, binários, tarefas, logs de importação e gerenciamento de mídia. O contexto da carreira, o calendário, a competição e o diagnóstico de captura concentram as referências esportivas associadas. Um estado de tarefa que aponta para relatório continua sujeito ao acesso e ao corte do documento esportivo.

A sonda identificou o corte H/189 na temporada 2 e consultou a rota coletiva com esse corte explícito. O processo desktop em `127.0.0.1:8765` sinalizou watcher ativo e build `6d9d98bbafe805757410b1703112a220a3e1e37183a0204bf527cb6cfcf5e8f1`. A rota devolveu HTTP 404 com o erro de endpoint inexistente. A prova operacional do Plano 02 fica `blocked`. O manifesto conserva `verified_pairs` vazio. As provas de equivalência desta etapa usaram fixtures sintéticas.

O inventário atualizado registra 2.346 entradas. Das 2.321 esportivas, 2.037 têm candidato e aguardam prova operacional, e 284 seguem sem par no perfil. As 25 exclusões operacionais mantêm justificativa explícita.

A suíte Python ampla executou 1.223 testes no Windows, com 1.195 aprovados e 28 ignorados. A regressão dirigida após o ajuste final dos recibos executou 159 testes, todos aprovados. O diff preparado passou em `git diff --cached --check`.

## Evidências de partida

Na bateria de 24/12, os dois modelos passaram no controle simples. Nenhuma das 24 perguntas abertas resultou em parecer aceito. Os rastros de investigação e a qualidade do parecer final são dimensões independentes. Onde não há resposta publicada, marcar a qualidade esportiva como **não avaliável** e registrar a rejeição técnica.

| Causa final nas 12 perguntas por modelo | Qwen 3.5 9B | GPT-OSS 20B |
| --- | ---: | ---: |
| Excesso de consultas ou bytes de evidência | 7 | 0 |
| Expiração em 120 s | 0 | 6 |
| Estrutura de referências da narrativa | 4 | 1 |
| Número literal em texto qualitativo | 1 | 3 |
| Achados vazios | 0 | 2 |

O histórico das [taxas por fundamento](atlas-intelligence-estabilizacao-luna.md) atribui as 2.774 taxas ao **H/187**. O relatório da rodada também menciona H/179 em um parágrafo. Usar o corte do registro original para essa amostra. A contagem não é requisito fixo de aprovação em outro corte.

## 1. Comparabilidade entre HTTP e MCP

Uma comparação só vale quando os processos identificam a implementação carregada, o contrato, o escopo de acesso e a mesma edição dos dados. O identificador do código precisa considerar mudanças locais. Consultar apenas o HEAD do Git ou reler arquivos do disco depois de iniciado o processo não identifica o código em memória. A revisão opaca de cada transporte continua sendo verificada pelo respectivo leitor.

| Dimensão | Evidência a registrar | Resultado quando falha |
| --- | --- | --- |
| Implementação | Identidade do artefato ou manifesto carregado, versão do contrato e opções que mudam o conteúdo. Associar a cada execução nos dois canais | Versão ausente ou incompatível deixa a equivalência da versão atual inconclusiva |
| Corte | Workspace, época da autoridade, carreira, clube, temporada, snapshot, sequência, data de jogo, hash de origem e revisão das fontes efetivamente usadas | Interromper a composição se o corte mudar. Nunca combinar páginas de revisões diferentes |
| Permissões | Visibilidade de atletas, aliases, acesso a contratos, mercado, PlayStyles e fontes opcionais | Comparar pelo mesmo perfil permitido. Campo privado indevido reprova segurança, mesmo com versões diferentes |
| Consulta | Filtros normalizados, limites inclusivos, mês isolado, período, temporada, semestre, comparação anterior e união de intervalos | Registrar consulta incompatível sem declarar igualdade |
| Transporte | Quantidade de páginas, conjuntos de IDs, partes ordenadas, chaves de negócio, referências e verificação dos recibos | Falhar em duplicação, lacuna, recibo inválido ou truncamento. Manter evidência do primeiro desvio e continuar casos independentes |

## 2. Onde procurar diferenças

| Produto | HTTP | Sports MCP | Controle independente |
| --- | --- | --- | --- |
| Desempenho | `/api/careers/{id}/sporting-reports` | `get_sporting_report`, relatório `performance`, seções estruturadas | Recuperar todos os jogadores, meses e partidas dos dois lados, inclusive fora da primeira página |
| Indicador individual | `statistics.<fonte>.rates` nos agregados de período e mês | `section=rates`, com e sem filtro `foundation` | Comparar cada combinação de identidade temporal, período, fonte e indicador. A união dos oito grupos deve recompor a consulta sem filtro |
| Semestre | Caminho `/semester` sob a rota de relatórios | `semester=1` e `semester=2` | Verificar meses incluídos e sem jogos, semestre parcial e virada do ano civil |
| Evolução de atributos | Caminho `/attributes`, incluindo `scope`, `q` e idioma | Relatório `attributes`, incluindo `scope` e `query` | Testar mesmo perfil de acesso e idioma. Conferir identidade, registros ausentes, filtros, visibilidade, PlayStyles e proteção financeira |
| Markdown e tela | `format=markdown` e detalhe do jogador na tela temporal | `section=markdown` em ordem de `index` | Comparar o documento recomposto no mesmo idioma e perfil. Conferir zero, ausência, precisão exibida, amostra e link da atuação na tela |

Examinar [HTTP](../atlas/server_http.py), [projeção nativa](../atlas/monthly_report_api.py), [adaptador MCP](../scripts/atlas_sports_reports.py) e [executor de homologação](../tests/qualify_intelligence_live.py). O executor atual percorre campos HTTP, registra campos exclusivos do MCP e usa `.get()` ao conferir certas linhas. Também remove um trecho de contrato do Markdown de atributos. Essas operações isoladas não provam igualdade nos dois sentidos.

### Casos que o verificador deve distinguir

| Entrada controlada | Evidência exigida |
| --- | --- |
| Retirar `strength`, `regularity` ou uma taxa de apenas um canal, alternando o lado | Divergência com caminho exato, identidade e fonte nos dois sentidos |
| Chave ausente, valor nulo, zero, falso e coleção vazia | Distinguir presença, tipo e valor antes de formatar números |
| Adicionar atleta, duplicar partida ou remover uma parte de `fixtureParts` | Falha de integridade antes de converter listas em mapas. Validar vínculo da parte ao atleta e mês |
| Reordenar uma coleção sem ordem esportiva ou inverter um ranking | Aceitar apenas a primeira mudança. Classificação e desempate têm ordem significativa |
| Rótulo de transporte, cursor ou recibo exclusivo | Validar por canal. Toda exceção de projeção precisa de caminho, motivo e teste. Campos novos de domínio ficam visíveis na comparação |
| Mesma taxa publicada com minutos diferentes | Reprovar mesmo se os valores arredondados coincidirem. Confrontar total, por jogo, por minuto, por 90, partidas cobertas, minutos e cobertura |
| Campo do save sem minutos positivos ou export sem indicador | Conservar o total disponível, não inventar taxa ou zero. Verificar fontes separadamente |
| Mesmo erro nos dois canais | Recalcular em teste independente com atuações conhecidas, sem usar o agregador sob teste como oráculo |

**Caso de referência** — MacKenzie, dezembro de 2026 no H/187. O histórico registra 367 minutos em quatro atuações. Para passes do MatchStats, 34 em 277 minutos de três jogos, cobertura de 75%. Para passes rasteiros certos do save, 42 em 367 minutos de quatro jogos, cobertura de 100%. Verificar as duas populações contra as atuações. Não somar os eventos nem apresentar os dois indicadores como equivalentes.

## 3. Ensaios das seis capacidades propostas

Para cada capacidade, comparar a consulta esportiva pelos dois canais e acompanhar uma investigação da Comissão. Manter os controles do produto existente quando já houver consulta equivalente. Os nomes são os propostos para a Comissão, sujeitos à revisão do desenho.

| Capacidade | Perguntas da bateria | O que deve chegar calculado e verificável |
| --- | --- | --- |
| `atlas_ranking_fundamento` | 2, 3, 8 e 10 | Classificação por indicador, fonte e unidade, direção, critério de amostra, população elegível, excluídos e motivo, empates e cobertura. Testar líder por total diferente do líder por 90 |
| `atlas_comparar_jogadores` | 6, 8 e 9 | Valores do mesmo indicador na mesma janela e fonte, amostras individuais, diferença orientada e motivo de incomparabilidade. Impedir cruzamento de identidades e comparação entre papel cadastral e posição observada |
| `atlas_dossie_jogador` | 1 e 7 | Síntese individual com utilização, função, produção, constância e contexto. Cada fato deve levar ao detalhe do fundamento sem copiar todas as partidas para a janela do modelo |
| `atlas_constancia` | 4 | Mediana, notas válidas, contagem e percentual cumulativo para ≥7, ≥8 e ≥9. Uma nota 9 contribui nos três limites. Sem nota válida, exibir indisponibilidade |
| `atlas_evolucao_desempenho` | 11 | Novembro e dezembro selecionados explicitamente. Base, valor final, diferença final menos inicial, unidade e amostra de cada lado. Variações de percentuais em pontos percentuais |
| `atlas_contexto_competitivo` | 5, 9 e 12 | GER próprio e rival dos participantes com minutos positivos, diferença rival menos próprio, cobertura e jogos parciais. Separar força do elenco de quem efetivamente jogou. Evitar causalidade presumida |

Verificar os critérios de [MatchStats](../atlas/match_stats.py) e [Comissão](../atlas/commission.py) separadamente. Os atuais 5 jogos e 300 minutos de classificação e os 5 jogos válidos e 450 minutos de confiabilidade da Comissão têm finalidades distintas. Testar limites dos dois lados. Usar a amostra da métrica para o critério pertinente e explicar exclusões, especialmente em janelas curtas.

## 4. Investigação e entrega

| Controle | Verificação |
| --- | --- |
| Custo | Medir consultas, repetições, tempo por leitura, tempo até a última leitura, bytes de evidência, páginas, bytes de fonte e tempo de finalização. Manter 8 chamadas, 16.384 bytes de evidências, 32 páginas e 512 KiB de fonte na comparação inicial |
| Escolha das consultas | Verificar se uma pergunta coletiva obtém a população em uma consulta e usa detalhe apenas quando necessário. Medir referências recuperadas, usadas e descartadas. Não impor uso de ferramenta irrelevante |
| Contrato | Validar exemplo aceito e recusas por referência inexistente, tipo incorreto, achados vazios, número literal, direção falsa, troca de fonte, evento faltante e cópia do exemplo. Preservar o vínculo de cada afirmação a fatos escolhidos explicitamente pelo modelo |
| Diagnóstico | Registrar fase, caminho, tipo, motivo, duração e identificadores permitidos. O [contrato vigente](atlas-intelligence-stage-4.md) exclui saída bruta de rejeições. Qualquer coleta integral requer decisão separada sobre autorização, proteção, retenção e descarte |
| Conversa | Quatro turnos e retrospectiva com cortes elegíveis. Parar a cadeia no primeiro turno rejeitado e manter os demais casos independentes. Distinguir opinião, recomendação, decisão confirmada e resultado observado |

## 5. Sequência de prova

1. Executar primeiro os controles sintéticos de igualdade, **desigualdade** e acesso. Usar as suítes de relatórios, MCP, investigação e conversa existentes. Não provocar mutações no H operacional.
2. Com o mesmo código identificado nos dois processos e o corte fixado, usar [o executor](../tests/qualify_intelligence_live.py) nos modos `probe` com `--hold 135`, `reports`, `projections` e `history`. Registrar uma saída nova por caso fora do workspace. Manter o watcher. Não recriar, copiar ou modificar a base.
3. Comparar `focus`, `sports` e `battery` com os mesmos modelos locais, versão do OpenCode, tempo, perguntas e contrato por rodada. A referência de 24/12 usou 120 segundos. Explicitar esse valor ao reproduzir a bateria. Não atribuir diferenças a uma causa se várias condições mudaram.
4. Publicar resultados independentes de paridade, custo, contrato, fidelidade factual, qualidade esportiva e continuidade. Exigir os critérios de aceite já aprovados no [plano vigente](atlas-intelligence-implementation-plan.md). Registrar separadamente os ensaios bloqueados, os rejeitados e os ainda não executados. Manter a Etapa 5 suspensa.
