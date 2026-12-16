# P11 — Comissão e semestre

Implementação do primeiro corte verificável de AT-021–023 e H33–H34. A entrega acrescenta uma visão semestral determinística aos relatórios esportivos e reutiliza os controles já existentes da Comissão Técnica; ela não faz chamadas de IA automaticamente.

## Semestre auditável

Em **Relatórios → Evolução temporal**, o treinador escolhe janeiro a junho ou julho a dezembro com ano explícito e pode trocar o snapshot de corte. O painel usa o mesmo relatório mensal e aceita também um mês ou intervalo personalizado. O contrato `GET /api/careers/{career_id}/sporting-reports/semester` continua disponível. [Painel e export Markdown](../monthly-reports.md).

O contrato semestral original informa:

- meses incluídos e excluídos, além de mês parcial;
- partidas com resultado e partidas com MatchStats detalhado;
- vitórias, empates, derrotas, gols e pontos somente quando os meses necessários são completos;
- minutos, atuações avaliadas, nota média ponderada por atuações e cobertura detalhada por atleta.

Não há inferência de causa tática, evolução de atleta ou disponibilidade. Nota ausente não vira zero. A leitura é somente de dados: não altera fixtures, snapshots, contratos, observações ou save.

## Comissão, revisão e privacidade

O semestre convive com os contratos já usados pela Comissão: fatos por evidência, cache por carreira/snapshot/escopo, validação posterior dos claims e sinal `review_required` quando uma afirmação é filtrada. O relatório exibido preserva cobertura, afirmações aceitas/rejeitadas e o aviso de revisão; uma resposta de modelo não se aprova apenas por declarar conformidade.

Os controles cloud permanecem opt-in: o envio só ocorre com provedor, chave protegida e consentimento explícito; revogar o consentimento bloqueia novos envios cloud. Falhas ou ausência do modelo não indisponibilizam as métricas determinísticas nem a visão semestral.

## Limites de aceite

Esta entrega não afirma benchmark entre modelos, custo efetivamente observado nem avaliação humana executada, pois nenhuma chamada externa foi disparada durante a implementação. Geração histórica em lote continua sujeita ao gate já existente e não é iniciada pela aba semestral.

## Verificação

```powershell
py -3 -m unittest tests.test_semester_report -v
py -3 -m unittest tests.test_semester_report_api -v
py -3 -m unittest discover -s tests -q
Set-Location frontend; npm run build
```

Os testes verificam o corte Jan–Jun/Jul–Dez, meses excluídos, nota ausente, mês parcial, parâmetros inválidos e que a rota abre o banco em modo somente leitura.

## FUT-04 — recordes com placar e partidas verificáveis · 03/12/2026

O catálogo existente de Recordes e do relatório de temporada passa a informar cobertura dos placares e os jogos de cada sequência. O expansível “Jogos da sequência” mostra data, adversário, placar e competição; cada link abre a observação que sustenta a marca, preservando o corte global e o estado ao voltar. Os novos rótulos estão disponíveis em PT/EN/ES. Este catálogo é o de `analysis` (`records` e `season-report`), distinto do agregador de relatórios mensais.

Antes, placares ausentes eram convertidos em zero: uma partida sem resultado podia gerar empate, invencibilidade e jogo sem sofrer gols. Agora, recordes por placar exigem vínculo válido do clube, fixture identificada e os dois placares não negativos. Um jogo datado sem esse suporte interrompe a sequência, sem unir trechos separados pela lacuna. Zero registrado continua válido. Se houver jogo sem data válida, as sequências cronológicas ficam indisponíveis; recordes de uma partida com placar conhecido permanecem possíveis. O desempate nos pênaltis não é somado aos gols nem transforma empate no placar em vitória nessa métrica. As marcas se referem aos jogos observados no recorte, sem comprovar cobertura de toda a carreira.

O contrato preserva os campos existentes e acrescenta `scoreCoverage` (`observedFixtures`, `eligibleScoreFixtures`, `excludedFixtures`, `undatedFixtures`), `observation_snapshot_id` nos recordes de partida e `fixtures` ordenadas nos recordes de sequência. Cada referência contém fixture, snapshot de observação, data, adversário, competição e placar orientado ao clube. Payloads antigos continuam renderizando sem inventar cobertura ou links.

### Evidência do recorte

