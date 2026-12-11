# Entrega 0 — Estabilização, segurança e contratos

> **Estado remapeado em 01/12:** implementação e gates restantes de AT-001–004 estão no [backlog consolidado](../backlog-consolidado.md), itens SEG-01/02, EXT-01 e OPS-01. Preservar os contratos e resultados históricos abaixo sem reiniciar entregas existentes.

[Índice](README.md) · [Governança](governanca-e-validacao.md) · Próxima: [Entrega 1](entrega-1-qualidade-rastreabilidade.md).

**Prioridade:** P0. **Base em 17/11:** AT-001/002 parcialmente implementados, validação integral pendente; AT-003/004 pendentes. **Dependências funcionais:** nenhuma. Homologação do AutoCapture exige FC26/Live Editor; testes reais cloud exigem provedor configurado e escopo controlado.

## Estado de implementação do primeiro corte

P01 acrescenta migração automática das chaves legadas para proteção do usuário Windows, resposta pública com presença/sufixo sem devolver a chave, indicação de proteção indisponível ou chave bloqueada, formulário sem chave no estado frontend e consentimentos distintos para provedor cloud e reserva. Erros HTTP cloud e log de requisições deixam de carregar URL com chave. Testes sintéticos cobrem migração, preservação na falha, substituição, remoção, usuário sem acesso, consentimento, falha HTTP e failover. O build do frontend gera `atlas/static/app.js`.

O teste funcional com provedor externo, a verificação de backups históricos anteriores à migração e o aceite operacional em instalação real permanecem pendentes; resultados sintéticos não os substituem. Chaves protegidas sob outro usuário Windows exigem substituição nesse usuário. A migração altera apenas a linha ativa de `app_settings` quando a aplicação inicia; backups e páginas antigas do SQLite não são saneados retroativamente.

P02 restringe a recuperação de posições históricas à mesma carreira e a `import_sequence` anterior ao snapshot selecionado, usando ID apenas para desempate dentro da mesma sequência. Se a sequência estiver ausente, a recuperação se abstém. A resposta de partida conserva fonte, snapshot e sequência da posição recuperada; o histórico do fixture também exclui snapshots futuros. Testes cobrem futuro, outra carreira, empate, sequência desconhecida e consumo pelo detalhe da partida. A homologação com histórico real e os demais consumidores da Comissão continuam como gate de aceite.

## Revisão Hub → Atlas

Preservados os quatro pacotes. AT-001/002 exigem fechar os gates originais: verificar chaves novas e legadas em armazenamento/API/frontend e consulta histórica sem observação futura. O commit `c0f1736` fornece implementação parcial, não aceite. AT-004 inclui testes cloud funcionais controlados, sem benchmark AT-020.

