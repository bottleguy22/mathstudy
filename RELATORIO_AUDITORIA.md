# Relatório de Auditoria Técnica Pré-Lançamento — Vellum / MathStudy Studio

**Data:** 2026-12-30  
**Repositório:** https://github.com/bottleguy22/mathstudy (branch `main`, commit `c9e1058`)  
**Avaliador:** Equipe multidisciplinar (Arquiteto, Segurança, QA, DevSecOps, DBA, Performance)  
**Escopo:** Desktop Python local (ThreadingHTTPServer) + interface Web (HTML/JS) em `localhost:8765`

---

## A. Resumo Executivo

O Vellum é um aplicativo desktop local (Python) com interface Web que roda em `127.0.0.1` (porta ~8765), expondo uma API REST para fluxos de estudo de matemática (explicar, formalizar, provar em Lean 4, importar respostas de contas Web). Armazena estado em IndexedDB no cliente e arquivos JSON em `LOCALAPPDATA/Vellum`. Não há backend relacional, autenticação, sessões nem JWT.

**Veredito geral:** NÃO PRONTO para lançamento público sem correções. Existem achados críticos de segurança (API key hardcoded commitada, XSS via renderer Markdown sem sanitização, SSRF via endpoints que aceitam `base_url` arbitrário) e lacunas de qualidade/testes. O app é adequadamente restrito a localhost, o que reduz a superfície, mas os achados acima comprometem confidencialidade e integridade.

| Seção | Status |
|-------|--------|
| A. Resumo Executivo | Completo |
| B. Findings de Segurança | 6 achados (2 críticos, 2 altos, 2 médios) |
| C. Findings de Qualidade | 4 achados |
| D. Findings de Performance | 3 achados |
| E. Findings de Reliabilidade | 3 achados |
| F. Roadmap de Remediação | 12 itens |
| G. Decisão de Release | Bloqueado |

---

## B. Findings de Segurança

### B1. API Key hardcoded e commitada (CRÍTICO)

**Arquivo:** `config.json:3,20`  
**Valor:** `AQ.Ab8RN6…[REDACTED]` (chave real removida deste relatório; ver `config.json`).  
**Risco:** A chave está no repositório Git (`commit c9e1058` já enviado ao `origin/main`). Qualquer pessoa com acesso ao repo (ou clone) obtém a chave da conta Gemini associada ao projeto. Permite uso indevido, esgotamento de cota/custos e possível revogação pelo provedor.  
**Recomendação:** Remover do repo e do histórico (`git filter-repo` / `BFG`), substituir por placeholder vazio, e carregar a chave via variável de ambiente ou input do usuário na UI. Nunca commitar segredos.

### B2. XSS via renderer Markdown sem sanitização (CRÍTICO)

**Arquivo:** `core/latex_renderer.py:35-53` (`markdown_latex_to_html`)  
**Risco:** `markdown.markdown(...)` é chamado com extensões padrão (`fenced_code`, `tables`, `nl2br`) **sem `safe_mode` nem sanitização HTML**. O Python-Markdown em modo padrão passa HTML bruto através. Conteúdo controlado pelo usuário (respostas de IA coladas via `/api/import_web_response`, erros do Lean 4 em `stderr`, prompts) fluem para `markdown_latex_to_html` e são injetados no DOM (`html` retornado nas respostas da API). Um atacante que consiga injetar `<img src=x onerror=...>` ou `<script>` numa resposta colada obtém execução de JS no contexto da aplicação local.  
**Vetores:** `/api/import_web_response` (texto colado pelo usuário), `/api/lean` (stderr do compilador no badge), `/api/followup` (history_text).  
**Recomendação:** Sanitizar a saída com `bleach` (permitir apenas tags seguras: `b,i,em,strong,code,pre,p,br,ul,ol,li,blockquote,table,thead,tbody,tr,th,td,math,annotation`) antes de retornar `html`. Ou forçar `safe_mode='escape'` / extensão `md_in_html` desativada. Aplicar sanitização também no `build_web_bridge_html` (prompt exibido em `<textarea readonly>` já usa `html.escape`, OK).

