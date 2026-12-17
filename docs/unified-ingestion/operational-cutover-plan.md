# Plano de ativação e retorno sobre H

Plano para uma futura Fase 6. O watcher aceita o controlador de coortes sob seleção explícita. O runtime exige uma geração H vinculada, a autoridade previamente transferida e uma carreira identificada. A configuração padrão continua sendo o leitor legado. Fixar o SHA aprovado, a versão dos contratos e o ponto de restauração antes de escolher a janela.

## Pré-condições

1. Obter aprovação da Fase 5 e autorização operacional explícita. Registrar workspace, carreira, época, corte, revisão, versão do código e opções de comparação.
2. Confirmar H como geração atual, conferir o ponto independente de recuperação e provar em cópia a restauração coordenada do banco, testemunhos, diário e registro de autoridade.
3. Provar paridade de coortes completas com fontes retidas, incluindo valores complementares e conflitos, e recuperar um lote que permaneceu pendente durante a troca. Definir limite de latência, disco e memória usando as medições da homologação.
4. No runtime aprovado, usar o modo `legacy` ou `cohort`. Em uma manutenção autorizada, abrir a autoridade vinculada ao workspace, conferir H, preparar a testemunha com `initialize_cohort_witness` e chamar `transfer_save_writer(db, expected="legacy", target="package")`. Esse procedimento exige a guarda da geração vigente. Incluir resets e demais operações que alteram âncoras na drenagem. Os testes desta preparação usam o binding privado da bancada.

## Sequência de ativação

1. Manter um único watcher. Congelar o conjunto de arquivos da janela, comparar hash e flags e registrar o corte e a revisão da coorte. Pacotes podem ser preparados sem escrita antes da janela.
2. Drenar as admissões de escrita da ingestão e bloquear reinício automático do leitor legado durante a troca. Verificar intenção pendente e testemunhos confirmados. Se houver divergência entre eles, manter o proprietário atual até a recuperação.
3. Transferir a autoridade das sete tabelas de save e dos eventos de taxa da fonte FC26 como um conjunto. Confirmar a recusa de uma nova tentativa legada e a admissão de um único importador.
4. Iniciar o runtime aprovado com `python run.py --workspace <workspace_id> --no-browser --save-reader cohort --save-career-id <career_id>`. O runtime verifica a carreira, a testemunha e a admissão antes de iniciar o watcher. Acompanhar a primeira extração natural, o READY e a primeira importação. Verificar vínculo, origem, versões, IDs e recibo em `save-ingestion` no diretório do registro de autoridade. Confirmar andamento do snapshot incremental em H.
5. Validar Dashboard, Hub, ficha de partida, MatchStats, perfil, competições, Elenco, histórico, mercado, relatórios e as seis operações do Sports MCP. Comparar os valores e a cobertura com o corte protegido.
6. Interromper diante de porta de escrita incoerente, divergência crítica, recuperação sem testemunho, integridade inválida, âncora regressiva ou atraso acima do orçamento acordado. Registrar a última tentativa e preservar as entradas.

## Retorno ao leitor legado

Drenar o importador, suspender novas admissões e fechar intenções a partir do testemunho da mesma transação. Preservar pacotes, diário, recibos e efeitos válidos já materializados. Sob a mesma admissão de H, chamar `transfer_save_writer(db, expected="package", target="legacy")` e confirmar a recusa de um novo pacote. Reiniciar com `--save-reader legacy` ou a opção padrão. O primeiro scan legado deve respeitar as âncoras existentes e produzir apenas enriquecimentos elegíveis. Verificar consumidores e a cadeia de versões. A eventual intervenção no formato físico é tratada pelo plano independente de recuperação de Storage V2.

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
