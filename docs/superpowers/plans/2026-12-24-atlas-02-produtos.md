# 02 · Migração dos domínios e consultas coletivas · Plano de implementação

> **Para agentes executores** — Na execução autorizada, usar Superpowers `executing-plans` por tarefa, ou `subagent-driven-development` se a delegação tiver sido escolhida. Marcar os passos concluídos com caixas de seleção.

**Objetivo** — Fechar lacunas de leitura dos grupos A, C, D, E e F e oferecer as seis consultas propostas nos dois canais.

**Arquitetura** — Reutilizar produtos nativos por domínio e completar as variantes ausentes em cada adaptador. Publicar fatos calculados e suas populações com a mesma proveniência esportiva. O ranking seleciona um indicador explícito, sem pesos inventados.

**Tecnologias** — Python do projeto, SQLite H em leitura, unittest, HTTP nativo, Sports MCP Evolution, OpenCode local, TypeScript e node:test quando houver interface.

**Especificação** — [Paridade global e Comissão](../specs/2026-12-24-atlas-paridade-global-design.md). Ler junto com o [inventário bidirecional](2026-12-24-atlas-inventario.md) e a [matriz de verificação](../../atlas-intelligence-matriz-paridade.md).

## Restrições globais

- Plano para execução posterior. Preservar a árvore local e o pacote fixo. Sem commit, push, merge, reinício, nova dependência, promoção de modelo ou Etapa 5 sem instrução específica.
- H operacional em leitura, sem cópia, reconstrução, workspace alternativo ou alteração provocada de revisão. Usar os exemplos sintéticos existentes para provas negativas.
- Preservar autenticação, visibilidade, teto de corte, identidade, proveniência, privacidade, limites e validação factual. MCP com até 50 itens e 60 KiB na resposta completa. Comissão com 8 chamadas, 16.384 bytes de evidência, 32 páginas e 512 KiB de fonte.
- Caminhos a partir da raiz. Usar PowerShell, `.venv/Scripts/python.exe -B -m unittest` e os módulos indicados. Primeiro confirmar a falha pelo motivo esperado, depois testar a menor mudança e registrar os resultados. Fazer revisão local por tarefa. Nomes de arquivos novos e interfaces abaixo são propostas.
- Uma prova sintética não dá aceite operacional. Qualquer variante esportiva pendente impede o aceite global.

---

**Execução** — As caixas marcadas registram os controles sintéticos concluídos. Os pares implementados, as restrições e o estado operacional estão na [matriz de verificação](../../atlas-intelligence-matriz-paridade.md).

## Contrato de integração

Depende da infraestrutura de [01 · Paridade](2026-12-24-atlas-01-paridade.md). O grupo B entra em P4. As demais famílias podem ser migradas separadamente. A tarefa de cada família só termina após verificar todas as linhas correspondentes do inventário, nos dois sentidos.

**Arquivos transversais** — Adicionar variantes em `atlas/server_http.py`, `scripts/atlas_sports_knowledge.py` e `tests/fixtures/sports_read_capabilities.json`. Documentar em `docs/sports-mcp/tool-inventory.md` e `docs/sports-mcp/response-contract.md`. Verificar `atlas/remote_web.py` sem ampliar a lista remota implicitamente. Preservar os formatos e nomes legados. Usar as rotas atuais onde a consulta já existe. Para um produto sem rota, criar um GET tipado sob `/api/careers/{career}/sporting-reports/` com corte explícito. Evitar uma operação arbitrária recebida como string.

**Ciclo obrigatório para cada variante** — Rodar `.venv/Scripts/python.exe -B -m unittest tests.test_sports_domain_parity` com o caso novo vermelho, confirmar que a causa é ausência ou divergência, extrair a leitura comum, ligar os dois adaptadores, repetir e acrescentar as regressões indicadas. Rejeitar o produto se o leitor depender de gravar cache ou recalcular dados históricos usando observações futuras.

### D0 · Comparação de produto por domínio