- Cinco testes novos cobrem placar ausente versus zero, lacuna no meio da sequência, vínculo inválido, data ausente/inválida, visitante e desempate por pênaltis; a regressão integrada mantém isolamento entre carreiras, cortes e correções de fixtures. Três testes frontend verificam idiomas, referências, escape de HTML e payload legado.
- Suítes observadas: 477 testes Windows; 471 Linux aprovados e seis skips esperados; 75 frontend. Build TypeScript, paridade do bundle e sintaxe JavaScript aprovados.
- Na cópia isolada da carreira Plymouth, os cortes 7/120/127 apresentaram cobertura 2/2, 58/58 e 69/69. Retirados somente os campos novos, as três respostas completas são iguais às anteriores. Foram conferidas 174 referências de sequências contra as observações SQLite originais — referências repetidas entre marcas/cortes, não 174 jogos únicos. O catálogo do relatório de temporada no corte 127 é idêntico ao da tela Recordes.
- Na interface real, o corte 127 mantém 19 vitórias, 64 jogos invictos e sete sem sofrer gols. Foi aberto Plymouth 1 × 0 Lincoln City, de 07/02/2026, pelo expansível; o retorno preservou o corte de 28/06/2026 e a sequência aberta. Nenhuma geração de IA foi acionada. O servidor da cópia foi encerrado após a conferência.

Evidências locais, ignoradas pelo Git: `artifacts/fut04-records-2026-12-03/` (respostas antes/depois, conferência SQLite e logs das suítes). FUT-04 permanece **Homologar**: faltam classificação parcial e desempates, fases de liga/copa/híbrida, distinção entre rodada e ordem no calendário, pontos somente da liga, origem simulada e fechamento em outros formatos. Este recorte não homologa essas regras.

## FUT-04 — tabela reconstruída, placares parciais e empates · 04/12/2026

### Regra e consumidores

A tabela calculada pelos resultados disponíveis criava linhas de clubes antes
de validar o jogo. Um resultado ausente podia deixar uma linha com zeros; valores
fracionários eram truncados e placares negativos, times não identificados ou uma
equipe contra si mesma podiam gerar números. Além disso, clubes empatados em
pontos/saldo/gols recebiam posições distintas pela ordem alfabética. Essas falhas
foram reproduzidas em testes antes da correção.

`reconstruct_standings` reutiliza o parser integral exato das fixtures para somar
somente jogos concluídos com dois clubes distintos identificados e placares
inteiros não negativos. Zero registrado é válido. A validação ocorre na leitura;
os payloads observados permanecem originais. Jogos inválidos são contabilizados
por motivo e não criam linhas ou pontos. Quando há jogo concluído excluído, as
posições de toda a tabela ficam indisponíveis; as somas dos jogos válidos continuam
visíveis como parciais.

A ordenação por pontos/saldo/gols é a reconstrução já existente. Empate nos três
campos deixa `position=null`: o nome ordena a apresentação, sem servir de
desempate esportivo. `display_order` guarda essa ordem; `position_status` distingue
`reconstructed`, `partial_results` e `unresolved_tie`, com `tie_break_unresolved`
separado. Isso não certifica outros critérios oficiais de desempate, sanções,
participantes ausentes ou cobertura integral da competição.

O helper de compatibilidade `aggregate_standings` mantém a lista de linhas usada
pelos consumidores. A ficha da competição acrescenta `standingsCoverage`:

- Origem `reconstructed_fixture_results` e escopo `observed_fixtures`.
- Fixtures no recorte da tabela, concluídas, elegíveis, excluídas e motivos.
- Clubes com somas, posições calculáveis e empates ainda sem resolução.
- Estado `empty`, `observed_results`, `partial` ou `not_applicable`. Uma copa sem
  tabela de liga usa `not_applicable`, não uma alegação de zero jogos na competição.

O contexto de posição atual não publica a posição de uma tabela parcial ou de
um empate não resolvido. O contexto pré-jogo também conserva jogos sem placar na
conferência e recusa participantes desconhecidos/fora do conjunto da liga,
permitindo o fluxo anterior de busca de um corte
anterior quando autorizado. Não elimina a lacuna antes de avaliar a cobertura.
Não reescreve relatórios salvos ou dispara geração de modelos.

