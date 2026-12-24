# Comparação de jogadores

A [auditoria de coerência de 01/12/2026](auditoria-comparacao-relatorios-2026-12-01.md)
complementa a validação desta funcionalidade com todos os profissionais do corte,
dez famílias de posições e reconciliação com os relatórios por período e da Comissão.

Em **Elenco → Comparar jogadores**, dois atletas do elenco profissional são
comparados na mesma carreira, temporada e corte. Os dados vêm das fontes
automáticas do Atlas. A comparação não atribui um vencedor nem produz diagnóstico
tático.

## Recorte e navegação

Mês e competição definem o **Resumo geral do período**. Posição observada,
utilização e divisão do adversário acrescentam restrições às **Atuações filtradas**.
O padrão inclui todas as atuações e exibe valores por 90 minutos; o seletor Total
muda somente medidas aditivas. Notas, percentuais e minutos por contribuição
mantêm suas unidades.

A posição cadastrada filtra o seletor de jogadores. A posição observada filtra
atuações inteiras a partir das origens confiáveis de `positions.py`. Esse registro
não comprova permanência durante todo o jogo. Registros conflitantes ficam sem
posição; não há divisão de estatísticas ou minutos entre posições.

Titular/reserva utilizado exige participação vinculada do save (`mflp`) ou XI
inicial completo do MatchStats, conforme os índices já utilizados na rotação.
Fontes em conflito ficam desconhecidas. Não se usa minutagem nem a escalação
salva no corte para deduzir titularidade. Reservas sem atuação não entram.

A divisão é consultada no último snapshot da mesma temporada estritamente
anterior à partida, sem ultrapassar o corte. Níveis só são comparados dentro do
mesmo país. Quanto menor o nível numérico, mais alta a divisão. GER não substitui
essa classificação. Desconhecidos entram no filtro geral e são excluídos dos
filtros específicos; suas contagens permanecem disponíveis.

Comparar aplica o formulário inteiro. Voltar recupera seleção, filtros, modo,
painéis e ponto de retorno pela navegação existente. Trocar Total/Por 90 não faz
outra consulta à API.

## Cálculos e cobertura

Cada métrica usa sua própria amostra. Compostos exigem todos os componentes na
mesma partida. `/90` exige ainda minutos positivos daquele mesmo MatchStats.
No resumo de atuações, o histórico da carreira fornece os minutos quando falta
esse campo no MatchStats. O denominador das taxas `/90` usa exclusivamente o
MatchStats. Um total pode ter cobertura maior que sua taxa. Eventos sem evidência
de atuação não entram.

Os acumuladores de `match_stats.aggregate_detailed_stats` são reutilizados com a
opção interna `precise=True`. Os consumidores existentes mantêm o comportamento
padrão. Os valores da comparação e suas diferenças não são arredondados antes da
apresentação. Percentuais são razões de somas, nunca médias de percentuais.

| Indicador | Fórmula sobre partidas com todos os componentes |
|---|---|
| Participações em gol | Gols + assistências |
| Produção esperada | NPK-xG + xA |
| Saldo de finalização | Gols sem pênalti − NPK-xG |
| Saldo de assistências | Assistências − xA |
| Conversão | 100 × gols / finalizações |
| xA por passe decisivo | xA / passes decisivos |
| Minutos por contribuição | Minutos / gols, assistências ou gols + assistências |
| Variação da precisão sob pressão | 100 × completos sob pressão / tentados sob pressão − 100 × completos / tentados |
| Aproveitamento de defesas | 100 × defesas / (defesas + gols sofridos), conforme convenção existente do Atlas |

Valores negativos são permitidos nos saldos. Denominador zero resulta em ausência
com motivo, sem infinito ou estimativa. Zero registrado permanece zero. Menos de
cinco jogos ou 450 minutos sinaliza **Amostra pequena**; não bloqueia o valor e
não apaga o resultado do outro atleta.

A cobertura padrão de cada jogador aparece no cabeçalho. Células repetem jogos e
minutos apenas quando divergirem desse padrão. **Cobertura completa e fontes**
mantém componentes, partidas, cobertura total, cobertura `/90` e motivos de
ausência. Jogos em que ambos atuaram são contexto separado: não restringem as
amostras individuais.

