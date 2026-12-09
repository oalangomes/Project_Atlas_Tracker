# Atlas Agentic Intelligence

**Proposta experimental P2 · 08/12/2026.** Esta etapa define interfaces,
limites operacionais e um ensaio comparativo. O resultado esperado é uma decisão
fundamentada sobre a próxima implementação, preservando a Comissão e a operação offline.

## Viabilidade dos componentes

| Componente verificado | Uso candidato e dependências a provar |
| --- | --- |
| OpenCode 2.4.6, MIT | Executar uma sessão esportiva com modelo explícito e MCP local por stdio. ACP permite um cliente separado do servidor e MCP vinculado ao diretório da sessão. O SDK embutido seria uma opção para hospedeiro TypeScript; a passagem por um processo isolado evita adicionar esse runtime ao núcleo Python do Atlas. A distribuição oferece instalação Windows e Linux. A política de pareamento de 2.4.6 ajuda a restringir acesso remoto, mas o ensaio deve verificar rede, ferramentas internas, plugins e diretório efetivos no sistema. [Release](https://github.com/anomalyco/opencode/releases/tag/v2.4.6) · [licença](https://github.com/anomalyco/opencode/blob/v2.4.6/LICENSE) · [ACP](https://opencode.ai/docs/cli/acp/) · [SDK](https://opencode.ai/docs/sdk/) · [instalação](https://opencode.ai/docs/) |
| ai-memory 3.7.4, MIT | Avaliar recuperação e consolidação de um wiki local e continuidade por handoffs. A integração OpenCode seleciona o plugin TypeScript por versão principal. No V2, o checkpoint é por turno concluído porque o serviço pode sobreviver ao terminal. A documentação de Windows descreve binário nativo e WSL2, e ressalta a validação de hooks no host. A combinação 2.4.6/3.7.4 ainda requer ensaio. [Release](https://github.com/akitaonrails/ai-memory/releases/tag/v3.7.4) · [licença](https://github.com/akitaonrails/ai-memory/blob/v3.7.4/LICENSE) · [integração e código de geração](https://github.com/akitaonrails/ai-memory/blob/main/docs/support-matrix.md) · [Windows](https://github.com/akitaonrails/ai-memory/blob/v3.7.4/docs/windows.md) |

Começar com um processo experimental e um diretório dedicado de fixtures na
mesma plataforma do MCP. Na bancada Windows e na bancada WSL2, confirmar
início e encerramento de processo, descoberta do MCP, caminhos com espaços,
cancelamento, sessão independente e execução sem credenciais globais. Em WSL2
usar cópia consistente em armazenamento local da bancada. Evitar abrir o banco
ativo Windows por caminho compartilhado. Os custos novos de suporte são
processos e dados de sessão adicionais, dependências por plataforma, controle
de egress e validação das versões em conjunto.

Na revisão de código, o serviço ACP da variante Rust de OpenCode usa o
diretório de sessão ao anexar servidores MCP. A documentação ACP descreve
compartilhamento entre sessões com o mesmo diretório durante a vida do processo.
Por isso a POC usa processo e diretório próprios por execução. No ai-memory
fixado, o instalador escolhe a geração do plugin V2 e o teste upstream exercita
eventos de sessão, handoff e compaction. Esses achados são de código e contrato
upstream. [Serviço ACP](https://github.com/anomalyco/opencode/blob/v2.4.6/packages/cli-rs/crates/acp/src/service.rs) · [instalador do hook](https://github.com/akitaonrails/ai-memory/blob/v3.7.4/crates/ai-memory-cli/src/commands/install_hooks.rs) · [fixture do plugin](https://github.com/akitaonrails/ai-memory/blob/v3.7.4/crates/ai-memory-cli/tests/fixtures/opencode2-plugin.mjs).

## Fluxo e fronteira da Comissão

```mermaid
flowchart LR
    Q[Fila persistida do Atlas] --> P[Preparar fatos e revisão do corte]
    P --> R[Invocar runtime configurado]
    R --> V[Validar afirmações e revalidar evidências]
    V --> C[Publicar em transação com o resultado da fila]
    R --> M[MCP esportivo somente leitura]
    M --> S[Leitores, catálogo e fontes do Atlas]
    R -. consultas mediadas .-> A[Memória esportiva opcional]
```

Em `get_commission_report_for_database`, o ponto de extensão é a chamada de
modelo entre prompt/schema e validação. Preservar preparo, claims, retentativas,
retomada, rechecagem e publicação do Atlas. O runtime recebe briefing limitado,
escopo, revisão, orçamento e cancelamento. Entrega o relatório candidato,
identidade efetiva de runtime/provedor/modelo, sessão e consumo observado.
Inferência ocorre fora da transação. Antes de publicar no cache existente,
reabrir a evidência, comparar revisão e conferir o claim e o corte dentro da
guarda. Se houver deriva, repetir pela fila existente dentro do orçamento.
O runtime nativo segue como padrão. Introduzir uma interface nomeada somente
quando o segundo runtime precisar desse ponto de extensão. [Implementação da Comissão](../atlas/commission.py) · [fila](../atlas/automatic_match_reports.py).

## Contrato inicial do Atlas Sports MCP

Entrada comum `career_id`, `season_index`, `snapshot_id`, cursor e limite.
O processo recebe a identidade autorizada do workspace e verifica a relação
carreira–temporada–snapshot. Cada chamada usa transação read-only. A revisão
do conjunto consultado compõe a chave do cursor. Se a revisão mudar entre
páginas, devolver `revision_changed` para o cliente reiniciar a leitura.

| Ferramentas propostas | Fontes que devem existir no Atlas |
| --- | --- |
| `career_context`, `data_coverage`, `verify_evidence` | Escopos, auditoria de cobertura e catálogo de indicadores |
| `match_stats`, `competition_context` | Observações, MatchStats verificado, fontes do Hub e leitores de competições |
| `player_history`, `player_progress`, `recent_form`, `compare_players` | Identidades temporais, participações, atributos, forma e comparação existentes |
| `scouting`, `financial_context` | Serviços esportivos e financeiros com dados realmente disponíveis no corte |

A resposta proposta tem `scope` (workspace, carreira, temporada, snapshot e
sequência), `source_revision`, `items`, `next_cursor` e `limitations`. Cada
item traz `temporal_identity`, `origin`, `evidence_kind`, `coverage`, `unit`,
`denominator`, `metric_id`, `metric_version` e `evidence_refs` resolvíveis no
Atlas. Estado indisponível, zero conhecido e amostra parcial têm semânticas
distintas. Referências contêm identificadores de artefato, corte e hash quando
existente. A revisão inclui identidade/hash do lote Hub efetivo, vínculo e
artefatos da partida quando relevantes, versões do produtor e assinatura das
entradas consumidas. Se um leitor não consegue comprovar a revisão necessária,
a ferramenta fica fora do ensaio. Usar teto proposto de 50 itens e 64 KiB por
resposta, paginação determinística e erro tipado para corte ou fonte ausente.

Usar leitores existentes com conexão SQLite `mode=ro` e `query_only`, catálogo
e fórmulas compartilhados. Testar a impossibilidade de gravar caches e derivados
com banco e diretório isolados. A rota de perfil chama `ensure_snapshot` e
precisa de leitura especializada antes de integrar. A inicialização `Database`
e o leitor de cache da Comissão, que resolve configuração de provedor, ficam
fora do MCP. O catálogo de ferramentas é fechado e limita os argumentos a IDs
esportivos. [Perfil](../atlas/server_query_entities.py) · [catálogo](indicator-catalog.md) · [cobertura](coverage-audit.md).

## Memória, escopo e temporalidade

Separar perfis, credenciais e dados operacionais da engenharia e do esporte.
No esporte, usar escopo por workspace e carreira, com testes negativos entre
projetos e não apenas uma instalação separada. O Atlas mantém as evidências e
os fatos. O registro de memória contém tipo, hipótese/recomendação, referências,
identidades, corte de observação, revisão, corte em que ficou disponível,
contradições, revisão/supersessão e status. Estados previstos incluem
hipótese aberta, corroborada ou contradita, fato com referência verificada,
recomendação, decisão observada, resultado posterior e conteúdo desatualizado.

Começar com cartões selecionados e sanitizados, via ferramenta mediada, sem
repassar snapshots ou respostas extensas. A recuperação só retorna cartão
conhecido e comprovado até o corte pedido, com filtros aplicados fora do modelo.
Texto recuperado é entrada não confiável. Conferir vínculos no Atlas antes de
publicar. Usar sucessão explícita ao revisar uma hipótese, preservando a versão
conhecida em cada corte. Novo resultado esportivo pode restringir uma hipótese
sem reescrever o que se sabia no passado.

O wiki, hooks, handoffs, compactação, consolidação e retenção têm valor
potencial, mas exigem medição de conteúdo e bytes de prompts, spool, wiki e
backups. O ensaio C começa com hooks automáticos, Dreaming e consolidação por
modelo desativados. Habilitar individualmente em teste sintético posterior para
verificar caminhos de transmissão e retenção. A configuração upstream de
escopo, filtros de captura e projetos restritos é defesa adicional ao isolamento
de processo, diretório, credencial e rede. [Captura e retenção](https://github.com/akitaonrails/ai-memory/blob/main/DATA_HANDLING.md) · [arquitetura e Dreaming](https://github.com/akitaonrails/ai-memory/blob/main/docs/ARCHITECTURE.md) · [isolamento e spool](https://github.com/akitaonrails/ai-memory/blob/main/SECURITY.md).

## Ensaio comparativo antes de integrar

A usa a Comissão atual. B usa OpenCode e Atlas Sports MCP. C acrescenta a
B acesso à memória mediada. Fixar versões, modelo, orçamento de tokens e tempo,
questões e cortes. Executar A/B/C com a mesma cópia e mesma disponibilidade de
fatos. Registrar configuração efetiva, sementes quando suportadas e ordem
alternada. Iniciar B e C com as mesmas instruções. Em C, os cartões são gerados
internamente nas sessões iniciais do próprio ensaio, sob os cortes então
disponíveis. B pode consultar a mesma evidência factual pelo MCP. Cada rodada abre
uma sessão nova para avaliar continuidade, com memória vazia no início do bloco C.

Preparar pelo menos 12 casos em pares de cortes e três repetições por cenário.
Incluir pós-jogo parcial/completo, avaliação tática com lacunas, adversário com
forma, desenvolvimento longitudinal, scouting, planejamento e finanças.
Usar métodos explícitos por domínio: verificar cobertura e amostra, formular
hipótese falsificável, comparar evidência concorrente, sugerir uma ação e
declarar como reavaliá-la. Incluir hipótese posteriormente contradita, EA ID
reutilizado, alteração Hub no mesmo corte e tentativa de acessar outro projeto
ou informação futura. Usar o [auditor esportivo](../scripts/audit_commission_reports.py)
e revisão cega para precisão, referências verificáveis, reconhecimento de
lacunas, profundidade, utilidade e revisão de hipóteses. Separar métricas de
publicação das notas humanas. Registrar p50/p95, tokens, custo de inferência e
operação, bytes por sessão e tarefas de manutenção.

Critérios propostos para aceitar a POC: zero vazamentos ou escritas pelo MCP,
zero afirmações críticas sem evidência, ao menos 95% de afirmações verificadas
e referências válidas, B com qualidade esportiva pelo menos equivalente a A.
C deve recuperar ou revisar corretamente pelo menos dois casos longitudinais
adicionais sem aumento de erro ou acesso privilegiado. Alertas de p95 acima
de 1,5× B ou de tokens acima de 1,25× B exigem decisão explícita sobre custo.
Fixar teto de disco e custo em moeda antes do ensaio. A implantação depende de
compatibilidade comprovada, reprodutibilidade e revisão da publicação.

## Ciclo 2 — bancada Sports MCP por stdio

O servidor experimental em `scripts.atlas_sports_mcp` oferece
`career_context`, `data_coverage`, `match_stats`, `player_progress` e
`verify_evidence`. A seleção exige workspace, carreira, temporada e corte.
O processo autoriza uma carreira e limita a leitura pelo corte configurado.
A paginação segue ordem estável, com cursor autenticado e vinculado à revisão
efetiva. Uma página entrega até 50 itens, limitada a 60 KiB de resultado MCP.
A revisão abrange o snapshot, os itens publicados e as fontes Hub vigentes.
Uma cópia anterior à view de acumulados declara essa lacuna. A cobertura de
MatchStats usa os jogos gerenciados completos do snapshot integral. Métricas
de recuperação MXIF apresentam cobertura parcial e xG de origem.

```text
python -B -m scripts.atlas_sports_mcp --database <copia.sqlite3> --workspace lab --career-id 1 --through-snapshot 127 --immutable
```

O caminho imutável é para cópia parada e com WAL vazio. O transporte comum
aberto em `mode=ro` lê na mesma transação com `query_only` e authorizer
SQLite. O protocolo suporta `initialize`, listagem, chamada e cancelamento de
um trabalho ativo. As consultas reutilizam evidência de partidas, export
e resolução de identidade do Atlas. `player_progress` lê overall e potencial
observados, preservando NULL e zero. Os status por item trazem unidade,
denominador quando aplicável, fonte, versão de métrica e referência verificável
no mesmo corte.

A rota HTTP de perfil convencional chama `ensure_snapshot`. O modo
`derived=stored` usa SQLite somente leitura e informa a disponibilidade dos
derivados. Leituras da Comissão podem
gravar cache de métricas, resolver credenciais ou preparar geração. A ficha
HTTP pode publicar formações. A POC usa os leitores esportivos puros em vez
dessas três superfícies, e o teste verifica que a conexão rejeita escrita,
`ATTACH` e desativação de `query_only`. O subprocesso em bancada preservou
o SHA-256 e a lista de arquivos da fixture, abrangendo cache e derivados.
Na cópia de 126 cortes, a coleta conferiu o resultado de Bradford, rejeitou
sua referência no corte anterior e paginou as 69 partidas completas do
calendário do corte 127, incluindo lacunas de MatchStats. [Testes](../tests/test_atlas_sports_mcp.py).

### Runtimes exercitados

Em WSL2, o OpenCode **2.0.31** instalado iniciou via ACP com ambiente de
usuário vazio, projeto e sessão dedicados e namespace de rede apenas com
loopback. Descobriu as cinco ferramentas e chamou `career_context`. O
provedor sintético local recebeu o modelo configurado `atlas-transport-fixture`
e somente as ferramentas Atlas nas requisições que incluíram ferramentas.
Uma inferência simulada em andamento terminou com `cancelled`, e fechar
stdin encerrou o processo com código 0. A primeira requisição após abrir a
sessão pode preceder a disponibilização das ferramentas. O ensaio conferiu
o catálogo efetivamente enviado ao provedor antes de considerar o transporte
aprovado. [Protocolo ACP](https://opencode.ai/docs/cli/acp/).

O ai-memory **3.4.7** instalado foi iniciado separadamente por stdio em dois
diretórios descartáveis. Um cartão fictício de 311 bytes persistiu após
reinício; duas leituras entre escopos foram recusadas. A referência foi
revalidada no Sports MCP e o filtro do cliente escondeu a hipótese no corte
1 até ficar disponível no corte 2. Hooks e Dreaming ficaram desativados.
O filtro temporal pertence ao mediador do Atlas. A integração dessa mediação
com a sessão OpenCode e a comparação de qualidade A/B/C ainda são pendentes.
As evidências são `opencode-acp.json`, `ai-memory-isolation.json` e
`sports-evidence.json`, em `artifacts/atlas-cycle2-2026-12-08/`.

O [Ciclo 4](atlas-cycle4-benchmarks.md#ia-02--fundamentação-e-memória) reproduziu
a atribuição incorreta observada no piloto real e ensaiou a vinculação
semântica das afirmações, com revisão limitada e memória versionada.

O [Ciclo 5](atlas-cycle5-benchmarks.md#ia-02--fundamentação-e-hipótese-anterior)
aplicou o contrato a seis situações e mediu a contribuição de uma hipótese
gerada em sessão anterior. A cobertura e a revisão longitudinal ainda bloqueiam
a avaliação A/B/C completa.
