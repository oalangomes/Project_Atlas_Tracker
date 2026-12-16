# Validação nativa do Windows — 03/12/2026

## 1. Cliente, perfil, shell e ambiente efetivos

Checkout: `C:\Users\alang\Documents\FC26-Preparacao\Project_Atlas_Tracker_v1.2.7`.
Sessão Codex Desktop `0.171.0-alpha.13.2`, Windows 10 build 19045, processo x64,
PowerShell Core **7.6.9** do runtime do Codex. Não é uma sessão WSL;
`WSL_DISTRO_NAME` está ausente. Nenhum comando WSL/Linux, serviço WSL, Docker,
instalador global ou alteração de distribuição foi utilizado.

O usuário efetivo do processo de ferramentas é `CodexSandboxOffline`, com
`USERPROFILE` e home herdados de `C:\Users\alang`. `CODEX_HOME` não está definido;
o arquivo de configuração presente é `C:\Users\alang\.codex\config.toml`.
Não há seleção de perfil nomeado nesse arquivo nem perfil PowerShell no caminho
`C:\Users\alang\Documents\PowerShell\Microsoft.PowerShell_profile.ps1`.
O isolamento efetivo desta sessão é `workspace-write`, com revisão automática de
escalonamentos. Os valores declarados no arquivo de configuração não substituem
as permissões impostas à sessão. Nenhuma configuração compartilhada foi editada.

O valor herdado de `SHELL` aponta para Windows PowerShell, mas o processo que
executou as inspeções foi `pwsh.exe` 7.6.9. O launcher também foi executado
explicitamente com **Windows PowerShell 5.1**, como fazem os `.bat` existentes.
Uma consulta CIM ao processo pai foi negada pelo sandbox; isso não impediu a
verificação do executável atual, plataforma, arquitetura e versões.

## 2. Repositório, dependências, testes e CI

Foram lidos README, `.gitignore`, launcher e entradas Windows, `run.py`, manifesto
e lockfile do frontend, `tsconfig`, gerador de bundle, testes, documentação da CI
e os dois workflows. Não foi encontrado `AGENTS.md` adicional no checkout;
aplicam-se as instruções fornecidas na conversa.

Estado inicial: `master`, HEAD `e2f1c1b`, 21 commits à frente da referência local
`origin/master`; sem staging. Não foi feito fetch para alterar essa referência.
Havia modificações em `atlas/goalkeeper_metrics.py`,
`atlas/server_query_entities.py` e `tests/test_goalkeeper_metrics.py`.
Os outros worktrees foram apenas listados, incluindo os registrados como
`prunable`; nenhum foi limpo, movido ou removido.

Durante a validação apareceram edições paralelas em relatórios mensais, seus
testes, fontes do frontend e bundle. Foram preservadas. As alterações desta
rodada se limitam ao launcher e aos dois documentos de validação, além da venv e
dos artefatos ignorados. A comparação de hashes e o diff do staging foram
registrados; o staging continua vazio. A suíte final foi repetida para abranger
as alterações paralelas que já estavam presentes nessa conferência.

| Fluxo existente | Contrato encontrado |
| --- | --- |
| Runtime | Windows 10/11, Python 3.11+; backend usa biblioteca padrão e SQLite. |
| Backend CI | Python **3.12**, matriz Windows/Ubuntu; `compileall` e `unittest discover`. |
| Mídia opcional | `Pillow>=11,<13`, `openpyxl>=3.1,<4`, em `requirements-media.txt`. |
| Frontend | npm; TypeScript **5.9.3** no lockfile; scripts `test`, `check`, `build`. |
| Contrato TypeScript | `strict`, `noEmitOnError`, ES2022, `module: none`, bundle único; fontes definidas pelo `tsconfig`. |
| Frontend CI | Node **22**; instalação pelo lockfile; testes Node; compilação/paridade; sintaxe do bundle. |
| CI GitHub | PR, push em `master`, execução manual; sem necessidade de iniciar runners locais. |

