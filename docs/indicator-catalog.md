# Catálogo de indicadores e fontes — DAD-01

O catálogo `atlas-indicator-catalog-v6` descreve os indicadores das consultas
esportivas automáticas e os modelos que as complementam. A referência estruturada
é [atlas/indicator_catalog.py](../atlas/indicator_catalog.py); a
[matriz completa](indicator-catalog-matrix.md) relaciona **577 definições em 28
famílias**, **15 consumidores** e suas fontes. Esta entrega amplia o contrato de
[evidência por fixture](plano-evolucao-2026-11-10/p03-contrato-evidencias.md), sem
substituir leitores, acumuladores, modelos ou telas existentes.

A família `report-rates` cobre os [83 indicadores individuais por fundamento](monthly-reports.md).
Cada definição corresponde ao indicador em suas unidades de leitura. As observações
mantêm a fonte e a amostra próprias, inclusive quando duas fontes medem o mesmo evento.

A v2 acompanha DAD-06: `comparison-profile` descreve somente atributos atuais;
34 definições de `comparison-growth` documentam a referência separada, sem
data-base inferida. As verificações iniciais de DAD-01 abaixo pertencem à v1,
com 447 definições, e não foram reescritas retroativamente.

A v3 acompanha DAD-05: a cobertura projeta os cinco campos opcionais validados
do save, preservando a flag e a proveniência. A [conferência por carreira e
corte](coverage-audit.md) reutiliza os IDs e os produtores existentes; há
evidência de carreira real no snapshot 127, separada do inventário de definições.

A v4 acompanha DAD-03: `position.registeredFamily` e `position.observedFamily`
descrevem as famílias canônicas de exibição, com posição desconhecida explícita.