### B3. SSRF via endpoints que aceitam `base_url` arbitrário (ALTO)

**Arquivos:** `main.py` (`/api/models:702`, `/api/test_provider:721`), `core/llm_service.py` (`_generate_openai_compat`, `_generate_anthropic`)  
**Risco:** Os endpoints aceitam `base_url` do payload e fazem requisições HTTP (`urllib` / `httpx`) para esse endereço. Como o servidor está restrito a localhost (Host header), um atacante com execução local poderia direcionar requisições a serviços internos da rede da máquina (ex: `http://169.254.169.254` metadados de nuvem, `http://localhost:6379` Redis, etc.). Embora o alvo seja o próprio localhost, o `base_url` é controlado pelo cliente.  
**Recomendação:** Validar `base_url` contra allowlist de esquemas (`http://`, `https://`) e hosts permitidos (`127.0.0.1`, `localhost`, domínios conhecidos dos provedores). Bloquear endereços privados/metadados quando aplicável. Impor timeout curto.

### B4. Ausência de autenticação/controle de acesso na API local (ALTO)

**Arquivo:** `main.py` (`StudioHandler._is_local_request:360`)  
**Risco:** A proteção se baseia apenas no `Host` header (`127.0.0.1:port` / `localhost:port`) e opcionalmente `Origin`. Qualquer processo rodando na mesma máquina pode consumir todos os endpoints (`/api/config` devolve chaves configuradas parcialmente, `/api/shutdown` encerra o servidor, `/api/export_pdf` dispara Chromium). Não há token de sessão, API key de app nem bind exclusivo a usuário do SO.  
**Recomendação:** Para um app desktop local, o modelo de confiança é "usuário da máquina". Adicionar, no mínimo, verificação de `User-Agent` esperado e log de acessos. Considerar bind a `127.0.0.1` apenas (já feito) e documentar que o app não deve ser exposto à rede.

### B5. `config.json` expõe configurações de provedores sem máscara (MÉDIO)

**Arquivo:** `config.json`, endpoint `/api/config`  
**Risco:** `api_key` de provedores é retornada em `/api/config` (via `_merge_config_with_cycle`). Embora o pool status mascare chaves (`test_ai_router.py:50` verifica ausência de `api_key`), o endpoint de config devolve o dicionário completo.  
**Recomendação:** Mascarar `api_key` nas respostas da API (devolver apenas `key_hint` / `* * *`). Nunca retornar segredos completos via HTTP.

### B6. Payload de requisição sem limite rígido além de 50 MB e sem rate limiting (MÉDIO)

**Arquivo:** `main.py:390-394` (`_read_json` limita a 50 MB)  
**Risco:** Não há rate limiting por endpoint nem limite de tamanho de corpo além de 50 MB. Um cliente local malicioso (ou script em loop) pode saturar o servidor (`ThreadingHTTPServer` cria threads por requisição) e causar exaustão de memória/CPU (DoS local). `/api/export_pdf` dispara Chromium com HTML arbitrário — custo elevado.  
**Recomendação:** Adicionar rate limiting simples (token bucket por IP/Host) e limitar corpo de `/api/export_pdf` e `/api/import_web_response` a poucos MB. Limitar concorrência de exportação PDF (semaforo já existe em `pdf_exporter.py`).

---

## C. Findings de Qualidade

### C1. Cobertura de testes limitada (ALTO)

**Arquivos:** `tests/test_ai_router.py` (único teste relevante, 124 linhas)  
**Risco:** Não há testes para `main.py` (rotas HTTP), `core/ai_cycle.py` (motor de orçamento/cache/failover), `core/llm_service.py`, `core/lean_runner.py` (execução de subprocess), `core/pdf_exporter.py`, ou a camada Web (JS). Mudanças no motor de ciclo ou rotas não são cobertas por regressão.  
**Recomendação:** Adicionar testes de unidade para rotas Flask/HTTP (usando `httpx.MockTransport` ou `unittest.mock`), `ai_cycle` (cache, cooldown, orçamento), `lean_runner` (mock de `subprocess.run`), e testes de sanidade do renderer Markdown (XSS).