**Criar** `tests/test_sports_domain_parity.py` e `tests/sports_domain_cases.py`. Consumir `diff` e `index_unique` de `tests/sports_parity.py`. Produzir `assert_product(case, http, mcp, expected)` para projeções de domínio normalizadas independentemente. O argumento `case` é o TestCase. Os exemplos abaixo são casos controlados e os nomes canônicos são locais aos testes.

- [x] Escrever o controle que detecta duas respostas igualmente erradas. Usar números conhecidos calculados a partir da entrada do teste, nunca a saída de um dos adaptadores como referência do outro.

```python
def test_two_wrong_readers(self):
    wrong = {"games":3, "minutes":367}
    with self.assertRaises(AssertionError):
        assert_product(self, wrong, wrong, {"games":3, "minutes":277})
```

- [x] Aplicar o comparador de P3 aos produtos e ao oráculo. Validar os envelopes públicos, revisões e permissões antes de chegar a este ponto.

```python
from tests.sports_parity import diff

def assert_product(case, http, mcp, expected):
    case.assertEqual(diff(http, mcp), [])
    case.assertEqual(diff(expected, http), [])
    case.assertEqual(diff(expected, mcp), [])
```

- [ ] Fazer os cenários existentes de HTTP e SportsKnowledge lerem a mesma amostra sintética do teste. Registrar cada variante atendida. Exigir falha se uma linha esportiva declarada completa não tiver criado um caso verificável nos dois canais.

### D1 · A — contexto, qualidade, histórico e catálogo

**Modificar** `atlas/server_state.py`, `atlas/server_query_base.py`, `atlas/server_query_history.py`, `atlas/server_query_dashboard.py` e `scripts/atlas_sports_readers.py`. Consumir `atlas/indicator_catalog.py`, `atlas/coverage_audit.py` e `atlas/capture_diagnostics.py`. Testar também `tests.test_chronology_dates tests.test_capture_diagnostics tests.test_coverage_audit tests.test_indicator_catalog`.

- [ ] Dispor de duas carreiras, cortes antigo e posterior, um evento sem data certa e aliases. Para a projeção de teste de descoberta com teto 137 e registros 137 e 184, exigir `assert_product(self, http, mcp, {"snapshots":[137]})`. Uma troca de carreira durante a sessão não pode mudar a lista.
- [ ] Separar resolução do corte, cronologia, comparação de snapshots, catálogo de indicadores e cobertura. Manter a comparação geral do HTTP e a variação individual do MCP como capacidades distintas. Expor o catálogo nativo ao MCP com famílias e paginação. Não reduzir o catálogo geral aos 83 indicadores.
- [ ] Verificar que disponibilidade por partida, participação do atleta e cobertura do indicador têm denominadores independentes. Exercitar cortes sem capturas e dados parciais, rejeitar IDs acima do teto e comprovar ausência de diretórios privados em diagnósticos.

### D2 · C — busca, clubes, elenco, tática e jogadores

**Modificar** `atlas/server_query_entities.py`, `atlas/server_query_dashboard.py`, `atlas/server_query_history.py` e `scripts/atlas_sports_readers.py`. Reusar `atlas/player_identity.py`, `atlas/player_comparison.py` e `atlas/comparison_metrics.py`. Testar `tests.test_player_identity tests.test_player_comparison_filters tests.test_player_playstyles tests.test_squad_finance`.

- [ ] Preparar dois homônimos, atleta que mudou de equipe, uma encarnação posterior com o mesmo ID e uma pessoa oculta. Para a busca visível que retorna apenas o atleta 7, exigir `assert_product(self, http, mcp, {"ids":[7], "count":1})` e negar diretamente o ID oculto.
- [ ] Separar busca por carreira, por snapshot e prospecção. Extrair as variantes de `_club`, `_player`, `_squad` e `comparison_options` sem dependência do pedido HTTP. Conferir elenco do clube gerido e de terceiros, escalados, banco, reservas, posição nominal, posição observada, função, PlayStyles, atributos, pé dominante e perna ruim.
- [ ] Alinhar janelas de atuação, dados derivados armazenados e os filtros de comparação do inventário. Cobrir `get_player_history` e `get_player_analysis` seção por seção. Verificar que a comparação não vincula encarnações distintas. Se a API exige derivado ausente, retornar indisponibilidade ou o estado nativo de recuperação pendente sem executar recuperação pelo MCP.