Cada atuação prioriza a nota válida e os minutos do MatchStats vinculado. O
histórico da carreira preenche cada campo ausente de forma independente. A tela
exibe os valores com a precisão da fonte e mostra os dois quando divergem, com
MatchStats em destaque. A API expõe os valores de origem em `historyMinutes`,
`historyRating`, `detailedMinutes` e `detailedRating`, além dos valores selecionados
em `minutes` e `rating` e suas origens em `minutesSource` e `ratingSource`.

Média, mediana, desvio-padrão populacional, extremos e percentuais de notas ≥7,
≥8, ≥9 e <6,5 usam uma nota válida por atuação, maior que zero e até 10. Uma nota
produz desvio zero e a ausência de notas mantém o indicador indisponível. A média
de minutos considera as atuações com minutagem registrada.

Diferença absoluta é jogador 1 menos jogador 2; entre percentuais, sua unidade é
pontos percentuais. A relativa é `100 × (jogador 1 − jogador 2) / jogador 2`,
somente para medidas não negativas com referência positiva. Não se aplica a
saldos assinados, referência zero ou dados ausentes. Inverter os jogadores
inverte a absoluta e recalcula a relativa. Sinal positivo não indica qualidade
superior.

## Perfil e limites

Idade, contrato, posições, atributos e valores financeiros representam o corte,
independentemente dos filtros de partidas. GER/POT usam a primeira e a última
observações no mês/temporada selecionados, com datas e limite do corte. Uma única
observação não comprova evolução.

Desde DAD-06, `profile.attributes` contém somente atributos atuais de
`player_states.raw_json`, com os mesmos grupos e valores numéricos/null.
Zero é válido; ausência, null, booleanos, valores fracionários ou fora de 0–99
não são preenchidos com crescimento. Comparação e relatório reutilizam o
extrator de [player_attributes.py](../atlas/player_attributes.py).

`profile.growthAttributes` é uma referência separada, ou null quando não há
registro nesse snapshot. `attributeProvenance.current` identifica fonte,
snapshotId e careerDate; `attributeProvenance.growth` identifica fonte,
recordedSnapshotId, recordedCareerDate, baselineDate e baselineDateReason.
A data do registro não comprova a data-base: baselineDate é null, com motivo
`not_recorded`. Essa referência não preenche valores atuais nem calcula evolução.
Filtros de partidas não mudam as duas fontes do corte.

A interface distingue **Atributos registrados no corte** e **Referência de
crescimento**, indicando **Data-base não informada**. A referência só aparece
quando há valores válidos. Payload sem proveniência confirmada para o mesmo
snapshot não é apresentado como atributo atual; os demais blocos continuam
disponíveis. Os textos estão em PT/EN/ES, com expansíveis no histórico existente.

O perfil reutiliza o modelo financeiro existente, identificado como **Estimativa
Atlas**, com modelo e data. O salário importado é identificado como contrato do
snapshot. A leitura financeira da comparação reutiliza estados dinâmicos já
calculados naquele corte e não gera simulações ao abrir a tela. Sem estado do
modelo, valor de mercado fica indisponível; o salário importado continua visível.

As fontes atuais não comprovam PlayStyles/PlayStyles+, funções/familiaridade
tática nem distâncias total/em corrida. Função contratual e posição de uma
predefinição não representam familiaridade. Também não há denominador validado
de finalizações sem pênalti: `tracker_non_set_piece_shots` exclui bolas paradas e
não é substituto. Por isso, NPK-xG por finalização sem pênalti e os indicadores de
distância permanecem indisponíveis. Nenhum desses limites bloqueia as demais
métricas. Não há migração, dependência nova ou alteração de exportador.

## Contrato e verificação

`GET /api/snapshots/{id}/player-comparison` mantém as opções de jogadores,
meses e competições. Com `first` e `second`, aceita `month`, `competition`,
`position`, `utilization` (`starter`, `substitute` ou vazio) e `opponentDivision`
(`higher`, `same`, `lower` ou vazio). Filtros inválidos são erros.

