# Regressão contínua do Atlas — OPS-01

Os dois workflows existentes foram ampliados em 02/12/2026, sobre `aea2e30`,
para cobrir o backend completo e a seleção/navegação do frontend. Não há novo
framework de testes, serviço ou dependência de execução do Atlas.

## Gatilhos e verificações

Ambos executam em qualquer `pull_request`, em `push` para `master` e por
`workflow_dispatch`. Não usam filtros de caminhos: módulos, testes, configuração
e ferramentas novos não ficam fora da regressão por uma lista desatualizada.
Isso inclui PRs documentais. O token só recebe `contents: read`; uma execução
mais recente do mesmo workflow/ref cancela a anterior.

| Workflow existente | Job | Verificações |
| --- | --- | --- |
| [p0-frontend.yml](../.github/workflows/p0-frontend.yml) · Atlas frontend regression checks | `contract-ui-build`, Ubuntu, Node 22 | Instalação pelo lockfile; `selection.test.cjs`; compilação TypeScript estrita; equivalência entre fontes e bundle; sintaxe do bundle; whitespace do commit. |
| [commission-prompt-contract.yml](../.github/workflows/commission-prompt-contract.yml) · Atlas backend regression checks | `commission-policy`, matriz Ubuntu/Windows, Python 3.12 | Compilação de `atlas`, `scripts`, `tests` e `run.py`; descoberta de todos os testes Python, incluindo Comissão, dados, extração e relatórios; whitespace do commit. |

Os nomes dos arquivos e IDs dos jobs foram preservados. O job de backend agora
tem variantes de matriz; regras de branch que exigirem checks pelo nome devem
ser conferidas contra os nomes efetivamente publicados pelo GitHub. Esta mudança
não configura proteção de branch. Os checkouts buscam dois commits para
`git diff --check HEAD^ HEAD` conferir o patch, e não apenas uma árvore limpa.

O frontend instala a versão **5.9.3** de TypeScript já fixada em
`frontend/package-lock.json`, sem scripts de instalação. Não depende mais de um
compilador temporário de outra versão obtido com `npx`.

## Build e execução local

### Windows nativo e dependências locais