### D3 · D — painel, análise, rotação e Comissão nativa

**Modificar** `atlas/server_query_analysis.py`, `atlas/server_query_dashboard.py` e `scripts/atlas_sports_readers.py`. Reusar `atlas/rotation_analysis.py` e `atlas/commission.py`. Testar `tests.test_analysis_views tests.test_analysis_match_denominators tests.test_rotation_analysis tests.test_commission_write_coordination`.

- [ ] Criar um mês com jogos e outro sem jogos. Exigir `assert_product(self, http, mcp, {"months":[{"games":2},{"games":0}]})` na projeção temporal. Uma posição sem jogador não equivale a posição sem evidência.
- [ ] Disponibilizar cada variante de `_analysis`, o painel e os filtros de rotação, inclusive setor, mando e adversário. Reaproveitar `team_period`, `team_trends` e `squad_analysis` somente após confirmar critérios de escopo e amostra. Cobrir equipe gerida e adversária, períodos disjuntos e histórico permitido de múltiplas temporadas.
- [ ] Comparar `get_commission(..., _persist=False)` com a projeção da tela em cenário controlado. Provar nenhuma persistência durante consulta de leitura. Manter nota ponderada separada de nota mensal. Exercitar, em particular, jogador que atende um critério de amostra mas não o outro.

### D4 · E — competições, mundo, movimentações e base

**Modificar** `atlas/server_query_competitions.py`, `atlas/server_query_management.py` e `scripts/atlas_sports_domains.py`. Reutilizar `atlas/competition_leaders.py`, `atlas/competition_population.py` e os leitores de eventos. Testar `tests.test_competition_standings tests.test_competition_leaders tests.test_snapshot_transfer_events tests.test_season_loan_events tests.test_youth_development_report`.

- [ ] Usar competição com duas fases e classificação de origens distintas. Exigir `assert_product(self, http, mcp, {"teamIds":[10,20], "mixed":True})` ao combinar uma linha capturada e uma simulada identificadas. Não apresentar uma estimativa como observação do save.
- [ ] Fazer uma leitura paginada integral de tabela, grupos e líderes e testar limites de cinco e seis participantes. Tratar identificadores de liga, objeto de competição e etapa separadamente. A variante de líderes por competição continua distinta do ranking por fundamento.
- [ ] Cobrir venda, empréstimo, retorno, campo financeiro ausente, transição da base ao profissional e mudança de data de detecção. Proteger observações manuais e provar que uma inscrição juvenil não confirma promoção nem elegibilidade.

### D5 · F — leituras mistas, financeiras e editoriais

**Consultar e adaptar apenas as projeções necessárias** em `atlas/finance_core.py`, `atlas/commercial.py`, `atlas/manual_data.py`, `atlas/match_diary.py`, `atlas/player_finance.py`, `atlas/automatic_match_reports.py`, `atlas/intelligence.py`, `atlas/commission.py` e `scripts/atlas_sports_domains.py`. Testar `tests.test_match_diary tests.test_manual_season_review tests.test_commission_cache_coherence tests.test_automatic_match_reports tests.test_remote_web`.

- [ ] Criar tabela de autorização por produto e perfil. Para usuário sem acesso, exigir `assert_product(self, http, mcp, {"state":"denied"})` após verificar a forma de recusa própria de cada canal. Provar que não há vazamento por recibo, cache, totais ou texto. Depois consultar com perfil permitido e inverter a ordem para detectar cache compartilhado indevidamente.
- [ ] Separar os dados esportivos dos metadados de fila. Publicar de maneira equivalente somente o documento que o perfil já pode ler, com autoria, data, estado editorial e fonte. Tratar diário e texto livre como conteúdo não confiável. Nunca acionar geração, publicação ou memória pela consulta. Se uma fonte não prova disponibilidade histórica, recusá-la no corte anterior.
- [ ] Exercitar papéis de contrato, projeção financeira de atleta, visão do clube por período, comercial, manual e edições por permissões distintas. As duas ferramentas financeiras atuais não autorizam acessar o restante. Sem política aplicável ou par seguro, manter bloqueado e registrar a pendência global.
- [ ] Revisar também cada exclusão O. Caso um recurso operacional contenha um fato esportivo que não possa ser obtido por outra leitura, criar a capacidade correspondente e retirar a exclusão daquela parte.

