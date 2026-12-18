# Comissão Técnica e inteligência de partidas no Atlas

A Comissão Técnica é uma camada do Project Atlas Tracker existente. Ela usa a carreira e o snapshot selecionados, preserva os cálculos estatísticos canônicos e não escreve no save EA FC. MatchStats, histórico, posição cadastrada e posição observada mantêm a proveniência própria.

## Análise automática de partidas

A geração automática abrange a análise coletiva de novas partidas com placar confirmado no snapshot ou com recibo validado do Hub e MatchStats completo da mesma captura. O primeiro snapshot de cada carreira estabelece a linha de base. A ativação registra um limite persistente por workspace, e importações antigas e repetidas ficam fora do agendamento. Os relatórios individuais continuam sob demanda.

A importação registra a pendência no SQLite junto com o snapshot ou o vínculo do Hub. Uma única thread da Comissão processa a fila e reutiliza o cache. O MatchStats completo libera a análise de imediato. Após um minuto, a via de snapshot pode começar com os dados disponíveis. Quando o detalhe chega após uma leitura limitada, o Atlas atualiza o relatório uma vez e mantém a leitura anterior enquanto aguarda. Um relatório completo produzido pelo Hub permanece disponível após a promoção do vínculo.

A ficha acompanha a fila sem montar o contexto do relatório. Um pedido manual para o mesmo corte acompanha o trabalho automático em andamento. O Atlas retoma trabalhos interrompidos ao reiniciar. A indisponibilidade do provedor recebe até quatro retentativas, com intervalos de 15, 60, 120 e 300 segundos. Timeout de inferência, resposta inválida e demais falhas recuperáveis mantêm os intervalos de 15 e 60 segundos. Modelo ausente, configuração recusada pelo provedor e evidência indisponível encerram a tentativa para o corte atual. Uma promoção que muda o corte libera a análise da revisão nova.

A fila com Ollama local envia placar, contexto pré-jogo, totais e comparações coletivas. A validação e a ficha continuam usando o catálogo completo. A resposta deve conter as seções de análise e pelo menos uma afirmação do modelo aprovada. Afirmações rejeitadas ficam fora da ficha. Quando há conteúdo aprovado junto com rejeições, o relatório conserva o indicador de revisão.

O log de inicialização `atlas_start_*.log` registra job, carreira, fixture, corte, captura, tentativa, duração, motivo e a próxima espera. A publicação inclui revisão, provedor e modelo efetivo. O reenfileiramento de um job falho registra o contador anterior antes do novo processamento. Consulte o [incidente do Ciclo 7](atlas-cycle7-postmatch.md) para a recuperação seletiva e sua evidência.

A configuração vem desativada por padrão até a homologação em uma partida real. Para testar no Windows, inicie o Atlas com a variável de ambiente no mesmo terminal:

```powershell
$env:ATLAS_AUTO_MATCH_ANALYSIS = '1'
.\launch_windows.ps1 -Mode start
```

Para habilitar a fila de forma persistente em um workspace com um modelo instalado no Ollama local, inicie com `--enable-auto-match-analysis qwen3.5:9b`. A opção `--enqueue-auto-match ID` inclui uma partida já vinculada e exige a opção de ativação. Essa configuração se aplica à fila automática e usa o Ollama em `127.0.0.1:11434`. Os pedidos manuais continuam usando o provedor de Configurações.

Para pausar a fila, reinicie com `ATLAS_AUTO_MATCH_ANALYSIS=0`. Sem a configuração persistente, remover a variável também pausa a fila. As pendências ficam no workspace e voltam a ser processadas na próxima inicialização habilitada.

