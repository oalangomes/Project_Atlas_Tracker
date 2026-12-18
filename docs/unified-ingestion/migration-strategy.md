# Migração progressiva para H

> Registro histórico do estratégia das fases anteriores. O comportamento atual está na [arquitetura consolidada](architecture.md) e no [guia operacional](save-ingestion-operations.md).

A matriz atual organiza a coorte pela prova de identidade e pelas dependências de escrita. A comparação das fases 4 e 5 usa dois clones equivalentes de H. Os critérios A/H abaixo pertencem ao ensaio histórico de posse. As decisões de adoção sobre H estão no plano de ativação. [Matriz](domain-migration-matrix.md) · [Plano](operational-cutover-plan.md)

## Referência histórica do piloto de posse

**Fase 2A implementada no recorte de extração.** O [piloto explícito](possession-extraction-pilot.md) comprovou os primeiros três critérios e os valores da origem no critério 4, com fixtures sintéticas, incluindo verificações de contagem, integridade e retry de publicação. Os vínculos Atlas e as provas de persistência da matriz abaixo foram exercitados na [bancada da Fase 2B](possession-import-lab.md), com dados sintéticos e sem transferência de propriedade no runtime.

**Desenho da bancada e da futura transição.** Posse tem dois percentuais, hash MXIF, fixture e corte ancorado. O seu gate atual abre os demais domínios, e a transação do scan abrange múltiplas fixtures e opcionais. O piloto deve provar a fronteira sem montar uma segunda cadeia produtiva. [Extração e transação atuais](../../atlas/fc26_save_possession.py) · [Schema](../../atlas/db.py)

```mermaid
flowchart LR
    Baseline["Congelar corpus, flags e provas de vínculo"] --> Extract["Extração paralela sem escrita operacional"]
    Extract --> Replay["Replay legado e piloto em cópias independentes A/H"]
    Replay --> Gate{"Paridade, falhas e autoridade validadas?"}
    Gate -- "Não" --> Baseline
    Gate -- "Sim" --> Review["Aprovação explícita de recibo e transição"]
    Review --> Single["Autorizar caminho único por domínio e escopo"]
    Single --> Later["Migrar os demais domínios após seus gates"]
```

## Preparação e execução da bancada de importação

1. Usar bytes imutáveis e identificados por SHA-256, opções, versão FC26 comprovada e corpus autorizado. Reutilizar os geradores e fixtures de `test_fc26_save_possession.py`, `test_save_hub_capture.py` e testes de autoridade, complementados no piloto por amostras reais retidas e inspecionadas. Materializar A e H de base equivalente com o procedimento qualificado. Dois clones por formato, com registros de autoridade separados e conteúdo inicial igual. Isolar raiz de saves, exportações, perfil, diretórios de pacote e diário. Os testes atuais demonstram partes do cenário. O piloto completo depende de aprovação da fase seguinte. [Testes de posse](../../tests/test_fc26_save_possession.py) · [Prova Hub](../../tests/test_save_hub_capture.py) · [Autoridade](../../tests/test_atlas_cycle9_authority.py) · [Qualificação](../atlas-storage-v2-qualification.md)
2. Extrair em sombra, sem usar DB operacional para produzir pacote. Consumir o pacote futuro em clone piloto e rodar a abordagem atual no clone de controle. Comparar o recorte de posse e as leituras que a consomem, conferindo separadamente que mudanças incidentais de outros domínios no controle estão fora da unidade de posse em teste. Capturar candidatos conflitantes do mesmo ciclo e verificar ordem invertida, replays e elegibilidade após chegada da prova. O shadow pode produzir diagnóstico isolado, e a flag de aplicação começa desabilitada.
3. Executar matriz de falhas em ambiente descartável por meio de cenários de teste homologados na fase autorizada. Interromper staging, validar arquivo truncado, lease vencido, lock, rollback, reinício entre commit e recibo, mudança de epoch durante admissão, correção de prova e conflito pós-commit. Conferir recepção de pacote antigo com importador novo e reextração da mesma fonte com versão nova. Comparar impactos em transações H, tempo de aquisição/parse/validação/vínculo, bytes e custo de retry. Definir limites aceitáveis usando a linha de base, antes da medição do candidato.
4. Antes de ativar, isolar a propriedade de escrita de posse. Passes, comparação e participação dependem da âncora atual de MXIF. Feed, tática e taxa dependem da mesma prova e têm regras de escrita próprias. A transição deve definir ordem e dependências para manter o resultado do conjunto, inclusive em Hub e na ausência de posse. A troca por escopo precisa de parada coordenada ou gate por domínio com prova de exclusão mútua, runtime atualizado e reversão controlada para o escritor legado. A flag sozinha não certifica exclusividade entre processos. [Orquestração atual](../../atlas/fc26_save_possession.py#L222)

## Matriz de aceite do piloto

| Critério | Comparação observável exigida |
| --- | --- |
| 1. Mesmo binário | SHA-256 integral e tamanho iguais nos dois braços, leitura do mesmo conteúdo estabilizado |
| 2. Mesmos dados | Comparar data, clubes, lados, placar, participantes candidatos, hash MXIF e dois percentuais do objeto legado e do pacote |
| 3. Mesma semântica | Percentual por lado, total 100, unidade e janela da última partida. Preservar 0 observado, ausência e recusa |
| 4. Mesmas identidades | Mesmos IDs originais, fixture, carreira, clube gerenciado e âncora no banco inicial equivalente |
| 5. Mesmas quantidades | Um resultado de posse por fixture elegível, dois lados e contagens iguais por cenário |
| 6. Mesmos vínculos | Provas integral e Hub, múltiplas carreiras e candidatos, placar contraditório, supersessão e prova atrasada |
| 7. Mesmos efeitos | Igualdade da projeção completa de `fc26_save_possession` e consulta canônica por corte em A e H. Diferenças operacionais do diário/contador são medidas com justificativa e FKs conferidas |
| 8. Mesma idempotência | Repetição, ordem invertida e concorrência preservam chaves e valores. Prova conflitante produz decisão reproduzível. Medir gravações/contador H separadamente |
| 9. Recuperação | Rollback sem alterações parciais, artefato recuperável e reconferência após commit. Mudança de epoch invalida writer antigo, nova tentativa revalida corrente |
| 10. Reprocessamento | Mesmo pacote com importador compatível repete resultado. Revisão nova de adapter produz nova identidade e comparação sobre o mesmo hash de fonte. Mudança de interpretação segue política explícita, com histórico preservado |

**Condições para adoção após o piloto.** Paridade em A/H, evidência de consumidores e ausência de escrita dupla. A decisão sobre recibo precisa sobreviver a falha/restauração. Para a primeira ativação, provar quem escreve a âncora e quem preserva as extensões, aceitar orçamento de desempenho/armazenamento e documentar retorno ao fluxo legado. O produtor da Fase 2A foi usado na importação isolada da Fase 2B. A transferência de propriedade de escrita permanece condicionada à homologação operacional. Tratar participação, passes e comparação como dependentes do mesmo vínculo. Feed, tática e taxas ganham pilotos próprios. PlayStyles permanece observação viva até revisão específica do seu contrato temporal. [Fronteira e recibo](canonical-import-architecture.md)