## Seis produtos nativos com dois canais

**Criar** `atlas/collective_reports.py`, `tests/test_collective_reports.py` e `tests/test_collective_transport.py`. **Modificar** `atlas/server_http.py`, `scripts/atlas_sports_reports.py`, `scripts/atlas_sports_knowledge.py` e as entradas de inventário. Reutilizar `atlas/report_rates.py`, `atlas/report_player_statistics.py`, `atlas/comparison_metrics.py`, `atlas/match_stats.py` e `atlas/commission.py`. Documentar em `docs/monthly-reports.md`.

**Proposta de contrato** — GET `/api/careers/{id}/sporting-reports/collective` e seção `collective` de `get_sporting_report(report="performance")`. O parâmetro `product` aceita somente os seis valores abaixo. Preservar `compare_players` e `compare_player_periods` existentes. A nova projeção usa as mesmas funções quando a semântica coincide. O MCP valida a combinação no schema e no leitor. O HTTP rejeita parâmetros repetidos ou desconhecidos nessa rota. O host resolve política e corte.

| product | Operação proposta para a Comissão | Parâmetros específicos |
| --- | --- | --- |
| ranking | atlas_ranking_fundamento | foundation, metric, source, unit, direction e posição opcional |
| comparison | atlas_comparar_jogadores | player_id, other_player_id, foundation, source e unit |
| dossier | atlas_dossie_jogador | player_id |
| consistency | atlas_constancia | player_id ou coorte autorizada, posição opcional |
| evolution | atlas_evolucao_desempenho | left_start_month, left_end_month, right_start_month, right_end_month, foundation, source, unit e player_id opcional |
| opposition | atlas_contexto_competitivo | player_id opcional, população individual ou coletiva identificada |

Somente `evolution` exige duas janelas. Os outros cinco produtos seguem mês, intervalo, semestre ou temporada do leitor. O formato de domínio deve identificar produto, janela, população antes e depois do critério esportivo, motivos de exclusão, alerta de amostra e linhas com identidade, fonte, unidade e valores. A população inicial já respeita a visibilidade. Paginação é posterior ao ranking completo. A resposta compacta da Comissão pode trazer líderes e quantidade omitida. O catálogo completo permite percorrer as linhas.

### D6 · Classificação e constância

- [x] Rodar `.venv/Scripts/python.exe -B -m unittest tests.test_collective_reports`. Exigir inicialmente um líder por volume distinto do líder por tempo, empate estável sem usar nota arredondada e ausência de nota distinta de nota válida baixa. Interface de teste proposta `rank(rows: list[dict], unit: str, direction: str) -> list[dict]` para população já filtrada, homogênea e única.

```python
def test_exposure_changes_leader(self):
    rows = [{"id":7, "total":10, "per90":1.0},
            {"id":8, "total":8, "per90":2.0}]
    self.assertEqual(rank(rows, "total", "desc")[0]["id"], 7)
    self.assertEqual(rank(rows, "per90", "desc")[0]["id"], 8)
```

- [x] Validar o campo contra `RATE_GROUPS` e a origem permitida. Aplicar elegibilidade a jogos e minutos do próprio indicador antes da ordenação. Reutilizar a regra de classificação de `_evidence_class` do MatchStats (5 jogos e 300 minutos) onde aplicável. Distinguir o aviso de confiabilidade de `assess_sample` (5 jogos válidos e 450 minutos). Testar 4 e 5 jogos, 299 e 300 minutos, 449 e 450 minutos. Expor amostras curtas separadas. Não extrapolar esse limiar para constância de notas. Para empate exato usar classificação 1, 1, 3 e ID estável para apresentação.

