# Conferência de cobertura por carreira e corte — DAD-05

A conferência reúne os consumidores existentes de Partida, Comissão, Rotação e
Relatórios em uma leitura consistente do SQLite. Usa os IDs do
[catálogo](indicator-catalog.md), sem transformar definições em promessa de dados.
Não importa, corrige ou completa dados e não executa modelos ou IA.

## Acesso

Na tela **Snapshots**, selecionar a carreira/corte e clicar em **Conferir cobertura
entre telas**. A consulta é sob demanda; a navegação habitual não executa a
conferência completa. O resultado mostra amostras por indicador, zeros e
denominadores; **Baixar conferência JSON** preserva todo o detalhamento. Respostas
de uma navegação anterior são descartadas, inclusive se o corte recebido não
coincidir com o solicitado.

API: `GET /api/careers/{careerId}/coverage-audit?snapshot_id={snapshotId}`.
O snapshot é obrigatório, inteiro positivo e deve pertencer à carreira.
Não há seleção implícita do último estado nem filtros ignorados. A temporada,
clube, data e sequência vêm desse snapshot. O endpoint abre `mode=ro`; o serviço
usa `SAVEPOINT` para manter a mesma leitura entre os produtores, sem confirmar
uma transação já aberta pelo chamador.

CLI, com o caminho do banco confirmado em `/api/status`:

```powershell
python scripts/audit_career_coverage.py --database "CAMINHO_DO_BANCO" --career-id 1 --snapshot-id 127 --format json --output cobertura-127.json
python scripts/audit_career_coverage.py --database "CAMINHO_DO_BANCO" --career-id 1 --snapshot-id 127 --format markdown --output cobertura-127.md
```

O diretório de saída deve existir. Sem `--output`, escreve na saída padrão.
Recusa sobrescrever o SQLite consultado e seus arquivos WAL/SHM. JSON e Markdown
mantêm carreira, snapshot, temporada, data, sequência e versões do contrato e do
catálogo. Os dados detalhados de fontes e fixtures ficam no JSON; o Markdown
contém a matriz de cobertura, diferenças e denominadores mensais.

## Contrato e responsabilidades

[coverage_audit.py](../atlas/coverage_audit.py) coordena os leitores. Cada produtor
continua responsável por suas fórmulas e seus critérios:

| Frente | Reuso e amostra conferida |
| --- | --- |
| Partida | `detailed_match`, leitores de posse/passes e `fixture_save_stat_sources`: contadores da equipe e campos do save em amostras **separadas por fonte**. |
| Comissão | `analyze_team_identity`: métricas, fixtures elegíveis e denominador dos passes pareados. `metric_coverage` mantém o formato compacto anterior; `metric_samples` acrescenta as amostras usadas e `completed_fixture_ids` explicita o universo. |
| Rotação | `rotation_continuity`: nove métricas, observação/export de origem, grupos e exclusões. Ausência de XI/grupo não significa ausência do resultado ou de uma métrica. Mantido o mínimo de três jogos por grupo para comparação. |
| Relatórios | `build_season_report` e `compact_report`: os quatro campos da equipe realmente publicados, posse, estatísticas individuais por fonte e o /90 mensal calculado pelo produtor. Não presume que todos os campos internos estejam na API compacta. |
| Cobertura existente | `snapshot_fixture_evidence`: universo dos jogos concluídos do clube no snapshot, estados de export e proveniência por campo. |

O catálogo v3 conserva **481 definições e 14 consumidores**. A alteração de
contrato documenta a projeção opcional do save em `/coverage`; a conferência é
uma composição desses consumidores, não uma nova fonte de estatísticas.

O JSON contém:

- `fixtures`/`evidenceStates`: completo, parcial, sem vínculo ou ausente,
  com motivo e origem. Completo qualifica o export; cada campo ainda pode faltar.
- `unassignedExports`: exports elegíveis da carreira/temporada ainda sem fixture
  identificada, separados da contagem de partidas. Não atribui um export órfão a
  um jogo por suposição.
- `consumers`: universo próprio, IDs do catálogo, fixtures cobertos/ausentes,
  zeros reais, valores disponíveis e denominadores. Indicadores fora da
  comparação de equipes ficam em `outsideTeamAuditIndicatorIds`.
- `differences`: diferenças de universo, de amostra por métrica, de valor nas
  amostras comparáveis e entre a projeção do save em Cobertura e Partida.
- `reportPlayerCoverage`: estatísticas e cobertura por jogador/mês em
  `matchStats`, `careerFile` e `officialDeltas`, com referências ao catálogo.
  As fontes permanecem separadas; acumulados de temporada não suprem jogos.
- `monthlyDenominators`: valor publicado, cobertura do campo/minutos, minutos
  usados e amostra com minutos positivos. Mantém o gate mensal estrito. A
  amostra pareada é informativa e não executa os filtros da Comparação.

