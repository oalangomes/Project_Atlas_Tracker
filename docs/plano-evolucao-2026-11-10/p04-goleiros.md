# P04 — Goleiros (AT-024; H11–H13)

Implementação em `codex/p04-goleiros`, sobre P03. O contrato `goalkeeperEvidence` está na resposta da partida detalhada; `goalkeeperSeason` e a evidência por fixture aparecem no perfil de goleiro. A Comissão recebe o mesmo estado de atribuição e não associa o xG do adversário ao atleta quando há mais de um goleiro elegível.

## Fonte e fórmulas

| Indicador | Cálculo e amostra | Quando fica indisponível |
| --- | --- | --- |
| Defesas / 90 | Defesas da linha individual FC26 × 90 / minutos positivos | Sem defesas ou minutos individuais |
| Taxa de defesas contextual | Defesas individuais / chutes no alvo da **equipe adversária** × 100. Na temporada, soma os numeradores e denominadores dos fixtures conciliados. | Mais de um goleiro, minutos incertos, campo ausente, chutes no alvo zero, diferença entre defesas individuais e coletivas, gols sofridos individuais e coletivos, ou defesas + gols sofridos ≠ chutes no alvo adversários |
| Gols sofridos / 90 | Gols sofridos individuais × 90 / minutos positivos | Gols sofridos individuais ou coletivos ausentes/divergentes; mais de um goleiro |
| xGA − GA | xG total convencional da equipe adversária − gols sofridos do goleiro | xG total ausente, gols sofridos ausentes/divergentes ou mais de um goleiro |
| xGA − GA / 90 | Soma de xGA − GA × 90 / soma dos minutos nos fixtures elegíveis | Sem fixture elegível |

O xG total vem de NPK-xG mais `0,7 × tentativas de pênalti` quando o contexto de pênaltis está disponível. xGA − GA é um **contexto de qualidade das chances**, não post-shot xG nem medida causal de mérito individual. `shots_against` do goleiro e `shots_on_target` da equipe adversária são preservados como fatos diferentes. A coluna cumulativa antiga agora se chama **Recorded save %** e usa `saves / (saves + goals_conceded)` das estatísticas oficiais; ela não é confundida com a nova taxa contextual.

O papel de goleiro usa posição observada de fonte confiável quando presente; caso contrário, posição cadastrada, marcada como tal. Apenas um goleiro com minutos positivos e sem outro com minutos desconhecidos recebe contexto coletivo. Quando dois goleiros aparecem, as linhas individuais permanecem disponíveis, mas os indicadores contextuais e a associação individual de xG ficam indisponíveis. O perfil mostra a amostra própria de cada indicador, sem transformar ausência em zero.

## Verificação

- 168 testes Python passaram, inclusive casos sintéticos de um, dois, zero e minutos desconhecidos, divergência de denominador, xG total ausente, posição observada e amostras distintas.
- `npm run build` do frontend passou.
- Consulta somente leitura ao banco ativo: o export 34 do fixture 1545 concilia as taxas; no export 27 do fixture 218216, um lado registra 5 defesas e 2 gols sofridos diante de 8 chutes no alvo adversários. A taxa fica indisponível com motivo `shots_on_target_mismatch`; os três valores originais permanecem expostos. Esta inspeção não é benchmark nem validação da captura no jogo.

Limite pendente: a captura FC26 não fornece post-shot xG nem cronologia confiável da troca de goleiros. Uma divisão temporal de xGA entre dois goleiros depende de nova fonte e validação futura.

A apresentação numérica reutiliza `num()` da interface, que aplica `Intl.NumberFormat(atlasLanguage())`; em pt-BR, os indicadores exibem vírgula decimal. A formatação não altera as fórmulas deste pacote.

## FUT-02 — Papel observado e universos de cobertura · 03/12/2026

