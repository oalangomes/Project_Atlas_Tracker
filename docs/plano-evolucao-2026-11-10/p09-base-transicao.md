# P09 — Relatório da base e trajetória cadastral

Implementação de AT-018, H24/H25 adaptados e H28. A entrega oferece um relatório expansível por jovem na lista da base; ela não calcula desempenho, carga ou prontidão a partir de partidas da base.

## Dados e limites

- O FC26 Youth continua sendo a fonte dos fatos importados: jogador, posição, GER, POT e presença na base no snapshot.
- Não há atuações ou minutos 5x5/11x11 da base no Atlas. O score H23 e o índice composto de prontidão do Hub não são portados.
- A entrada no elenco profissional, as estatísticas acumuladas e a posição efetivamente observada só entram no relatório quando há registro profissional confiável no snapshot. GER/POT não provam promoção nem tempo de jogo.
- A posição cadastrada não é tratada como posição efetivamente jogada. Sem evidência profissional confiável, o relatório declara que a posição em campo não pode ser confirmada.

## Comportamento

Em **FC26 Youth**, cada linha tem um **relatório de desenvolvimento e posição** expansível. Ao gerá-lo, a Comissão recebe a posição cadastrada, GER, POT e o histórico desses valores por snapshot; quando existirem, também recebe presença no elenco profissional, estatísticas profissionais acumuladas e posições de partida com proveniência confiável.

O modelo deve responder se a posição cadastrada parece defensável e, se sugerir alternativa, precisa fazê-lo como hipótese condicional vinculada às evidências. Ele não confirma troca de posição, não calcula prontidão e não altera o save. O relatório explicita que não há dados de partidas 5x5/11x11, minutos ou estatísticas da base.

Os planos manuais introduzidos no primeiro corte foram retirados da interface por não serem o fluxo aprovado. As tabelas e eventuais registros já gravados permanecem preservados para não apagar histórico, mas não direcionam a lista, o perfil ou o relatório.

## Persistência e reversão

O relatório é cacheado pela Comissão com o snapshot, o jogador, a versão do contrato de evidências e o idioma. Dados de snapshot continuam imutáveis. O esquema 5 e `manual_youth_development_plans`/`manual_youth_development_plan_revisions` continuam existentes somente para preservar registros já salvos.

Reverter o código não apaga os registros manuais nem os relatórios em cache. Uma versão anterior ignora as novas tabelas; para retornar a uma versão que não conhece o esquema, restaure o backup de contexto produzido antes da migração quando isso for necessário.

## Verificação

```powershell
py -3 -m unittest tests.test_youth_development_plans -v
py -3 -m unittest tests.test_youth_development_report -v
py -3 -m py_compile atlas/db.py atlas/manual_data.py atlas/server_query_management.py atlas/server_query_entities.py atlas/server_http.py
Set-Location frontend; npm run build
```

Os testes cobrem a preservação do histórico manual e o contrato factual do relatório: trajetória cadastral, limite explícito dos dados 5x5/11x11 e rejeição de jogador ausente do export juvenil.

## FUT-03 — registro da academia e evidência profissional · 03/12/2026

A lista da base e o modo `youth_development` interpretavam a simples presença
em `roster_states` como registro profissional. No save real, essa tabela inclui
também os jovens da academia. No corte 127, os 16 jovens estavam nela; isso
não comprova promoção. A lista continua sendo definida exclusivamente pelo
export juvenil do snapshot, preservando seu menu, atributos e expansível.

### Contrato implementado

- `roster_observed` informa a presença genérica no cadastro de elenco.
  `professional_roster_observed` é falso para a lista atual da academia.
  A Comissão também exclui registros presentes em `youth_player_states`
  ao buscar o elenco profissional; GER/POT e posição profissionais não são
  preenchidos com o cadastro juvenil.
- Tela e Comissão compartilham `youth_trajectory.professional_appearances`.
  O histórico consultado é `player_match_performances` **do snapshot escolhido**,
  proveniente de `managed_team_match_players.csv`. Exige vínculo
  `joined_by_date`, fixture da carreira, data coincidente e não futura,
  partida concluída com clube gerido participante, `managed_team_id` igual
  ao clube do snapshot e minutos positivos. Nome/identidade incompatíveis e
  datas anteriores à nova identidade de um ID reutilizado são rejeitados.
  Posição efetiva continua restrita às fontes confiáveis já existentes;
  posição sem proveniência não passa no novo fato de primeira atuação.