O launcher Windows prioriza `.venv\Scripts\python.exe` quando esse interpretador
existe e atende ao requisito Python 3.11+. Sem uma venv válida, conserva a busca
pelos interpretadores globais. Para preparar os recursos opcionais de mídia no
checkout, sem instalar pacotes no Python global:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: -r requirements-media.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
.\install_optional_dependencies.bat
```

O modo `dependencies` instala na venv selecionada; fora de venv mantém o destino
legado `--user`. A abertura normal continua sem instalar pacotes automaticamente.
Não é necessário ativar a venv nem mudar a política de execução do PowerShell.
A `.venv` é ignorada pelo Git. Node e npm continuam sendo ferramentas separadas.

A [validação nativa de 03/12/2026](windows-native-validation-2026-12-03.md)
registra ambiente, ferramentas reaproveitadas, resultados, limitações e reversão.

Para usar o Node 22 e o GitHub CLI portáteis deste checkout em um terminal
PowerShell nativo, executar `. .\scripts\use_windows_tools.ps1`. A ativação vale
apenas para esse processo. A função `gh` usa a credencial GitHub já existente no
Git Credential Manager do Windows, sem novo login ou token em arquivo. O
[complemento de validação](windows-native-validation-2026-12-03.md#7-complemento--node-22-github-cli-e-ai-memory)
documenta versões, instalação, comandos, escopo e reversão. Em um sandbox com
outro usuário, o acesso ao cofre do Windows exige execução no contexto autorizado
do usuário proprietário; os comandos de versão e frontend não exigem credenciais.

### Comandos da CI

Na raiz do checkout:

```powershell
python -m compileall -q atlas scripts tests run.py
python -B -m unittest discover -s tests -v
npm ci --prefix frontend --ignore-scripts --no-audit --no-fund
npm --prefix frontend test
npm --prefix frontend run check
node --check atlas/static/app.js
git diff --check
```

`npm ci` prepara as dependências do diretório escolhido. Para validar instalação
limpa preservando um `node_modules` de trabalho, executar em uma cópia isolada.
Não é necessário iniciar o Atlas, importar pacotes ou acessar a carreira real.

O gerador existente [tools/build_frontend.mjs](../tools/build_frontend.mjs) usa
o compilador instalado no frontend e a lista de arquivos e regras do
`frontend/tsconfig.json`. Sua antiga lista fixa omitia relatórios e comparação;
ela deixou de ser uma segunda definição do build.

- `npm --prefix frontend run check` compila em diretório temporário e compara
  o resultado com `atlas/static/app.js`, sem escrever no bundle distribuído.
  Ignora apenas a diferença de finais de linha CRLF/LF. Erro de tipos ou bundle
  desatualizado encerra com falha.
- `npm --prefix frontend run build` gera o candidato `frontend/.build/app.js`.
  Para distribuir, seguir a [publicação explícita do bundle](atlas-cycle11-operations.md#publicação-explícita-do-bundle)
  e incluir o bundle atualizado junto com a mudança das fontes.
- `npm --prefix frontend test` executa os testes existentes de seleção e
  navegação com o compilador local, inclusive descarte de respostas tardias,
  histórico, comparação e relatório de atributos.

## Evidência local de 02/12/2026

| Verificação executada | Resultado observado |
| --- | --- |
| Compilação Python e suíte completa no Windows, Python 3.12.1 | **299 testes**, todos aprovados, sem skips; suíte em **11,033 s**. |
| Suíte completa no Ubuntu-A2/WSL | **299 testes**, **293 aprovados e seis skips**, em **3,369 s**. Os skips são proteção DPAPI e credenciais específicas do Windows; não representam falha nem homologação Windows pelo Linux. |
| `actionlint` instalado no WSL, nos dois workflows finais | Aprovado; YAML e gatilhos sem filtros de paths também conferidos. |
| Instalação limpa com `npm ci` em cópia de fontes, testes, configuração e bundle | Instalou o TypeScript fixado sem alterar o lockfile nem as dependências do checkout de trabalho. |
| Testes frontend na cópia limpa, Node 20.10.0 | **28 aprovados**. Compilação estrita, paridade do bundle e sintaxe aprovadas. |
| Frontend na mesma cópia pelo Ubuntu-A2/WSL, Node 24.13.0 já instalado | **28 aprovados**, compilação estrita, paridade e sintaxe aprovadas. Não substitui a execução hospedada com Node 22. |
| Bundle propositalmente alterado na cópia | `check` rejeitou com saída 1 e preservou o arquivo alterado para diagnóstico. |
| Erro de tipos proposital na cópia | `check` rejeitou com `TS2322`, saída 1, e preservou o bundle. |
| Apenas finais de linha CRLF/LF diferentes | `check` aprovou sem reescrever o arquivo. |
| Comando canônico de build na cópia | Gerou o mesmo bundle; o bundle do checkout de trabalho permaneceu intacto. |

Os cenários negativos só modificaram a cópia isolada e foram restaurados ao
final. Evidência local ignorada pelo Git:
`artifacts/ci-ops01/validation.json` e `artifacts/ci-ops01/fixture.json`.
Em comandos Node dentro do sandbox Windows deste chat, foi necessário
`NODE_OPTIONS=--preserve-symlinks --preserve-symlinks-main` devido à restrição de
`realpath` do diretório do usuário. Essa opção não foi adicionada aos workflows.

## Homologação remota — 02/12/2026

OPS-01 **entregue no recorte**. A implementação foi publicada em `master` no
commit [0db46f4102d56696501c01d2c97ab75db10b8bf0](https://github.com/oalangomes/Project_Atlas_Tracker/commit/0db46f4102d56696501c01d2c97ab75db10b8bf0).
Ambos os workflows foram disparados por **push** desse SHA, concluíram com
`success`, e os logs dos três jobs foram conferidos. Não houve falha de CI nem
necessidade de correção ou reexecução.

| Execução / job | Ambiente observado | Resultado remoto |
| --- | --- | --- |
| [Frontend #27](https://github.com/oalangomes/Project_Atlas_Tracker/actions/runs/46952892439) · [contract-ui-build](https://github.com/oalangomes/Project_Atlas_Tracker/actions/runs/46952892439/job/143718925643) | Ubuntu, Node **22.23.5**, npm **10.9.9**, TypeScript do lockfile | **28 testes aprovados**, zero falhas; instalação limpa, compilação estrita, paridade do bundle, sintaxe e whitespace aprovados. |
| [Backend #31](https://github.com/oalangomes/Project_Atlas_Tracker/actions/runs/46952892485) · [commission-policy (windows-latest)](https://github.com/oalangomes/Project_Atlas_Tracker/actions/runs/46952892485/job/143718925739) | Windows Server 2025, Python **3.12.10** | **299 testes aprovados**, sem skips, em **24,728 s**; compilação e whitespace aprovados. |
| Mesma execução · [commission-policy (ubuntu-latest)](https://github.com/oalangomes/Project_Atlas_Tracker/actions/runs/46952892485/job/143718926743) | Ubuntu, Python **3.12.16** | **299 descobertos: 293 aprovados e seis skips esperados de DPAPI/credenciais Windows**, em **3,141 s**; compilação e whitespace aprovados. |

O acompanhamento também confirmou `success` para os dois workflows pelo
`runnerctl ci watch oalangomes/Project_Atlas_Tracker --sha
0db46f4102d56696501c01d2c97ab75db10b8bf0 --json`. O fallback ao RunnerOps foi
usado durante uma falha transitória de conexão da integração GitHub; a integração
voltou a responder e forneceu os logs e conclusões finais.

Esta rodada comprova o gatilho de push e os ambientes hospedados acima. Não houve
PR nem execução manual; em um PR futuro, registrar também o SHA de merge testado
quando diferir da cabeça da branch. Proteção obrigatória de branch continua fora
do escopo; não confundir uma configuração de gatilho com evidência de execução
desse evento específico.

Os testes usam fixtures e serviços simulados quando aplicável. CI verde não
comprova captura no FC26, instalação real, qualidade esportiva de IA ou contrato
de provedor externo; esses gates continuam nos itens próprios do backlog.