### C2. Versionamento e dependências sem pinos exatos (MÉDIO)

**Arquivo:** `requirements.txt`  
**Conteúdo:** `google-genai>=1.0.0`, `httpx>=0.27.0`, `markdown>=3.6`. Sem `==` nem lockfile (`poetry.lock`/`requirements.lock`).  
**Risco:** Builds não reproduzíveis; atualização automática pode introduzir quebrando mudanças (ex: `markdown` mudou comportamento de HTML entre versões).  
**Recomendação:** Pinar versões (`==`) e gerar `requirements.lock` via `pip freeze` ou `pip-compile`. Versionar o app (semver) em `__init__.py` / `pyproject.toml`.

### C3. Código legado não removido (`ai_router.py` vs `ai_cycle.py`) (MÉDIO)

**Arquivo:** `ai_router.py` (importado em `main.py:17`) coexiste com `core/ai_cycle.py`  
**Risco:** Dupla camada de roteamento/failover (AIRouter + AI_CYCLE) com lógica sobreposta. Dificulta manutenção e aumenta superfície de bugs (ex: cooldowns duplicados em `/api/ai/pool-reset` reseta ambos).  
**Recomendação:** Consolidar em uma única camada (preferencialmente `core/ai_cycle.py`, já mais recente) e remover `ai_router.py` ou torná-lo wrapper deprecated.

### C4. Logs podem vazar dados sensíveis (MÉDIO)

**Arquivo:** `main.py:357-358` (`log_message`), `logging.exception` em handlers  
**Risco:** Exceções são logadas com `logging.exception` que pode incluir payloads de requisição (incluindo `api_key`, prompts, texto colado) em arquivo rotativo em `LOCALAPPDATA/Vellum`.  
**Recomendação:** Sanitizar logs (remover `api_key`, `prompt`, `response_text` antes de logar). Não logar corpos de requisição completos.

---

## D. Findings de Performance

### D1. Download síncrono do pdf.worker no path crítico (MÉDIO)

**Arquivo:** `main.py:_get_pdf_worker_bytes:138-157`  
**Risco:** Na primeira requisição a `/vendor/pdf.worker.min.js`, faz download síncrono de CDN (cdnjs/jsDelivr) com timeout 20s, bloqueando a thread. Se o CDN estiver indisponível, falha e não há fallback local embebido.  
**Recomendação:** Embutir `pdf.worker.min.js` no repositório/assets e servir localmente, com download de fallback apenas se ausente, executado em background.

### D2. Sincronização de fundo a cada 300s sem backoff exponencial (MÉDIO)

**Arquivo:** `main.py:1285` (`AI_CYCLE.start_background_sync(..., interval_sec=300)`)  
**Risco:** Sincronização de todos os provedores a cada 5 minutos, mesmo quando o app está ocioso. Sem backoff em caso de falha repetida, pode gerar tráfego desnecessário e consumo de bateria.  
**Recomendação:** Adicionar backoff exponencial após falhas consecutivas e sincronizar apenas quando houver providers habilitados e app ativo (detetar foco da janela).

### D3. Thread por requisição sem limite de concorrência (MÉDIO)

**Arquivo:** `main.py:1278` (`ThreadingHTTPServer`)  
**Risco:** `ThreadingHTTPServer` cria uma thread por conexão. Sem limite de concorrência, muitos clientes locais (ou um script malicioso) esgotam threads/memória.  
**Recomendação:** Usar `ThreadingHTTPServer` com `daemon_threads = True` e um semáforo global de requisições concorrentes (ex: `threading.Semaphore(50)`), ou migrar para `http.server.ThreadingHTTPServer` com pool limitado.

---

## E. Findings de Reliabilidade

### E1. Execução de Lean 4 depende de ferramenta externa não garantida (ALTO)

