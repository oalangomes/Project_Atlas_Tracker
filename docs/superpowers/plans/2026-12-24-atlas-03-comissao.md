# 03 · Investigação, contrato e homologação · Plano de implementação

> **Para agentes executores** — Na execução autorizada, usar Superpowers `executing-plans` por tarefa, ou `subagent-driven-development` se a delegação tiver sido escolhida. Marcar os passos concluídos com caixas de seleção.

**Objetivo** — Permitir que a Comissão investigue com menos leituras, entregue afirmações verificáveis e preserve diagnósticos úteis sob rejeição.

**Arquitetura** — O Atlas decide magnitudes e direção, a ponte concede leituras tipadas e o modelo seleciona evidências e interpreta. O adaptador experimental converte somente estrutura e chama os mesmos verificadores finais. A publicação continua exclusiva de edições válidas.

**Tecnologias** — Python do projeto, SQLite H em leitura, unittest, HTTP nativo, Sports MCP Evolution, OpenCode local, TypeScript e node:test quando houver interface.

**Especificação** — [Paridade global e Comissão](../specs/2026-12-24-atlas-paridade-global-design.md). Ler junto com o [inventário bidirecional](2026-12-24-atlas-inventario.md) e a [matriz de verificação](../../atlas-intelligence-matriz-paridade.md).

## Restrições globais

- Plano para execução posterior. Preservar a árvore local e o pacote fixo. Sem commit, push, merge, reinício, nova dependência, promoção de modelo ou Etapa 5 sem instrução específica.
- H operacional em leitura, sem cópia, reconstrução, workspace alternativo ou alteração provocada de revisão. Usar os exemplos sintéticos existentes para provas negativas.
- Preservar autenticação, visibilidade, teto de corte, identidade, proveniência, privacidade, limites e validação factual. MCP com até 50 itens e 60 KiB na resposta completa. Comissão com 8 chamadas, 16.384 bytes de evidência, 32 páginas e 512 KiB de fonte.
- Caminhos a partir da raiz. Usar PowerShell, `.venv/Scripts/python.exe -B -m unittest` e os módulos indicados. Primeiro confirmar a falha pelo motivo esperado, depois testar a menor mudança e registrar os resultados. Fazer revisão local por tarefa. Nomes de arquivos novos e interfaces abaixo são propostas.
- Uma prova sintética não dá aceite operacional. Qualquer variante esportiva pendente impede o aceite global.

---

## Ordem experimental

Usar a [linha de base](../../atlas-intelligence-homologacao-real-20261224.md). As 24 tentativas abertas terminaram sem parecer aceito. Só cinco rastros registraram consulta de fundamento. Uma ferramenta individual não estabelece os líderes do elenco. Os seis timeouts do GPT-OSS em 120 s não identificam, sozinhos, o componente lento.

1. Medir o fluxo atual com telemetria mínima e contrato atual.
2. Acrescentar os produtos do [plano 02](2026-12-24-atlas-02-produtos.md) mantendo a estrutura de saída.
3. Alterar apenas a orientação de investigação e comparar sob os mesmos limites.
4. Experimentar apenas a representação compacta da resposta, preservando as provas já exigidas. Examinar custo e qualidade entre rodadas. Mudança de modelo, versão, pergunta, tempo ou corte exige nova referência.

### C1 · Localizar o ponto de interrupção

**Modificar** `atlas/intelligence_engine.py` em `execute` e `_completed`, `atlas/intelligence_investigation.py` em `stats`, `atlas/intelligence.py` em `_analyze` e `tests/qualify_intelligence_live.py` em `conversation`. **Testar** `tests/test_intelligence_engine.py`, `tests/test_intelligence_live.py` e `tests/test_intelligence.py`.

**Interface proposta** — `diagnostic(phase: str, started: float, now: float, calls: int) -> dict` produz apenas telemetria do host. Manter `contract_error` para caminho, motivo e tipo. Não gravar entrada ou saída do modelo neste objeto.

- [ ] Criar teste de erro antes de uma ferramenta, depois da última consulta e durante validação. Rodar `.venv/Scripts/python.exe -B -m unittest tests.test_intelligence_engine tests.test_intelligence_live`. Esperar falha por fase não registrada.

```python
def test_no_payload_in_diagnostic(self):
    info = diagnostic("validation", 10.0, 10.25, 4)
    self.assertEqual(info, {"phase":"validation", "elapsed_ms":250, "calls":4})
    self.assertEqual(diagnostic("texto privado", 1, 1, 0)["phase"], "unknown")
```

- [ ] Medir com relógio monotônico. Só relatar fases observadas. O tempo fora das ferramentas pode incluir inicialização, fila e transporte. Não atribuir todo esse tempo à inferência.