Os campos anteriores continuam disponíveis. O resultado acrescenta `profile`,
`generalSummary`, `filteredSummary`, `filteredAppearances`, `unknownCounts`,
`sharedFilteredFixtures` e metadados de métricas. Cada métrica traz `group`,
`kind`, `signed`, `values` e `differences.total/per90`; os valores incluem
`total`, `per90`, componentes, partidas, cobertura `/90` e motivos de ausência.
`value` mantém o valor por 90 para contagens e o valor próprio das razões.

Regressões: `tests/test_comparison_metrics.py`,
`tests/test_player_comparison*.py`, `tests/test_squad_finance.py` e
`frontend/tests/selection.test.cjs`. Executar os testes Python e Node existentes
e o build TypeScript. Dados reais devem ser auditados com conexão SQLite somente
leitura, sem inicializar o watcher ou gerar estados financeiros.

### Evidências de 01/12/2026

- Suíte completa: **282 testes Python** aprovados; frontend: **23 testes Node**
  aprovados; compilação TypeScript e verificação de whitespace aprovadas.
- ARGILA, corte **126 (01/05/2026)**, banco em leitura imutável após confirmar
  ausência de WAL: Tolaj tem 51 atuações e 47 jogos com MatchStats; Oseni, 36 e 33.
  A inversão dos atletas foi conferida nas diferenças absolutas de todas as
  métricas, nos modos Total e Por 90.
- Março + EFL League One + ST + titular + mesma divisão: duas atuações de Tolaj
  e uma de Oseni. Hazard e Ashby-Hammond têm respectivamente 49 e sete jogos com
  MatchStats; o grupo de goleiros foi exercitado com os dados reais.
- Prévia local usou o handler HTTP e frontend atuais com banco somente leitura,
  sem watcher. Foram conferidos filtros combinados, totais, diferenças, inversão,
  preservação de painéis ao mudar o modo, largura normal e iframe de 390 px.
  Corrigido o transbordamento da comparação: largura útil de 375 px, com rolagem
  horizontal confinada às tabelas. Console sem erros de JavaScript.
- O corte 126 não tinha estados dinâmicos financeiros calculados. Portanto,
  **o valor de mercado não foi validado com dados reais nesse corte**. O uso do
  modelo e a preservação da data foram verificados por testes com dados
  controlados; nenhum estado foi gerado no banco real.
- A prévia não substitui uma validação completa das páginas de destino. A
  restauração da comparação, filtros/modo, nova tentativa e descarte de resposta
  atrasada têm regressões automatizadas. Para carregar o backend alterado no
  aplicativo já aberto, reiniciar o Atlas.

### Validação na aplicação real após reinício — 01/12/2026

**Reinício.** O PID anterior (19972) já não existia e a porta 8765 estava livre.
Iniciado `run.py --desktop --workspace ws_f5151a33099c`, com Python 3.12.1, PID
16312. O log confirmou frontend compilado, servidor em `http://127.0.0.1:8765/`
e abertura da janela Edge. A API confirmou workspace ARGILA, banco de produção
desse workspace e watcher ativo. A janela real abriu no corte 126, 01/05/2026.

**Filtros.** No frontend servido pela aplicação real, aberto no Chrome, foi
percorrido Elenco → Comparar jogadores. Tolaj × Oseni com março/2026 + EFL League
One (827) + ST + titular + mesma divisão resultou em duas atuações/128 minutos
para Tolaj e uma atuação/69 minutos para Oseni. O resumo geral manteve duas e
quatro atuações, respectivamente, distinguindo o filtro adicional de utilização.

**Valores por 90.** Alternância Total/Por 90 conferida na interface. Uma leitura
SQLite `mode=ro`, em transação de leitura, recalculou oito valores a partir dos
JSONs originais dos exports elegíveis e confirmou igualdade com a API sem
arredondamento antecipado:

| Jogador | Métrica | Total na fonte | Minutos na mesma fonte | Por 90 |
|---|---|---:|---:|---:|
| Tolaj | Gols | 1 | 128 | 0,703125 |
| Tolaj | Finalizações | 5 | 128 | 3,515625 |
| Tolaj | Passes | 19 | 128 | 13,359375 |
| Tolaj | Passes completos | 16 | 128 | 11,25 |
| Oseni | Gols | 0 | 69 | 0 |
| Oseni | Finalizações | 0 | 69 | 0 |
| Oseni | Passes | 6 | 69 | 7,8260869565 |
| Oseni | Passes completos | 4 | 69 | 5,2173913043 |

