# Plano histórico do cutover sobre H

> Registro histórico da Fase 6, concluída na PR #23. Consulte as instruções vigentes de [operação e recuperação](save-ingestion-operations.md).

O plano da Fase 6 foi escrito antes da janela de ativação. O watcher aceita o controlador de coortes sob seleção explícita. O runtime exige uma geração H vinculada, a autoridade previamente transferida e uma carreira identificada. A configuração padrão continua sendo o leitor legado. Fixar o SHA aprovado, a versão dos contratos e o ponto de restauração antes de escolher a janela.

## Pré-condições

1. Obter aprovação da Fase 5 e autorização operacional explícita. Registrar workspace, carreira, época, corte, revisão, versão do código e opções de comparação.
2. Confirmar H como geração atual, conferir o ponto independente de recuperação e provar em cópia a restauração coordenada do banco, testemunhos, diário e registro de autoridade.
3. Provar paridade de coortes completas com fontes retidas, incluindo valores complementares e conflitos, e recuperar um lote que permaneceu pendente durante a troca. Definir limite de latência, disco e memória usando as medições da homologação.
4. A janela histórica partiu do escritor direto e instalou as triggers do escritor de pacotes. A transferência foi feita na mesma geração e incluiu a drenagem de operações que alteravam âncoras.

## Sequência de ativação

1. Manter um único watcher. Congelar o conjunto de arquivos da janela, comparar hash e flags e registrar o corte e a revisão da coorte. Pacotes podem ser preparados sem escrita antes da janela.
2. Drenar as admissões de escrita da ingestão e bloquear reinício automático do leitor legado durante a troca. Verificar intenção pendente e testemunhos confirmados. Se houver divergência entre eles, manter o proprietário atual até a recuperação.
3. Transferir a autoridade das sete tabelas de save e dos eventos de taxa da fonte FC26 como um conjunto. Confirmar a recusa de uma nova tentativa legada e a admissão de um único importador.
4. Iniciar o runtime aprovado com `python run.py --workspace <workspace_id> --no-browser --save-reader cohort --save-career-id <career_id>`. O runtime verifica a carreira, a testemunha e a admissão antes de iniciar o watcher. Acompanhar a primeira extração natural, o READY e a primeira importação. Verificar vínculo, origem, versões, IDs e recibo em `save-ingestion` no diretório do registro de autoridade. Confirmar andamento do snapshot incremental em H.
5. Validar Dashboard, Hub, ficha de partida, MatchStats, perfil, competições, Elenco, histórico, mercado, relatórios e as seis operações do Sports MCP. Comparar os valores e a cobertura com o corte protegido.
6. Interromper diante de porta de escrita incoerente, divergência crítica, recuperação sem testemunho, integridade inválida, âncora regressiva ou atraso acima do orçamento acordado. Registrar a última tentativa e preservar as entradas.

## Retorno ao leitor legado

O plano original previa retirar as triggers de admissão para voltar ao escritor direto da então vigente aplicação. Esse procedimento ficou restrito ao cutover histórico. Na arquitetura consolidada, as triggers permanecem aplicadas e a recuperação usa uma revisão unificada compatível ou um checkpoint coordenado. [Runbook vigente](save-ingestion-operations.md#regressão-de-software)

## Retenção proposta

| Artefato | Regra proposta |
| --- | --- |
| READY pendente | Reter até decisão e validação do estado terminal. Incluir o corte esperado e a relação de pacotes da coorte |
| Importado | Reter manifesto, JSONL, testemunho, intenção e recibo no mesmo ponto de recuperação e durante a janela aprovada de investigação |
| Rejeitado | Quarentena com motivo, hash, versão e política de expiração após resolução; acesso restrito |
| Incompleto | Reter enquanto houver tentativa em andamento. Praticar expiração em ambiente descartável após determinar abandono |
| Evidência original | Reter amostras e fontes ainda necessárias à investigação de parser. Controlar acesso e custo por coleção de SHA-256 |
| Cache | Descartável. Limitar por versão de parser, hash, volume medido e corte da seleção. Invalidar quando mudar o contrato ou o binário |

Reimportar reaplica o pacote existente. Renormalizar muda a representação de uma extração dentro da cobertura retida. Corrigir a interpretação binária e ler campos novos pode exigir o save ou bytes brutos suficientes. Definir prazos e orçamento depois de medir o espaço por coorte e o custo de reextração. Nenhuma rotina de limpeza operacional foi exercida.