A v5 inclui o consumidor `competition`, da rota capturada de competições, e a
família `competition-leaders`: quatro definições com fonte em
`season_stat_states` no snapshot/competição exatos, sem fallback do World.
World ganha a definição do mínimo de jogos com nota e explicita as guardas de
contadores já entregues em [UX-02/FUT-04](plano-evolucao-2026-11-10/p11-comissao-semestre.md#ux-02fut-04--contadores-elegíveis-e-zero-jogos-nos-líderes--07122026).
A lista `snapshot.tables` agora inclui a tabela de temporada realmente usada.
Os IDs anteriores permanecem; a versão do catálogo muda, não os modelos,
sementes, comprovantes de derivados ou o estado de qualquer carreira.

A v6 acrescenta as taxas individuais de acerto de passe e de chute da
Comissão. A publicação de uma taxa depende de numerador e denominador
disponíveis em todas as atuações detalhadas da amostra e de denominador
positivo. [Contrato v6](#taxas-individuais-da-comissão--v6--07122026)

## Contrato e uso

`GET /api/indicators/catalog` devolve:

- `version` e `coverageMeaning=definitions_only_not_career_coverage`;
- `indicators`: ID, campo, fonte, origem, fórmula/algoritmo, unidade, universo,
  corte, consumidores, referência de implementação e restrições;
- `sources`: tabelas de origem principais e critérios de elegibilidade;
- `consumers`: API, produtor e entrada de apresentação relacionada;
- `cutoffs` e `producerVersions`: semântica temporal e versões dos produtores.

A rota é independente de carreira, não aceita filtros e não abre banco, gera
dinâmica, simula ligas, importa dados ou chama IA. Um parâmetro como
`snapshot_id=127` é rejeitado: cobertura de uma carreira deve ser consultada nas
APIs esportivas e na [conferência DAD-05](coverage-audit.md), não inferida desta lista.

O vínculo de um indicador a um consumidor significa que seu contrato pode
transportar esse campo, sujeito às condições indicadas. Não significa que todo
cartão da tela o exiba ou que toda partida tenha um valor. A área comercial está
identificada como API sem tela direta neste recorte. As demais entradas de
apresentação foram conferidas no código atual.

A lista de tabelas descreve a persistência principal de cada fonte. Dependências
transitivas, parâmetros de perfil e configurações dos modelos continuam nas
referências de algoritmo; este inventário não é um grafo completo de todas as
consultas SQL do produto.

### Fontes e regras reutilizadas

| Família | Fonte e cálculo reutilizados | Distinção essencial |
| --- | --- | --- |
| MatchStats e seus acumulados | `_SUM_FIELDS`, razões, contexto e `aggregate_detailed_stats` | Cada campo tem cobertura; não preencher ausências com zero. Percentuais são recalculados dos componentes. |
| Comparação | `COUNT_GROUPS`, `RATIOS`, `COMPOSITES`, `metric_value` e `regularity` | Interseção de componentes por jogador; /90 usa minutos positivos da mesma amostra. Diferenças percentuais são p.p. |
| Relatórios mensais/semestre | `ROLE_FIELDS`, `_monthly_player`, `player_statistics` e acumulador existente | O /90 mensal exige campo e minutos em toda a amostra detalhada. O consolidado por fonte recalcula taxas; não calcula média de percentuais mensais. |
| Evidência e save | `METRICS`, `PASS_METRICS`, `PASS_RATE_METRICS`, campos individuais e fallback opcional | MatchStats, mxif e deltas de temporada são fontes distintas. Chutes/defesa do save dependem de flag; catálogo não a ativa. |
| Goleiros | `fixture_goalkeepers` e `summarize_keeper_matches` | Um goleiro elegível, minutagem conhecida e pares conciliados para contexto. xGA convencional não é post-shot xG. |
| Defesa e rotação | `DIRECT_FIELDS`, `CONTEXT_FIELDS`, `METRICS` e funções existentes | Exposição ponderada é estimativa. Co-presença não é simultaneidade; limite superior de minutos não é tempo real conjunto. |
| Atributos e contrato | `VALUE_KEYS`, `_comparison` e `_contract` | Valores atuais e contrato no corte; evolução com observações distintas; duração não é tempo restante. |
| Pré-jogo e contexto | `selection_evidence`, `_best_assignment`, aparições e XI salvo | Forma recente ponderada por minutos, carga observada e encaixe posicional; não é condição física medida. |
| Comissão | `STAT_FIELDS`, `analyze_players`, `analyze_team_identity` e limiares existentes | Nota de forma ponderada por minutos, últimos cinco jogos válidos e amostras utilizável/confiável; não confundir com média simples ou limiares do detalhe. |
| Dinâmica, finanças, legado EA, mundo e comercial | IDs de versão e algoritmos das classes existentes | Modelo/estimativa/simulação não vira fato do jogo. Salário exibido pode ser importado ou estimado; consultar `operativeSource`. |

Os modelos complexos são documentados por algoritmo, fatores, unidade, versão e
referência de código. O catálogo não replica sua implementação nem apresenta
uma fórmula resumida como calibragem comprovada. O campo `tableSource` distingue
a classificação importada do FC26 de uma tabela simulada, mesmo quando a API do
mundo traz `modelId`.

O escopo não é um dicionário de todos os IDs, opções, colunas brutas ou elementos
visuais do produto. Diário, formulários e lançamentos administrativos manuais
legados não são requisitos deste inventário esportivo automático. Contratos
comerciais locais e overrides de modelos são identificados como estado do Atlas,
sem serem promovidos a fatos esportivos extraídos do FC26.

O [inventário de gestão EXT-04](plano-evolucao-2026-11-10/p03-contrato-evidencias.md#inventário-de-gestão--ext-04--04122026) complementa este catálogo com campos de persistência e layouts brutos, estado por bloco e lacunas de significado/unidade. Não acrescenta indicadores esportivos nem promove cabeçalhos de save a fatos de uma carreira.

A [conferência por campo EXT-03](plano-evolucao-2026-11-10/p03-contrato-evidencias.md#conferência-por-campo-entre-save-e-matchstats--ext-03--04122026) reutiliza os produtores para medir paridade no banco/carreira/corte escolhidos. Zero, ausência, divergência e relógios não comparáveis permanecem distintos; a ferramenta não ativa flags nem estabelece equivalência de xG.

## Diferenças e lacunas verificadas

| ID | Evidência concreta | Destino / disposição |
| --- | --- | --- |
| CAT-01 · proveniência de atributos | Corrigido em DAD-06: atributo atual ausente e 42 no crescimento agora produz null em `attributes` e 42 somente em `growthAttributes`. O extrator compartilhado preserva zero e null; a proveniência separa a data do registro da data-base desconhecida. API real no corte 127: Oseni 67 atual/62 referência; Pepple 70/64. | **Implementado e validado em API/testes e inspeção visual real no corte 127**, conforme a evidência registrada ao final deste documento. [Contrato e limites](player-comparison.md). |
| CAT-02 · família posicional resumida | **Corrigido em DAD-03:** CAM/LAM/RAM usam MID e família `attacking_midfield`; ST usa ATT e `striker`. Desconhecidos não são atacantes presumidos. Posições originais e observadas permanecem separadas. | [Regras, JSON, Markdown e validação](monthly-reports.md#famílias-posicionais--dad-03); mesma família em Comparação e Relatórios, com aliases canônicos. |
| CAT-03 · projeção opcional do save na cobertura | **Corrigido em DAD-05.** `snapshot_fixture_evidence` passa os cinco campos validados de `save_shooting_defending`, com origem e identidade dos clubes, quando a flag já estiver ligada e sem substituir MatchStats disponível. | [Conferência e regressões](coverage-audit.md): flag ligada/desligada em fixture isolada, zeros e corte preservados. Nenhuma flag ativada na carreira real. **EXT-03** mantém o gate de paridade para ampliar a fonte. |
| CAT-04 · taxas de goleiro diferentes | `save_success_pct_derived` usa `saves/(saves+conceded)`; `saveRatePct` contextual reconcilia isso com chutes a gol do rival. Com 4 defesas, 1 gol e 8 chutes a gol, o primeiro é 80% e o segundo fica indisponível com `shots_on_target_mismatch`. | **Contrato distinto, não defeito confirmado.** Documentado na matriz e protegido por exemplo executável; ampliações seguem FUT-02/UX-02. |
| CAT-05 · denominadores e cobertura | Com 2 chutes/30 min e 4 chutes/sem minutos, Comparação retorna total 6 e /90 igual a 6, apoiado só na primeira fixture. O resumo mensal não publica esse /90, pois exige minutos em toda a amostra detalhada. Também há nove campos no registro básico de evidência de equipes, contra um inventário mais amplo de estatísticas detalhadas. | **Preservado e explicitado em DAD-05:** denominador publicado, minutos pareados e cobertura por consumidor no [relatório](coverage-audit.md). Diferença de gate não é automaticamente divergência de fórmula nem dado perdido. |

Os campos avançados sem fonte comprovada continuam em EXT-06/07; xA existente,
posse e passes do save não foram declarados globalmente ausentes. A calibração
de xG direto/NPK/derivado segue DAD-02. O catálogo não altera estes gates nem
constitui validação de provedores, quotas ou qualidade das interpretações de IA.

## Reprodução e manutenção

```powershell
python -B scripts/generate_indicator_catalog.py
python -B scripts/generate_indicator_catalog.py --check
python -B -m unittest discover -s tests -p test_indicator_catalog.py -v
```

O gerador só escreve a matriz derivada. `--check` falha se ela estiver
desatualizada e não a reescreve. As regressões verificam:

- IDs únicos, metadados obrigatórios, tabelas reais, referências Python,
  rotas HTTP e entradas de apresentação existentes;
- todos os campos produzidos pelo acumulador e pelos registros de Comparação,
  papéis mensais e relatórios individuais incluídos no inventário;
- zero/ausência, minutos da mesma amostra, taxa de goleiro, contexto defensivo,
  fallback de crescimento e limites da cobertura opcional;
- resposta HTTP real em servidor efêmero sem `AppState`, independência de banco
  e de geração de estados, rejeição de filtros e isolamento dos metadados entre
  chamadas;
- consistência da matriz gerada, incluída na descoberta Python já coberta pela
  CI de OPS-01.

CAT-01 protege a separação corrigida em DAD-06. CAT-03 foi corrigido em DAD-05,
com exemplos e matriz atualizados. CAT-02 também foi corrigido em DAD-03, com famílias compartilhadas.

Nenhuma tela foi alterada nem o Atlas ativo reiniciado. A validação de
consumidores usa código e fixtures executáveis; não é inspeção visual de todos
os cartões nem auditoria de cobertura da carreira real. Essa conferência foi
realizada posteriormente no recorte de [DAD-05](coverage-audit.md).

### Resultado observado em 02/12/2026

Verificação local sobre `7c79bc2`, antes da publicação:

- **13 testes novos** do catálogo aprovados, incluindo contrato HTTP real em
  porta efêmera e exemplos dos consumidores.
- Suíte completa Windows, Python 3.12.1: **312 aprovados**, sem skips, em
  **11,797 s**.
- Suíte completa Ubuntu-A2/WSL: **306 aprovados e seis skips esperados** de
  proteção/credenciais Windows, em **4,256 s**.
- Frontend: **28 aprovados**; TypeScript estrito e paridade do bundle aprovados.
- Gerador `--check`, referências locais e `git diff --check` aprovados.

Os tempos acima medem suítes de teste, não a latência da aplicação. As 447
definições não representam 447 campos presentes em toda partida ou uma medição
da cobertura do save.

### Homologação remota de 02/12/2026

A implementação foi publicada em `master` no commit
[39c8b969817f7eb26f8e427d8e76afb23fd21b63](https://github.com/oalangomes/Project_Atlas_Tracker/commit/39c8b969817f7eb26f8e427d8e76afb23fd21b63).
Os dois workflows disparados por **push desse SHA** concluíram com `success`.
Foram conferidos os logs dos três jobs; não houve falha, correção de código ou
reexecução necessária nesta homologação.

| Execução / job | Ambiente | Evidência observada |
| --- | --- | --- |
| [Frontend #29](https://github.com/oalangomes/Project_Atlas_Tracker/actions/runs/46981586996) · [contract-ui-build](https://github.com/oalangomes/Project_Atlas_Tracker/actions/runs/46981586996/job/143823870817) | Ubuntu, Node **22.23.5** | **28 aprovados**, zero falhas; instalação pelo lockfile, TypeScript estrito, paridade do bundle, sintaxe e whitespace aprovados. |
| [Backend #33](https://github.com/oalangomes/Project_Atlas_Tracker/actions/runs/46981586975) · [Windows](https://github.com/oalangomes/Project_Atlas_Tracker/actions/runs/46981586975/job/143823846166) | Python **3.12.10** | **312 aprovados**, sem skips, em **25,717 s**; compilação e whitespace aprovados. |
| Mesma execução · [Ubuntu](https://github.com/oalangomes/Project_Atlas_Tracker/actions/runs/46981586975/job/143823845903) | Python **3.12.16** | **312 descobertos: 306 aprovados e seis skips esperados de proteção Windows**, em **3,937 s**; compilação e whitespace aprovados. |

A descoberta integral de testes da CI de OPS-01 incluiu as 13 regressões do
catálogo, com rota HTTP efêmera, vínculos de consumidores, cenários sem dados e
consistência da matriz gerada. Esta evidência remota complementa a local e não
substitui a conferência da carreira real de DAD-05 nem resolve as lacunas
CAT-02/03 naquele momento. CAT-03 foi posteriormente corrigido em DAD-05 e
CAT-02 foi corrigido em DAD-03. A correção posterior de
CAT-01 em DAD-06 foi publicada em `a96447b`, com os três jobs da CI aprovados.
[Publicação e evidências da Comparação](player-comparison.md). A inspeção visual
real de DAD-06 foi posteriormente concluída no corte 127: valores atuais 67/70
e referência de crescimento 62/64 para Oseni/Pepple, separados e com data-base
desconhecida explícita. Na entrega v4, o catálogo continha 483 definições e 14
consumidores; sua matriz gerada foi reconferida. Isso não preenche as cinco
células reais faltantes da pesquisa de xG em DAD-02.

## Consumidores dos líderes e guardas — v5 · 07/12/2026

A revisão de UX-02/FUT-04 encontrou uma lacuna do inventário: o consumidor
World estava declarado, mas a rota capturada
`/api/snapshots/{snapshotId}/competitions/{competitionId}` não tinha entrada
própria. A v5 descreve seus `topScorers`, `topAssists`, `topRatings` e
`ratingMinimumAppearances`, com referência a `_competition`/`renderCompetition`.
Essas linhas têm origem derivada de fatos observados; não recebem `modelId`
World. A matriz existente é regenerada, sem outro catálogo paralelo.

As definições distinguem contador principal desconhecido de zero, exclusão de
zero jogos explícito, jogos ausentes preservados, contador secundário ausente
e amostra baseada em jogos com nota. São as regras do leitor já entregue,
sem inferir cobertura global ou regulamento oficial. World mantém o contexto
capturado/estimado por clube; seu mínimo aparece apenas no consumidor World.

A nova regressão cruza as quatro definições capturadas com uma resposta do
produtor executado em banco descartável com dados controlados e confere
fonte/origem separadas do modelo.
**26 testes direcionados** do catálogo e dos dois leitores aprovados, incluindo
a rota HTTP estática, rejeição de parâmetros de cobertura e proibição de acesso
ao banco/geração nesse endpoint. Definições não comprovam cobertura da carreira.

Na candidata isolada final, **759 testes Windows** e **759 Linux com oito
skips** aprovados; matriz consistente. A comparação com a v4 preservou os
**483 IDs anteriores**, todos os consumidores anteriores e `producerVersions`.
Há cinco definições novas e quatro fórmulas World esclarecidas. Evidências
privadas em `artifacts/dad01-leader-consumers-2026-12-07/`. A validação de dados
reais e renderização pertence ao recorte UX-02/FUT-04 acima; esta ampliação do
catálogo não reabre a instalação, os provedores ou os modelos.

## Taxas individuais da Comissão — v6 · 07/12/2026

A v6 acrescenta `commission-player.pass_accuracy_pct` e
`commission-player.shot_accuracy_pct`, com referência ao acumulador existente
e sua guarda completa de componentes em todas as atuações detalhadas. Essas
definições distinguem zero observado, denominador zero e componentes ausentes;
as contagens originais permanecem independentes da disponibilidade da taxa.

O produtor `commissionMetrics` passa a 6 para impedir reuso do cálculo anterior;
`commissionReports` permanece 37. O [contrato, reproduções e validação](comissao-tecnica-atlas.md#taxas-individuais-com-componentes-incompletos--ux-02dad-05--07122026)
registra a diferença em relação aos demais consumidores, a preservação do
cache v5 e os limites das amostras reais. São **490 definições, 26 famílias e
15 consumidores**; os 488 registros anteriores foram comparados integralmente
e permaneceram iguais. Matriz regenerada pela ferramenta existente. Valores
esportivos dos recortes reais examinados não mudaram; isso não certifica
cobertura universal nem dispensa os gates de DAD-02/05 e IA-02/03.