**Navegação.** Comparação → Plymouth 3–1 Huddersfield (fixture 1713) → Voltar e
comparação → perfil de Lorent Tolaj (266886) → Voltar abriram os destinos reais.
Nos dois retornos foram preservados corte 126, jogadores, todos os filtros e
painéis abertos. O modo Por 90 foi preservado no percurso da partida; Total, no
percurso do perfil. O foco retornou ao link acionado. Com os links já visíveis
antes do clique, a rolagem foi idêntica antes/depois: 10098 px no percurso da
partida e 20 px no percurso do perfil. O console do navegador não teve erros.

**Perfil financeiro.** Após a navegação real pela ficha, os estados financeiros
ficaram disponíveis. A comparação exibiu €7,8 milhões para Tolaj e €1,6 milhão
para Oseni, identificados como estimativas `atlas-player-finance-v4`, datadas de
01/05/2026. Os salários de €2100 e €1000/semana vieram do contrato importado.
Isso complementa a ausência de estado financeiro observada na prévia anterior;
não significa que o valor estimado seja um preço observado no FC26.

Os detalhes da execução estão no artefato local
`artifacts/player-comparison-validation/live-application.json` e os logs de
inicialização em `actual-runtime.out.log`/`actual-runtime.err.log` no mesmo
diretório. A consulta de conferência não escreveu no SQLite. O Atlas real foi
mantido aberto com o watcher ativo; a aba Chrome de teste foi encerrada.

## DAD-06 — validação de 02/12/2026

Verificação local sobre `27c13e7`, antes da publicação. **315 testes Python** passaram
no Windows (11,997 s); no Linux, **309 passaram e seis tiveram skips esperados**
de proteção Windows (4,664 s). Os **30 testes frontend** passaram, incluindo
separação das fontes nas três línguas, proveniência ausente/incompatível, zero
e null. Build TypeScript, paridade do bundle e matriz do catálogo v2 aprovados.
As três regressões Python novas cobrem validação numérica, ausência de tabela
ou registro de crescimento, carreira/temporada/corte, filtros e API sem escrita.
O exemplo CAT-01 do catálogo agora protege a correção.

O Atlas deste checkout foi encerrado graciosamente e iniciado pelo lançador
existente, PID **4256**, workspace **ARGILA**, watcher ativo e 126 snapshots
cadastrados. Na API real, corte **127 de 28/06/2026**:

| Jogador | Finalização atual | Referência de crescimento | Data-base da referência |
| --- | ---: | ---: | --- |
| Owen Oseni | 67 | 62 | Não informada |
| Bim Pepple | 70 | 64 | Não informada |

O snapshot 127 e sua data identificam o registro, sem datar a base de
crescimento. Evidência local ignorada pelo Git: `artifacts/dad06/live-api.json`.
O Atlas ficou em execução com a correção.

**Limite visual daquela execução:** a ferramenta de controle de interface encerrou a automação
porque não conseguiu determinar a URL atual da janela Windows com confiança
suficiente para aplicar a política. Não foi concluída nova inspeção visual na
janela real; os testes frontend usam ambiente simulado. Esse é o delta de
homologação de DAD-06, distinto dos percursos históricos descritos acima.

### Publicação seletiva e CI — 02/12/2026