**Arquivo:** `core/lean_runner.py` (`verify_lean_code`, `lake_exe`/`lean_exe`)  
**Risco:** A verificação Lean 4 requer `lean`/`lake` instalados e, opcionalmente, mathlib num workspace. Se ausentes, o fluxo "Provar em Lean 4" degrada silenciosamente para `status: unavailable` sem avisar claramente o usuário na UI em todos os caminhos. O caminho `web_bridge` para Lean não valida localmente (`check.status == pending_web`).  
**Recomendação:** Validar presença de Lean no `probe_environment` e exibir aviso proeminente na UI quando indisponível. Documentar pré-requisito de instalação.

### E2. Dependência de navegador Edge/Chrome para exportação PDF (MÉDIO)

**Arquivo:** `core/pdf_exporter.py:31-49` (`find_chromium_executable`)  
**Risco:** `render_html_to_pdf_bytes` falha com RuntimeError se não encontrar Edge/Chrome. Não há fallback (reportlab/weasyprint). Exportação PDF indisponível em sistemas sem Chromium.  
**Recomendação:** Adicionar fallback puro-Python (ex: `weasyprint` ou `reportlab`) ou informar claramente o requisito e permitir exportar .tex como alternativa.

### E3. `config.json` único ponto de falha e sem backup (MÉDIO)

**Arquivo:** `core/config.py` (`AppConfig.load`/`save`)  
**Risco:** Arquivo único de configuração sem backup automático. Corrupção (escrita parcial, falta de energia) perde configuração e chaves do usuário. Não há validação de schema ao carregar.  
**Recomendação:** Adicionar backup com timestamp antes de salvar, validação de schema (pydantic/`dataclasses` com campos obrigatórios), e migração de versão de config.

---

## F. Roadmap de Remediação

| Prioridade | Item | Seção | Esforço |
|------------|------|-------|---------|
| Crítico | Remover API key do repo/histórico; carregar via env/UI | B1 | 1h |
| Crítico | Sanitizar saída Markdown (`bleach`) antes de retornar `html` | B2 | 2h |
| Alto | Validar `base_url` (allowlist de esquema/host) em `/api/models` e `/api/test_provider` | B3 | 2h |
| Alto | Mascarar `api_key` nas respostas de `/api/config` | B5 | 1h |
| Alto | Adicionar testes de unidade (rotas, ai_cycle, lean_runner, renderer XSS) | C1 | 4h |
| Médio | Rate limiting + limite de corpo em endpoints sensíveis | B6 | 2h |
| Médio | Consolidar `ai_router.py` em `ai_cycle.py` | C3 | 2h |
| Médio | Pinar dependências + gerar lockfile | C2 | 1h |
| Médio | Sanitizar dados sensíveis nos logs | C4 | 1h |
| Médio | Embed `pdf.worker.min.js` localmente | D1 | 1h |
| Baixo | Backoff exponencial na sync de fundo | D2 | 1h |
| Baixo | Semáforo de concorrência no servidor HTTP | D3 | 1h |
| Baixo | Backup automático + schema de `config.json` | E3 | 2h |

**Total estimado:** ~21h de trabalho.

---

## G. Decisão de Release

**BLOQUEADO para lançamento público.**

Motivos:
1. **B1** expõe segredo de conta de IA comprometendo confidencialidade e custo (chave já no Git histórico).
2. **B2** permite XSS via conteúdo colado/IA, comprometendo integridade do contexto de execução local.
3. **B3** expõe vetor de SSRF via `base_url` controlado pelo cliente.

**Condições para liberação (must-fix antes do release):**
- [ ] B1: remover chave do histórico e parar de commitar segredos.
- [ ] B2: sanitizar HTML do renderer Markdown.
- [ ] B3: validar `base_url` com allowlist.
- [ ] C1: testes de unidade cobrindo rotas críticas e renderer.

**Condições para lançamento em beta limitado (após must-fix):**
- [ ] B4/B5/B6, C2, C3, C4, D1–D3, E1–E3 (remediação parcial aceitável em beta com avisos no UI).

Após a correção dos itens críticos, reavaliar com nova rodada de auditoria focada nos itens de qualidade e desempenho.

---

*Relatório gerado com base na inspeção estática do código-fonte (commit `c9e1058`). Não foram executados testes dinâmicos nem varredura de dependências (SAST/SCA) neste escopo.*