```python
def diagnostic(phase, started, now, calls):
    phases = {"startup", "tool", "waiting_final", "trace", "parse", "validation", "publication"}
    return {"phase":phase if phase in phases else "unknown",
            "elapsed_ms":round(1000 * (now - started)), "calls":calls}
```

- [ ] Em `_completed` distinguir número de eventos, ID de consulta, nome de operação, argumento e resultado divergentes, preservando `tool_trace_mismatch` como código público. Recusar evento repetido e sessão trocada. Registrar apenas códigos de motivo permitidos. Capturar os tokens reportados quando disponíveis e guardar ausência como desconhecida.
- [ ] Testar erro de JSON, cancelamento, tempo esgotado, orçamento, discrepância de rastro e rejeição factual. Confirmar que não há resposta bruta, mensagem de parser com conteúdo do modelo, material privado, nova memória ou edição aprovada. Revisar a política de diagnóstico em `docs/atlas-intelligence-stage-4.md`. Qualquer ensaio futuro com a resposta final rejeitada exige autorização e política próprias.

### C2 · Ligar os seis produtos sem ampliar permissões

**Modificar** `scripts/atlas_investigation_mcp.py`, `atlas/intelligence_investigation.py`, `atlas/intelligence_products.py`, `frontend/src/views_intelligence.ts` e `tests/qualify_intelligence_live.py`. **Testar** `tests/test_intelligence_investigation.py`, `tests/test_intelligence_live.py` e `frontend/tests/selection.test.cjs`.

**Interface** — `operation(args, start, end, club)` continua devolvendo ferramenta e filtros. Após a resolução do escopo, mapear para `get_sporting_report`, `report=performance`, `section=collective` e o `product` de D6–D8. A consulta não aceita caminhos, flags privados, workspace, snapshot, revisão ou SQL nos argumentos do modelo.

- [ ] Adicionar caso vermelho que verifica a tradução de uma pergunta coletiva. Preservar as 17 operações originais. Só ativar cada uma das seis novas após prova de paridade. Usar o prefixo `atlas_` exposto pelo OpenCode, sem duplicá-lo em `OPTIONS`.

```python
def test_collective_ranking(self):
    args = dict(fonte="ranking_fundamento", motivo="Avaliar criação", periodo="temporada",
                fundamento="criacao", indicador="key_passes", origem="matchStats",
                unidade="per90", ordem="desc")
    name, filters = operation(args, "2026-07-05", "2027-01-10", 1929)
    self.assertEqual(name, "get_sporting_report")
    self.assertEqual(filters, dict(report="performance", section="collective",
        product="ranking", foundation="criacao", metric="key_passes",
        source="matchStats", unit="per90", direction="desc"))
```

- [ ] Definir argumentos obrigatórios e opcionais por operação. O validador atual exige conjunto exato. Preservar essa regra para as antigas. Para as novas, conferir faltas e excedentes antes de construir filtros, incluindo a exclusividade entre jogador e coorte. O prazo é verificado no servidor e no host.

```python
def valid_keys(args, required, optional):
    fields = set(args) - {"fonte", "motivo"}
    return set(required) <= fields <= set(required) | set(optional)
```

- [ ] Mapear `comparar_jogadores` a `comparison`, `dossie_jogador` a `dossier`, `constancia` a `consistency`, `evolucao_desempenho` a `evolution` e `contexto_competitivo` a `opposition`. Validar titular do fato, fonte, recorte, filtros e amostra. Preservar direção, unidade e base nas diferenças. Manter verificação dos recibos em `_Products.read`. Impedir que uma lista parcial seja descrita como a população inteira.
- [ ] Testar primeira e última página, recibo adulterado, fundamento incompatível, pessoa errada, filtro temporal omitido na navegação e perfil individual tentando consultar coorte. Abrir a origem pelo corte e filtros guardados. Se a tela não reproduzir o filtro, mostrar a evidência original com aviso e impedir que uma janela diferente pareça a mesma.
- [ ] Rodar `.venv/Scripts/python.exe -B -m unittest tests.test_intelligence_investigation tests.test_intelligence_live tests.test_intelligence_context`. Validar a interface com `node tools/build_frontend.mjs`, examinar o candidato antes de atualizar o bundle pelo fluxo do projeto, depois `node tools/build_frontend.mjs --check` e `node --test frontend/tests/selection.test.cjs`.

### C3 · Disciplina e limites

**Modificar** `atlas/intelligence_investigation.py` em `consult`, `_read` e `_charge`, `atlas/intelligence_engine.py` em `_system` e `conversation_contract` e a orientação nativa `.opencode/skills/atlas-sports-investigation/SKILL.md`. **Testar** `tests/test_intelligence_investigation.py` e `tests/test_intelligence_engine.py`.

