# Plano de ativação e retorno sobre H

Estado proposto para a Fase 6. A bancada está disponível por chamada explícita em cópias privadas. A versão operacional futura precisa incorporar um controlador de coortes, a admissão do escritor no runtime e a política de restauração coordenada. Fixar o SHA aprovado e a versão do schema de pacote, do consumidor e da autoridade antes de selecionar a janela.

## Pré-condições

1. Obter aprovação da Fase 5 e autorização operacional explícita. Registrar workspace, carreira, época, corte, revisão, versão do código e opções de comparação.
2. Confirmar H como geração atual, conferir o ponto independente de recuperação e provar em cópia a restauração coordenada do banco, testemunhos, diário e registro de autoridade.
3. Provar paridade de coortes completas com fontes retidas, incluindo valores complementares e conflitos, e recuperar um lote que permaneceu pendente durante a troca. Definir limite de latência, disco e memória usando as medições da homologação.
4. Disponibilizar configuração de modo com valores legado e pacote. A seleção precisa ser atômica com a admissão ou restrita por uma guarda comum a todos os processos. A guarda deve abranger resets e outros administradores que alterem as âncoras. O código experimental e as funções da bancada ficam restritos aos diretórios temporários.

## Sequência de ativação

1. Manter um único watcher. Congelar o conjunto de arquivos da janela, comparar hash e flags e registrar o corte e a revisão da coorte. Pacotes podem ser preparados sem escrita antes da janela.
2. Drenar as admissões de escrita da ingestão e bloquear reinício automático do leitor legado durante a troca. Verificar intenção pendente e testemunhos confirmados. Se houver divergência entre eles, manter o proprietário atual até a recuperação.
3. Transferir a autoridade das sete tabelas de save e dos eventos de taxa da fonte FC26 como um conjunto. Confirmar a recusa de uma nova tentativa legada e a admissão de um único importador.
4. Habilitar o modo pacote no runtime aprovado. Acompanhar a primeira extração natural, o READY e a primeira importação natural. Verificar ligação a fixture/snapshot, origem, versões, ID de pacote, importação e recibo. Confirmar andamento do snapshot incremental em H.
5. Validar Dashboard, Hub, ficha de partida, MatchStats, perfil, competições, Elenco, histórico, mercado, relatórios e as seis operações do Sports MCP. Comparar os valores e a cobertura com o corte protegido.
6. Interromper diante de porta de escrita incoerente, divergência crítica, recuperação sem testemunho, integridade inválida, âncora regressiva ou atraso acima do orçamento acordado. Registrar a última tentativa e preservar as entradas.

## Retorno ao leitor legado

Drenar o importador, suspender novas admissões e fechar intenções a partir do testemunho da mesma transação. Preservar pacotes, diário, recibos e efeitos válidos já materializados. Sob a mesma admissão de H, transferir a autoridade ao legado e confirmar recusa do importador antes de retomá-lo pelo watcher. O primeiro scan legado deve respeitar as âncoras existentes e produzir apenas enriquecimentos elegíveis. Verificar consumidores e a cadeia de versões. A eventual intervenção no formato físico é tratada pelo plano independente de recuperação de Storage V2.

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
