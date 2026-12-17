# Compatibilidade entre FIFA e EA Sports FC

| Versão do jogo | Evidência disponível | Estado |
| --- | --- | --- |
| FIFA de gerações anteriores | O Atlas tem um modelo financeiro de legado EA e referência de cadastros. Esses componentes fornecem fórmulas ou dados auxiliares. A coleta não encontrou homologação de ingestão de carreira, fixture, export ou save de um FIFA anterior. | **NÃO VERIFICADO**. [Modelo EA](../../atlas/financial.py) · [Referência](../../atlas/reference.py) |
| EA Sports FC 24 | Sem corpus ou adapter homologado no recorte de código, contratos e testes examinados. | **NÃO VERIFICADO**. [Exportadores existentes](../exporter-operations.md) |
| EA Sports FC 25 | Mesma lacuna de corpus. A auditoria não conhece paridade de IDs, nomes, layouts e cobertura. | **NÃO VERIFICADO**. [Contrato existente](../../schemas/FC26_CareerTracker_Snapshot_Contract_v1.2.0.json) |
| EA Sports FC 26 | Manifesto 1.2.0, snapshot do AutoCapture 1.1.1 e MatchStats embutido 1.1.4 confirmados na amostra H-168. O snapshot avulso e o export de partida avulso têm versionamento próprio. Leitores de save e probes têm cobertura por campo e fixture. | **IMPLEMENTADO PARCIALMENTE** para o universo de formatos e capacidades FC26, com ingestão principal **IMPLEMENTADA**. [Evidência](source-lineage.md#exemplo-verificado-do-arquivo-ao-consumidor) · [Operação](../exporter-operations.md) · [Paridade de save](../../atlas/save_field_parity.py) |
| EA Sports FC 27 e versões futuras | Formato, acesso e semântica dependem de evidência quando disponíveis. | **NÃO VERIFICADO**. |

Versão do jogo/build/plataforma, versão do Lua, versão do manifesto, revisão de leitor, modelo de cálculo e versão do SQLite Atlas devem ter identidades distintas. Aceitação de versões MatchStats com prefixos `0.41`, `1.0` e `1.1` significa que o validador prevê variantes de exportador, com gates de conteúdo. O alcance operacional permanece restrito à evidência de cada variante. [Validador MatchStats](../../atlas/match_stats_importer.py#L105)

## Matriz de homologação de uma nova origem

| Eixo | Padrão FC26 observado | Evidência a obter no novo jogo |
| --- | --- | --- |
| Schema e nomenclatura | Manifesto e cabeçalhos CSV, wide CSV MatchStats, chaves Lua e binárias | Cabeçalhos, assinatura, codificação, nova tabela/campo, remoção, aliases e arquivos opcionais. |
| Tipos e unidades | Texto de CSV vira ints/reais; significados variam entre rating, moeda, contagem, porcentagem, bitmask e data | Casos-limite e evidência de escala, arredondamento, calendário, convenção de duração, unidades monetárias e tempo. |
| Semântica | NPK-xG separado de xG, jogo concluído, titularidade e escopo de acumulados | Jogos comparáveis com pênalti, prorrogação, substituição, transferência, correção, lacuna e contagens na UI ou outra fonte autorizada. |
| Identificadores | EA ID por tipo, ID de objeto de carreira, ID estático, chave de fixture, encarnação | Namespace e estabilidade, IDs reaproveitados, comparação dentro da carreira, correspondência mandante/visitante e competição. |
| Export e cobertura | READY, recibo, MatchStats, snapshot e save têm condições próprias | Capacidade independente por família e build, com estados ausente, parcial e completo. Validar pacote interrompido e duplicado. |
| História e interoperabilidade | Cortes de origem ordenados, registro de autoridade e consulta por limite | Importar ou ler fixture de geração anterior em amostra isolada, verificar retenção de origem, datas, revisão e ausência de contaminação do histórico. |

## Fronteira recomendada

| Estratégia | Aplicação e trade-off |
| --- | --- |
| Adapter por versão do jogo | Encaixa em formatos binários ou Lua com diferenças fortes por build. Um adapter monolítico duplicaria regras comuns de manifesto, MatchStats e seleção canônica. |
| Adapter por formato | Reaproveita contratos de CSV/manifesto quando amostras comprovam paridade. Formatos iguais podem carregar unidade, identidade ou cobertura diferentes. |
| Adapter por família de fonte com especialização por formato, versão e build | Reutiliza validação e transporte de snapshot, MatchStats, Hub e save. Mantém registradas as capacidades e restrições validadas por combinação de jogo e build. Exige registrar qual leitor reconheceu a origem e sua revisão. |

Use FC26 como referência de contrato, preserve os consumidores atuais e escolha uma amostra pequena de outro jogo, com captura autorizada e resultado esportivo verificável. Compare saída normalizada e projeção canônica antes de generalizar. A engenharia reversa exigida pelos layouts de runtime e save fica condicionada ao material e à homologação de cada formato. [Modelo de referência](canonical-data-model.md) · [Critérios de qualidade](data-quality-contracts.md)

A paridade do [overlay entre A e H](hub-overlay-identity-contract.md) testa independência de armazenamento para fontes FC26. Um eventual adapter de outro jogo precisará provar a identidade do jogador no corte, a atribuição da equipe representada e as unidades antes de produzir o mesmo contrato. Compatibilidade interjogo permanece sem homologação.