Em competições híbridas, a tabela continua restrita aos grupos identificados como
fase de liga pelo mecanismo existente; jogos eliminatórios não entram em pontos,
gols ou cobertura da tabela. O reconhecimento dos grupos/fases não mudou.

### Interface e compatibilidade

Os novos avisos de cobertura estão em PT/EN/ES e mostram a razão das posições
indisponíveis, a amostra de placares válidos e a distinção entre ordem visual e
posição. A coluna de posição usa o traço já existente para `null`, preservando
zero em gols/pontos. Payload legado ou metadados de cobertura inconsistentes não
recebem cobertura inferida. Fonte, corte e links existentes permanecem.

```powershell
python -m unittest tests.test_competition_standings tests.test_match_competitive_context tests.test_fixture_identity_ingestion tests.test_fixture_identity_audit -v
npm --prefix frontend test
npm --prefix frontend run build
npm --prefix frontend run check
python scripts/generate_indicator_catalog.py --check
```

Sete regressões backend novas cobrem jogos inválidos, zero e representações
integrais, empate, cobertura parcial, contexto atual/pré-jogo, leitura preservada
e fase de liga versus eliminatória. Cinco testes frontend conferem os três
idiomas na renderização, traço sem usar ordem visual como rank, zero, escopo
preservado, ausência de cobertura legada e metadados inconsistentes.

### Evidência real e limites

Na cópia consistente de **22.270.554.112 B**, foram comparadas quatro respostas
HTTP 200: EFL League One (objeto 827) nos cortes 7/120/127 e Vertu Trophy (749)
no corte 120. A liga tinha 0/476/552 jogos concluídos válidos e 0/24/24 clubes
com somas; não houve placar inválido ou empate nos três critérios nesses recortes.
A copa manteve a ausência de tabela de liga. Retirados somente os novos campos
de cobertura/diagnóstico, os payloads completos anteriores permaneceram iguais.
Assim, os erros de placar e empates foram comprovados nas fixtures sintéticas;
não são apresentados como falhas encontradas no save real.

As quatro respostas reais foram renderizadas em VM nos três idiomas (**12
renderizações**), conferindo a amostra e o corte. Isso não verifica layout nativo,
teclado ou tamanhos de janela. A interação nativa não foi retomada após o Esc
anterior; essa homologação visual permanece em UX-01/02 e FUT-04.

Tamanho/mtime da origem, os quatro mapas de mídia e o hash integral dos **1.695
relatórios da Comissão** permaneceram iguais. Servidores temporários encerrados;
nenhum banco esportivo foi migrado. Artefatos privados e receita reproduzível em
`artifacts/fut04-standings-2026-12-04/`: casos vermelhos, respostas antes/depois,
conferência de preservação, renderização em VM e logs. Catálogo/matriz mantêm
483 definições e versão v4, documentando o limite dessa reconstrução.

## FUT-04 — participantes com jogos pendentes · 04/12/2026

A reconstrução descartava fixtures pendentes antes de identificar seus clubes.
Uma vitória de A contra B, com C–D ainda pendente, mostrava somente A/B e dava
ao perdedor a segunda posição. Agora os quatro clubes entram no universo
observado: A fica em primeiro, C/D têm posição indisponível por empate e B fica
em quarto. São posições dentro do calendário capturado, sem certificação da
classificação oficial ou da população completa da competição.

`reconstruct_standings` e sua projeção `aggregate_standings` reutilizam a
validação integral de IDs também para fixtures explicitamente pendentes. Os dois
clubes devem ter IDs positivos e distintos. Seus placares são ignorados, mesmo
quando preenchidos: não somam jogos, pontos, gols ou vitórias. Estado de conclusão
ausente/desconhecido não comprova pendência. Jogos concluídos inválidos continuam
sem criar clubes falsos e mantêm todas as posições indisponíveis. Não se alteram
posições registradas pelo FC26, cortes, fases nem relatórios salvos.

`standingsCoverage.teamsWithoutResults` conta as linhas sem jogos válidos
concluídos. O aviso em PT/EN/ES explica que seus zeros são totais dos resultados
válidos disponíveis no corte. O campo é aditivo: payload legado ou valor inválido
não recebe contagem inferida. `status=empty` continua significando ausência de
resultados concluídos, mesmo com participantes conhecidos no calendário.

Validação na árvore isolada, preservando os trabalhos paralelos:

- Três regressões backend novas e uma ampliada: clubes pendentes, placares
  preenchidos ignorados, IDs/estados inválidos, independência da ordem das fixtures,
  empates e resultado parcial. Os três casos novos/reformulados que dependem da
  inclusão dos pendentes falharam antes da implementação.
- **695 testes Windows**, **695 Linux com seis skips** e **122 frontend**
  aprovados; tipos, bundle e matriz do catálogo consistentes. Três regressões
  frontend novas cobrem aviso e compatibilidade nos três idiomas.
- Quatro respostas HTTP reais: League One, objeto 827 nos cortes 7/120/127, e
  Vertu Trophy, objeto 749 no corte 120. No corte 7, os 552 jogos pendentes passam
  a mostrar 24 clubes com totais zero e posição desconhecida. Os mesmos 24 IDs
  aparecem em `team_states` e `team_league_states` desse corte; os manifests de
  `teams.csv`/`team_leagues.csv` registram 817 linhas e status `ok` cada.
- Nos cortes 120/127 os resultados, totais e posições anteriores permanecem
  iguais. A copa permanece sem tabela. Os quatro payloads integrais foram
  comparados, excluindo somente as linhas/contadores alterados no corte inicial
  e o novo contador. **24 renderizações em VM** verificaram os três idiomas e as
  abas de resultados/calendário, incluindo 24 posições desconhecidas e zeros.
- Tamanho/mtime da origem de 22.270.554.112 B, quatro vínculos de mídia e hash
  integral dos 1.695 relatórios da Comissão permaneceram iguais. Servidores
  temporários encerrados; nenhuma migração, regeneração ou reinicialização do
  Atlas ativo. Evidências privadas em `artifacts/fut04-pending-teams-2026-12-04/`.

A concordância desses três conjuntos confirma este recorte real. Não torna o
status do manifest uma garantia universal de extração completa, nem detecta um
clube ausente simultaneamente do calendário e dos cadastros. A conferência global
da população segue aberta: exige fonte independente/calibrada por competição,
carreira e corte, distinguindo ligas, fases híbridas e saves modificados. Os
quantitativos do catálogo de regulamentos são referências e não devem substituir
automaticamente o universo registrado no save. Layout, foco e interação nativa
permanecem pendentes após o Esc anterior.

FUT-04 segue **Homologar** para regulamentos específicos de desempate, cobertura
global de participantes, calibração real de formatos híbridos/fases e rodada
oficial, origem simulada e fechamento em outros formatos. A nova cobertura é dos
resultados observados fornecidos ao cálculo; `observed_results` não certifica
uma classificação oficial ou a completude da competição.

Na candidata isolada final passaram **595 testes Windows**, **589 Linux com seis
skips esperados** e **98 frontend**. Build TypeScript, paridade do bundle,
sintaxe JavaScript e matriz gerada foram aprovados. A suíte backend foi repetida
após reproduzir/corrigir o descarte de participantes desconhecidos no pré-jogo;
os arquivos frontend permaneceram idênticos por hash. Logs das duas rodadas e
manifestos da candidata ficam na pasta privada do recorte. Apenas os arquivos
desse avanço entram no commit local; os demais trabalhos permanecem no workspace.

## FUT-04 — grupos do calendário e rodada registrada · 04/12/2026

A ficha de Competições apresentava todo `match_group_id` como rodada, inclusive
zero, com um rótulo alemão que o frontend não traduzia. Na liga real, **552 jogos
compartilham o código 0**; isso não comprova uma rodada oficial 0. O recorte corrige
a apresentação sem reconstruir o calendário ou presumir regulamentos.

`fixture_group_info` reutiliza o parser integral das fixtures e informa `source`
e `value` em cada item de `fixtureGroups`. A tupla de compatibilidade de
`fixture_group_value` continua disponível. A prioridade dos campos permanece
`match_group_id`, `matchday`, `round`, `stage_id`, depois data. Zero é um código
válido, sem substituição por um campo secundário; frações, booleanos, negativos
e valores não finitos não são truncados em códigos. Um campo válido seguinte
continua elegível quando o anterior é inválido.

- `match_group_id`: **grupo do calendário**, sem equivalência com rodada oficial.
- `matchday` / `round`: rodada registrada explicitamente nesse campo. Isso não
  valida o regulamento ou a correspondência com um torneio oficial.
