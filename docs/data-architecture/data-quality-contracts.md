# Qualidade e semântica dos valores

O Atlas já valida identidade, presença de arquivos, algumas faixas e o estado de export. Catálogo, DAD-05, diagnóstico, recibos de derivados e provas do MCP cobrem aspectos complementares. O catálogo define indicadores, a cobertura mede a disponibilidade no recorte, e o diagnóstico informa o estado de uma captura. Um pacote válido ou completo ainda pode deixar campos ausentes. [Validador de snapshots](../../atlas/manifest.py) · [Validador MatchStats](../../atlas/match_stats_importer.py#L105) · [Cobertura](../coverage-audit.md) · [Evidência MCP](../../scripts/atlas_sports_mcp.py#L108)

## Contrato de referência por campo

| Dimensão | Regra proposta | Evidência atual e lacuna |
| --- | --- | --- |
| Identidade e tipo | Definir ID estável do campo, sujeito, granularidade, tipo, domínio aceitável, timezone quando houver e unidade explícita. | DDL e catálogo cobrem parte do escopo. Campos de JSON e origem binária exigem definição e testes por versão. |
| Obrigatoriedade | Diferenciar chave imprescindível, valor obrigatório por capacidade declarada e valor opcional. | Snapshot rejeita certas identidades e gera avisos de faixa. Parte das normalizações descarta o motivo original. |
| Natureza e origem | Identificar observado, derivado exato, estimado, inferido por regra, inferido por IA, inserido pelo usuário e indisponível. Identificar fonte primária e método de aquisição em atributos próprios. | `origin`, `evidence_kind`, `operativeSource` e `stats_origin` existem em projeções específicas. O significado de tags como `performance_source=observed` precisa ser preservado no contexto do produtor. |
| Ausência e validade | Distinguir campo ausente, quebra de validação, origem incompatível, falta de vínculo, cobertura parcial e valor zero observado. | DAD-05 e MatchStats preservam parte desses estados. Defaults e coerção podem mesclar ausência e falso, como em MVP tipado. |
| Cobertura | Identificar numerador coberto, universo de referência e janela. Taxas trazem seus componentes, denominador e motivo quando suprimidas. | Métricas da Comissão, Relatórios, Comparação e cobertura do MCP têm amostras distintas. [DAD-05](../coverage-audit.md) |
| Tempo, atualização e revisão | Registrar data da observação, disponibilidade, corte solicitado, corte fonte e revisão. Evidência supersedida mantém identidade no histórico. | Snapshots, exports e MCP cobrem partes desse contrato. Uma época de geração também precisa ser distinguida da revisão de uma resposta. |
| Produção e confiança | Informar parser/transformação/modelo, versão, insumos e confiança quando definida/calibrada. Indicar limitações observadas de origem e método. | Recibos, catálogo e modelos versionam seus próprios cálculos. Não há envelope transversal de confiança e lineage por campo. |

## Exemplos de aceite

| Campo | Expectativa de um consumidor |
| --- | --- |
| `player.potential` | Se houver observação elegível, publicar pontos do snapshot com origem e identidade temporal. Se houver projeção da base, expor como outro valor, com produtor e evidências. Quando ausente, emitir indisponibilidade com motivo, sem preencher com projeção ou zero. [Base](../../atlas/youth_trajectory.py) · [MCP](../../scripts/atlas_sports_mcp.py#L277) |
| `wage.currentObserved` e `wage.market` | Em contrato de 11.500 por semana, preservar fonte do valor observado. Em falta de contrato, a estimativa pode aparecer no espaço de exibição com natureza explícita. Moeda e periodicidade precisam ser legíveis para exportadores e agentes. [Perfil financeiro](../../atlas/player_finance.py#L521) |
| `fixture.score` | Em Hub elegível, preservar capture ID, corte-base e origem transitória. Após confirmação, devolver a observação do snapshot quando elegível. Um placar de 0 a 0 exige observação concluída, como qualquer outro placar. [View](../../atlas/db.py#L348) · [MCP](../../scripts/atlas_sports_mcp.py#L193) |
| `match.team.npk_expected_goals` e `match.team.xg` | MatchStats pode fornecer NPK-xG e recuperação parcial fornecer xG. Publicar as unidades e origem com IDs de métrica distintos. O agregado estrito só usa a população elegível do campo. [Contrato MCP](../../scripts/atlas_sports_mcp.py#L238) · [Catálogo](../indicator-catalog.md) |
| `pass_accuracy_pct` e `shots_per90` | Zero observado participa da amostra. Denominador zero ou ausente mantém taxa indisponível. Informar população e minutos aceitos. Um percentual nunca vira média direta de percentuais de partidas. [Agregação](../../atlas/match_stats.py#L224) · [DAD-05](../coverage-audit.md) |
| `club.profitability` | Valor fora de 1–10 preservado no bruto e com aviso. Cálculo do controle salarial EA fica indisponível. Contrato observado e estimativa Atlas continuam avaliáveis conforme suas entradas. [Caso H-168](../evidence-index.md#operação-no-workspace) · [Regra](../../atlas/financial.py#L310) |

Para OpenCode, a apresentação pode exigir que fatos esportivos indiquem fonte e referência revalidável, e que números calculados ou inferidos usem rótulo de natureza e qualidade do item. Em revisão divergente, a consulta deve recompor a evidência ou declarar indisponibilidade. A memória deve guardar interpretações com escopo, revisão e referências, aplicar limite temporal e respeitar a política de supersessão. O mecanismo pode ser validado offline com itens das ferramentas existentes e exemplos de falta de campo, corte errado, geração substituída e export parcial. [Superfície atual](consumer-dependencies.md#sports-mcp-e-opencode) · [Política e roadmap](../atlas-agentic-intelligence.md)
## FieldObservation e metadados existentes

`FieldObservation` é um contrato conceitual de leitura por campo. O consumidor resolve metadados autoritativos na origem ou no contexto da sessão. Identificadores e hashes mantêm seus namespaces. O campo derivado tem dependências explícitas quando o produtor já as registra.

| Elemento | Disponibilidade hoje | Fonte ou regra de preenchimento |
| --- | --- | --- |
| `field_id` | Disponível parcialmente | IDs do catálogo e `metric_id` do MCP. Coluna física ou chave CSV pode ser o localizador de origem. |
| `entity_id` | Disponível parcialmente | ID nativo com escopo, PK de fixture, chave de observação e encarnação quando resolvida. Identidade longitudinal entre jogos está ausente. |
| `value` | Já disponível | Valor tipado ou nulo, na granularidade definida pelo produtor. |
| `source_type` | Disponível parcialmente | Snapshot, Hub, MatchStats, save e entrada manual têm caminhos persistidos. `origin` e `stats_origin` classificam algumas projeções. API externa só recebe este rótulo quando comprovada como fonte primária. |
| `source_artifact_id` | Disponível parcialmente | ID externo/hash do snapshot, export/capture ID do MatchStats, capture ID/hash do Hub, hash de bloco no save e hash de recibo no derivado. API ou transporte pode carregar referência para esses IDs. |
| `source_record_locator` | Disponível parcialmente | Snapshot/arquivo/chave, export/jogador/lado, Hub/captura/jogador/competição, fixture e hash MXIF/MFLP, ou dependência registrada. Offset de save e linha de CSV nem sempre são persistidos. |
| `acquisition_method` | Disponível parcialmente | O produtor informa pelo seu contrato como adquiriu o valor. Snapshot, MatchStats e totais Hub fazem parsing de CSV; recibos/auxiliares podem usar JSON; save usa leitura binária; a aquisição anterior ao CSV pode ser observação de runtime. O transporte HTTP pode servir como nova aquisição para o agente. |
| `value_nature` | Disponível parcialmente | O envelope atual do Sports MCP usa `evidence_kind`. Contrato mínimo usa `observed`, `derived`, `estimated`, `inferred`, `unknown`. Entrada manual tem autoria em `source_type` e natureza conforme a prova. Nulo tem qualidade e motivo separados. |
| `unit`, `original_unit` e `transformation` | Disponível parcialmente | Unidade canônica no catálogo/MCP para métricas cobertas. Registre conversão, normalização e fórmula quando conhecidas. Unidade original permanece ausente onde o produtor não a comprova. |
| `transformation_version` | Disponível parcialmente | Revisão de leitor binário onde persistida, versão de métrica e versões de contrato/entrada em recibos. **Não aplicável** se o valor não passou pela transformação em questão. |
| `producer_version` | Disponível parcialmente | Versão do exportador no manifesto ou em metadados MatchStats, revisão de leitor quando informada e versão de modelo nos recibos. Um lote Hub tem identidade e hash, sem versão por célula. |
| `workspace_id`, `epoch_id` | Disponível parcialmente | Perfil e registro de autoridade. O MCP informa o workspace declarado. A época vem da validação da sessão local, sem inferência a partir do hash. **Não aplicável** para arquivo sem autoridade registrada. |
| `career_id`, `snapshot_id`, `cut` | Já disponível no leitor escopado | Carreira e snapshot na seleção, com sequência para ordem e teto temporal. Um valor pode ter corte-fonte anterior distinto do corte solicitado. |
| `revision` | Disponível parcialmente | Hashes por artefato, versão dos recibos e `source_revision` da resposta MCP. Cada revisão responde a uma camada e granularidade. |
| `observed_at`, `acquired_at` | Disponível parcialmente | Data da carreira/timestamp do artefato e `imported_at` no snapshot e no export quando disponível. Tempo efetivo de observação e tempo de aquisição podem divergir. |
| `quality_status` e `absence_reason` | Disponível parcialmente | Cobertura e motivo em diagnóstico e fontes específicas. Completude do lote, validade do valor e regra de apresentação são independentes. Status ausente quando o leitor não informa o motivo. |
| `coverage` e `limitations` | Disponível parcialmente | Catálogo, DAD-05, denominadores, provas e limites devolvidos pelo MCP. Confiança quantitativa só quando calibrada. |
| Registro transversal e histórico por valor | Ausente | O contrato usa referências existentes. Uma estrutura física comum fica fora deste incremento. |

[Snapshot](../../atlas/importer.py#L273) · [MatchStats](../../atlas/match_stats_importer.py#L288) · [Hub](../../atlas/hub_season_stats.py#L102) · [Save](../../atlas/fc26_save_possession.py#L166) · [Recibos](../../atlas/derived_receipts.py) · [MCP](../../scripts/atlas_sports_mcp.py#L108)

## Campos críticos

| Família | Como preservar significado e natureza |
| --- | --- |
| Nome, EA Player ID, encarnação e observação | Nome é o rótulo observado no corte. EA ID identifica a origem no namespace aplicável. Encarnação usa regras de continuidade de identidade e é inferida a partir de evidências; se não há estado profissional no corte, a encarnação não substitui a observação. Use a chave de observação e a de histórico nos seus respectivos escopos. [Contrato Hub](hub-overlay-identity-contract.md) |
| Clube atual, representado, histórico e referência | Clube atual é o clube observado no cadastro profissional daquele corte. Representado é a partição de equipe do acumulado. Clube histórico vem de observação anterior ou evento com data/intervalo e natureza próprios. Clube de referência fornece cadastro e rótulo; não atesta alocação esportiva. [Inventário](database-inventory.md#topologia-do-domínio) |
| Jogos, gols e assistências | Contagens observadas por fonte e população. Total do Hub é por jogador, clube representado e competição. Gols e assistências calculados por soma ou delta são derivados com regra e denominador. Ausência continua nula. |
| Minutos e nota média | Minutos da atuação cumprem a fonte e a janela informadas, com unidade minuto. Nota extraída por partida ou média importada é observada naquela fonte. Média ponderada no Atlas é derivada e inclui o universo de partidas com nota válida. [Catálogo](../indicator-catalog.md) |
| xG e xA | Identidade da métrica e produtor acompanham o valor. xG sem pênaltis, xG total, xA e uma estimativa Atlas a partir de outras entradas têm semânticas distintas. Os valores exportados são observados no artefato, com sua origem modelada no jogo. Agregações do Atlas são derivadas; marcar parcialidade do save. [Evidência](../../atlas/metric_evidence.py) |
| Salário e valor de mercado | Salário contratual é observado, com periodicidade e moeda apenas quando comprovadas. Referência salarial EA é saída estimada do modelo de controle legado. Estimativa Atlas tem fórmula e produtor próprios. Valor de mercado carregado de artefato exige prova de origem e unidade. Valor produzido por modelo é estimado. Taxa observada de transferência é valor de transação. [Salário e mercado](../../atlas/player_finance.py) · [EA legado](../../atlas/financial.py) |
| Atributo e potencial | Atributo/potencial extraído é observado em pontos. Potencial estimado por modelo e potencial inferido de sinais incompletos requerem método e proveniência próprios. O Atlas só os apresenta quando existir produtor ou prova, e mantém nulos observados separados das projeções. [Dicionário](data-dictionary.md) |

## Exposição gradual no Sports MCP e OpenCode

O leitor e as seis ferramentas atuais mantêm o contrato existente. O contexto da sessão local pode registrar workspace, carreira, época publicada e teto, com corte solicitado e revisão observada em cada resposta. A proposta de adaptação usa os itens atuais para origem, natureza, qualidade e cobertura. Limitações e provas seguem o recorte consultado. Campos ausentes nessa superfície permanecem indisponíveis até obter prova em outra fonte autorizada. Adicionar uma representação negociada em outro incremento preserva clientes da versão atual. [Mapa das ferramentas](consumer-dependencies.md#sports-mcp-e-opencode)

O piloto OpenCode pode avançar em processo local somente leitura, com as seis ferramentas existentes, arquivo publicado verificado, carreira/corte/revisão fixados e permissões explícitas. A autorização para conexão externa e a homologação do piloto são etapas próprias. A ausência de evidência no corte e a supersessão precisam ser exercitadas no piloto. [Roadmap](../roadmap.md#próximas-frentes)
