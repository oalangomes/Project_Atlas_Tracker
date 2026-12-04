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