- `stage_id`: **código de fase**, sem inferir nome ou significado da fase.
- `date`: data observada; ausência continua sem data, sem rodada presumida.
- `mixed`: fixtures com fontes distintas no mesmo grupo existente. O rótulo
  permanece neutro independentemente de qual fixture apareceu primeiro.

Chaves, ordem e membros dos grupos válidos existentes permanecem; a fusão de
chaves iguais não foi substituída por uma nova regra. Identificação de formato,
grupos da fase de liga, pontos, decisões eliminatórias, abas Resultados/Calendário,
expansão inicial e carregamento sob demanda continuam pelos mecanismos anteriores.
O pré-jogo mantém sua política própria de rodada explicitamente registrada,
sem usar código de grupo como rodada. Não há alteração do exportador ou dos dados.

Rótulos, contagem de agrupamentos e aviso estão em **PT/EN/ES**. O aviso explica
que códigos de grupo não comprovam rodada/fase oficial; a nota da tabela híbrida
fala em grupos identificados pelo formato disponível. Payload legado sem a nova
origem recebe rótulo neutro pela chave, sem promover o antigo texto genérico a
rodada. Metadados inconsistentes também não autorizam esse rótulo.

Cinco regressões backend cobrem zero, fontes explícitas, códigos inválidos,
fallback exato, mistura de fontes e leitura sem gravação. Cinco frontend cobrem
os três idiomas, formatos liga/copa/híbrido, payload legado, fonte inconsistente,
ordem, abas, expansão e carga sob demanda. Na candidata isolada passaram **600
testes Windows**, **594 Linux com seis skips** e **103 frontend**; build estrito,
paridade, sintaxe JavaScript e catálogo/matriz v4 com 483 definições aprovados.

Quatro respostas HTTP 200 na cópia consistente foram comparadas antes/depois:
liga 827 nos cortes 7/120/127, com um grupo 0 e 552 fixtures por corte, e copa
749 no corte 120, com 79 fixtures em três grupos. **Nenhuma fixture desses
recortes contém campo explícito de rodada ou fase.** Removidos `source`/`value`
e normalizado apenas o rótulo de grupo, os payloads completos são iguais,
incluindo classificação, links e decisões eliminatórias. Os novos casos de
fontes explícitas/mistas foram validados com fixtures sintéticas.

As quatro respostas reais passaram por **24 renderizações em VM**: três idiomas
e as duas abas, conservando corte e expansão padrão. Não é homologação de layout,
teclado ou janela nativa; a interação não foi retomada após o Esc anterior.
Tamanho/mtime do banco de **22.270.554.112 B**, quatro mapas de mídia e os
**1.695 relatórios** conservaram suas evidências de preservação. Servidores
temporários encerrados; banco ativo e jogo não foram operados. Artefatos locais
ignorados em `artifacts/fut04-grouping-2026-12-04/`: candidata e hashes, logs,
respostas, comparação integral e renderizações.

FUT-04 segue **Homologar**: identificar a rodada/fase oficial continua dependendo
de fonte e calibração reais, assim como regulamentos de desempate, formatos
híbridos, origem simulada e fechamento em outros formatos. O aviso e a origem
agora preservam essa lacuna em vez de atribuir significado esportivo ao código.

## FUT-04 — conferência da população registrada por corte · 04/12/2026

A presença de todos os clubes que já jogaram não comprova cobertura dos
participantes registrados. Foi reproduzido o caso com quatro clubes no cadastro
e somente um jogo entre dois deles: a versão anterior publicava posições 1/2;
a nova mantém os mesmos jogos/pontos, com posições desconhecidas e dois clubes
ausentes explicitados. Não cria linhas com zeros para clubes sem fixture elegível.
Clubes com pendência explícita continuam entrando conforme a entrega anterior.

`captured_league_population` lê `team_states` e `team_league_states` somente no
snapshot/liga selecionados. Havendo duas fontes com dados nesse corte, os
conjuntos devem concordar; divergência não escolhe uma fonte preferida. Banco
legado com uma única fonte disponível usa esse cadastro com a origem explícita.
ID inválido, cadastro ausente, liga não identificada ou falta de vínculo deixam
a conferência indisponível. Nada é buscado em outro corte/carreira/temporada.

