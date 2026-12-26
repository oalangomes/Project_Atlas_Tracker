# Relatórios mensais e consolidado da temporada

Para atributos detalhados e contrato no corte, consulte a aba
[Evolução de atributos](player-attribute-reports.md). Ela acompanha valores
atuais e mudanças mensais por snapshots, inclusive em meses sem partidas;
este relatório temporal mantém seus contratos de estatísticas esportivas.

O serviço `atlas.monthly_reports.build_season_report(conn, career_id, season_index, snapshot_id)`
produz um dicionário estruturado, sem escrever no banco. `build_month_report(..., month)`
seleciona um mês `AAAA-MM` com partida concluída. A renderização Markdown fica em
`atlas.monthly_report_markdown`. O painel **Relatórios → Evolução temporal**
usa essa mesma estrutura para mostrar a trajetória do time, as partidas, a
cobertura e o histórico mensal de cada atleta.

Arquivos da implementação: `atlas/monthly_reports.py` (consulta e agregação),
`atlas/monthly_report_markdown.py` (apresentação),
`atlas/monthly_report_api.py` (projeção para a tela e download),
`atlas/server_http.py` (endpoint de leitura), `frontend/src/views_temporal_report.ts` (painel),
`scripts/generate_monthly_reports.py` (CLI) e `tests/test_monthly_reports.py`
(contratos de cálculo).

## Execução

Na interface, selecione a carreira e abra **Relatórios → Evolução temporal**.
O painel abre no semestre do snapshot de corte. O seletor **Recorte** permite
trocar entre semestre civil com ano explícito, mês, toda a temporada e
período personalizado com mês inicial e final inclusivos. Um intervalo pode
atravessar dezembro e janeiro dentro da mesma temporada do jogo.
O seletor de snapshot do painel atualiza também o cabeçalho. Ao escolher outra
temporada em Relatórios, o Atlas seleciona o snapshot mais recente dela. Partida,
Comissão e Rotação abrem com a mesma carreira e o mesmo corte.

A trajetória mostra os meses com partidas concluídas. Clique em um mês para
abrir o recorte mensal. Expanda um atleta em **Evolução do elenco** para ver a
trajetória e as **Estatísticas individuais**. O seletor do atleta alterna o total
do recorte e os meses disponíveis. Cada atuação abre a linha do atleta na ficha
da partida. Voltar recupera o recorte, a busca e o atleta aberto.

As estatísticas incluem ataque e criação, passe e cruzamento, drible e posse,
defesa, duelos, disciplina e goleiro. Cada valor indica jogos cobertos sobre
atuações registradas do atleta. MatchStats, campos do arquivo da carreira e gols
e assistências atribuídos por diferença entre snapshots têm blocos próprios.
Zero registrado aparece como zero. A falta de cobertura fica indicada na ficha.
A nota do período usa as atuações avaliadas e os minutos somam as atuações
rastreadas. Nas atuações individuais e na ficha da partida, cada nota e minutagem
é exibida com a precisão disponível na fonte. Quando divergem, o MatchStats
aparece em destaque e o histórico da carreira aparece na mesma linha, com as
duas origens identificadas. Meses sem jogos concluídos ficam fora da trajetória.
O período é sinalizado como parcial quando alcança o mês do snapshot de corte
ou avança além dele.

**Baixar Markdown** usa a carreira, a temporada, o snapshot e o recorte exibidos.
O relatório mensal descreve as atuações individuais. Semestre, intervalo personalizado
e temporada também incluem o consolidado estatístico por atleta e fonte.
As comparações cadastrais do período começam no primeiro mês incluído. O
relatório individual de um mês mantém a comparação com o mês anterior disponível.

`GET /api/careers/{id}/sporting-reports?season_index={n}&snapshot_id={n}`
devolve JSON compacto com os meses da temporada. Use `month=AAAA-MM` ou o par
`start_month=AAAA-MM&end_month=AAAA-MM` para limitar o recorte. Nas respostas
com recorte, `availableMonths` lista os meses disponíveis no snapshot e
`period` informa os limites e se o período é parcial. Um intervalo vazio
tem zero partidas e uma mensagem correspondente no Markdown.
O objeto `playerStatistics` tem os totais do recorte por ID de atleta. Cada
entrada mensal em `players` tem `statistics` com a mesma estrutura para o mês.
O endpoint de semestre civil disponibiliza `players[].statistics`. Cada fonte
informa `values`, `coverage` por indicador e quantidade de atuações com registro.
`format=markdown` devolve `fileName` e `content` para download. A consulta
usa uma transação de leitura em `mode=ro` e valida o vínculo entre
carreira, temporada e snapshot.

