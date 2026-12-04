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