O formato acrescenta `participantLeagueId` somente para liga reconhecida por
identidade/referência, nome exato ou ID estático validado. O reconhecimento
heurístico pelo próprio conjunto de participantes conserva o formato existente,
mas não pode certificar sua própria população. Formatos híbridos não recebem
automaticamente o cadastro de uma liga doméstica como população da fase.

Os três consumidores de reconstrução usam a mesma conferência: ficha da
competição, posição atual calculada e tabela pré-jogo. O contrato aditivo
`standingsCoverage.participants` contém origem, snapshot, liga, cadastros usados,
motivo, quantidades e IDs faltantes/inesperados. Estados:

- `matched_registry`: todas as linhas de participantes elegíveis da tabela
  correspondem ao conjunto registrado no corte; posição ainda depende dos
  placares válidos e dos critérios de empate já existentes.
- `registry_mismatch`: há clube registrado sem linha elegível ou clube extra na
  tabela; todas as posições calculadas ficam indisponíveis, com totais preservados.
- `unavailable`: não há conferência utilizável; quantidade registrada é `null`,
  sem inventar zero ou importar o universo de outra fonte/fase.

`position_status=participant_coverage` identifica o bloqueio pelo conjunto;
`partial_results` continua tendo precedência quando há resultado inválido.
A projeção de baixo nível sem contexto continua limitada aos participantes
observados; todos os consumidores de produção passam o contexto explicitamente.
Posições registradas no FC26 não são alteradas e continuam disponíveis onde o
fluxo existente permite a fonte observada. A tela explica tabela/cadastro e o
motivo da indisponibilidade em PT/EN/ES, sem inferir cobertura para payload legado
ou metadados inconsistentes. Catálogo/matriz incluem as duas dependências da
reconstrução, conservando 483 definições e 14 consumidores.

Evidências na candidata isolada:

- **707 testes Windows**, **707 Linux com seis skips** e **132 frontend**
  aprovados, com tipos/bundle e catálogo consistentes. Doze regressões backend
  novas cobrem conjunto completo com pendentes, clubes ausentes/extras, fontes
  divergentes, IDs inválidos, origem única legada, corte/ligas separados, estado
  de jogo desconhecido, consumidores e identidade inferida/fase híbrida. Três
  testes frontend novos cobrem os estados e metadados legados/inconsistentes
  nos três idiomas.
- A reprodução antes/depois confirma `[1,2] → [null,null]` para o cadastro de
  quatro clubes com apenas duas linhas na tabela, preservando exatamente
  `(clube, jogos, pontos) = (100,1,3), (200,1,0)`.
- **15 respostas HTTP reais**: os campos anteriores completos permanecem iguais,
  com novas informações apenas no formato e na cobertura da competição.
  League One (827), cortes 7/120/127, tem **24/24** e duas fontes concordantes;
  Vertu Trophy (749), corte 120, continua sem tabela nem população de liga.
  Dashboard, listas e cinco detalhes mantêm integralmente os payloads anteriores.
- **75 renderizações em VM** conferem os novos avisos; removido só o novo texto
  de população, o HTML anterior completo é igual. As 10.410 conferências de
  fixtures mantêm placares, pendências e sete disputas reais por pênaltis.
- Origem somente leitura de 22.270.554.112 B, mtime, quatro vínculos de mídia,
  preferências e hash integral dos 1.695 relatórios preservados. Servidores
  temporários encerrados, sem geração/migração/reinício do Atlas ativo.
  Evidências privadas em `artifacts/fut04-population-2026-12-04/`.

O estado `matched_registry` comprova concordância com o **cadastro capturado**,
não a extração de todos os clubes possíveis. Um clube ausente simultaneamente
das duas fontes e do calendário continua indetectável por esse cruzamento.
Cobertura global por fonte independente/calibrada, critérios oficiais de
desempate, população/fases híbridas, outros formatos e homologação visual nativa
após o Esc continuam abertos em FUT-04. Não se força o quantitativo de uma regra
oficial sobre um save modificado nem se usa status `ok` do manifest como prova
de completude.


## FUT-04 — líderes por jogador e clubes representados · 07/12/2026