### Geração por linha de comando

No diretório do repositório, preencha `$AtlasDatabase` com o caminho de um banco
no formato SQLite A, que a CLI abre diretamente. Defina `$AtlasCareer`,
`$AtlasSeason` e `$AtlasSnapshot` com os IDs da carreira e do recorte nesse banco.
Para um workspace ativo em Storage v2 (H), use **Baixar Markdown** na interface,
que consulta a geração publicada com as projeções do Atlas.

```powershell
py -3 -m scripts.generate_monthly_reports `
  --database "$AtlasDatabase" `
  --career $AtlasCareer --season $AtlasSeason --snapshot $AtlasSnapshot `
  --out "artifacts/reports/career-$AtlasCareer/season-$AtlasSeason/snapshot-$AtlasSnapshot"
```

Adicione `--month 2026-01` para gerar apenas esse mês. A conexão SQLite usa
`mode=ro`. A execução completa escreve um índice, um consolidado e um Markdown
por mês com partida concluída. Para selecionar outra carreira ou snapshot, consulte
`careers` e `snapshots` no banco correspondente e passe os IDs encontrados.
Reexecutar com os mesmos argumentos sobrescreve os mesmos arquivos com conteúdo
determinístico, sem timestamp de geração. O exemplo grava os relatórios da
carreira em `artifacts/`, que fica fora do Git.

## Fontes e regras

- `fixture_observations` e `fixtures` do snapshot selecionado definem a lista de
  jogos, data da carreira, competição, mando e placar. O fixture ID aparece uma vez;
  observações do mesmo jogo em snapshots anteriores não somam novos jogos.
  `competition_scope.competition_category` classifica a liga para o cálculo de pontos.
- `match_stats.detailed_match` escolhe o export completo, vinculado e elegível até
  a sequência de importação do snapshot. `metric_evidence.snapshot_fixture_evidence`
  preserva o estado e a origem da cobertura. Os indicadores de MatchStats usam os exports elegíveis; NPK-xG não inclui pênaltis. O xG total exibido é a
  derivação existente do Atlas: NPK-xG + 0,7 por pênalti cometido pelo adversário,
  quando há contexto para ambos os lados. A posse percentual vem do registro de save do FC26 vinculado à partida
  até o corte. O ID do clube determina o lado, inclusive fora de casa. A média
  considera uma observação por jogo coberto e acompanha a fração de jogos com
  leitura sobre partidas concluídas do recorte. Sem leitura, o valor fica `n/d`.
- `player_match_performances` fornece a nota ou os minutos quando o campo está
  ausente no MatchStats da mesma atuação. O jogador e o fixture são deduplicados
  pela observação mais recente até o snapshot selecionado. A comparação de
  jogadores usa a mesma precedência por campo.
- `match_stats.aggregate_detailed_stats` soma contagens e calcula cobertura por
  campo. O Atlas recompõe as taxas do período a partir das contagens dos fixtures
  e apresenta a taxa quando os componentes cobrem os mesmos exports da fonte.
  O contexto de goleiro usa os critérios de atribuição da ficha de partida e indica
  quantas partidas sustentam cada cálculo. Indicadores por 90 usam minutos da fonte.
  O cálculo por 90 usa os totais originais, antes do arredondamento de apresentação;
  o total público mantém a precisão existente do agregador.
  Médias de nota indicam o número de jogos avaliados. Amostra curta usa o limiar
  existente de `commission.assess_sample`.
- **Constância das notas** usa uma nota válida por atuação (maior que zero e até
  dez), com prioridade para MatchStats. A mediana e os percentuais de notas
  ≥ 7, ≥ 8 e ≥ 9 usam as notas originais, sem ponderação por minutos. Os cortes
  são cumulativos. Uma nota 9 entra nos três. O período reúne os jogos únicos.
  Sem notas, mediana e percentuais ficam indisponíveis.
- **GER em campo** usa os jogadores de cada lado com minutos positivos no
  MatchStats e GER válido em `player_states` no snapshot do export. Titulares e
  substitutos pesam igualmente. A tela mostra quantos têm GER sobre quantos
  jogaram. O consolidado usa a média das partidas com dados de ambos os lados,
  cada jogo com peso igual. A diferença é rival menos nosso time. No individual
  entram apenas jogos com participação do atleta e minutos positivos. A média
  inclui o próprio atleta e não pressupõe simultaneidade em campo. O contexto
  pré-jogo continua descrevendo o elenco disponível.
- **Taxas individuais por fundamento** seguem o [registro de campos](../atlas/report_rates.py).
  O relatório distingue 83 indicadores em finalização, criação, passes, drible e posse,
  defesa, duelos, disciplina e goleiro. São 74 contadores do MatchStats, cinco tipos de
  passe do save, três saldos ou somas (NPK-xG + xA, gols sem pênalti menos NPK-xG e saldo
  de posses) e gols evitados. Os três compostos exigem os dois componentes na amostra
  completa da fonte. Minutagem, notas, GER, porcentagens, razões e cobranças da disputa
  de pênaltis mantêm as unidades próprias. Pênaltis durante o jogo entram nas taxas.
- Cada entrada em `statistics.<fonte>.rates` traz `foundation`, `total`, `perGame`,
  `perMinute`, `per90`, `minutes`, `games` e `coveragePct`. O Atlas divide o total
  pelos jogos com o indicador ou pelos minutos desses mesmos jogos. Por 90 usa
  90 vezes o total sobre os minutos. A cobertura percentual compara esses jogos
  com todas as atuações distintas do atleta no recorte. Zero registrado conta.
  Sem minutos positivos em algum registro do indicador, o total continua em
  `values` e a taxa fica ausente. A projeção mensal legada `per90` mantém seu
  critério de cobertura completa.
- `matchStats` exige minutos do próprio export. `careerFile` e `officialDeltas`
  usam a minutagem daquele jogador na mesma partida, priorizando o MatchStats
  e recorrendo ao histórico se o campo faltar. O save acrescenta as enfiadas
  rasteiras e altas, os passes rasteiros e altos e os de bola parada concluídos.
  Com o fallback já habilitado e conciliado, também entram chutes, chutes no alvo,
  bloqueios, cortes e duelos aéreos ganhos nas partidas sem export elegível.
  Os deltas separam gols e assistências. `goalkeeperContext` preserva as amostras
  próprias de defesas, gols sofridos e gols evitados. Não somar fontes sobrepostas.
- A Comissão consulta [taxas por fundamento pelo Sports MCP](sports-mcp/response-contract.md#relatorios-nativos),
  as notas e o GER mensal em `desempenho`, o GER coletivo em `mes` e a regularidade
  da temporada em `taxas`.
- `match_stats.reconstruct_match_stats` atribui deltas oficiais por partida apenas
  quando exatamente um novo jogo foi concluído entre snapshots consecutivos.
  Totais acumulados de `season_stat_states` não são rateados entre meses e não são
  misturados aos exports para preencher faltas.
- `roster_states`, `player_states`, `youth_player_states` e `loan_states` dão vínculo,
  posição natural, GER, potencial e idade quando disponíveis no último snapshot
  do mês até o corte selecionado. O primeiro registro limita a presença do atleta
  nos meses anteriores; registros históricos preservam jovens e saídas.
- Divisão do adversário vem de `team_states` e `league_states` no snapshot
  selecionado. Divisão numericamente menor que a do clube é marcada como superior.
  É classificação cadastral, sem modelo de dificuldade de partida. Diferenças de
  elenco entre fechamentos mensais são mudanças cadastrais, não prova de transação.

## Produtos coletivos

As seis projeções usam o mesmo relatório de desempenho do clube gerido e o mesmo corte no [HTTP desktop e no Sports MCP](sports-mcp/response-contract.md#consultas-coletivas-por-snapshot). A leitura mantém as fontes dos oito fundamentos e informa a população inicial, os elegíveis, as exclusões e a cobertura. Mês, intervalo, semestre ou temporada delimitam a amostra. A evolução recebe dois intervalos disjuntos e preserva a população de cada um.

- **Ranking** ordena um indicador, fonte, unidade e direção informados pelo chamador. Para indicadores sujeitos à regra de classificação, exige 5 jogos e 300 minutos da própria métrica. O aviso de confiabilidade segue 5 jogos e 450 minutos. Empates exatos recebem a mesma posição e são exibidos por ID estável.
- **Comparação e evolução** usam primeiro menos segundo entre atletas e final menos inicial entre períodos. A base zero conserva a diferença absoluta. Proporções comparáveis de MatchStats expressam a diferença em pontos percentuais. Vínculos, grupos posicionais incompatíveis e ausência de amostra podem impedir o cálculo.
- **Constância e dossiê** usam notas válidas de partidas únicas com média aritmética, mediana e frequências cumulativas de ≥7, ≥8 e ≥9. O dossiê inclui uso, função registrada e observada, amostra de cada fundamento e o seletor que leva ao detalhe individual.
- **Contexto da oposição** agrega a diferença de GER rival menos próprio nas partidas com os dois lados disponíveis. Considera o GER dos participantes com minutos positivos no snapshot ligado à evidência. A consulta individual limita-se aos jogos em que o atleta atuou.

## Limitações

Partidas sem export detalhado elegível exibem `n/d` nas métricas que dependem
dele. O recorte de notas e minutos pode ter cobertura diferente do export.
Titularidade, cronologia dos eventos, posição jogada sem proveniência confiável,
força excepcional de um adversário da mesma divisão e efeito causal de decisões
táticas não são reconstruídos. Uma mudança de elenco sem evento confirmado em
`transfer_market_events` aparece como mudança cadastral. O mês do snapshot
selecionado é parcial e ainda pode receber jogos ou correções.

Cobertura de escalações, eventos de mercado e MatchStats deve crescer nas fontes
do Atlas; o serviço mensal não mantém um motor paralelo para essas métricas.

## Verificação

```powershell
py -3 -m unittest tests.test_monthly_reports tests.test_monthly_report_api -v
```

Os testes exercitam recorte por snapshot, deduplicação de fixture, soma de liga,
comparação de GER e taxa por 90 calculada somente com minutos dos exports.

A [auditoria de comparação e relatórios de 01/12/2026](auditoria-comparacao-relatorios-2026-12-01.md)
registra a conferência por posição com o banco real, as diferenças de fontes e
a regressão de arredondamento encontrada e corrigida.

## Famílias posicionais — DAD-03

Relatórios e Comparação reutilizam `positions.detailed_position_group`, com as
nove famílias canônicas: goleiro, zagueiro, lateral, volante, meia central, meia
ofensivo, ponta pela direita, ponta pela esquerda e centroavante. Há ainda
`unknown`, sem atribuir ao ataque quem não tem posição reconhecida. Aliases e
IDs de posição seguem a normalização já existente em `positions.py`.

No JSON, `positionFamily` acompanha a posição natural em cada mês e no jogador
da Comparação. Nas atuações e no resumo de posições observadas da Comparação,
a família vem exclusivamente da posição observada confiável; posição ausente
ou conflitante não recebe a família do cadastro. Os códigos originais e os
filtros permanecem iguais. Família de exibição não comprova função tática,
aptidão ou minutos efetivos numa posição.

O grupo estatístico resumido `role` também usa `broad_position_group`: CAM,
LAM e RAM são MID; ST/CF/RS/LS são ATT; desconhecidos são UNKNOWN. Os campos de
estatística geral continuam disponíveis e suas fórmulas não mudam. O conjunto
priorizado de indicadores do relatório acompanha o grupo; /90 mantém seu gate
de cobertura. Markdown mensal e de temporada usam setores detalhados, sem
agrupar meias ofensivos e centroavantes como uma função única.

Validação de 02/12/2026: **353 testes Python**, **37 frontend**, build TypeScript
estrito, paridade do bundle e matriz do catálogo aprovados. Os cenários cobrem
as 28 posições canônicas, aliases, SUB/RES e desconhecidos, natural CAM com
observado ST, histórico CAM → ST, JSON/Markdown e rótulos PT/EN/ES. O diagnóstico
CAT-02 foi substituído pela regressão da correção.

Na carreira 1, snapshot 127, **597 registros jogador/mês** mantiveram posição
original e família coerentes; os **57 registros CAM** ficaram em
`attacking_midfield`. Comparação real de 199960 e 257247 confirmou a mesma
família de cadastro; o Markdown mensal foi gerado sem escrita no banco.
Evidências locais em `artifacts/dad03/validation.json` e `month.md`. A inspeção
visual ampla continua separada em UX-01/02; não se declara realizada aqui.