A correção foi publicada em `master` no commit
[a96447b0c97fd25b583bb8de793862c15118fc74](https://github.com/oalangomes/Project_Atlas_Tracker/commit/a96447b0c97fd25b583bb8de793862c15118fc74).
A versão publicada foi montada sobre `27c13e7` e validada isoladamente, incluindo
os trechos próprios dos arquivos compartilhados e o bundle gerado a partir
dessas fontes. As alterações paralelas de PlayStyles ficaram locais: não foram
incluídas nem revertidas. A publicação não modificou os arquivos de trabalho.

Na cópia isolada, passaram 315 testes Windows, 309 + seis skips Linux, 30 testes
frontend, instalação pelo lockfile, TypeScript, sintaxe, paridade do bundle e
matriz gerada. Os dois workflows disparados por **push do SHA acima** também
concluíram com sucesso, sem falhas nem reexecuções:

| Execução / job | Ambiente | Resultado remoto |
| --- | --- | --- |
| [Frontend #31](https://github.com/oalangomes/Project_Atlas_Tracker/actions/runs/46987002836) · [contract-ui-build](https://github.com/oalangomes/Project_Atlas_Tracker/actions/runs/46987002836/job/143843360782) | Node **22.23.5** | **30 aprovados**; TypeScript estrito, paridade do bundle, sintaxe e whitespace aprovados. |
| [Backend #35](https://github.com/oalangomes/Project_Atlas_Tracker/actions/runs/46987002869) · [Windows](https://github.com/oalangomes/Project_Atlas_Tracker/actions/runs/46987002869/job/143843359894) | Python **3.12.10** | **315 aprovados**, sem skips, em **18,948 s**; compilação e whitespace aprovados. |
| Mesma execução · [Ubuntu](https://github.com/oalangomes/Project_Atlas_Tracker/actions/runs/46987002869/job/143843360376) | Python **3.12.16** | **309 aprovados e seis skips esperados de proteção Windows**, em **4,015 s**; compilação e whitespace aprovados. |

A CI confirma a versão publicada, incluindo os testes de proveniência nas
três línguas e o catálogo v2. Naquela publicação, DAD-06 permaneceu **Homologar**
somente para a inspeção visual real, cujo bloqueio está descrito acima; CI verde
não encerrou esse gate nem publicou as alterações de outras frentes. A seção
seguinte registra a homologação visual posteriormente concluída.

A família de exibição `positionFamily` usa a mesma classificação canônica de
[Relatórios — DAD-03](monthly-reports.md#famílias-posicionais--dad-03). Cadastro e
observação permanecem separados; a família não modifica filtros ou métricas.

### Homologação visual concluída — DAD-06, 02/12/2026

O bloqueio visual registrado acima foi superado em nova execução autorizada.
O Atlas foi encerrado graciosamente e iniciado pelo lançador existente, no
mesmo workspace ARGILA (`ws_f5151a33099c`), com watcher ativo e 126 snapshots.
A API do novo processo confirmou catálogo v4 (483 definições, 14 consumidores),
corte 127 de 28/06/2026 e as origens distintas de atributos atuais e crescimento.

Na aba local Chrome `http://127.0.0.1:8765/`, pelo percurso Elenco → Comparar
jogadores, foram selecionados Owen Oseni e Bim Pepple. Em Perfil no corte →
Atributos registrados no corte, a tabela de finalização exibiu **67 / 70**,
com aviso de que atributos ausentes ou inválidos ficam sem registro. Ao abrir
Referência de crescimento, a tabela separada exibiu **62 / 64** e o aviso:
“Referência importada separada dos valores atuais. Não é usada para calcular
evolução ou preencher atributos ausentes.” Para ambos, a interface informou
data-base não informada e registro no corte de 28/06/2026. Valores, rótulos e
avisos foram observados na árvore de acessibilidade e nas capturas da janela.
Isso encerra o gate visual de DAD-06 no recorte indicado; não amplia o aceite
geral de idiomas, teclado e responsividade de UX-01/02.

A conferência integrada atual passou **365 testes Windows**, **359 Linux e seis
skips esperados**, **37 testes frontend**, TypeScript estrito, paridade do bundle
e matriz gerada do catálogo. Na API reiniciada, a evolução de Issa Mane e Alisson
Bueno ficou em **+2 GER** para cada um, limitada à identidade atual (DAD-04), com
uma e 12 atuações, respectivamente. A conferência cruzada de DAD-05 manteve
69 fixtures, 63 completas, uma parcial e cinco ausentes, sem diferenças entre
amostras comparáveis. As leituras de conferência não escreveram no SQLite.
Artefatos locais: `artifacts/dad-final/runtime-validation.json` e
`runtime-attribute-provenance.json`. Esta rodada teve commits locais, sem push
ou nova CI remota; as execuções publicadas acima correspondem aos seus SHAs.