Os líderes das competições capturadas e do Atlas World agora usam a mesma
agregação de temporada, em `atlas/competition_leaders.py`. Antes, World conservava
a primeira linha do atleta e a competição capturada podia mostrar o mesmo atleta
mais de uma vez. Uma transferência controlada, com nove gols pelo clube 100 e
um pelo 200 na mesma competição/corte, mudava a presença do jogador no top 5
quando a leitura SQLite era invertida. A correção do orçamento por clube em
`e8a785f` já estava entregue; este recorte corrige a leitura dos líderes.

Regras do consumidor:

- Os chamadores restringem snapshot e competição antes de agregar. Parcelas
  distintas de clubes representados são somadas por jogador. Dados capturados
  substituem apenas a estimativa do **mesmo jogador/clube**; estimativas de outro
  clube permanecem explicitamente identificadas. Identidade inválida não recebe
  um clube presumido. Modelos, fórmulas geradoras, sementes e entradas v4 não mudam.
- `representedTeams` conserva cada clube, seus jogos/gols/assistências/nota e
  `source=fc26` ou `atlas_simulation`. O total tem `source=mixed` quando necessário.
  Para dois clubes, o campo singular de ID é nulo e o nome contém ambos; a tela
  usa links separados e mostra a origem de cada parcela em PT/EN/ES. Payload
  legado continua renderizando o clube singular, sem atribuir origem ausente.
- Se alguma parcela de um contador estiver ausente, o total desse contador fica
  indisponível. Notas válidas são ponderadas pelos jogos **com nota**, segundo a
  convenção já usada nas leituras de temporada. `ratedAppearances` explicita o
  denominador e controla o gate de amostra; jogos sem nota não fazem o jogador
  atingir o mínimo. Sem participação com nota, a média fica indisponível, inclusive
  se um cache estimado antigo continha nota positiva com zero jogos.
- Desempates das três listas terminam no EA ID inteiro, após os critérios
  esportivos/nome anteriores. A interface mostra uma linha por atleta e informa
  os jogos com nota no ranking de médias. World também protege cache legado com
  competição ambígua, preservando a tabela e suspendendo somente os líderes.

Verificação na candidata isolada:

- **741 testes Windows**, **741 Linux com seis skips**, **135 frontend**, TypeScript
  estrito, paridade de bundle e matriz do catálogo aprovados. Sete regressões
  Python novas e três frontend; o ensaio de geradores com leitura invertida passa
  a comparar também o payload normalizado completo da liga, excluindo só datas
  técnicas de geração. Transferência resulta em **10 gols, 11 jogos**, clubes
  100/200 e mesmas listas em ambas as ordens; origem mista, sobreposição, métricas
  ausentes, rating parcial, nomes empatados e isolamento de competição são cobertos.
- **Quatro respostas HTTP reais** (League One, cortes 7/120/127; Trophy no corte
  120): campos fora dos líderes integralmente iguais; os 12 rankings mantêm IDs
  e métricas. Corte 127 não contém jogador/competição com duas parcelas de clube
  no acervo capturado. A transferência é comprovada na fixture, sem alegar caso
  real inexistente. Origem de 22.270.554.112 B, preferências, mídia e hash das
  1.695 entradas da Comissão preservados.
- **Oito leituras reais World**, cortes 1/4 e quatro ligas, reutilizam o prefixo
  preparado sem geração/transação de escrita: IDs, contagens e demais campos
  iguais. Sessenta ocorrências de nota positiva com **zero jogos** nas listas
  de gols/assistências passam a indisponível; são ocorrências nas listas, não
  60 atletas distintos. Notas com participação mantêm os valores. Tamanho/mtime
  e hash dos oito comprovantes do prefixo permanecem iguais.
- **39 renderizações em VM** cobrem respostas reais e transferência nos três
  idiomas, com uma requisição por rota e corte preservado. Não substituem a
  homologação visual nativa, ainda pendente após o Esc.

Evidências privadas: `artifacts/fut04-transfer-leaders-2026-12-07/`. Este leitor
não recalcula nem certifica saídas legadas: a correção dos vínculos antigos requer
a recuperação explícita de PERF-04. Permanecem calibração semântica de outras
fontes, formatos/fases/regras oficiais e abrangência visual/esportiva de FUT-04.

## UX-02/FUT-04 — contadores elegíveis e zero jogos nos líderes · 07/12/2026

