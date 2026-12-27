# Atlas Intelligence · Etapa 4 · Conversa sobre a janela

Entrega experimental do [PR #30](https://github.com/oalangomes/Project_Atlas_Tracker/pull/30). O fluxo conversacional está implementado. O aceite esportivo do [CU-03](atlas-intelligence-use-cases.md#cu-03) permanece pendente.

## Uso pela Comissão Técnica

1. Abra **Comissão Técnica → Conversar com a Comissão**. Confira clube, temporada, data e snapshot. Escolha o modelo local e envie a pergunta. O histórico mostra a fila e permite cancelar ou abrir o parecer concluído.
2. Em uma edição, use **Continuar neste corte**. Selecione pergunta, correção ou prioridade e escreva a mensagem. Cada resposta gera outra edição. **Abrir edição anterior** recupera o parecer que ela revisou. Para mudar de corte, inicie outra conversa ou selecione **Retrospectiva**.
3. Em **Consultar evidências**, confira achados, referências, revisão e parâmetros. **Abrir fonte no Atlas** usa o snapshot e o filtro da consulta quando há uma tela nativa correspondente. Voltar restaura o seletor e reabre a edição. O Markdown registra fontes e vínculos.
4. Use **Confirmar minha decisão** para registrar a escolha esportiva. A revisão editorial tem formulário próprio. A decisão fica associada à edição local, com a data da confirmação.
5. Para a retrospectiva, escolha a edição original e um corte posterior da mesma carreira, clube e temporada. A edição apresenta trechos do parecer original, a decisão expressamente confirmada quando houver, e as observações do corte posterior. O dossiê com pacote fixo continua acessível pelo seletor de especialista.

## Contrato e arquitetura

O [serviço](../atlas/intelligence.py) continua responsável pelo escopo e pela fila. O OpenCode executa uma sessão por turno com o modelo selecionado. O [adaptador de investigação](../atlas/intelligence_investigation.py) expõe leituras dos grupos de adequação já calculados pelo Atlas, partidas do clube por mês, busca nominal, pé dominante e perna ruim, e inscrição de um atleta na academia ou no plantel. Uma opção em dois grupos não demonstra cobertura simultânea. Idade e inscrição da base não comprovam elegibilidade. Mercado e orçamento dependem de fonte autorizada.

O POST local em `/api/intelligence` reaproveita `career_id`, `snapshot_id`, `agent: "commission"`, `model` e `question`. `turn_kind` habilita a conversa. `question` pode iniciar ou continuar. `observation` e `preference` exigem `previous_id`. `retrospective` exige a edição anterior e `outcome_snapshot_id`, mantendo o snapshot original em `snapshot_id`. A confirmação usa `POST /api/intelligence/{id}/decision` com `career_id` e `text`. Aprovação e recusa editorial usam a rota existente.

O encadeamento suporta até oito turnos por caminho. A continuidade exige o mesmo corte e exclui edições reprovadas. As falas do treinador e os trechos anteriores chegam ao modelo com autoria e estado editorial. Cada turno consulta e valida seus próprios fatos. Uma seção qualitativa cita os achados que a sustentam. O Atlas permite inserir o nome da entidade pelo marcador da referência e publica valores, comparações e exposição no bloco factual. O revisor avalia a coerência esportiva e a suficiência das fontes.

Na retrospectiva, o contexto registra os dois cortes e suas revisões. O ID e o hash vinculam o parecer original. Apenas as consultas ao corte posterior emitem novos achados na edição retrospectiva. O substituto H/137 sustenta a leitura no corte escolhido para o ensaio. O instante da decisão histórica original continua sem comprovação.

O histórico local sustenta a continuidade explícita mesmo quando o ai-memory está indisponível. Somente o parecer com aprovação editorial pode ser publicado na memória pelo fluxo existente. A confirmação do treinador permanece local. A recuperação autônoma entre épocas integra a Etapa 8.

## Evidência e limites do aceite

Os testes sintéticos exercitam os vínculos entre edições, revisão e recusa, confirmação separada, navegação a outro corte e retorno, referências por afirmação, retrospectiva com duas datas e reabertura após reinício. Os controles anteriores de mudança de revisão, orçamento de ferramentas, cancelamento, timeout e acesso restrito continuam na suíte.

Em ARGILA H, época 2, a leitura de inscrições confirmou Mbandi como RB da academia no corte 137 de 30/08/2026 e no 184 de 01/01/2027. Allen consta como CB do profissional no 184. A autoridade permaneceu na época 2. São registros de inscrição no Plymouth, com alcance limitado a esses cortes.

Na primeira rodada com H ativo, a conversa em 137 e 187 parou em `revision_changed` antes da inferência. O catálogo do head anterior do PR #30 devolveu o mesmo erro nesses cortes. A presença de WAL, por si só, não explica a recusa. A [estabilização no Luna](atlas-intelligence-estabilizacao-luna.md) documenta a gravação vazia do indexador, as condições do leitor e a nova rodada. Para repetir com o Atlas e o watcher ativos, use o [executor online](atlas-intelligence-homologacao-luna-etapas-2-3-4.md#atlas-ativo-no-luna).

Para repetir a sequência com o H existente em repouso, use um novo arquivo de evidência fora da autoridade. O qualificador recusa bancos com arquivos auxiliares ativos. As edições do ensaio ficam isoladas, com ai-memory desativado.

```powershell
$saida = Join-Path $env:TEMP ('atlas-intelligence-etapa4-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.json')
.venv/Scripts/python.exe -B -m tests.qualify_intelligence_investigation --case window --authority "$env:LOCALAPPDATA/ProjectAtlasTracker/workspaces/ws_f5151a33099c" --opencode .tools/windows/opencode-2.4.6/opencode.exe --model qwen3.5:9b --output $saida
.venv/Scripts/python.exe -B -m unittest tests.test_intelligence_investigation tests.test_intelligence tests.test_intelligence_context tests.test_intelligence_engine tests.test_atlas_sports_knowledge tests.test_atlas_sports_mcp
```

Confronte o artefato com a [referência de H/137](atlas-intelligence-stage-1.md#comparação-para-a-mesma-pergunta) e aplique os sete critérios do CU-03. A execução técnica e o aceite esportivo têm registros próprios.