- [ ] Reproduzir a pergunta sobre criação diante de vários atletas. Provar que o produto coletivo retorna líderes e cobertura em uma consulta do agente. Para Robertson, verificar uso do dossiê e eventual detalhe. Para MacKenzie, procurar uma contraprova de utilização antes de avaliar produção.
- [ ] Testar deduplicação por consulta efetiva. Motivo reformulado não gera novo fato. Preservar filtros aplicados somente na projeção, como posição da base. Um mês diferente e uma fonte diferente são leituras distintas. Usar a revisão fixada pelo pacote.

```python
def test_reuse_without_changing_evidence(self):
    q = self.investigation()
    args = dict(fonte="desempenho", jogador=7, mes="2026-01", motivo="Conferir uso")
    first = q.consult(args)
    pages = q.pages
    again = q.consult({**args, "motivo":"Rever utilização"})
    self.assertEqual(again["reutilize"], first["consulta"])
    self.assertEqual(q.pages, pages)
    self.assertEqual(again["refs"], list(first["dados"]))
```

- [ ] Incluir nas respostas compactas o que resta de chamadas e o custo de evidência quando mensurável. Contar o envelope final. Se uma síntese não couber, retornar uma lacuna explícita dentro do limite ou recusar a chamada. Não cortar uma referência ou esconder uma população parcial. Preservar limites e o significado de chamada repetida.
- [ ] Orientar a Comissão a escolher uma síntese para perguntas coletivas, a buscar detalhe para dúvidas específicas e a concluir quando houver prova. Não oferecer IDs, conclusões, dicas por caso ou nomes de ferramentas nos enunciados da bateria. Não obrigar uma ferramenta em perguntas simples. Medir consultas úteis, repetidas e sem evidência.
- [ ] Executar `.venv/Scripts/python.exe -B -m unittest tests.test_intelligence_investigation tests.test_intelligence_engine`. Confirmar limites exatos e uma unidade acima de cada limite, com falha controlada e sem publicação parcial.

### C4 · Piloto de contrato compacto

**Criar** `atlas/intelligence_response.py` e `tests/test_intelligence_response.py`. **Modificar** `atlas/intelligence_engine.py`, `atlas/intelligence_investigation.py` e os exemplos da conversa. **Preservar** `atlas/intelligence_conversation.py` como verificador final e a leitura das edições anteriores.

**Desenho experimental** — Somente na sessão que o host iniciou explicitamente com a versão compacta. Cada seção contém texto e referências em sequência, por exemplo `["A amostra pede cautela.","F4"]`. O host extrai a união ordenada de referências declaradas. Nenhuma referência é inferida do texto. Perguntas factuais podem declarar `achados` diretamente. O formato vigente continua padrão até o teste comparativo.

- [ ] Reproduzir as falhas anteriores de lista, objeto errado, seção vazia, referência ausente, número literal e exemplo copiado. Executar `.venv/Scripts/python.exe -B -m unittest tests.test_intelligence_response`. Cada entrada compacta válida precisa gerar o mesmo objeto de domínio que o formato anterior.

```python
def test_explicit_refs_only(self):
    result = expand_sections({"interpretacao":["Amostra curta.","F4"]}, {"interpretacao"})
    self.assertEqual(result, {"achados":["F4"],
        "interpretacao":{"texto":"Amostra curta.", "refs":["F4"]}})
    for bad in ["frase", ["frase", {"ref":"F4"}], {"texto":"frase"}]:
        with self.assertRaises(ValueError):
            expand_sections({"interpretacao":bad}, {"interpretacao"})
```

- [ ] Implementar conversão estrutural estrita. `allowed` vem do host conforme o turno. Preservar comparações para o verificador original. Manter os limites de 12 achados e 4 comparações. Não converter saída inválida de uma versão tentando a outra.

```python
def expand_sections(raw, allowed):
    if not isinstance(raw, dict) or set(raw) - (allowed | {"achados", "comparacoes"}):
        raise ValueError("invalid_investigation")
    refs = raw.get("achados", [])
    if not isinstance(refs, list) or len(refs) > 12 or not all(type(r) is str for r in refs):
        raise ValueError("invalid_reference")
    result = {"achados":list(refs)}
    for key, value in raw.items():
        if key in allowed:
            if not isinstance(value, list) or not value or not all(type(x) is str for x in value):
                raise ValueError("invalid_narrative_references")
            result[key] = {"texto":value[0], "refs":value[1:]}
            if "achados" not in raw:
                for ref in value[1:]:
                    if ref not in result["achados"]:
                        result["achados"].append(ref)
    if "comparacoes" in raw:
        result["comparacoes"] = raw["comparacoes"]
    return result
```

