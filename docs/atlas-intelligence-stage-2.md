# Atlas Intelligence · Etapa 2 · Relatórios no Sports MCP

**CT-03 verificado no recorte técnico da etapa.** A execução local parte do PR #30 em `738881d`. A Comissão continua com o pacote fixo da Etapa 1. A investigação durante a sessão depende da [Etapa 3](atlas-intelligence-implementation-plan.md#etapa-3).

## Decisão

O [catálogo Evolution](../scripts/atlas_sports_knowledge.py) ganhou uma operação de grupo, [get_sporting_report](sports-mcp/response-contract.md#relatorios-nativos). Ampliar `get_player_analysis` para grupos conflitaria com seu uso em sessões vinculadas a um único jogador. O [leitor](../scripts/atlas_sports_reports.py) usa os geradores da tela e os exportadores Markdown. O gerador de desempenho passou a conferir também a carreira da partida. Um vínculo inconsistente com outra carreira ficou de fora no teste controlado.

## Evidência de equivalência

ARGILA H, época 2, carreira 1, Plymouth Argyle 1929, temporada 2, snapshot 184, 01/01/2027 no jogo. O [ensaio de CT-03](../tests/qualify_intelligence_reports.py) invocou as rotas que alimentam a tela e o exportador, em leitura imutável do H existente. A comparação usa o JSON sem aliases, ocultação personalizada, modelo financeiro ou leitura de save externo. A identidade dos arquivos, tamanho, data de modificação e geração permaneceram iguais. Em conferência separada, as funções reais `temporalSquad` e `attributeComparisonMarkup` renderizaram as amostras de Robertson no ambiente de testes do frontend, sem abrir o navegador.

| Seleção e amostra | JSON da tela | Markdown | Sports MCP |
| --- | --- | --- | --- |
| Desempenho, `month=2026-12` | 8 jogos, 7 exports, 57 jogadores | Igualdade integral do texto reconstituído | 124 itens em 26 páginas de `full`, 52 blocos em 8 páginas de texto. Cobertura parcial |
| Alex Robertson, 259677, dezembro | 402 min, média 7,71 em 7 jogos com nota, 6 detalhados | 402 min, 7,7 (7), 6 exports. O texto arredonda a nota para uma casa decimal | Mesmos valores e amostras do JSON. A nota do relatório mensal segue a média aritmética |
| Atributos, `scope=season`, dezembro | 57 jogadores. Para Robertson, GER 71 → 74 na temporada e 73 → 74 em dezembro | Busca `259677`, linhas de GER com +3 e +1. Texto igual após retirar o bloco privado | 57 registros em 9 páginas de `players`. Em `player_months`, +1 entre os cortes 169 de 29/11 e 183 de 29/12. O cadastro segue no 184 |
| Desempenho, semestre civil 2 | 33 jogos de julho a dezembro, 30 exports | A exportação usa o intervalo dos meses incluídos | Métricas e cobertura do semestre iguais às da rota. Julho–outubro unido a setembro–dezembro trouxe exatamente as mesmas 33 partidas do intervalo julho–dezembro |
| Janeiro de 2027 | Mês parcial sem partida concluída no corte | Sem relatório mensal de partida disponível | `empty` com aviso, sem inventar atuações ou notas |

Os testes controlados exercitam revisão alterada entre páginas, troca de consulta com o mesmo cursor, recibos com filtros adulterados, autorização de contratos em ambos os formatos e isolamento de jogador. O ensaio real revalidou a última referência de cada consulta com itens e conferiu o limite de resposta em cada página. Em outro ensaio pelo transporte stdio, a temporada inteira retornou 437 itens estruturados de desempenho e 248 de atributos profissionais. As duas exportações foram percorridas até o último bloco.

## Evidências para a janela

| Fonte | O que se pode afirmar no corte 184 | Limite |
| --- | --- | --- |
| `get_current_squad`, `get_match_statistics`, `player_months` | Robertson atuou em CAM em dezembro. A folha padrão ativa gravada tem CAM, função `playmaker` e foco `roaming` | A posição observada não comprova a instrução usada em cada partida |
| `get_player_profile(section=feet)` | Robertson tem `preferred_foot_id=1` e `weak_foot=5` | O primeiro é o identificador do lado preferido. O segundo mede a perna ruim. Campo ausente continua nulo |
| `get_youth_squad` e atributos de `youth` | A inscrição de Mauro Mbandi não traz idade. O relatório de atributos encontra 17 anos no cadastro | Elegibilidade para promoção imediata continua sem comprovação |
| `list_matches` e detalhes da partida | Calendário e placar têm disponibilidade própria, conforme os [controles da Etapa 1](atlas-intelligence-stage-1.md) | Uma data agendada não comprova resultado |
| `get_transfer_history` | Para Taylor Allen, o registro detectado em 01/01/2027 traz data efetiva de 31/08/2026. A consulta no 137 ficou vazia | Não transportar o conhecimento posterior para agosto. Valores de negociação ficam fora dessa leitura |

## Reprodução

Com o Atlas parado, sem escritor ou arquivos auxiliares ativos, executar no H existente. O ensaio é específico do snapshot 184 de ARGILA e emite JSON em saída padrão.

```powershell
.venv/Scripts/python.exe -B -m tests.qualify_intelligence_reports --authority <diretorio-da-autoridade-H-de-ARGILA>
.venv/Scripts/python.exe -B -m unittest tests.test_atlas_sports_knowledge tests.test_atlas_sports_mcp tests.test_monthly_reports tests.test_monthly_report_api tests.test_semester_report tests.test_semester_report_api tests.test_player_attribute_reports
node --test frontend/tests/selection.test.cjs
```

No snapshot 137, a exportação do segundo semestre parcial indicou julho a dezembro e coincidiu integralmente com o Markdown nativo do intervalo, em 40 blocos.

O arquivo local `artifacts/intelligence-stage2-184-20261223-183005.json` preserva os parâmetros, amostras e recibos. SHA-256 `3077b9d7f3aa0bf9353abfb4c0393eb0cfba5a84ef6a41d7254f056ba223ef10`. A rodada ampliada passou em 158 testes Python e 196 testes do frontend.