`aligned` significa ausência de diferenças **nas amostras comparáveis
auditadas**; não significa que todos os campos existem ou que todos os modelos
foram homologados. `empty` identifica ausência de jogos concluídos; não declara
cobertura completa. `differences_found` requer interpretar as fontes/gates,
sem presumir perda de dados.

## CAT-03 e CAT-05

CAT-03 foi corrigido: `snapshot_fixture_evidence` projeta os cinco campos de
chutes/defesa validados do save quando o fallback já estiver habilitado. Mantém
fonte, snapshot, hash e revisão do leitor. O fallback carrega a identidade dos
dois clubes mesmo sem um payload de posse. Não substitui MatchStats disponível
nem torna um export ausente/parcial completo. A falta da segunda linha de equipe
segue o mesmo gate de disponibilidade de Partida. Com a flag desligada, a consulta
não busca esse fallback e a interface o identifica como fonte opcional desligada.
Nenhuma flag foi ativada na carreira real; o gate de paridade de EXT-03 permanece.

CAT-05 permanece uma diferença de contrato: com 2 chutes/30 minutos e 4
chutes/sem minutos, Comparação usa 30 minutos na sua amostra pareada e o resumo
mensal não publica /90. A conferência mostra 2 campos observados, 1 registro de
minutos e os 30 minutos pareados, sem preencher o denominador mensal ausente.
Taxas da Comissão usam componentes pareados; passes observados iguais a zero
podem cobrir o campo, mas denominador zero mantém a taxa indisponível.

Rotação pode incluir a última observação anterior ao corte quando uma fixture
não consta no snapshot selecionado. Comissão aplica suas fronteiras de
temporada; Relatórios exclui datas ausentes/posteriores à data da carreira.
Essas diferenças de universo são informadas, sem reescrever os consumidores.

## Validação de 02/12/2026

Carreira **1 / ARGILA / Plymouth**, temporada de índice **1**, snapshot **127**,
data **28/06/2026**, sequência **126**. Rota HTTP real em servidor efêmero com
`ApiHandler`, banco ativo aberto somente para leitura; não foi necessário
reiniciar o Atlas ou seu watcher.

| Evidência | Resultado observado |
| --- | --- |
| Universo | **69 fixtures** nas quatro frentes; **63 completos, 1 parcial, 0 sem vínculo, 5 ausentes**. Nenhum export elegível sem fixture identificada. |
| Chutes, passes e NPK-xG da equipe | **63/69** nas amostras correspondentes. Sem diferenças de universo, amostra ou valor nas quatro métricas comparáveis auditadas. |
| Posse do save | **8/69** nas quatro frentes; fonte própria, sem converter a ausência nos demais jogos em zero. |
| Precisão de passe da Comissão | Componentes pareados em **63** jogos; denominador de **9.292 passes**, distinto da quantidade de partidas. |
| Relatórios | **597 jogador/mês** com fontes discriminadas; **6.349** registros de denominadores mensais, **3.127** com /90 publicado. Nenhum campo observado sem referência ao catálogo nesse recorte. |
| Consulta completa | **15,515 s** em uma execução HTTP local; observação pontual, sem controle de cache, não benchmark frio/quente. Permanece sob demanda; linha de base e otimizações seguem PERF-01. |

Fixtures sem export elegível: `10988`, `1343`, `1486`, `1535`, `305786`.
Fixture parcial: `423357`. A conferência registra essas lacunas sem prometer
recuperação ou atribuir os acumulados da temporada a essas partidas.

Validação automatizada: **11 regressões novas Python** e **quatro frontend**.
A cópia isolada com somente DAD-05 sobre `6a6278f` passou **326 testes Windows**,
**320 Linux + seis skips de proteção Windows**, **34 frontend**, build
TypeScript estrito e paridade do bundle. Os testes incluem HTTP real efêmero,
carreira/corte inválidos, export futuro/de outra carreira, universo vazio,
fixtures históricas adicionais na Rotação, zeros, taxa com denominador zero,
CLI/Markdown, transação preexistente, flag ligada/desligada em fixture isolada,
precedência de MatchStats e descarte de respostas tardias na interface.
Na árvore compartilhada, incluindo trabalhos paralelos, passaram **351 testes
Python** e **36 frontend**, além de build/paridade e matriz do catálogo.

Evidências locais detalhadas: `artifacts/dad05/live-audit.json`,
`live-audit.md`, `live-summary.json` e `validation-manifest.json` (artefatos
ignorados pelo Git). Alterações paralelas de identidade/PlayStyles foram
preservadas. **Commit local seletivo do DAD-05; sem push ou nova CI remota nesta etapa.** A interface foi
validada por testes de renderização/eventos em DOM simulado; inspeção visual
real e aceite de jornadas mais amplas continuam em UX-01/02 e FUT-02.

[Backlog consolidado](backlog-consolidado.md) · [Catálogo](indicator-catalog.md)