- [ ] Traduzir erros para o contrato de rejeição seguro do host. Executar `Investigation.finish` uma vez sobre o objeto expandido. Quando houver `achados` explícitos, uma referência externa à lista continua inválida. Conferir fatos consultados, direção, suporte direto, contraprova, recomendação, limite, revisão e origem. Não corrigir um número digitado pelo agente.
- [ ] Rodar `tests.test_intelligence_response tests.test_intelligence_engine tests.test_intelligence_investigation tests.test_intelligence`. Qualquer contraprova antes recusada que seja aceita interrompe o piloto. Voltar ao formato anterior por seleção do host e conservar a versão de cada edição.

### C5 · Rodada operacional após autorização de execução

**Modificar** `tests/qualify_intelligence_live.py` e `tests/test_intelligence_live.py`. Manter os 12 enunciados, os quatro turnos e a retrospectiva. **Atualizar após a execução** `docs/atlas-intelligence-stage-4.md` e o registro de homologação, preservando as rodadas anteriores.

- [ ] Examinar `identity`, `historical_cuts` e `conversation`. Hoje o executor é específico de Plymouth, carreira 1, com 137 e 184 nos controles históricos. Confirmar os vínculos reais ou declarar o caso bloqueado. Não substituir o corte ativo pelo histórico nem usar o selamento de H/187 como premissa.
- [ ] Testar saída recusada e timeout. `evidence_check` deve conferir cada caso aplicável. Separar falta de evidência, erro de ferramenta e recusa por contrato. Uma cadeia falha bloqueia apenas turnos dependentes. Registrar grupos independentes até o fim.
- [ ] Preparar um diretório novo de evidências fora do workspace. Confirmar o executável local de OpenCode e os digests dos modelos. A função abaixo recebe os caminhos reais e uma identificação da rodada. O executor atual abre arquivos em modo exclusivo. Nunca sobrescrever evidência anterior.

```powershell
function Invoke-AtlasQualificationCase {
    param([string]$Authority, [string]$EvidenceDir, [string]$Round,
          [string]$CaseName, [string]$Model, [string]$OpenCode)
    $label = if ($Model) { $Model.Replace(':','-') } else { 'technical' }
    $out = Join-Path $EvidenceDir "$Round-$CaseName-$label.jsonl"
    if (Test-Path -LiteralPath $out) { throw "Rodada já registrada. Use uma identificação nova." }
    $parameters = @('--authority',$Authority,'--output',$out,'--case',$CaseName,'--timeout','120')
    if ($CaseName -eq 'probe') { $parameters += @('--hold','135') }
    if ($Model) { $parameters += @('--opencode',$OpenCode,'--model',$Model) }
    & .venv/Scripts/python.exe -B -m tests.qualify_intelligence_live @parameters
    $exitCode = $LASTEXITCODE
    if (-not (Test-Path -LiteralPath $out)) { throw "Sem artefato para $CaseName" }
    [pscustomobject]@{Case=$CaseName;Model=$Model;Exit=$exitCode;File=$out;
        SHA256=(Get-FileHash -LiteralPath $out -Algorithm SHA256).Hash}
}
```

- [ ] Executar `probe`, `reports`, `projections` e `history` com saída própria. Ampliar `reports` para incluir os pares do manifesto ou anexar a suíte independente de paridade global. Estabilidade e recibos não comprovam equivalência de valores. Se código, dados ou permissões não coincidirem, invalidar a composição afetada e prosseguir com controles independentes.
- [ ] Rodar `focus` para cada variante de contrato em separado. Rodar `sports` e `battery` em série com `qwen3.5:9b` e `gpt-oss:20b` nas condições equivalentes selecionadas. Repetir uma pergunta ampla para medir consistência. Preservar a classificação dos casos mesmo se o modelo falhar. Não misturar 120 s com o timeout padrão do serviço.
- [ ] Verificar CT-01 a CT-08, troca de seletor, cancelamento, navegação à evidência, edição anterior, indisponibilidade de memória e retrospectiva. Usar o navegador somente em ensaio autorizado e controlado. Não criar edições ou decisões no ambiente operacional para simular aceite.
- [ ] Relatar por pergunta e modelo a fase da falha, fontes, evidências aproveitadas, tempos, chamadas e orçamentos. Separar cobertura técnica sobre todas as tentativas, fidelidade factual de afirmações verificáveis, avaliação esportiva de entregas aceitas e utilidade final sobre todas as perguntas. Pontuar autonomia e escolha de ferramenta quando o rastro permitir. Não usar zero técnico como nota semântica de resposta inexistente.
- [ ] Exigir aprovação independente da paridade global de P5, da investigação sustentada e da jornada CU-03. A decisão continua pendente se não houver amostra adequada. Publicar índice com hashes, limitações e condições de reversão. Não promover modelo, avançar para a Etapa 5 nem ativar mudança em produção por resultado de piloto.