Não há necessidade de introduzir pytest, Vite, Vitest, Ruff, Docker ou Dagger para
executar esses fluxos. A presença de testes de Comissão não exige acesso a um
provedor real: a suíte existente usa fixtures e mocks nos pontos apropriados.

## 3. Catálogo e ferramentas já disponíveis

Referência consultada: [catálogo alan-tools no commit solicitado](https://github.com/oalangomes/alan-tools/blob/9bc6bc74c0c802b9cbea0d142b402eb0ebf796ea/docs/prompts/README.md).
Somente os prompts de Git, ripgrep, GitHub CLI, Python/venv, Node/npm,
TypeScript, Context7 e Playwright MCP e o README desse componente foram abertos.
Os scripts Linux de instalação/wiring não foram executados no Windows.

| Ferramenta | Origem/estado observado | Prova funcional |
| --- | --- | --- |
| Git 2.39.1.windows.1 | `C:\Program Files\Git\cmd\git.exe` | status, diff, worktrees, remoto e whitespace. |
| ripgrep 15.2.0 | binário Windows distribuído pelo Codex | Busca de símbolos e arquivos; `run.py` encontrado; `.env`, bancos e `node_modules` ausentes da busca padrão. |
| Python 3.12.1 | `C:\Python312\python.exe`, launcher `C:\Windows\py.exe` | Compilação e 418 testes; também há 3.11 e 3.9, que não foram alterados. |
| Node 20.10.0 / npm 10.2.3 | `C:\Program Files\nodejs` | 53 testes, build estrito/paridade e sintaxe aprovados. |
| TypeScript 5.9.3 | `frontend/node_modules/typescript`, já instalado | Scripts reais do frontend aprovados; lockfile preservado, sem reinstalação. |
| Context7 | Integração MCP já disponível | Resolução e consulta públicas reais de TypeScript e Playwright; nenhum código privado enviado. |
| Playwright 1.62.1 | Pacote já presente no runtime Windows do Codex | Edge 158.0.4370.45 em modo headless e contexto descartável, navegando na interface local. |
| GitHub | Integração disponível; `gh` ausente no PATH | Leitura remota do workflow exato de `oalangomes/Project_Atlas_Tracker`. Não equivale a homologar a CLI `gh`. |

O Git recusou inicialmente o proprietário diferente do sandbox. Foi usado
`git -c safe.directory=<checkout> ...`, limitado a cada comando e ao checkout
solicitado. Não foi gravado `safe.directory` global. O aviso de um registro global
antigo referente a outro repositório WSL foi preservado.

O Node encontrou `EPERM` no `realpath` do diretório do usuário no sandbox.
Foi reutilizada a solução já documentada: `NODE_OPTIONS` com
`--preserve-symlinks --preserve-symlinks-main`, apenas no processo de teste.
Nenhuma variável persistente, configuração npm ou configuração Codex foi criada.

## 4. Escolhas e ajustes aplicados

O fluxo principal já funcionava. A instalação global tinha Pillow **10.4.0**,
abaixo do manifesto, e não tinha openpyxl. Foi criada somente uma `.venv` local
com Python 3.12.1, sem acesso aos pacotes globais. O pip instalou wheels oficiais
do PyPI: **Pillow 12.3.0**, **openpyxl 3.1.5**, **et_xmlfile 2.0.0**. `pip check`
aprovou. As faixas existentes do manifesto foram mantidas.

O launcher recebeu duas mudanças relacionadas: prioriza o Python da `.venv` se
válido e omite `pip --user` dentro de uma venv, onde essa opção não é aceita.
Mantém a busca global e o destino legado de instalação fora de venv. Isso permite
que os `.bat` existentes utilizem as dependências locais sem ativação do ambiente.
Não há nova dependência do runtime obrigatório.

Não foi registrada integração MCP Playwright: as ferramentas desse servidor não
estão expostas nesta sessão. Foi reaproveitada a biblioteca Playwright existente
para um smoke descartável. Esse teste comprova navegador e aplicação via API
Node, não o transporte MCP nem integração Playwright em outros clientes.

AI-Memory e Langfuse não foram instalados, reconfigurados ou ativados para
capturar esta sessão. Nenhuma chave, autenticação, hook ou serviço foi alterado.

## 5. Comandos executados e resultados

Os comandos abaixo foram executados no PowerShell, na raiz, com o interpretador
explicitado. `LOCALAPPDATA` e `USERPROFILE` foram redirecionados apenas nos
processos de teste para subdiretórios de `artifacts/windows-native-2026-12-03`.
Isso isolou configurações, bancos e raízes de exportação da carreira existente.

```powershell
Get-Location
$PSVersionTable
Get-Command git,rg,py,python,node,npm.cmd
git --version
rg --version
py -0p
node --version
npm.cmd --version
git -c safe.directory="$($PWD.Path.Replace('\','/'))" status --short --branch
git -c safe.directory="$($PWD.Path.Replace('\','/'))" worktree list

C:\Python312\python.exe -m compileall -q atlas scripts tests run.py
C:\Python312\python.exe -B -m unittest discover -s tests -v
C:\Python312\python.exe -m venv .venv
.\.venv\Scripts\python.exe -m pip install --disable-pip-version-check --only-binary=:all: --progress-bar off -r requirements-media.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v

$env:NODE_OPTIONS='--preserve-symlinks --preserve-symlinks-main'
npm.cmd --prefix frontend test
npm.cmd --prefix frontend run check
node --check atlas/static/app.js

# LOCALAPPDATA/USERPROFILE isolados antes dos testes do launcher e da aplicação.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\launch_windows.ps1 -Mode dependencies
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\launch_windows.ps1 -Mode debug
node artifacts\windows-native-2026-12-03\browser-smoke.cjs
git -c safe.directory="$($PWD.Path.Replace('\','/'))" diff --check
```

| Verificação | Resultado observado |
| --- | --- |
| Compilação Python | Saída 0. |
| Backend com Python global | **418 testes**, zero falhas, zero skips, 24,540 s. |
| Backend na nova venv | **418 testes**, zero falhas, zero skips, 24,005 s. |
| Dependências opcionais | Import do Atlas/Pillow/openpyxl, `pip check` e leitura/gravação de WebP/XLSX aprovados. |
| Frontend | **53 testes**, zero falhas/skips; TypeScript estrito e paridade do bundle aprovados; sintaxe aprovada. |
| Launcher, modo dependencies | Saída 0, selecionou `.venv\Scripts\python.exe`, detectou pacotes prontos; sem instalação global. |
| Launcher completo, modo debug | Iniciou com a venv, compilou frontend, carregou referências e respondeu `GET /api/status`; encerramento por `/api/shutdown`, saída 0. |
| Aplicação isolada | Escolheu `127.0.0.1:8766`, banco e exportação dentro de `artifacts`; zero carreiras/snapshots; nenhum outro processo foi encerrado para liberar uma porta. |
| Interface em Edge real | Abriu bundle real, conferiu seletores sem carreira, abriu Configurações, conferiu idioma e voltou à visão geral; sem `pageerror`, HTTP 4xx/5xx relevante ou solicitações externas. |
| Preservação do bundle | A compilação automática do launcher produziu bytes idênticos ao bundle anterior. |
| Conferência final após edições paralelas | **419 testes Python**, zero falhas/skips, 26,964 s; **54 testes frontend**, zero falhas/skips; compilação Python, TypeScript/paridade, sintaxe JavaScript e `git diff --check` aprovados. |

Os totais 418/53 correspondem ao estado inicial testado; 419/54 correspondem à
última execução no checkout compartilhado. `final-scope.json` separa as mudanças
desta rodada das edições paralelas. O bundle permaneceu idêntico imediatamente
após o teste do launcher; a edição posterior do bundle pertence ao trabalho
paralelo e passou novamente na checagem de paridade.

A primeira tentativa do roteiro Playwright falhou por esperar visibilidade de
um `<option>` em um seletor fechado. A verificação foi corrigida para presença
no DOM; a repetição passou. Foi um erro no roteiro descartável, sem alteração do
frontend. A primeira tentativa de executar `py` após trocar `USERPROFILE` também
não iniciou o Python (saída 109); os testes foram executados com o caminho
absoluto do interpretador, evitando a resolução por perfil do launcher Python.

Logs, resultados JSON, hashes iniciais, backup do launcher, roteiro e captura de
tela estão em `artifacts/windows-native-2026-12-03/`, ignorado pelo Git.
Os processos dos smokes foram encerrados; nenhum serviço de teste ficou instalado.

## 6. Pendências, limites e reversão

Os itens Node 22 e GitHub CLI abaixo descrevem o fechamento da primeira rodada.
Foram resolvidos no complemento da seção 7, com autorização posterior do usuário.

- **Node 22 nativo não disponível no PATH**: falta para repetir exatamente a
  versão da CI. Node 20.10.0 passou nos comandos existentes; o runtime do Codex
  também contém Node 24.22.3, mas não foi usado como substituto do Node 22.
  Se for necessário padronizar o SDK do Windows, usar a distribuição oficial
  Node.js 22 com npm; nenhuma instalação global foi aplicada nesta rodada.
- **GitHub CLI ausente no PATH**: faltaria o binário oficial `gh.exe` e uma
  consulta autenticada de leitura para homologar a CLI. A integração GitHub
  existente supriu a leitura necessária; nenhuma credencial foi criada/migrada.
- Transporte Playwright MCP, captura no FC26/Live Editor, provedor de IA real e
  execução remota de CI **não foram validados** nesta rodada. Os testes de
  aplicação usam um banco vazio e fixtures, sem importar exportações reais.
- O modo dependencies foi validado com a venv já preparada. Não se reinstalaram
  pacotes apenas para forçar seu ramo de instalação; a instalação real na venv
  foi comprovada pelo pip e pelos testes posteriores.

Para desfazer, primeiro encerrar qualquer Atlas que esteja utilizando a `.venv`.
Restaurar somente `launch_windows.ps1` a partir de
`artifacts/windows-native-2026-12-03/launch_windows.ps1.before`, se não houver
alterações posteriores nesse arquivo; esse backup conserva os bytes originais.
Remover a subseção Windows e o link adicionados em `continuous-integration.md`,
e remover este relatório. Excluir somente a `.venv` criada neste checkout remove
os três pacotes locais e o interpretador virtual. Excluir somente o diretório
`artifacts/windows-native-2026-12-03` remove os bancos, perfis, logs e fixtures de
teste; não remove a carreira em `%LOCALAPPDATA%\ProjectAtlasTracker`.

`safe.directory`, `NODE_OPTIONS`, `LOCALAPPDATA` e `USERPROFILE` foram limitados
aos comandos/processos executados, portanto não exigem reversão de configuração
persistente. Nenhum commit, push, merge, alteração de remoto ou limpeza de
worktree foi realizado.

## 7. Complemento — Node 22, GitHub CLI e AI-Memory

O usuário autorizou resolver Node 22 e GitHub CLI no Windows, reaproveitando as
credenciais existentes e preservando WSL e configurações compartilhadas.

### Node 22

Foi instalada a distribuição ZIP oficial **Node 22.23.5 x64**, com **npm 10.9.9**,
em `.tools/windows/node-v22.23.5-win-x64`. Essa versão pertence à linha 22 exigida
pela CI. O pacote veio de [nodejs.org](https://nodejs.org/dist/v22.23.5/), com
SHA-256 conferido contra o `SHASUMS256.txt` oficial. A instalação Node 20 global,
o registro do Windows e os PATHs persistentes do usuário/máquina não mudaram.

### GitHub CLI e credencial Windows

Foi extraído o ZIP oficial **GitHub CLI 2.106.0 amd64** em
`.tools/windows/gh_2.106.0_windows_amd64`, conferindo o SHA-256 contra o manifesto
do [release oficial](https://github.com/cli/cli/releases/tag/v2.106.0).
Versões, caminhos, URLs e hashes estão em `tools/windows-toolchain.json`.
Os binários e o diretório de configuração local são ignorados pelo Git.

O Git já usava `credential.helper=manager` no Windows. A consulta de credencial
falhou sob `CodexSandboxOffline` e funcionou no contexto Windows existente
`alang`, com prompts desabilitados. Não houve login, criação/migração de token ou
consulta ao cofre do WSL. `scripts/gh_windows.ps1` reaproveita essa credencial
com `git credential fill`, captura o resultado em memória e define `GH_TOKEN`
somente durante o comando. Os valores do ambiente são restaurados em `finally`.
Não imprime nem grava o token. Se `GH_TOKEN`/`GITHUB_TOKEN` já estiver presente,
reaproveita-o. O comando é fixado para a credencial `github.com` deste fluxo.

`GH_CONFIG_DIR` também é temporariamente isolado em `.tools/windows/gh-config`,
preservando a configuração compartilhada do CLI. Comandos locais como
`gh --version` não consultam credenciais. Uma função `gh` preexistente não é
sobrescrita; nesse caso pode-se chamar `scripts/gh_windows.ps1` explicitamente.

### Uso no PowerShell nativo

```powershell
# O primeiro ponto faz dot-source; não altera PATH persistente.
. .\scripts\use_windows_tools.ps1
node --version
npm.cmd --version
gh --version

npm.cmd --prefix frontend test
npm.cmd --prefix frontend run check
node --check atlas/static/app.js

gh api user --jq .login
gh repo view oalangomes/Project_Atlas_Tracker --json 'nameWithOwner,url,defaultBranchRef'
```

O terminal passa a resolver Node e npm locais. A função `gh` chama o wrapper que
reaproveita o GCM. Se for necessário usar o launcher com esse Node, iniciar o
`.bat` no mesmo terminal ativado. Terminais novos e a instalação global continuam
com a resolução anterior até ativação explícita. Não há modificação em perfis
PowerShell, Codex, Git ou WSL.

No sandbox Windows do Codex, a checagem Node continuou usando o ajuste de processo
`NODE_OPTIONS=--preserve-symlinks --preserve-symlinks-main`, já documentado acima.
Não é uma variável persistente definida pelo script de ativação.

### Evidência desta rodada

| Verificação | Resultado observado |
| --- | --- |
| ZIPs oficiais | Ambos passaram na conferência SHA-256; hashes preservados no manifesto local. |
| Resolução Node | `process.platform=win32`, x64, `v22.23.5`, executável dentro deste checkout. |
| Frontend com Node 22 | **55 testes aprovados**, zero falhas/skips; TypeScript estrito, paridade do bundle e sintaxe aprovados. |
| Consistência durante a execução final | Hashes das fontes, testes, manifesto/lockfile, configuração, gerador e bundle não mudaram durante os comandos. |
| CLI autenticado, Windows PowerShell 5.1.19041.6456 | `gh api user` retornou **oalangomes**; `gh repo view` confirmou **oalangomes/Project_Atlas_Tracker**, branch padrão **master**; ambos saída 0. |
| Tratamento de erro do wrapper | Comando inexistente retornou saída 1; ambiente de autenticação restaurado também nesse caso. |
| Ativação | Parsing PowerShell, ativação repetida sem duplicar Node no PATH, versão local e reversão do PATH aprovados. |
| Configurações compartilhadas | Hashes de `config.toml` e `hooks.json` do Codex permaneceram idênticos durante a validação autenticada. |

Os 55 testes refletem novas edições paralelas no frontend, preservadas. A primeira
checagem de paridade nesta rodada encontrou um bundle temporariamente divergente
durante esse trabalho; a comparação seguinte coincidiu sem sobrescrever o bundle.
A execução final estável passou. Não se regenerou o bundle de terceiros para
contornar essa falha. Não foi necessário repetir a suíte Python nesta rodada,
que altera apenas ferramentas de desenvolvimento e documentação.

As primeiras verificações também identificaram dois ajustes no wrapper local:
lista de campos JSON passada como uma única string no PowerShell e seleção
explícita do overload de `String.Split` compatível com PowerShell 5.1. As
validações acima foram feitas depois dessas correções.

Logs e resultados ficam em `artifacts/windows-tools-2026-12-03/`, incluindo
`verified-downloads.json`, `node22-result-final.json`, `github-cli-result.json`
e os logs dos testes. Os downloads oficiais foram feitos com rede autorizada,
depois que o sandbox bloqueou as consultas HTTPS. Não se desabilitou TLS.

### Estado observado do AI-Memory

O MCP já está registrado no perfil compartilhado do Codex com
`http://127.0.0.1:49374`. A inspeção nativa `Get-NetTCPConnection` mostrou o
listener atendido por **`C:\Program Files\WSL\wslrelay.exe`**. Portanto, o
endpoint disponível ao cliente Windows encaminha para um serviço no WSL.

Os hooks de captura em `C:\Users\alang\.codex\hooks.json` apontam para
`/home/alangomes/.local/bin/ai-memory`, um caminho Linux. Sua presença não
comprova execução/captura na sessão nativa Windows. Nesta rodada foi feita
somente uma consulta MCP de status, sem escrita ou ativação de captura; ela
resolveu o escopo implícito como `default / oalangomes-fetchcore` por
`shared_slot`, não como Atlas. Nenhuma informação desse outro projeto foi usada
na implementação ou na análise do Atlas.

As notas locais lidas em `C:\Users\alang\.codex\memories` são um mecanismo
distinto do serviço AI-Memory. A preparação anterior consultou essas notas, não
a base MCP do AI-Memory. Não há evidência suficiente nesta inspeção para afirmar
que a sessão Atlas nativa está sendo capturada. Não foram executados os hooks,
alterado o escopo, criado um marcador de captura, ou alterado/reiniciado o serviço
WSL. A autorização desta rodada não incluiu ativar captura real.

### Reinstalação e reversão

Para reinstalar os portáteis, usar as URLs de `tools/windows-toolchain.json`,
baixar os ZIPs e os manifestos SHA-256 oficiais para `artifacts`, conferir os
hashes do manifesto e extrair para os diretórios indicados. O ZIP de Node já
contém `node-v22.23.5-win-x64`; o ZIP do CLI foi extraído dentro de
`gh_2.106.0_windows_amd64`. Não são instaladores MSI e não alteram o registro.

Para desfazer a ativação no terminal:

```powershell
if ($AtlasWindowsToolsAddedGhFunction) { Remove-Item Function:gh }
$env:PATH = $AtlasWindowsToolsPreviousPath
```

Fechar esse terminal também encerra a ativação. Para desfazer a instalação,
excluir somente `.tools/windows` deste checkout. Para desfazer os ajustes
versionáveis desta rodada, remover `scripts/use_windows_tools.ps1`,
`scripts/gh_windows.ps1`, `tools/windows-toolchain.json`, a linha
`/.tools/windows/` adicionada ao `.gitignore`, e os trechos de documentação deste
complemento. Excluir `artifacts/windows-tools-2026-12-03` remove somente os
downloads, logs e fixtures desta rodada. Nenhuma reversão no WSL ou em
configurações/credenciais compartilhadas é necessária. Sem commit ou push.