AT-003 é uma linha de homologação separada: usar **uma cópia segura do save**, reutilizada em ciclos pós-partida com FC26/Live Editor, logs e export por partida. Nenhuma métrica determinística com dados já disponíveis fica parada apenas por AT-003; a publicação de campos dependentes da captura continua bloqueada. Ver [P01/P02/P12](plano-execucao-integracao-hub.md#prs-pequenos-propostos).

As referências numéricas a PR 1–4 nas seções originais abaixo são históricas; P01/P02/P03/P12 definem a divisão vigente.

## Objetivo e condição de conclusão

Garantir confiança nos dados e mecanismos atuais antes de ampliar sua interpretação. Ambiente local e cloud devem ser utilizáveis sem comprometer privacidade, integridade histórica ou estabilidade conhecida. Esta entrega desbloqueia as demais; implementação parcial não equivale a conclusão do P0.

| Pacote | Implementação | Critério de aceite original |
| --- | --- | --- |
| AT-001 | Proteger credenciais e sanitizar a configuração da IA | Nenhuma chave completa em GET, logs, frontend ou exportações |
| AT-002 | Corrigir recuperação temporal de posições | Nenhum snapshot posterior influencia consultas históricas |
| AT-003 | Validar AutoCapture pós-partida | Capturas repetidas reais sem erros nativos observados no cenário de homologação |
| AT-004 | Ampliar CI e testes de integração | Importação, cloud, cache, posições e recuperação cobertos |

Arquivos centrais indicados na análise: `server_http.py`, `commission.py`, `server_query_matches.py`, `positions.py`, exporters Lua e workflows GitHub. Confirmar caminhos reais antes das alterações.

## AT-001 — Credenciais e configuração pública

### Diagnóstico a confirmar

Segundo a análise estática, `GET /api/llm/config` expõe `**config`, incluindo `keys`; o frontend as mantém em `state.llmKeys`; o backend persiste JSON em `app_settings`. O bind localhost reduz exposição, mas não torna seguro devolver segredos à interface.

### Cortes de implementação

1. **Contrato público e fronteira do segredo:** inventariar GET, respostas de atualização, estado frontend, logs, erros, exportações e cache. Definir resposta permitida por lista explícita: provedor, modelo, indicador de configuração e sufixo mascarado. Campos operacionais adicionais só se forem necessários e não secretos.
2. **Armazenamento protegido:** escolher mecanismo protegido por usuário no Windows, por exemplo Credential Manager ou proteção equivalente, após verificar compatibilidade do ambiente. Backend resolve o segredo apenas para a chamada do provedor. Se a proteção estiver indisponível, não persistir em texto puro; comunicar a condição e preservar uso local.
3. **Migração:** reconhecer configurações antigas, transferir chaves para a proteção, verificar recuperação no usuário correto e só então remover valores legíveis ativos. Falha não pode apagar o único segredo nem iniciar chamadas com configuração incoerente. Reexecução deve ser segura. Documentar que backups históricos anteriores podem continuar contendo chaves e orientar seu tratamento sem expô-las.
4. **Setup:** interface mostra presença e sufixo, permite substituir/remover e não recebe o valor completo de volta. Entrada de chave existe apenas durante a operação necessária; não reidratar o segredo em estado persistente frontend.
5. **Integração e privacidade:** erro, quota, timeout e falha de migração devem produzir mensagens sanitizadas. Separar consentimento cloud da mera existência da chave.

### Validação e aceite

- Verificar respostas públicas, logs capturados, mensagens de erro, exportações e estado persistido com um segredo sintético identificável, incluindo falhas do provedor.
- Cobrir criação, substituição, remoção, migração repetida, falha da proteção e execução com outro contexto de usuário.
- Confirmar que armazenamento ativo não mantém o segredo legível e que a chamada autorizada ainda usa o valor correto.
- Verificar frontend e build; registrar validação Windows do mecanismo escolhido separadamente dos testes simulados.
- Não usar chaves reais como fixtures ou evidência publicada.

**Reversão:** desativar cloud e manter recursos locais se necessário; não restaurar endpoints que devolvam segredos nem backups legíveis de credenciais. Documentar compatibilidade da migração e eventual necessidade de reconfigurar a chave.

## SEG-01 — integração HTTP/DPAPI nativa isolada · 07/12/2026

### Armazenamento protegido e rotação sob controle do operador · 09/12/2026

1. Rever o inventário sanitizado do [Ciclo 4](../atlas-cycle4-benchmarks.md#ext-01-e-seg-01) e identificar o responsável pela conta do provedor. A ocorrência com formato de chave em `.env` deixa validade e titularidade indeterminadas.
2. Manter as credenciais operacionais na tela de configuração do Atlas, que grava o slot com DPAPI vinculada à conta Windows em uso. Revisar ACL e backups de arquivos legados pelo caminho e pelos metadados. Evitar copiar valores para tickets, logs, linha de comando e contas Windows diferentes.
3. Se o operador decidir rotacionar, emitir a substituta na conta do provedor e salvá-la pelo mecanismo protegido do Atlas. Conferir, na mesma conta Windows, apenas o status sanitizado da configuração, a persistência após reabertura e a identificação do provedor. Qualquer verificação funcional externa precisa de autorização própria.
4. O operador revoga a chave anterior pelo provedor quando tiver confirmado a troca e as dependências. Tratar cópias legadas conforme a retenção autorizada e registrar apenas status, paths e resultado. A auditoria em segunda conta Windows continua pendente.

Na operação do Ciclo 9, confirme primeiro a carreira ativa e o caminho do banco em
**System status**. Na mesma sessão Windows que executa o Atlas, a seção **AI Analysis
Engine** mostra o provedor selecionado e os slots configurados. O leitor da Comissão
resolve as credenciais de `llm_config` no banco da carreira, pelo armazenamento
DPAPI. Para identificar consumidores do `.env` legado, rastreie launchers, serviços
e scripts externos pelo nome da configuração e pelo caminho do arquivo. Registre o
consumidor e a origem, sem valores nem capturas de campos de senha.

Para trocar uma chave, o operador salva a substituta no slot do provedor, reabre
a configuração com a mesma conta Windows e confirma os estados de configuração e
desbloqueio. Se houver autorização para uma validação externa, use uma análise
controlada e confira o provedor que efetivamente respondeu, pois o fallback pode
mascarar a falha do slot escolhido. Após a confirmação de todos os consumidores, o
operador revoga a anterior e autoriza a retirada da configuração legada. Reabra os
consumidores que usavam o arquivo e registre somente os resultados. Na segunda
conta Windows autorizada, use uma fixture com credencial sintética e confira o
estado bloqueado com o mesmo banco descartável. [Armazenamento protegido](../../atlas/llm_credentials.py)
· [Teste nativo de referência](../../tests/test_native_credentials_http.py).

A etapa de armazenamento de credenciais do arranque está em
`llm_credentials.initialize_storage`, reutilizada pelo AppState e pelo ensaio
nativo. Preserva a sequência existente: criar `app_settings` quando necessário
e executar a migração por usuário. O banco principal sozinho não criava essa
tabela; não se acrescentou outro armazenamento ou algoritmo de proteção.

O ensaio Windows usa um banco descartável com schema do Atlas, os serviços de
configuração/apresentação e o servidor HTTP reais, com **duas chaves sintéticas**.
Somente os caminhos de configurações/logs são direcionados à fixture; a proteção
DPAPI não é substituída. O provedor selecionado permanece local, sem consentimento
cloud e sem chamadas a provedor. Configurações, chaves e backups da instalação
real não são lidos nem modificados.

Foram exercitados:

- migração no arranque de uma chave sintética legada e GET repetido, com linha
  ativa protegida e estável, sem devolver plaintext ou blob DPAPI;
- gravação de outra chave por POST, com contenção SQLite real para produzir uma
  requisição lenta; query/body de credencial não aparecem no log de performance;
- quatro respostas HTTP, inclusive erro 400 com valor sensível sintético em campo
  inválido, sem exposição do valor completo e com `Cache-Control: no-store`;
- término do servidor/workers e recarga das duas credenciais em **outro processo**
  do mesmo usuário, comparando somente hashes em memória/argumentos de controle;
- alteração de um byte de blob DPAPI mantendo base64 válido: o leitor público
  marca a chave como bloqueada, enquanto a credencial do outro provedor permanece
  disponível. Isso é falha de decifração nativa, **não** troca de conta Windows.

Candidata: **751 testes Windows**, **751 Linux com oito skips**, catálogo/matriz
consistentes. Duas regressões novas; os oito skips Linux incluem os dois cenários
novos exclusivos de DPAPI. O ensaio nativo separado executou os dois casos sem
skip e salvou somente indicadores de resultado. No arquivo principal descartável,
não foram encontrados os bytes da chave legada ao final; essa observação não
certifica saneamento de páginas antigas, WAL ou backups e não é um inventário
da instalação real.

Artefatos privados em `artifacts/seg01-native-http-2026-12-07/`: candidata, testes,
`exercise-native.py` e `native-verification.json`, sem valores de chaves. Não houve
novo provedor, jogo, navegador ou reinício do Atlas em uso. **SEG-01 permanece
em homologação**: faltam UI nativa, instalação/conta adicional, troca real de
usuário e inventário das exposições históricas sem imprimir/apagar segredos.
SEG-02 conserva autenticação, consentimento e contrato reais dos provedores.

Em 08/12, duas fixtures DPAPI na conta local validaram a migração de um
marcador sintético. O marcador estava presente antes e ficou ausente tanto
no SQLite serializado em memória quanto na cópia da API de backup, com
`secure_delete` em 0 e em 1. Os cenários de WAL em disco, segunda conta,
instalação e vestígios históricos continuam abertos.

No Ciclo 2, uma leitura imutável classificou dois slots configurados DPAPI na
instalação ativa. O inventário verificou 283 logs e quatro backups pequenos
para assinaturas ASCII de chaves dos provedores configuráveis, sem encontrar
candidatos nesse recorte. Os quatro backups não continham a tabela de settings.
O teste nativo de HTTP repetiu migração e uma gravação lenta sob contenção com
valores sintéticos. Respostas e log permaneceram sanitizados. O relatório
local contém somente contagens em `artifacts/atlas-cycle2-2026-12-08/credential-inventory.json`.
Páginas antigas do arquivo principal, outros formatos de credenciais, WAL
histórico e outra conta Windows ainda precisam de verificação.

## AT-002 — Corte temporal das posições

### Diagnóstico a confirmar

`historical_observed_positions()` filtra carreira e fixture, mas a consulta descrita não limita explicitamente `import_sequence` pelo snapshot selecionado. Uma consulta histórica pode incorporar informação registrada depois.

### Cortes de implementação

1. **Elegibilidade temporal:** definir snapshot selecionado como limite dentro da carreira correta; usar a sequência temporal canônica existente e tratar empates/ausências explicitamente. Não comparar identificadores de carreiras diferentes como se fossem uma linha do tempo única.
2. **Consulta e propagação:** aplicar o corte na recuperação e verificar os consumidores de posições históricas, sem trocar posição jogada por posição natural quando faltar observação.
3. **Proveniência:** retornar a origem e snapshot da observação recuperada; impedir que cache antigo contorne o corte.
4. **Regressão:** validar fronteiras e confirmar que recuperação anterior elegível continua funcionando.

### Validação e aceite

- Criar cenário com carreira A, snapshots anterior, selecionado e posterior e uma observação que só existe no posterior. No selecionado, ela deve continuar ausente; no posterior, deve ser elegível.
- Cobrir observação anterior recuperável, observação no limite, fixture diferente e carreira B com identificadores semelhantes.
- Cobrir ordenação fora da ordem física de inserção e ausência de fonte válida.
- Consultar API histórica e consumidor de relatório, além da função isolada; confirmar que a proveniência corresponde ao resultado.

**Reversão:** preservar dados importados; reverter código somente com o limite temporal garantido ou desativar a recuperação afetada. Invalidar caches incompatíveis conforme o mecanismo existente.

## AT-003 — AutoCapture pós-partida

### Limite da evidência atual

A documentação registra falhas nativas do FC26 em transições pós-partida e mudanças sucessivas no ciclo de handlers Lua. Testes atuais de contrato não comprovam estabilidade real no Live Editor. Não atribuir crash a uma causa específica sem reprodução.

### Cortes de implementação e homologação

1. **Preparação verificável:** confirmar versões, configuração, cópia segura do save, backup e roteiro de restauração. O documento de hotfix citado na versão anterior deste plano não está neste checkout; consultar o código e os [testes de segurança pós-partida](../../tests/test_autocapture_postmatch_safety.py), sem tratá-los como homologação real. Definir antecipadamente quantidade de ciclos e cenários do lote de homologação, justificando a amostra.
2. **Linha de base:** executar captura, final de partida, retorno ao Career Hub, reativação e importação com a configuração atual. Registrar ciclos bem-sucedidos e falhas, sem alterar automação antes de observar a base.
3. **Correção restrita, se necessária:** modificar apenas handlers/ciclo relacionados ao problema reproduzido, preservando a leitura do jogo. Repetir o roteiro após cada alteração relevante.
4. **Homologação repetida:** verificar arquivos produzidos, completude, vínculo correto de carreira/fixture, duplicação, reativação e importação no Atlas. Interrupção ou crash permanece resultado do lote, sem apagá-lo com uma nova tentativa.
5. **Liberação do escopo comprovado:** documentar o cenário validado e manter automações mais agressivas desabilitadas até evidência correspondente.

### Evidência e aceite

Registrar versão FC26/Live Editor/exporter, configuração, sequência dos passos, quantidade de ciclos, horários, arquivos, logs disponíveis e resultados de importação. Ausência de erro nativo observado vale apenas para esse cenário e amostra.

Sem execução real, AT-003 permanece pendente, mesmo com testes Lua de contrato verdes. Não substituir essa homologação por CI ou teste simulado.

**Reversão:** restaurar scripts/configuração conhecidos, desativar a automação afetada e usar o backup verificado se a cópia de homologação exigir restauração. Não testar alterações arriscadas no único save de carreira.

## AT-004 — Integração, cloud e CI

### Cortes de implementação

1. **Inventário da suíte:** mapear testes e workflows existentes, identificar lacunas e estabelecer a bateria afetada por cada PR. Preservar assertions; não mascarar falhas com skips ou retries.
2. **Provedores simulados:** testar respostas válidas e inválidas, erro de autenticação, indisponibilidade, quota, timeout, falha de rede e resposta incompleta. Simulações devem controlar o resultado sem depender da internet.
3. **Políticas de execução:** cobrir ordem e limites de failover, encerramento após o orçamento, cancelamento/timeout e execução offline. Falha de provedor não deve produzir laço de chamadas nem mudança silenciosa para cloud sem consentimento.
4. **Cache e concorrência:** testar acerto, invalidação por versão/contexto, isolamento por carreira/snapshot/período e política de modelo/provedor. Preservar concorrência cloud e serialização local descritas no plano, verificando limites com chamadas instrumentadas.
5. **Importação e recuperação:** cobrir fluxo de importação, consultas históricas, posições e comportamento com dados parciais. Somar testes de segurança do AT-001 e de história do AT-002.
6. **CI consolidada:** ligar os contratos às verificações de Python, frontend e JS gerado conforme estrutura existente. Workflows parciais não substituem a regressão necessária.
7. **Testes reais controlados:** após simulados, executar por provedor disponível com escopo pequeno, dados apropriados, consentimento e limites. Registrar provedor/modelo, cenário, chamadas, falhas e custos quando observáveis.

### Matriz mínima

| Eixo | Casos necessários | Evidência esperada |
| --- | --- | --- |
| Segurança | GET, erro, log, exportação, migração | Segredo sintético não exposto |
| Cloud | Sucesso, timeout, quota, autenticação, resposta inválida | Resultado e fallback corretos, com limite |
| Offline | Sem chave, sem rede, sem provedor | Aplicação determinística utilizável |
| Cache | Acerto, mudança de entrada/versão, carreiras e datas | Reuso válido sem contaminação |
| Execução | Cloud concorrente, local serial, cancelamento | Contagem e simultaneidade controladas |
| Dados | Importação parcial, posições e fronteira temporal | Ausência explícita e origem correta |
| Interface | Setup, erro e estado mascarado | Build e fluxo integrado verificados |

**Reversão:** reverter integração defeituosa e desabilitar provedor afetado, preservando testes que demonstraram a falha e uso local. Não declarar testes reais executados quando só houve simulação.

## Sequência e fronteira de saída

PRs propostos 1 e 2 podem seguir linhas independentes; AT-003 depende do ambiente real. AT-004 acompanha cada mudança e consolida a regressão no PR 4, sem postergar os testes necessários aos PRs iniciais.

- [ ] AT-001 validado, incluindo proteção Windows e migração.
- [ ] AT-002 validado na função e nos consumidores históricos.
- [ ] AT-003 homologado no escopo real registrado.
- [ ] AT-004 integrado à CI e testes reais disponíveis identificados.
- [ ] Checklist transversal aplicado, limitações e reversão documentadas.

Nenhuma caixa está marcada nesta fase documental.