- `firstProfessionalAppearance` conserva partida e nomes e passa a incluir
  minutos, snapshot de origem e `source=managed_team_match_players`.
  A Comissão recebe o mesmo resultado em
  `professional_evidence.first_captured_professional_appearance`; suas posições
  profissionais observadas passam pela mesma conferência de vínculo/minutos.
  O expansível mantém o link de partida, mostra os minutos quando registrados
  e explica em PT/EN/ES que a primeira atuação capturada **não confirma a
  estreia absoluta nem partidas da base**. Ausência não vira zero minutos.

As duas observações datadas e a identidade histórica já existentes são
reutilizadas. Não há novo score, promoção automática, agregador de partidas
juvenis, formulário, fonte manual ou migração. Estatísticas profissionais
acumuladas existentes permanecem separadas; não sustentam data de estreia.
As fontes factuais corrigidas participam do hash de elegibilidade normal da
Comissão. O cache anterior não é regravado nem há geração ao navegar.

### Evidência e limites

Na cópia consistente da carreira 1, consultas `mode=ro`/`query_only` compararam
o código anterior e o novo nos cortes **7, 120 e 127**. Foram corrigidas
respectivamente **8, 14 e 16 classificações** de cadastro profissional. As listas,
históricos, finanças, planos legados e demais fatos da Comissão coincidiram
integralmente fora dos campos corrigidos/adicionados. As três respostas HTTP
também coincidiram com a leitura direta nova, em todos os campos.

Nenhum jovem atual desses cortes tem atuação profissional elegível nesse
histórico. Como controle separado, Brandão e Stepanović estão fora da lista
da academia no corte 127. O leitor comum encontrou a primeira atuação
**capturada naquele histórico**, respectivamente: fixture 1535,
Stevenage–Plymouth em **01/01/2026, 31 min**; fixture 1707,
Plymouth–Stevenage em **17/03/2026, 90 min**. Não são alegações de estreia
absoluta, partida juvenil nem nova apresentação desses controles no perfil.

No Chrome real, Base no corte 127 conservou os 16 jogadores e o expansível.
Vargas exibiu somente **28/06/2026, GER 60/POT 85**, sem delta herdado do
ocupante anterior do ID. Bucuane mostrou **01/05 e 28/06/2026, GER 53/POT 93**.
Não se solicitou leitura de posição. O caso visual com minutos positivos foi
verificado com fixtures de renderização em PT/EN/ES, pois não existe entre
os jovens atuais da amostra real. Console não foi coletado nesta visita.
A aba temporária e a instância isolada foram encerradas ao final.

Três regressões Python adicionais com schema real cobrem cadastro juvenil
também presente no elenco, evidências inválidas, vínculo, minutos, datas,
posição sem fonte confiável e ID reutilizado. Três regressões frontend
mantêm histórico, minutos, link, pedido sob demanda e limite em PT/EN/ES.
Passaram **468 testes Windows**, **462 Linux com seis skips esperados**,
**69 frontend**, compilação Python, build TypeScript estrito/paridade e
sintaxe JavaScript. As **1.695 entradas do cache** permaneceram idênticas
antes/depois da leitura e da navegação, SHA-256
`868a1761b8cc38c03c040b0746c0bf29b4caeb9ef348f8e8a97b4885d3197297`,
calculado sobre os oito campos declarados ordenados pela chave.

Artefatos privados: `artifacts/fut03-2026-12-03/check_real.py`,
`real-checks.json`, `youth-*.json`, `http-checks.json`, `cache-after-ui.json`
e logs de testes. Produção e configurações preservadas. FUT-03 permanece
em homologação para a passagem completa base → profissional no perfil e
outras transições/carreiras; EXT-07 mantém a pesquisa de partidas da base.

## FUT-03 — trajetória no perfil · 03/12/2026