```python
def rank(rows, unit, direction):
    if unit not in {"total", "perGame", "perMinute", "per90"} or direction not in {"asc","desc"}:
        raise ValueError("invalid_ranking")
    ordered = sorted(rows, key=lambda r: r["id"])
    ordered.sort(key=lambda r: r[unit], reverse=direction == "desc")
    result = []
    for i, row in enumerate(ordered):
        if not i or row[unit] != ordered[i-1][unit]:
            position = i + 1
        result.append({**row, "rank":position})
    return result
```

- [x] Reutilizar `rating_distribution` após `recorded_rating` sobre partidas únicas. Para notas 6,999, 7, 8 e 9, exigir mediana 7,5 e percentuais 75, 50 e 25. Nenhuma nota válida produz indicadores indisponíveis. Não usar a média ponderada da Comissão como média aritmética.
- [x] Validar uma janela curta sem elegíveis, posição sem participantes, zero registrado e direção crescente para perdas explicitamente solicitada. Não inferir que maior volume sempre significa melhor desempenho.

### D7 · Comparação e evolução

- [x] Criar testes de orientação usando `differences` já existente. A comparação entre jogadores preserva primeiro menos segundo. A evolução temporal é final menos inicial. Uma taxa com base zero mantém a diferença absoluta sem crescimento relativo.

```python
from atlas.comparison_metrics import differences

def test_change_direction(self):
    self.assertEqual(differences(3, 0), {"absolute":3, "relative":None})
    self.assertEqual(differences(60, 40, signed=True)["absolute"], 20)
    self.assertIsNone(differences(None, 40)["absolute"])
```

- [x] Implementar `period_change(initial, final, *, percentage=False, signed=False)` somente após validar identidade, unidade, indicador, fonte e janelas. Exigir duas populações explícitas. Não misturar amostras de goleiro e jogador de linha.

```python
def period_change(initial, final, *, percentage=False, signed=False):
    return differences(final, initial, signed=percentage or signed)
```

- [x] Identificar pontos percentuais para diferenças de porcentagens. Recusar períodos sobrepostos nesta capacidade. Conferir transição dezembro/janeiro e jogador ausente em uma janela. Preservar as duas séries e a razão de indisponibilidade em vez de preencher com zero.

### D8 · Dossiê, força da oposição e entrega

- [x] Criar dois jogos com lados de tamanhos distintos e um sem GER rival. Testar o agregado nativo sem ponderar a média pelo tamanho das equipes. A diferença é do rival menos o clube do treinador.

```python
from atlas.report_player_statistics import strength_summary

def test_paired_strength(self):
    def side(average):
        return {"average":average, "known":11, "played":11}
    games = [{"strength":{"own":side(a), "opponent":side(b)}}
             for a, b in [(70, 76), (72, 80), (65, None)]]
    result = strength_summary(games)
    self.assertEqual((result["games"], result["eligible"], result["gap"]), (2, 3, 7))
```

- [x] Construir o dossiê de `player_statistics` e da mesma identidade temporal do perfil. Selecionar um resumo rastreável dos oito fundamentos, com uso, função, força em campo, regularidade, fonte e lacunas. Separar posição observada e gravada. O detalhe remete a `section=rates`. Não substituir a amostra do atleta pela média coletiva.
- [ ] Descrever em `tests/test_collective_transport.py` cada produto em temporada, mês, filtro e cenário indisponível. Validar acessos cruzados, consulta com filtros inválidos e recibos. Comparar IDs, ordem, valores, unidades, cobertura e exclusões com `assert_product`. Executar `.venv/Scripts/python.exe -B -m unittest tests.test_collective_reports tests.test_collective_transport tests.test_sports_domain_parity tests.test_report_player_statistics tests.test_comparison_metrics tests.test_atlas_sports_knowledge`.
- [ ] Disponibilizar as ferramentas da Comissão somente após prova pelos dois canais. Na regressão, retirar a nova capacidade afetada dos dois catálogos de modo coordenado, preservar produtos anteriores e reabrir a pendência de equivalência. Prosseguir ao [plano 03](2026-12-24-atlas-03-comissao.md) para a medição com agentes.