O carregamento em lote usado pelo perfil ainda identificava goleiros apenas pela
posição cadastrada no snapshot do export, enquanto Partida e Relatório Temporal
já aplicavam a posição observada confiável. Uma regressão SQLite reproduziu um
atleta cadastrado GK e observado CB que recebia indevidamente `single_goalkeeper`
e taxa de 80%. Outro cenário mostrou o risco de ignorar um goleiro de emergência
cadastrado em outra posição e continuar atribuindo todo o contexto ao primeiro.
Esses cenários são sintéticos; não foram identificados como partidas reais da
amostra abaixo.

`contexts_for_exports` agora carrega posições observadas em lote, por fixture,
carreira, temporada e limite de `import_sequence`. O perfil informa o corte
selecionado; sem esse argumento, o limite é a captura do próprio export.
Observação futura, de outra carreira/temporada ou de fonte não confiável não
substitui a evidência elegível. Na ausência de posição observada confiável,
permanece o fallback cadastrado com `positionBasis=registered`. O cálculo de
`fixture_goalkeepers`, suas fórmulas e as guardas de amostra não mudaram.

Na cópia ARGILA, carreira 1, temporada 1, corte 120 (sequência 119), os **53 exports**
conferidos produziram 106 lados, todos com um goleiro elegível. Todos os valores
e estados permaneceram iguais ao carregamento anterior; 53 linhas do clube
passaram de origem cadastrada para observada. O carregamento faz três SELECTs
por lote de até 400 exports, sem cache adicional. Uma coleta somente leitura do
lote levou 1,072 s antes e 2,287 s depois; são observações únicas, sem controle
de cache do sistema e sem alegação de ganho de performance.

O perfil de Hazard (242289) e o JSON da Evolução Temporal no mesmo corte tiveram
contexto de goleiro integralmente igual:

| Campo | Valor / amostra própria |
| --- | --- |
| Registros de contexto de goleiro | 45 |
| Taxa contextual de defesas | 78,0% em 38 jogos |
| Defesas / 90 | 2,03 em 45 jogos |
| Gols sofridos / 90 | 0,58 em 45 jogos |
| xGA − GA / 90 | 0,68 em 45 jogos |

Nos sete jogos sem taxa contextual, três tinham divergência de chutes no alvo e
quatro tinham zero chutes no alvo; não foram preenchidos por outra fórmula.
O relatório tem **49 atuações**, das quais quatro sem MatchStats: fixtures
10988, 1343, 1535 e 305786. Por isso, o perfil mostra 38/45 entre partidas
vinculadas e o relatório 38/49 sobre todas as atuações do período. Essa diferença
é de universo de cobertura. A tela do relatório em PT/EN/ES e o Markdown agora
explicam total de atuações, quantidade com registros de contexto e amostra própria
de cada indicador. Nenhum valor, taxa ou denominador foi substituído. Se o acervo
antigo não informar a quantidade de registros de contexto, a nota adicional é
omitida, sem inventar um zero.

No navegador real, o perfil manteve o corte 120 e mostrou o painel com amostras
38/45 e 45/45; console sem erros. O Markdown da temporada conferiu a nota 49/45
e as linhas de 78,000% (38/49) e 2,030 defesas/90 (45/49). Isso não é evidência de
dois goleiros em uma partida real nem de pós-shot xG.

Quatro regressões novas cobrem papel observado, limites temporais, fonte incerta,
goleiro de emergência e lotes acima de 400 IDs com conexão somente leitura; uma
regressão Markdown e uma frontend cobrem a nota de cobertura, zero conhecido e
metadados antigos incompletos. Passaram 419 testes Windows, 413 Linux com seis
skips esperados, 54 frontend e TypeScript estrito/paridade do bundle.

Artefatos privados: `artifacts/fut02-2026-12-03/keeper-batch-{before,after}.json`,
`hazard-profile-after.json`, `season-report-after.json`, `consumer-reconciliation.json`
e `season-report.md`. O [aceite de setores, pares e Rotação](p05-defesa-contextual.md#fut-02--amostras-de-setores-pares-e-rotação--03122026)
avançou no recorte seguinte de 03/12. FUT-02 continua em homologação pela
apresentação dos perfis não cadastrados como GK; a detecção do goleiro de
emergência no lote já está protegida.