A aba **Evolução** do perfil existente passa a incluir **Da academia ao
profissional**, em PT/EN/ES. O campo opcional `academyJourney` vem da leitura
comum `youth_trajectory.academy_journey`, no mesmo contexto de identidade,
carreira e corte do perfil. Sem observação juvenil dessa pessoa, o campo é
nulo e a seção não aparece. Gráficos, tabela de evolução, atributos, contrato
e histórico existentes são preservados; não foi criada outra tela de perfil.

A seção mostra as observações de GER/POT e posição cadastrada por fase.
Academia usa `youth_player_states`; profissional usa presença no elenco do
clube gerido naquele snapshot, excluindo os IDs ainda presentes na academia.
A ausência juvenil sozinha não cria observação profissional. Se não estiver
em nenhuma dessas fases no corte, o estado é `outside_observed_stages`, sem
afirmar que o atleta deixou de ser profissional em outro clube.

Em cada fase, a última importação de uma data prevalece. A primeira data
não tem delta; as seguintes comparam somente valores disponíveis com a data
anterior **da mesma fase**, preservando zero e ausência. A passagem observada
delimita a última observação juvenil anterior à primeira presença profissional.
`exact_promotion_date` permanece nulo: os snapshots não comprovam o instante
da promoção. Datas iguais nos dois lados continuam observações distintas por
sequência, sem inventar dia ou hora. Não se classifica empréstimo ou venda
pela simples ausência de cadastro.

Partida, data e minutos vêm do leitor de atuações profissionais entregue no
recorte anterior. O rótulo permanece **primeira atuação neste histórico
capturado**, sem transformá-la em estreia absoluta ou desempenho da base.
Nome/birthdate/nacionalidade e limites de ID reutilizado são os contratos
existentes de `player_identity`; observações futuras, de outra carreira ou
de uma pessoa anterior não entram na trajetória. Não há escrita de dados,
alteração de contratos ou chamada de IA nessa leitura.

### Evidência desta etapa

A cópia real foi lida em `mode=ro`/`query_only`, nos cortes 1/7/120/127.
No corte 127, Brandão tem 44 datas juvenis e 39 profissionais: última base
no snapshot 78 e primeiro profissional no 79, ambos **01/01/2026**.
Stepanović tem 65 datas juvenis e 23 profissionais: **14/02/2026** no snapshot
98 e **17/02/2026** no 99. Permanecem as atuações capturadas de 31/90 minutos
do recorte anterior. Vargas tem só uma data juvenil; Bucuane conserva 57.
No corte 120, o ocupante do ID 460011 não tem trajetória juvenil dessa
identidade; a leitura retorna nulo. Esses resultados não provam datas exatas
de promoção nem cobertura de outras carreiras.

O perfil HTTP real de Stepanović no **corte 1** respondeu com uma observação
juvenil, deltas nulos e nenhuma fase profissional. No Chrome, Base → jogador
→ Evolução mostrou **01/07/2025, GER 60/POT 77**, traços nos dois deltas,
aviso de promoção não datada e ausência profissional explícita. Os gráficos
e a tabela anteriores continuaram visíveis. Sem nova geração, edição,
coleta de console ou medição de renderização; aba e servidor isolados fechados.

O perfil completo exige estimativas derivadas antes de responder. A cópia
tem quatro cortes em dinâmica v13 e 119 em v12; esta etapa usou o corte 1 já
atualizado e **não iniciou um lote de recálculo** para abrir perfis tardios.
A visita real ao perfil com passagem/atuação positiva permanece pendente;
esses cenários foram verificados na leitura real e na renderização de contrato
em PT/EN/ES. Não apresentar o teste de tela como visita a um profissional real.

Quatro regressões integradas novas cobrem fases datadas, saves no mesmo dia,
primeira observação sem delta, intervalo de passagem, ausência/clubes distintos,
ID reutilizado, importação futura, outra carreira e temporada seguinte com
atuação vinculada. A regressão do perfil existente também confere a identidade
do campo novo. Três testes frontend renderizam a aba existente nos três idiomas.
Passaram **472 testes Windows**, **466 Linux com seis skips esperados**,
**72 frontend**, compilação Python, TypeScript estrito/paridade e sintaxe JS.
O cache de 1.695 relatórios continua com o SHA do recorte anterior.