O leitor compartilhado ainda classificava contadores ausentes como zero. Na
reprodução controlada, cinco linhas com gols desconhecidos ocupavam todas as
vagas de artilheiros, deslocando um jogador com zero conhecido. A leitura nova
do prefixo World confirmou outro caso real: seis recortes tinham líderes de
gols/assistências com zero jogos registrados, antes de haver participação.

`competition_leaders` agora aplica a elegibilidade por indicador, depois da
agregação existente por jogador/clubes, na competição e no corte selecionados:

- Gols conhecidos permitem entrar nos artilheiros; assistências conhecidas
  permitem entrar nas assistências. O contador principal deve ser inteiro e
  não negativo. Ausência, fração, valor negativo ou inválido não se tornam zero
  nem consomem uma das cinco vagas. Um contador ausente não bloqueia o outro
  conhecido; as parcelas incompletas continuam indisponíveis no agregador.
- Zero conhecido continua elegível quando há participação. **Zero jogos
  explicitamente registrado** exclui o jogador desses dois rankings, inclusive
  diante de contador legado contraditório positivo. Jogos ausentes não viram
  zero: um total conhecido permanece utilizável sem preencher a participação.
- O contador principal mantém precedência na ordenação. Em empate, o secundário
  conhecido vem antes do desconhecido, inclusive quando o conhecido vale zero;
  ausência não é empate numérico com zero. Nome e EA ID inteiro conservam o
  desempate estável de apresentação. Isso não certifica regulamento oficial.
- Notas, `ratedAppearances`, mínimo de amostra, clubes representados e origem
  capturada/estimada/mista mantêm suas regras. Não se alteram observações,
  modelos, sementes ou o contrato de entradas v4; não há geração/invalidação.

Competições capturadas e World reutilizam `leaderList` na interface. Os cartões
de gols/assistências explicam que usam totais disponíveis e excluem zero jogos
registrados. O estado vazio usa o texto elegível já existente em PT/EN/ES. Os
cabeçalhos dos três rankings capturados também reutilizam os textos World,
incluindo o mínimo de **jogos com nota**, em vez de jogos genéricos. As demais
seções da página não foram declaradas integralmente traduzidas. Participação
ausente continua exibida como indisponível, sem fabricar zero. Camada World
ambígua/indisponível conserva seu motivo e não revela líderes antigos.

Validação na candidata isolada:

- **758 testes Windows**, **758 Linux com oito skips**, **147 frontend**, build
  TypeScript estrito/paridade e matriz do catálogo aprovados. Quatro regressões
  backend novas e três frontend: contadores independentes, zero conhecido,
  secundário ausente, dados inválidos, participação ausente/zero, ambas as fontes
  e endpoint capturado com dump íntegro. Ausência do contador principal foi
  demonstrada em controles, sem alegar que esse caso foi encontrado no acervo.
- **Quatro respostas HTTP reais** (League One nos cortes 7/120/127 e Trophy no
  120) permaneceram integralmente iguais. **Oito leituras World** no prefixo
  existente, cortes 1/4 e ligas 20/54/80/351, mantiveram todos os campos fora
  dos dois rankings, inclusive notas, tabela e cobertura. Nos seis recortes de
  20/54/80, as listas ficaram vazias: **60 ocorrências de cartão** removidas,
  não 60 atletas distintos. Os dois recortes da 351 mantiveram suas listas com
  participação e totais zero, conferidos também na renderização.
- Origem de 22.270.554.112 B, configuração, mídia e hash das **1.695 entradas**
  da Comissão iguais antes/depois. Prefixo de 678.789.120 B com tamanho/mtime
  e hash dos **oito comprovantes** preservados. Sem escrita/geração na origem,
  provedor, jogo, novo clone ou reinício do Atlas em uso.
- **36 renderizações em VM** dos 12 recortes nos três idiomas conferiram regra,
  vazio/zero, títulos, uma requisição por rota e corte preservado. Não medem
  layout, foco/teclado ou navegação nativa; o aceite visual após o Esc continua
  pendente em UX-01/02. O bundle entregue corresponde aos fontes da candidata.

Evidências privadas em `artifacts/ux02-leader-eligibility-2026-12-07/`:
reprodução anterior, respostas novas antes/depois, paridade dos demais campos,
candidata, logs, renderizações e preservação. UX-02/FUT-04 continuam em
homologação nas demais superfícies, formatos, fontes e critérios já registrados.