Os testes de integração usam pacotes sintéticos e provedor controlado. Eles cobrem importação, vínculo tardio, promoção do Hub, retomada, falha e geração concorrente com a importação. [Medições do caminho de leitura](atlas-read-performance.md#fila-de-análise-coletiva-de-partidas)

Em 08/12/2026, a fila local foi habilitada no ARGILA com `qwen3.5:9b`. A
análise de Plymouth 3–0 Stoke City foi publicada no snapshot 137, que já
continha a confirmação do placar. A saída ficou com revisão pendente porque
o modelo forneceu referências inválidas. O Atlas exibiu os fatos validados.
A geração antes de um novo snapshot foi verificada com recibo e MatchStats
em banco descartável.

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

Em **Preparar o XI**, o Atlas calcula a sugestão mesmo com a IA desligada. A escalação gravada pode ser expandida abaixo para comparação. A orientação combina o GER médio dos elencos, a forma dos dois clubes, o confronto entre equipes do G6 da mesma liga, a fase e o calendário. Diferenças de GER de até dois pontos permitem que a sequência desempate a orientação. Fora dessa faixa, a forma pode moderar a recomendação com calendário apertado. A amostra usa a mesma quantidade de resultados válidos de cada lado, de três a cinco. Cada vitória vale três pontos de forma, empate vale um e derrota vale zero, com o mesmo desempate por pênaltis usado no histórico exibido. O contexto mostra os sinais disponíveis mesmo quando o elenco não permite montar um XI completo.

Uma final confirmada no calendário do mesmo corte, a até três dias antes ou depois de um jogo de liga, ativa a rotação seletiva na liga. O cálculo preserva a formação de referência e faz até três trocas na mesma vaga, cada uma com minutagem registrada menor para quem entra e perda de GER individual de até dois pontos. Quando os dois atletas têm minutagem da final concluída, ela tem prioridade. O Atlas usa MatchStats vinculado à final ou a minutagem do histórico da própria partida, e pode recorrer à carga recente quando a da final é incompleta. A tela mostra quem sai, quem entra e os minutos registrados. Sem uma troca sustentada pelos dados, mantém o XI de referência.

A fase vem de `round_name`, `stage_name` ou `phase_name` da observação da própria partida. O importador preserva essas colunas quando recebidas. Os exportadores versionados de `fixtures.csv` ainda não trazem esses rótulos. Quando a fase está ausente, o calendário continua contribuindo pelo intervalo disponível. O nome da copa e códigos de agrupamento não confirmam uma final. [Cálculo e calendário](../atlas/pre_match_selection.py) · [Regressões da orientação](../tests/test_pre_match_evidence.py)

No corte 179 (17/12/2026), o cálculo de Burnley × Plymouth Argyle encontrou GER de 73,1 × 68,6 e forma de 10 × 15 pontos em cinco partidas por clube. O Burnley é segundo e o Plymouth é líder. A orientação sugeriu continuidade e retornou 11 jogadores. O calendário desse corte tem 55 partidas do clube, sem fase explícita. Os casos com final confirmada foram exercitados com dados de teste.

O cálculo individual combina encaixe de posição, GER, nota média ponderada por minutos e XI gravado. A forma do jogador pesa a partir de três atuações somando pelo menos 180 minutos com nota, nas últimas cinco atuações registradas do atleta. A carga recente usa a minutagem registrada nos últimos cinco jogos do clube. A falta de minutos registrados não dá vantagem de rotação. As indicações de banco ou reserva no XI sugerido incluem a evidência individual. Quando a justificativa é carga ou forma comparável, a ficha aponta o titular de referência da posição.

O calendário anterior ao jogo escolhido inclui compromissos ainda agendados
conhecidos naquele corte. Assim, abrir um jogo mais distante não ignora as
partidas previstas entre o corte e esse jogo. Os compromissos mostram Agendado,
Concluído ou resultado indisponível no corte, em PT/EN/ES. Esse calendário não
projeta atuações: forma, notas e minutos continuam restritos aos jogos concluídos
observados até a data da carreira. Um registro inconsistente de conclusão com
data posterior ao corte não fornece minutos nem jogo anterior concluído.

#### Aceite de FUT-01 · 03/12/2026

Na cópia isolada ARGILA, carreira 1, corte 120 (29/03/2026, opção `#2`),
foi reproduzido um erro ao abrir Plymouth–Exeter de 21/04: o jogo anterior era
Bradford de 28/03, com intervalo de 24 dias, apesar de Wimbledon em 18/04 já
constar como agendado. O cálculo agora usa esse compromisso de 18/04, com três
dias de intervalo. A correção afeta a orientação de rotação; não cria partidas
disputadas, forma ou carga futura.

| Pré-jogo no corte 120 | Anterior / seguinte conhecidos | Critério conferido |
| --- | --- | --- |
| Bolton, 01/04, liga | Bradford concluído em 28/03 (4 dias) / Sunderland agendado em 05/04 (4 dias) | G6: posições verificáveis 1 e 6; continuidade |
| Sunderland, 05/04, FA Cup | Bolton agendado em 01/04 (4 dias) / Luton agendado em 12/04 (7 dias) | Copa eliminatória; continuidade |
| Exeter, 21/04, liga | Wimbledon agendado em 18/04 (3 dias) / Port Vale agendado em 25/04 (4 dias) | Intervalo curto; rotação, antes `standard` |

Para cada um dos três jogos, uma reconstrução independente desde o calendário
e `player_match_performances` conferiu os **32 atletas**: minutos nos cinco jogos
do clube, atuações com minutos, cinco atuações individuais mais recentes, notas
e minutos elegíveis para a média ponderada. As evidências do elenco permaneceram
iguais antes/depois; os XIs de Bolton e Sunderland também. As três sugestões
têm 11 IDs únicos, nas vagas e posições permitidas. Não houve contradições
explícitas de identidade nas linhas consultadas contra os atletas desse corte;
isso não prova identidade universal de IDs EA reciclados.

As três respostas HTTP coincidiram com a validação direta das fontes e o mesmo
corte. No navegador real, os jogos, intervalos, estados e critérios acima foram
conferidos; a tabela do XI de Bolton e Exeter teve 12 linhas DOM incluindo o
cabeçalho. O botão Revisar escalação com IA permaneceu separado e não foi
acionado. Voltar conservou o corte e a agenda; console sem erros. Não foi
executada nova revisão por modelo ou alterada configuração de produção.

Seis regressões Python novas cobrem fonte legada/view de resultado, corte e
carreira, jogos não realizados, time diferente, nota ausente/inválida,
posição sem proveniência, limiar de três atuações/180 minutos, G6, elenco
insuficiente/incompatível e ausência de vantagem por minutagem desconhecida.
A revisão por IA com IDs válidos/inválidos e cache continua coberta pelo teste
existente com provedor simulado; não representa rodada real. Uma regressão de
renderização verifica os estados e a explicação de ausência de projeção em
PT/EN/ES. Passaram 406 testes Windows, 400 Linux com seis skips esperados,
53 frontend e build TypeScript estrito/paridade do bundle.

As evidências privadas ficam em
`artifacts/fut01-2026-12-03/{before,after,api-validation}.json` e
`frontend-tests.txt`. FUT-01 sai da fila neste recorte. Disponibilidade física,
minutos futuros e resultado esportivo do XI continuam sem previsão; UX-01/02
e SEG-02 mantêm seus próprios gates de interface e provedor.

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

### Elegibilidade e legado — IA-01 · 03/12/2026

A leitura exige modo conhecido e coerente com a linha buscada, catálogo de fatos
com IDs únicos e valores declarados, resumo com texto e seções em listas de
afirmações. Resumo determinístico continua dispensado de referências de modelo,
mas sua estrutura precisa ser válida. Entrada sem relatório, seção escalar ou
fato legado incompatível fica inelegível. A busca continua pelas entradas
anteriores elegíveis do mesmo escopo, carreira, temporada e corte; uma entrada
ruim não deve interromper a consulta. Se nenhuma servir, retorna `missing`, sem
resultado, exclusão ou geração automática. Cache com fatos diferentes conserva
o estado `stale`; a correção não promete que esse texto represente o corte atual.

Foram reproduzidos em fixtures dois defeitos da leitura anterior: relatório
ausente era aceito e seção numérica causava `TypeError`. Não foram encontrados
esses formatos nos 192 relatórios reais v37 examinados. As novas regressões
incluem oito modos × três idiomas × afirmação numérica válida/conflitante,
conflito de equipe e atleta, fatos incompletos, modo divergente e busca em SQLite
com somente leitura. Esta última cobre retorno `ready`, `stale` e `missing`,
entrada inválida mais recente e isolamento de outro corte/carreira/temporada.

O inventário existente ganhou a opção independente `--cache-eligibility`:

```powershell
python -m scripts.audit_commission_reports --db CAMINHO_DO_BANCO --career-id 1 --cache-eligibility
```

Abre com `mode=ro` e `query_only`, sem chamar provedor ou gerar relatório. Informa
linhas examinadas, total encontrado, truncamento por `--limit` (padrão 5.000),
contagens por modo e versão atual e SHA-256 das linhas examinadas. O hash inclui
metadados e payload original; não é checksum do banco inteiro. Não publica textos
nem catálogos no resultado. `--immutable` continua restrito a banco checkpointado
sem WAL pendente; não deve ser usado para ocultar escrita concorrente.

Na cópia real ARGILA, carreira 1, foram examinadas todas as **1.695 linhas**, em
oito modos: **192 v37**, sendo **189 elegíveis e três incompatíveis**, iguais à
linha de base anterior à mudança. Os v37 reais abrangem cinco modos; os outros
três modos e EN/ES foram exercitados em fixtures, sem alegar novos relatórios
reais nesses idiomas. Leitura real dos três casos históricos rejeitados
(77/1506/199960, 113/1313/75330 e 113/1653/264311) retornou `missing`; o controle
119/1723/242289 permaneceu `stale`, com cache. Zero chamadas de provedor, novos
jobs ou alterações de cache; SHA das linhas antes/depois
`dd03aedecfa2c2707ddf33a10592e7dffdd91be9188c07776554535e4ac3b901`.

Passaram 400 testes Windows e 400 descobertos no Linux (394 aprovados e seis
skips esperados). As evidências privadas ficam em
`artifacts/ia01-2026-12-03/{cache-before,cache-after,real-cache-reads}.json`.
IA-01 sai da fila neste recorte de elegibilidade. A qualidade esportiva do texto
e a liberação do replay completo continuam em IA-02/03; não houve rodada externa
nem autorização de geração em lote.

O Ollama é opcional. Sem serviço local, as estatísticas, gráficos e comparações do Atlas continuam disponíveis. Relatórios existentes podem ser lidos do cache; uma chamada falha não grava uma análise nova. O piloto Windows com `qwen3.5:9b` foi executado em uma cópia do workspace Plymouth, nos checkpoints inicial (22/07/2025), intermediário (20/09/2025) e recente (25/10/2025): 12 chamadas reais v30 e três revalidações individuais v31 responderam sem cache e sem falha de conexão. O piloto encontrou uma falha de proveniência no modo individual (o modelo citava `matchstats`, mas os valores pertenciam à linha do jogador), corrigida no v31. Mesmo após a correção, as três revalidações individuais mantiveram `review_required` e rejeitaram de quatro a sete afirmações por relatório. Algumas recomendações continuaram genéricas ou não suficientemente ligadas a uma comparação histórica. Portanto, o piloto confirma conectividade, persistência na cópia e a correção da referência individual; **não demonstra qualidade esportiva suficiente para liberar o replay cronológico completo**. O replay completo permanece pendente até nova avaliação aprovar os relatórios coletivos e individuais sem falsos positivos relevantes.

## IA-02 — Amostra fixa e revisão independente · 03/12/2026

A auditoria aceita uma amostra explícita. O manifesto histórico
`commission-quality-sample.json` fica no acervo privado de evidências. Os cinco
relatórios fixados na Entrega 5 foram reaproveitados, com mais um perfil de
jogador e uma identidade coletiva: sete relatórios v37, em cinco modos, e 20
frases do modelo. Resumos e observações marcados `model_generated: false` ficam
fora da contagem de frases de IA.

Para uma nova amostra, crie um JSON local com `version: 1` e uma lista
`cases`. Em cada caso informe `case_id` único, `career_id`, `snapshot_id`,
`mode`, `scope_key`, `model`, `source_hash` e `payload_sha256`. Copie a
identidade da linha salva em `technical_commission_report_cache` e calcule o
SHA-256 do texto original de `payload_json` codificado em UTF-8. As anotações
opcionais ficam em `reviews`, indexadas pelo hash da afirmação, com `verdict`
e `rationale`. Passe o caminho do novo JSON em `$AtlasSampleManifest`.

```powershell
python -m scripts.audit_commission_reports --db "$AtlasDatabase" --career-id $AtlasCareer --quality-sample "$AtlasSampleManifest"
```

O comando abre SQLite com `mode=ro`, `query_only` e uma transação de leitura. Não
carrega provedor, solicita geração, regrava cache ou seleciona substitutos para
casos ausentes. Cada caso fixa carreira, snapshot, modo, escopo, modelo, hash de
fontes e SHA-256 dos bytes UTF-8 do payload salvo. Se o cache foi substituído,
retorna `pinned_report_missing` ou `payload_changed`; duplicidade retorna
`ambiguous_pinned_report`. A amostra não vira automaticamente o relatório mais
recente. O inventário abrange todas as linhas da carreira, sem aplicar `--limit`
ao recorte fixo. A saída JSON do CLI é UTF-8 também no Windows.

Cada frase tem hash de seção, índice e conteúdo completo, incluindo tipo,
referências e limitações. As referências preservam o ID original e o hash do
valor citado. A saída mantém três avaliações separadas:

- `rule_validation`: reaplicação das regras atuais contra os fatos **armazenados
  na geração**, com motivos de rejeição. Não é reconciliação com fontes novas.
- `specificity`: sinais lexicais de frase genérica e repetição textual. Não
  detectam toda repetição semântica ou recomendação pouco útil.
- `qualitative_review`: julgamento registrado em `adds_context`, `repeats_data`,
  `generic`, `unsupported` ou `requires_review`, com justificativa. Esses valores
  não são notas calculadas. A revisão de 03/12 foi feita pelo Codex contra o
  catálogo salvo, independentemente do gerador; **não é aprovação humana**.

`status: reviewed` significa que as frases têm anotações correspondentes aos
hashes; não significa aceitação esportiva. Uma revisão positiva não suprime
rejeições objetivas, e uma anotação órfã produz `unmatched_review_hashes`.

### Resultado da amostra real

| Caso fixo | Corte / escopo | Leitura contra os fatos e valor adicional |
| --- | --- | --- |
| Mando fora | 119 / `fixture:1723` | Quatro frases passam pelas regras. Duas destacam comparações já calculadas; “significativa” e a postura defensiva inferida de 41 × 3 desarmes pedem revisão. Contagens não comprovam localização ou significância estatística. |
| Mando casa | 113 / `fixture:1707` | Duas passam. A queda de xG de 4,537 para 0,932 é uma chamada descritiva útil; posição e média do elenco repetem contexto disponível, sem descrever a atuação. |
| Goleiro | 119 / `fixture:1723:player:242289` | Três passam. A síntese de xG convencional adversário, defesa e placar é útil; a repetição de 4/4 passes não acrescenta informação. A interpretação de construção curta não tem fonte para distância dos passes e pede revisão. |
| Poucos minutos | 77 / `fixture:1506:player:199960` | Duas de três passam; a frase sobre terço final é rejeitada por `unsupported_pitch_zone`. As comparações de passes sob pressão e dribles são descritivas, com dois e cinco eventos. O relatório inteiro é inelegível para reutilização. |
| Base | 121 / `youth_development:460025` | Duas passam. Repetição da ausência de evidência profissional e sugestão genérica de treino; sem nova evidência de desempenho da academia. |
| Perfil do jogador | 118 / `player:199960` | Três passam. Atributos repetem a ficha; manutenção da função exige critério mais explícito e orientação de espaços defensivos é genérica. |
| Identidade coletiva | 121 / `team_identity:season:1` | Três passam. Perfis de adversário com 18 jogos por grupo ajudam a descrever pontos por partida; médias agregadas não comprovam constância temporal nem instrução tática. |

Das **20 frases**, **19 passam pelas regras** e uma é rejeitada. Os sete
relatórios incluem seis elegíveis para cache e um inelegível; frases válidas
dentro do relatório inelegível não o tornam exibível. A revisão qualitativa
classificou **sete como contexto descritivo adicional, cinco como repetição,
duas como genéricas, uma como não sustentada e cinco para revisão**. Os sinais
lexicais não marcaram generalidade ou duplicidade nessa amostra; a leitura
qualitativa identificou os problemas acima. Não são taxas de qualidade do
acervo inteiro nem autorização para replay.

O jogo básico 119/305786 foi reconsultado pelo produtor existente de fatos e
resumo determinístico: Plymouth 4–0 Huddersfield, sem `matchstats` no catálogo.
Isso confirma a leitura pelo placar; não conta como interpretação assistida.
Os 24 minutos de Paterson não comprovam entrada como reserva. Não há
participação persistida elegível desse fixture nesse corte; esse caso permanece
como pouca minutagem, sem inventar titularidade.

### Cobertura por modo e lacunas

| Modo | Linhas salvas | v37 | Casos fixos v37 |
| --- | ---: | ---: | ---: |
| `match` | 89 | 12 | 2 |
| `match_player` | 1.332 | 171 | 2 |
| `next_match` | 1 | 0 | 0 |
| `player` | 230 | 2 | 1 |
| `player_form` | 1 | 0 | 0 |
| `player_season` | 1 | 0 | 0 |
| `team_identity` | 40 | 6 | 1 |
| `youth_development` | 1 | 1 | 1 |

O único `next_match` é legado sem versão; `player_form` e `player_season` são
v34. IA-02 passa a homologação: faltam amostras reais atuais desses três modos,
caso de reserva com participação comprovada, revisão esportiva humana e
conferência das referências na interface para os novos escopos. Aberturas de
referências dos casos antigos permanecem evidência da Entrega 5; não houve nova
validação visual nesta etapa. IA-03 e SEG-02 conservam os gates de replay e
provedor; a revisão não acionou chamadas externas nem corrigiu textos no cache.

## IA-02 — reconferência do acervo ativo · 04/12/2026

Foi executado novamente o auditor existente com a **mesma amostra fixa**, agora
diretamente no banco ARGILA identificado por `/api/status`: carreira 1 e 127
snapshots no momento da consulta. O acesso SQLite usou URI `mode=ro`,
`query_only=ON` e transação consistente. Não houve inicialização de schema,
chamada a provedor, geração ou alteração de relatório. A aplicação existente
continuou em execução; nenhuma janela foi operada.

O resultado JSON completo coincidiu com os dois artefatos da revisão de 03/12
(`quality-cli.json` e `quality-reviewed.json`), incluindo inventário, hashes,
regras e veredictos registrados. Foram conferidas as **1.695 linhas**, com
`scanned_rows_sha256`:
`dd03aedecfa2c2707ddf33a10592e7dffdd91be9188c07776554535e4ac3b901`.
Esse digest é o do algoritmo do auditor sobre os oito campos ordenados; não
deve ser comparado a um hash do arquivo SQLite ou a outra serialização do cache.

Continuam **sete casos fixos v37 em cinco modos**, 19 itens que passam pelo
validador e um rejeitado. Seis casos têm cache elegível; o caso de poucos minutos
mantém a rejeição já registrada. Isso não constitui nova revisão qualitativa,
aprovação humana ou prova de qualidade esportiva: os veredictos da amostra
anterior foram apenas reconferidos contra os mesmos payloads.

Os modos `next_match`, `player_form` e `player_season` continuam sem caso atual:
há somente o `next_match` legado sem versão e os dois relatórios v34. Os 171
`match_player` v37 não substituem esses modos. `human_approved` permanece
`false`. As lacunas de participação como reserva, amostras atuais, revisão
humana e referências na interface permanecem em IA-02; IA-03/SEG-02 conservam
seus gates próprios. Não promover um relatório legado a atual por nome do modo
ou apenas porque seu payload ainda pode ser lido.

Artefato privado da execução atual:
`artifacts/ia02-refresh-2026-12-04/quality-refresh.json`. A comparação integral
com os resultados anteriores confirmou que o inventário da cópia continua
representando este cache, apesar da diferença na contagem de snapshots. Não
há motivo para refazer a amostra existente ou gerar novo clone completo para
essas conferências. O restante depende das evidências explicitadas acima.

Foram reexaminadas **1.695 linhas** da cópia real existente, com o mesmo hash
antes/depois e no inventário da amostra:
`dd03aedecfa2c2707ddf33a10592e7dffdd91be9188c07776554535e4ac3b901`.
O hash inclui as linhas do cache, não o banco inteiro. O manifesto tem SHA
`92a535fc9f79f323434e615e9cb8f12a28fcaf760395551e2f19ee4d639e8eb6`.
O CLI real produziu JSON idêntico ao resultado da função; a rodada também foi
executada com chamadas HTTP via `urllib` bloqueadas por mock. Não houve criação de jobs ou
relatórios. O banco de produção não foi alterado.

Onze regressões novas protegem seleção exata, carreira/corte/modo/modelo, hashes,
legado, estrutura inválida, tabela ausente, anotações órfãs, separação das
avaliações, leitura sem rede/escrita, exclusividade do CLI e UTF-8 com terminal
cp1252. Validação final: **440 testes Windows aprovados; 434 Linux aprovados e seis skips
esperados**. O frontend não mudou nesta etapa.
Artefatos privados: `artifacts/ia02-2026-12-03/{cache-before,cache-after,quality-reviewed,quality-cli,basic-match}.json`
e payloads originais dos casos. O manifesto mantido contém hashes e pareceres,
sem copiar os catálogos completos para o repositório.

## Avaliação reproduzível e alcance da evidência

Nos relatórios de partida e de atuação, **Estatísticas individuais** mostra as
métricas do participante diretamente das fontes do Atlas. No relatório coletivo
é possível selecionar um participante do export vinculado. A tabela também está
disponível em resumos automáticos e no cache compatível. O texto da Comissão usa
seu próprio catálogo de fatos, com o mesmo recorte da partida. [Relatórios por período](monthly-reports.md)

`tests/fixtures/commission_intelligence_cases.json` contém doze casos sintéticos de contrato, incluindo contradição entre placar e desempenho, conversão, defesa, comparação individual, posições, amostra pequena, divergência de fonte e hipótese não comprovada. Os testes adicionais validam o pacote de comparações, pedido de contexto, sanitização e reenvio das respostas e cache separado. A amostra da carreira do Plymouth na Entrega 5 usa os relatórios salvos para medir a validação das fontes e discutir a utilidade do texto em cada caso. [Resultado da Entrega 5](auditoria-ux-funcional-2026-11-27.md#entrega-5--medir-a-utilidade-da-leitura-assistida--30112026)

## UX-02 — Provedor configurado e origem do relatório · 03/12/2026

O painel sob demanda mostrava `Local Ollama` em verde para qualquer seleção de
provedor. Agora identifica o **provedor configurado**, reutilizando a configuração
carregada no bootstrap, sem afirmar disponibilidade ou autoria dos relatórios
salvos. A mensagem de pausa histórica passa a dizer provedor indisponível em
PT/EN/ES; o erro específico existente continua ao lado. A descrição de relatório
salvo não o chama de local, pois armazenamento local não comprova geração local.

Três regressões renderizam o painel real em PT/EN/ES, cada uma com Ollama,
Gemini e Groq configurados. Passaram **63 testes frontend**, build TypeScript
estrito, paridade do bundle e sintaxe JavaScript. São verificações com fixtures,
sem chamadas de geração ou alteração de credenciais/configuração.

A inspeção somente leitura da cópia real encontrou **1.695 relatórios sem campo
de provedor registrado**. O nome do modelo e a configuração atual não comprovam
por qual serviço cada relatório foi gerado. O contrato abaixo passa a registrar
o provedor efetivo de novas gerações e apresentar a ausência no legado,
preservando os textos e a elegibilidade existentes. Não se regrava o acervo
nem se infere o provedor pelo nome do modelo para completar esse metadado.

### Provedor registrado no resultado

Novos resultados da Comissão incluem `provider`: `ollama`, `gemini` ou `groq`,
com o serviço que efetivamente respondeu **depois** da alternância autorizada.
O campo é persistido no JSON do cache, junto do modelo efetivo já existente.
Resultados calculados pelo Atlas, inclusive o resumo factual quando o serviço
falha, identificam `atlas`. A disponibilidade da geração e a origem do texto
são informações separadas; o resumo calculado pelos dados continua rotulado
como tal quando as demais seções vêm de um modelo.

`provider` é metadado opcional: não muda o hash das fontes, a versão do
relatório, os critérios de elegibilidade nem as chaves do cache. Um relatório
legado sem esse campo continua elegível quando seus fatos são compatíveis,
mas exibe `Provedor do relatório: Não registrado`, junto do modelo gravado.
O contrato de validação de uma leitura inteiramente determinística também
permite identificar Atlas, sem deduzir provedor de nomes de modelos. Alterar
a configuração para a próxima geração não reatribui o cache existente.

A apresentação é compartilhada entre cartão normal e sugestão de escalação
de pré-jogo, em PT/EN/ES. Ambos distinguem relatório salvo de gerado agora,
preservam as referências e escapam o texto do modelo. O rótulo de configuração
no painel sob demanda permanece neutro e independente dessa origem.

Quatro regressões Python verificam geração primária, alternância real do
orquestrador com transporte simulado, provedor/modelo retornados e persistidos,
troca posterior de configuração, leitura `query_only`, cache legado sem campo,
Ollama e resumo determinístico após falha. Três regressões frontend adicionais
exercitam cartões salvos/novos, pré-jogo, legado, origem determinística e modelo
escapado em cada idioma. Passaram **461 testes Windows**, **455 Linux com seis
skips esperados**, **66 frontend**, compilação Python, build TypeScript estrito,
paridade do bundle e sintaxe JavaScript. Chamadas de geração nesses testes usam
transporte simulado; não representam operação de um provedor externo.

Na cópia real da carreira 1, duas consultas de cache de partidas conservaram
`stale`. O relatório `team_identity` do **corte 121, 05/04/2026**, permaneceu
`ready`, v37 e com modelo `gemini-flash-lite-latest`, sem provedor registrado.
O navegador mostrou o cartão como **relatório salvo**, origem **Não registrado**,
enquanto o painel avançado mostrou **Provedor configurado: Ollama (local)**.
Nenhuma análise foi solicitada; console sem erros. Aba temporária e servidor
isolado foram encerrados ao final.

As **1.695 linhas do cache** permaneceram idênticas, incluindo JSON bruto,
modelo, hash de fontes e data de geração. SHA-256 antes/depois, calculado sobre
os oito campos declarados ordenados pela chave:
`868a1761b8cc38c03c040b0746c0bf29b4caeb9ef348f8e8a97b4885d3197297`.
Artefatos privados: `artifacts/ux02-provider-2026-12-03/cache-{before,after}.json`,
`cache-response-*.json`, `cache-team-identity.json` e logs de testes. Produção e
configuração preservadas. UX-02 mantém as demais superfícies/datas; SEG-02
mantém a operação real de provedores e seus consentimentos, custos e limites.

## Publicação coordenada com reset — OPS-02 · 07/12/2026

Os pedidos v37 da aplicação agora preparam os fatos sob guarda de escrita,
geram/validam em conexão somente leitura sem essa guarda e reconferem carreira,
identidade do snapshot, escopo e assinatura de fonte antes de publicar. Reuso
mantém modelo/provedor efetivos e data de geração; não relabela um relatório
antigo pela configuração atual. O job assíncrono permanece no banco do pedido.

Se os dados mudarem, a resposta tem `available=false`, `state=stale` e
`reason=source_changed`, com mensagem em PT/EN/ES e sem relatório obsoleto.
No replay, a tarefa volta a pendente e o job pausa sem nova chamada automática
ou contagem de conclusão. Job removido pelo reset não publica nem quando sua
fonte histórica é retida. Casos aprovados usam gerador controlado; não são
liberação de replay real ou aceite esportivo de IA-02.
[Contrato, testes e limites operacionais](plano-evolucao-2026-11-10/governanca-e-validacao.md#ops-02--publicação-e-progresso-fora-da-geração--07122026).

A reconferência somente leitura dos sete recortes históricos de IA-02 encontrou
contextos/escopos/hashes iguais entre os percursos anterior e novo na versão
atual. O leitor salvo classificou cinco cartões como `stale`, um como `missing`
(nenhum resultado elegível) e um como `ready`; seis hashes diferem do manifesto
histórico. O leitor e a assinatura não mudaram nesta entrega. As 1.695 linhas e
a configuração ficaram intactas; sem credenciais, provedor ou geração. A revisão
da amostra/fonte atual e a aprovação humana continuam pendentes, sem renovação
automática dos relatórios antigos.

## Cartão salvo e atualização — UX-02 · 07/12/2026

O cartão coletivo distingue o estado confirmado pelo leitor de uma falha de
consulta. Os textos e as ações estão disponíveis em PT/EN/ES:

| Estado confirmado | Apresentação e ação |
| --- | --- |
| `ready`, com resultado utilizável | Atualizado; exibe relatório salvo, origem efetiva, referências e aviso de revisão quando aplicável. A próxima ação é atualizar explicitamente. |
| `stale` | Desatualizado; oculta a narrativa antiga e oferece atualização sob demanda. |
| `missing` | Sem relatório elegível neste corte; oferece geração sob demanda. Isso não afirma inexistência de linhas persistidas. |
| `queued` / `running`, com identificador de job | Na fila / Em análise; oferece acompanhar o job existente, sem novo POST. |
| Falha de consulta, estado desconhecido ou resposta incompleta | Não foi possível conferir; oferece consultar o relatório salvo, somente por GET, antes de solicitar geração. As estatísticas continuam disponíveis. |

Abrir a Comissão ou consultar novamente não gera relatórios. Uma ação explícita
de geração para `missing`/`stale` confere antes o cache e pode reutilizar um
resultado que tenha ficado pronto. Atualizar um resultado já confirmado usa
`force_refresh`; sucesso reconcilia badge, narrativa, origem salva/gerada,
aviso de revisão e próxima ação. `source_changed` volta a desatualizado, sem
narrativa antiga. Falha passa a não conferido; um resumo determinístico devolvido
pelo backend conserva sua identificação, sem promover o cartão a atualizado.

Os bindings compartilhados ignoram sucesso e erro tardios depois de mudança de
carreira, corte ou versão da tela, mesmo que o DOM antigo ainda esteja conectado.
Uma atuação histórica pode usar snapshot de fonte anterior ao corte global;
essa diferença legítima não invalida o pedido. A consulta de recuperação atualiza
apenas o cartão, preservando filtros, estatísticas e rolagem.

Validação: **166 testes frontend**, incluindo 19 regressões novas, **41 testes
Python focados da Comissão**, TypeScript estrito, paridade do bundle e sintaxe
JavaScript aprovados na candidata isolada. Não houve alteração backend nem nova
execução da suíte backend completa neste incremento. Os sete recortes reais já
conhecidos foram lidos em `query_only`: cinco `stale`, um `missing`, um `ready`;
**21 apresentações em VM** e três templates coletivos nos três idiomas mantiveram
estado e origem sem exibir narrativa obsoleta. Apenas o caso coletivo foi usado
como relatório coletivo; os demais exercitaram o apresentador compartilhado.

Banco de 22.270.554.112 B, tamanho/mtime, configuração e hash das **1.695** entradas
preservados. Sem DDL, credenciais, provedor ou geração. Evidência privada em
`artifacts/ux02-saved-cards-2026-12-07/`, com reprodução anterior, candidata,
testes e resultados somente leitura. VM não homologa layout, foco, teclado ou
navegação nativos após o Esc. IA-02/03 e SEG-02 conservam seus gates reais.

## Cache estatístico e consulta sem escrita — OPS-02 · 07/12/2026

O GET estatístico da Comissão usa leitura/cálculo em transação somente leitura
e publicação do cache de métricas após reconferir carreira, identidade do corte
e assinatura das fontes sob a guarda de reset. O cache continua reutilizável e
idempotente; mesma fonte conserva data de geração. Fonte alterada ou corte
removido durante a operação exige atualizar a seleção, sem publicar métricas
antigas como atuais.

Consultar relatório salvo ou preparar fatos de jogador, forma e temporada não
preenche esse cache indiretamente, mesmo quando ele está frio ou não existe.
A rota legada `commission/ollama` permanece determinística, agora `query_only`
e com conexão fechada antes do envio da resposta; essa rota não ativa o helper
de geração local. Nenhum modelo, contrato de fatos ou acervo foi renovado.

[Reprodução, fases, testes, custo e limites operacionais](plano-evolucao-2026-11-10/governanca-e-validacao.md#ops-02--publicação-do-cache-de-métricas-da-comissão--07122026).

## Taxas individuais com componentes incompletos — UX-02/DAD-05 · 07/12/2026

A revisão de ausência/zero encontrou um defeito no acumulador profissional:
`passes` sem `passes_completed` ou `shots` sem `shots_on_target` podia gerar
`KeyError` e interromper a Comissão. Quando existiam somas marginais, a taxa
também podia parecer completa: uma partida com 8/10 passes e outra com 20
tentativas sem quantidade completa produziam 26,7% sobre componentes desiguais.
Essas reproduções usam campos omitidos de forma controlada; não demonstram
perda ou falha já ocorrida nos recortes reais examinados.

`_sum_stats` reutiliza agora `_recalculate_rates` do MatchStats para essas duas
taxas. A regra é de cobertura completa dos componentes em todas as atuações
detalhadas do jogador, inclusive para os agregados por posição/função:

| Amostra | Taxa e contagens |
| --- | --- |
| Ambos os componentes em todas as atuações e denominador positivo | Percentual calculado pela razão das somas, sem média dos percentuais por partida. |
| Numerador observado igual a zero e denominador positivo | 0%, preservando zero conhecido. |
| Qualquer componente ausente, componentes em atuações diferentes ou denominador zero | Taxa indisponível; contagens registradas continuam disponíveis, sem preenchimento de ausência. |

A tabela profissional já usa a indisponibilidade da taxa para mostrar `N/D`;
nenhum layout foi reconstruído. Minutos, /90, limites de amostra e regras das
taxas coletivas e da Comparação permanecem próprios de seus consumidores.
A política individual não é uma nova regra universal de denominadores.

O contrato estatístico passa de **METRIC_VERSION 5 para 6**. Caches v5 ficam
armazenados; a próxima leitura estatística pode publicar v6 pelo percurso já
coordenado com reset. Uma regressão semeia v5 com a assinatura atual e taxa
antiga, confirma que ele não é reutilizado e preserva sua linha integralmente.
Relatórios v37 não são regenerados nem reatribuídos; continuam sujeitos ao
hash dos fatos e à elegibilidade existentes.

O [catálogo v6](indicator-catalog.md#taxas-individuais-da-comissão--v6--07122026)
explicita as duas taxas e o contrato do produtor. Matriz regenerada com
**490 definições, 26 famílias e 15 consumidores**; as 488 definições anteriores
permanecem iguais. Não é comprovação de cobertura de uma carreira.

Validação na candidata isolada: **801 testes Windows**, **801 Linux com oito
skips**, **169 frontend**, compilação Python, tipos/bundle e catálogo aprovados.
Seis regressões backend novas e três frontend novas cobrem componente isolado,
amostras desiguais/vazias, zero observado, zero denominador, independência das
duas taxas, versão/cache anterior e apresentação PT/EN/ES. Foram 61 testes
direcionados no conjunto Comissão/catálogo.

Três requisições HTTP em banco importado descartável confirmaram GET 200 com
componentes omitidos, reuso idempotente e catálogo estático. O payload parcial
e três respostas reais da Comissão passaram por **12 renderizações em VM**.
Nas **13 leituras reais** de Comissão, rota legada e relatórios salvos, apenas
seis campos `metric_version` mudaram de 5 para 6; demais valores e sete estados
salvos permaneceram iguais (cinco stale, um missing e um ready).

Origem de 22.270.554.112 B, tamanho/mtime, configuração e as **172 entradas de
métricas** e **1.695 de relatórios** preservados em `mode=ro/query_only`. Sem
DDL, credenciais, provedor, geração de IA ou reinício do Atlas. Servidor
temporário encerrado; evidências privadas em
`artifacts/ux02-commission-partial-2026-12-07/`. VM não homologa layout/foco/
teclado nativos. Demais superfícies de UX-02, pares reais de DAD-02/EXT-03 e
aceites de IA-02/03 continuam pendentes.

## IA-02 — limite tático de contadores · 08/12/2026

A regra esportiva rejeita a inferência de pressão coletiva, altura da linha
ou postura defensiva ativa/passiva a partir de contagens de desarmes. Os testes
cobrem PT/EN/ES, aceitam a descrição do contador e a taxa observada de passes
sob pressão, e aceitam explicitar indisponibilidade de evidência espacial.

Na cópia isolada da carreira 1, a auditoria examinou 1.695 linhas e a amostra
fixa de sete relatórios v37, com 20 afirmações. O caso real Plymouth–Bradford
que inferia postura defensiva de 41 contra 3 desarmes passou a falhar a regra.
O total ficou em 18 afirmações aceitas e dois relatórios inelegíveis na amostra.
Relatórios já gravados foram preservados e rechecados em leitura imutável.
O artefato local está em `artifacts/atlas-audit-2026-12-08/commission-quality.json`.
`next_match`, `player_form` e `player_season` seguem sem amostra atual no
recorte. A revisão humana e a avaliação de um reserva com participação
comprovada ainda condicionam IA-02 e IA-03.

## IA-02 — casos longitudinais com referência verificável

O Ciclo 2 fixou as referências de três modos antes de uma nova avaliação.
O Sports MCP e os leitores nativos consultaram a mesma cópia PERF-01 em
modo imutável. A amostra não exige replay do acervo.

| Modo | Evidência de aceitação |
| --- | --- |
| `next_match` | Bradford–Plymouth, fixture 1723. No corte 118 havia calendário e placar ausente. No 119 havia 0–1. A referência do corte 119 foi rejeitada pelo verificador no 118. |
| `player_form` | Para Oseni, comparar as cinco atuações de MatchStats completas conhecidas em 119 e 127. Preservar fixture, export, data e minutos, e explicar que o recorte mede atuações com export. |
| `player_season` | A identidade de Oseni é a mesma nos dois cortes. A cobertura passa de 30/33 para 33/36 atuações, e os minutos nos exports completos de 1.013 para 1.160. O overall observado vai de 64 a 65 e o potencial permanece em 70. Evitar inferir causa para a evolução. |

O JSON `artifacts/atlas-cycle2-2026-12-08/sports-evidence.json` contém as
referências e os denominadores. Os casos validam fatos temporais para a
futura comparação A/B/C. A geração de saídas nesses três modos, o caso de
reserva, a avaliação humana e um orçamento comum de inferência permanecem
pendentes.