Artefatos privados: `artifacts/fut03-profile-2026-12-03/real-journeys.json`,
`check_journeys.py`, `profile-1-stepanovic.json`, `after-ui.json` e logs.
FUT-03 continua aberto para o percurso profissional real no perfil, outras
transições/carreiras e abrangência dos atributos; esta etapa entrega a seção
e seu contrato sem reabrir o relatório coletivo de atributos de FUT-05.

## FUT-03 — contradição de clube na fase profissional · 07/12/2026

Uma reprodução controlada encontrou fase profissional baseada apenas no
roster do clube gerido quando `player_states.team_ea_id` informava outro clube
no mesmo snapshot. Com cadastro juvenil anterior, isso também podia criar a
passagem observada sem evidência coerente de presença profissional.

O leitor existente `academy_journey` mantém os requisitos de roster do clube
gerido, identidade, carreira/corte e ausência no registro juvenil daquele
snapshot. Acrescenta uma guarda: clube explicitamente diferente em
`player_states` não sustenta aquele ponto profissional. Clube ausente (`NULL`)
não vira contradição e conserva a evidência do roster. O leitor não escolhe
qual fonte está correta nem altera os registros importados.

Quando a única passagem seria sustentada pelo ponto contraditório,
`professional` fica vazio e `transition` permanece nulo. No corte em conflito,
o estado pode ser `outside_observed_stages`, apresentado pelo texto neutro já
existente em PT/EN/ES. Isso não afirma dispensa, empréstimo, venda ou fim da
carreira profissional. Pontos anteriores coerentes, seus deltas e o intervalo
de passagem já comprovado permanecem disponíveis. Uma observação contraditória
mais recente no mesmo dia não substitui o ponto profissional anterior válido.

Atuação histórica continua independente da inscrição atual: partida vinculada,
data, minutos positivos e identidade compatível podem comprovar participação
anterior no clube, mesmo quando o cadastro atual informa outro clube. O leitor
comum `professional_appearances` não foi alterado. Não se atribuem minutos à
base nem se infere a data exata da promoção.

Na origem isolada, a conferência de cadastro/roster profissional encontrou uma
divergência: **Nathanael Ogbeta, corte 9, 26/07/2025**, clube 1932 no cadastro e
1929 no roster/clube gerido. Ele não tem trajetória juvenil nesses controles;
o leitor retorna nulo antes/depois nos cortes 9/127. Esse achado não prova uma
promoção falsa exibida no acervo real. A política dessa divergência nas demais
listas e relatórios ficou registrada em **DAD-07**, sem definir precedência ou
corrigir fontes por inferência.

A candidata isolada passou **815 testes Windows**, **815 Linux com oito skips**,
**172 frontend**, compilação Python, tipos/bundle e matriz do catálogo. São
seis regressões backend novas e três frontend novas; 15 testes direcionados
cobrem trajetória e relatório da base, incluindo histórico coerente, primeira
passagem contraditória, clube ausente, roster de outro clube, mesma data e
atuação anterior preservada.

Foram solicitadas 18 combinações jogador/corte: **14 leituras reais disponíveis
ficaram integralmente iguais** à referência; quatro combinações sem jogador
no corte permanecem ausentes. Os controles incluem Brandão, Stepanović,
Vargas, Bucuane e Ogbeta nos cortes 1/7/9/120/127 conforme disponibilidade.
**48 conferências em VM** (42 de leituras reais e seis de dois controles) nos
três idiomas conservaram 39 seções visíveis e nove resultados sem trajetória,
com links/minutos do histórico preservados. Não são visitas nativas ao perfil.

Banco de 22.270.554.112 B, tamanho/mtime, configuração e hash das **1.695**
entradas da Comissão preservados em `mode=ro/query_only`. Sem DDL, geração de
derivados, provedor, jogo, navegador ou reinício. Nenhum campo/formato de API,
layout ou relatório de atributos de FUT-05 foi reconstruído. Candidata e commits
excluem os trabalhos paralelos de Partida e armazenamento; arquivos conferidos
por hash antes/depois. Artefatos privados: `artifacts/fut03-club-conflict-2026-12-07/`.
FUT-03 mantém o percurso profissional nativo, outras carreiras/transições e
abrangência de atributos pendentes; DAD-07 mantém a conferência das fontes e
consumidores do vínculo.
