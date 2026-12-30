# Vellum

**Um ambiente desktop local para estudar Cálculo, Física e demonstrações matemáticas.**

A interface simula um livro aberto sobre uma mesa de estudos: leia um PDF à
esquerda e construa um caderno interativo à direita, com explicações em LaTeX,
análise de rigor, verificação formal em Lean 4 e ciclo automático entre
múltiplos provedores de IA.

[![Baixar instalador para Windows](https://img.shields.io/badge/Windows-Baixar%20instalador-263B55?logo=windows)](https://github.com/bottleguy22/mathstudy/releases/latest)

## Sumário

- [Instalação rápida no Windows](#instalação-rápida-no-windows)
- [O que o software faz](#o-que-o-software-faz)
- [Como configurar os motores de IA](#como-configurar-os-motores-de-ia)
- [Ciclo Automático de IAs (8s)](#ciclo-automático-de-ias-8s)
- [Arquivos de configuração (`config.json` e `ai_cycle.json`)](#arquivos-de-configuração-configjson-e-ai_cyclejson)
- [Configuração opcional de Lean 4 + Mathlib local](#configuração-opcional-de-lean-4--mathlib-local)
- [Atalhos de teclado](#atalhos-de-teclado)
- [Para desenvolvedores](#para-desenvolvedores)
- [Endpoints da API local](#endpoints-da-api-local)
- [Arquitetura do projeto](#arquitetura-do-projeto)
- [Armazenamento, segurança e privacidade](#armazenamento-segurança-e-privacidade)
- [Licença](#licença)

## Instalação rápida no Windows

Quando o instalador estiver anexado a uma Release, baixe
`Vellum_Setup.exe` na [página de Releases](https://github.com/bottleguy22/mathstudy/releases/latest),
execute-o e siga **Avançar → Instalar**. A instalação padrão é por usuário e
não exige Python, Git nem permissão de administrador. A opção de instalar para
todos os usuários pode exigir elevação.

O instalador ainda precisa ser publicado em uma Release para que o download
esteja disponível. Se o instalador não tiver assinatura digital, o Windows
SmartScreen pode exibir um alerta na primeira execução; nesse caso, confira a
origem do arquivo antes de escolher **Mais informações → Executar assim mesmo**.

Na primeira abertura, o assistente inicial ajuda a escolher entre **Conta Web**,
**API** ou **IA Local**. Microsoft Edge ou Google Chrome permitem abrir o app em
uma janela dedicada com controles de janela no Windows; se não forem
encontrados, o app abre no navegador padrão e exibe um aviso.

## O que o software faz

### Livro e caderno lado a lado

- Interface bilíngue em **português (PT)** ou **inglês (EN)**, com detecção
  inicial pelo idioma do navegador e respostas da IA no idioma selecionado.
- Leitura de PDF na página esquerda (via botão **Abrir PDF** ou arrastando e
  soltando o arquivo) e caderno interativo na página direita.
- Controles de navegação por página, zoom independente para PDF e caderno, botão
  **Ajustar** e divisor central arrastável.
- **Modo Foco** (`F`) para ocultar as barras durante a leitura.
- **☀ Scan** para clarear fundos cinza ou amarelados de livros digitalizados.
- Controles de janela integrados na barra superior (Fechar, Minimizar,
  Maximizar/Restaurar) no Windows.

### Captura híbrida: texto e imagem

- **Auto (Texto/Foto):** detecta automaticamente se a página contém texto
  selecionável ou se é uma imagem digitalizada.
- **Selecionar Texto:** arraste sobre o texto do PDF para selecioná-lo e
  enviá-lo como contexto.
- **Recortar Foto:** selecione uma região retangular para capturar gráficos,
  diagramas e fórmulas complexas em PNG.

### Estudo em etapas e dúvidas

1. **1. Explicar:** gera uma explicação didática em Markdown com fórmulas
   renderizadas em LaTeX/KaTeX.
2. **2. Formalizar & Limites:** organiza hipóteses, domínio de validade,
   exceções e casos-limite/contraexemplos.
3. **3. Provar em Lean 4:** gera uma tentativa de prova em bloco ```` ```lean4 ````,
   verifica automaticamente com Lean 4 local (se configurado) ou permite abrir
   no **Lean 4 Web** e copiar o código.

Abaixo do caderno há uma barra de **dúvidas contínuas** para fazer perguntas
sobre o trecho ou recorte atual mantendo o histórico estudado.

### Caderno interativo e personalização

- Ferramentas de anotação vetorial em SVG (sem pixelização no zoom):
  **Cursor**, **Caneta**, **Destacar** (marca-texto), **Borracha**,
  **T Digitar** e **⬚ Mover Área**.
- 4 cores de caneta (azul, preto, vermelho, verde) e espessura ajustável.
- Botão **+ Nota** para inserir blocos editáveis, **↶ Desfazer** (`Ctrl+Z`) e
  limpeza de traços.
- **6 temas de papel:** Caderno A4 (Linhas Azuis), Ivory Buff (Monografia),
  A4 Branco Liso, A4 Quadriculado, A4 Pontilhado e Noturno (Deep Lyon).
- **5 fontes:** EB Garamond, STIX Two, Cormorant Garamond, Baskerville e
  Source Sans 3, com ajuste de tamanho de letra (`A−` / `A+`).
- Salvamento automático por livro (notas, traços e última página lida) no
  IndexedDB do navegador.

### Exportação

- **Exportar PDF:** gera um arquivo PDF (A4) do caderno atual usando Chromium
  headless (Edge/Chrome), com fallback para impressão.
- **Exportar `.tex`:** gera o código-fonte LaTeX editável das seções do
  caderno.

## Como configurar os motores de IA

Clique no selo do motor ativo no topo da janela para abrir o **menu rápido**
(troca imediata, status do ciclo e reativação de IAs em pausa) ou em
**⚙ Configurações** para adicionar chaves, testar conexões e buscar modelos.

### 1. Provedores suportados

| ID | Provedor | Modo | Requer chave? | URL padrão | Modelo padrão |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `auto_cycle` | **Ciclo Automático (8s)** | Auto | Não* | — | `8s failover` |
| `gemini_lite` | **Gemini Lite (Grátis)** | API | Sim** | Google AI Studio | `gemini-2.5-flash-lite` |
| `gemini_api` | **Gemini API** | API | Sim | Google AI Studio | `gemini-2.5-flash` |
| `groq_api` | **Groq API (Grátis)** | API | Sim | `https://api.groq.com/openai/v1` | `meta-llama/llama-4-scout-17b-16e-instruct` |
| `openrouter_api` | **OpenRouter (`:free`)** | API | Sim | `https://openrouter.ai/api/v1` | `google/gemma-3-27b-it:free` |
| `openai_api` | **OpenAI API** | API | Sim | `https://api.openai.com/v1` | `gpt-4o-mini` (UI) / `gpt-4.1-mini` (`config.py`) |
| `anthropic_api` | **Claude API** | API | Sim | `https://api.anthropic.com` | `claude-sonnet-4-20250514` (UI) / `claude-sonnet-4-5` (`config.py`) |
| `ollama` | **Ollama Local** | Local | Não | `http://127.0.0.1:11434` | auto (detecta instalado) |
| `lmstudio` | **LM Studio** | Local | Não | `http://127.0.0.1:1234/v1` | auto (`local-model`) |
| `local_openai` | **Servidor Local** | Local | Opcional | `http://127.0.0.1:8080/v1` | definido pelo usuário |
| `gemini_web` | **Gemini Web** | Web | Não | `https://gemini.google.com/app` | — |
| `chatgpt_web` | **ChatGPT Web** | Web | Não | `https://chatgpt.com/` | — |
| `claude_web` | **Claude Web** | Web | Não | `https://claude.ai/new` | — |

\* O Ciclo Automático usa apenas os provedores que estiverem configurados/disponíveis e cai na Ponte Conta Web se nenhum responder.  
\*\* Se você já salvou sua chave gratuita do Google AI Studio em **Gemini API**, o slot **Gemini Lite** herda essa mesma chave automaticamente (você pode deixar o campo de chave em branco e escolher qualquer modelo Lite, como `gemini-2.5-flash-lite` ou `gemini-3.5-flash-lite`).

Onde obter chaves gratuitas / oficiais:
- **Gemini Lite / Gemini API:** [Google AI Studio](https://aistudio.google.com/apikey)
- **Groq API:** [Groq Console](https://console.groq.com/keys)
- **OpenRouter (`:free`):** [OpenRouter Keys](https://openrouter.ai/keys)
- **OpenAI API:** [OpenAI Platform](https://platform.openai.com/api-keys)
- **Claude API:** [Anthropic Console](https://console.anthropic.com/settings/keys)

### 2. IA Local (sem internet)

- **Ollama:** instale o Ollama e clique em **Buscar modelos** (ou use o
  assistente inicial para baixar `qwen2.5vl:7b` com barra de progresso). No modo
  automático, o Vellum prioriza modelos com visão (`vl`, `vision`, `gemma3`,
  `llava`, `minicpm`, `pixtral`).
- **LM Studio / Servidor Local:** inicie o servidor compatível com OpenAI e
  informe a URL base (e modelo, no caso de `local_openai`).

### 3. Contas Web grátis (sem chave de API)

Nos modos **Gemini Web**, **ChatGPT Web** e **Claude Web**, o caderno exibe um
cartão de **Ponte Conta Web**:

1. Copie a imagem recortada em PNG (**Copiar Imagem**).
2. Copie o prompt gerado (**Copiar Prompt**).
3. Abra o serviço no navegador (há atalhos diretos para Gemini, ChatGPT e Claude).
4. Cole a resposta em Markdown/LaTeX no cartão e clique em **Importar para o
   caderno** (com renderização KaTeX e extração/verificação de Lean 4 quando a
   etapa for prova).

Disponibilidade, custos e limites dependem de cada provedor. Ao usar APIs ou
serviços Web, os trechos enviados ficam sujeitos às políticas desse serviço.

## Ciclo Automático de IAs (8s)

O **Ciclo Automático** (`core/ai_cycle.py`) permite alternar automaticamente
entre suas IAs gratuitas, pagas e locais sem interromper o estudo.

### Como funciona a regra dos 8 segundos

- A requisição é aberta em **streaming**.
- Se o **primeiro texto** chegar em até **8 segundos**, a IA conclui a resposta
  inteira normalmente (mesmo que leve mais tempo para terminar).
- Se não chegar nenhum caractere em 8s, ocorrer erro de rede, HTTP `503`/`529`,
  limite de cota (`429`/`402`) ou erro de chave (`401`/`403`), o provedor entra
  em **pausa automática (cooldown)** e o próximo da fila assume imediatamente.
- Provedores sem chave configurada são pulados sem esperar.
- Se todos os provedores falharem ou estiverem sem cota, o Vellum abre o cartão
  da **Ponte Conta Web** (Gemini Web por padrão, ou o serviço escolhido na aba
  Web).
- Cada resposta gerada pelo ciclo informa no rodapé qual motor e modelo foram
  usados e o tempo total.

### Ordem padrão do ciclo

1. `gemini_lite` (Gemini Lite — Grátis)
2. `gemini_api` (Gemini API)
3. `groq_api` (Groq Grátis)
4. `openrouter_api` (OpenRouter `:free`)
5. `openai_api` (ChatGPT API)
6. `anthropic_api` (Claude API)
7. `ollama` (Ollama Local)
8. `lmstudio` (LM Studio)
9. `local_openai` (Servidor Local)
10. Rede final: **Ponte Conta Web** (`gemini_web` / `chatgpt_web` / `claude_web`)

### Tempos de pausa (cooldown) em `core/ai_cycle.py`

| Motivo | Exemplos | Duração da pausa |
| :--- | :--- | :--- |
| `timeout` / `busy` | Sem resposta em 8s, rede, HTTP `503`/`529` | **60s** |
| `auth` | Chave inválida ou sem permissão (HTTP `401`/`403`) | **600s** (10 min) |
| `quota` | Cota ou créditos esgotados (HTTP `429`/`402`) | **900s** (15 min) |
| `skip` | Modelo não aceita imagem (HTTP `400` de visão) | Sem pausa (pula para o próximo) |

> Se **todos** os provedores configurados estiverem em pausa ao mesmo tempo, o
> roteador tenta usá-los mesmo assim para não travar seu estudo. Você também pode
> clicar em **↻ Reativar IAs em pausa** no menu rápido a qualquer momento.

### Como ativar

- **Pelo menu rápido:** clique no selo do motor no topo e escolha
  **⚡ Ciclo Automático (8s)**.
- **Pelas configurações:** em **⚙ Configurações**, preencha as chaves das APIs
  que desejar usar (por exemplo `gemini_lite` ou `gemini_api`, `groq_api` e
  `openrouter_api`), marque a caixa **Manter Ciclo Automático (8s) ativo** e
  clique em **Salvar**.

### Compatibilidade com `ai_pool` (`ai_router.py`)

O projeto também mantém o roteador `ai_router.py` (bloco `ai_pool` em
`config.json`, também com timeout padrão de **8s**, cooldown de `60s` para
`busy`/`timeout` e `900s` para `quota`/`auth`), exposto pelas rotas
`/api/ai/pool-status` e `/api/ai/failover`. Já as 4 ações principais do
caderno (`/api/explain`, `/api/formalize`, `/api/lean`, `/api/followup`) usam
`core/ai_cycle.py` sempre que o **Ciclo Automático** ou um provedor extra
(`gemini_lite`, `groq_api`, `openrouter_api`) estiver selecionado.

## Arquivos de configuração (`config.json` e `ai_cycle.json`)

No Windows, os arquivos de configuração do usuário ficam em:

```text
%LOCALAPPDATA%\Vellum\
├── config.json      # Provedores principais, Lean 4 e bloco legado ai_pool
├── ai_cycle.json    # Estado do Ciclo Automático (8s) e provedores extras
├── app.log          # Logs de execução (rotação automática)
├── cache/           # Cache local (inclui pdf.worker.min.js)
└── AppProfile/      # Perfil dedicado do Edge/Chrome
```

Em Linux, o diretório base é `~/.local/share/Vellum`; no macOS,
`~/Library/Application Support/Vellum`. Use
[config.example.json](config.example.json) como referência e **nunca** coloque
suas chaves reais no arquivo de exemplo.

### Principais campos de `config.json`

| Campo | Padrão | Descrição |
| :--- | :--- | :--- |
| `provider` | `"ollama"` | Provedor padrão quando o Ciclo Automático não está ativo |
| `providers` | mapa | Configurações de `ollama`, `lmstudio`, `local_openai`, `gemini_api`, `openai_api`, `anthropic_api` e `web_account` |
| `auto_explain_on_select` | `true` | Executa **Explicar** automaticamente ao selecionar/recortar |
| `lean_workspace` | `""` | Caminho opcional para um projeto Lean 4 + Mathlib |
| `lean_max_retries` | `4` | Tentativas automáticas de correção de provas Lean 4 (`1` a `8`) |
| `ai_pool` | objeto | Pool usado por `/api/ai/failover` (`enabled`, `timeout_sec`: `8`, `strategy`: `"priority"` ou `"round_robin"`, `providers`) |

### Exemplo de `ai_cycle.json`

O arquivo é criado e atualizado automaticamente ao usar o menu rápido ou salvar
em **⚙ Configurações**. Caso queira editar manualmente (por exemplo, para mudar
`order`, `strategy`, `timeout_sec` ou desabilitar um provedor em `disabled`):

```json
{
  "enabled": true,
  "timeout_sec": 8.0,
  "strategy": "priority",
  "fallback_web_service": "gemini_web",
  "order": [
    "gemini_lite",
    "gemini_api",
    "groq_api",
    "openrouter_api",
    "openai_api",
    "anthropic_api",
    "ollama",
    "lmstudio",
    "local_openai"
  ],
  "disabled": [],
  "extra_providers": {
    "gemini_lite": {
      "api_key": "",
      "base_url": "",
      "model": "gemini-2.5-flash-lite"
    },
    "groq_api": {
      "api_key": "",
      "base_url": "https://api.groq.com/openai/v1",
      "model": "meta-llama/llama-4-scout-17b-16e-instruct"
    },
    "openrouter_api": {
      "api_key": "",
      "base_url": "https://openrouter.ai/api/v1",
      "model": "google/gemma-3-27b-it:free"
    }
  }
}
```

- `timeout_sec`: aceita valores de `3.0` a `30.0` (padrão `8.0`).
- `strategy`: `"priority"` (sempre começa pelo primeiro pronto) ou
  `"round_robin"` (revezamento).
- `disabled`: lista de IDs a ignorar no ciclo (ex.: `["openai_api", "anthropic_api"]`).

## Configuração opcional de Lean 4 + Mathlib local

Você **não precisa** instalar Lean 4 para usar o Vellum — o botão **Lean Web**
abre a prova diretamente em `live.lean-lang.org`.

Se quiser verificar provas localmente com Mathlib:

1. Instale **Git** e **Lean 4 (`elan`/`lake`)** no Windows.
2. Execute [configurar_lean_mathlib.bat](configurar_lean_mathlib.bat) para criar
   a pasta `lean_workspace` e baixar o cache pré-compilado da Mathlib.
3. Em **⚙ Configurações → Avançado**, informe o caminho completo de
   `lean_workspace` (e o número máximo de tentativas em `lean_max_retries`) e
   salve.

## Atalhos de teclado

| Atalho | Ação |
| :--- | :--- |
| `F` | Alternar o Modo Foco |
| `Esc` | Sair do Modo Foco ou fechar configurações abertas |
| `←` / `→` | Página anterior / próxima do PDF |
| `Alt + 1` | Executar **1. Explicar** |
| `Alt + 2` | Executar **2. Formalizar & Limites** |
| `Alt + 3` | Executar **3. Provar em Lean 4** |
| `Enter` (no campo de dúvidas) | Enviar pergunta de acompanhamento |
| `Ctrl + Scroll` | Ajustar o zoom do PDF ou do caderno |
| `Ctrl + Z` | Desfazer o último traço ou movimento no caderno |
| `F11` | Alternar a tela cheia do navegador |

## Para desenvolvedores

### Requisitos

- Python **3.10** ou superior.
- Dependências em [requirements.txt](requirements.txt): `google-genai>=1.0.0`,
  `httpx>=0.27.0`, `markdown>=3.6`, `bleach>=4.1.0`.
- Microsoft Edge ou Google Chrome recomendado (navegador padrão como alternativa).
- **Opcional:** Inno Setup 6 para gerar o instalador `.exe`.
- **Opcional:** Ollama, LM Studio e/ou Lean 4/Mathlib.

### Executar pelo código-fonte

```powershell
git clone https://github.com/bottleguy22/mathstudy.git
cd mathstudy
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python main.py
```

Se `py -3` não estiver disponível, use `python -m venv .venv`. No Windows, você
também pode dar duplo clique em [abrir_app.bat](abrir_app.bat), que cria o
`.venv`, instala as dependências e inicia o app. Mantenha o terminal aberto
enquanto usar o app pelo código-fonte.

### Rodar os testes

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
```

### Gerar o executável, ícones e instalador

Com o `.venv` preparado e o Inno Setup 6 instalado:

```bat
build\gerar_instalador.bat
```

O script instala PyInstaller no `.venv` se necessário, gera a pasta portátil
`dist\Vellum` (sem console) e compila `dist\Vellum_Setup.exe` quando o Inno
Setup 6 está disponível. Lean 4/Mathlib não é empacotado no instalador.

Para regenerar os ícones PNG/ICO a partir de `assets\vellum-icon.svg`:

```powershell
.\.venv\Scripts\python.exe -m pip install Pillow
.\.venv\Scripts\python.exe build\make_icon.py
```

## Endpoints da API local

O servidor HTTP escuta exclusivamente em `127.0.0.1` (porta preferencial `8765`,
com fallback automático para porta livre):

| Método | Rota | Finalidade |
| :--- | :--- | :--- |
| `GET` | `/api/config` | Retorna configuração mesclada com `ai_cycle`, diagnóstico Lean e `pool_status` |
| `POST` | `/api/config` | Salva `config.json` (atômico) e `ai_cycle.json`, resetando cooldowns do ciclo |
| `GET` | `/api/ai/pool_status` | Status dos provedores no Ciclo Automático (`core/ai_cycle.py`) |
| `GET` | `/api/ai/pool-status` | Status dos provedores no pool legado (`ai_router.py`) |
| `POST` | `/api/ai/pool_reset` / `/api/ai/pool-reset` | Limpa todos os cooldowns (`AI_CYCLE` e `AI_ROUTER`) |
| `POST` | `/api/ai/failover` | Executa geração via `ai_router.py` (`ai_pool`) |
| `POST` | `/api/ai/sync` | Sincroniza provedores em paralelo e retorna `pool_status` |
| `POST` | `/api/ai/cache_clear` | Limpa o cache local de respostas do Ciclo Automático |
| `POST` | `/api/setup/probe` | Detecta ambiente (Ollama, chaves, modelo de boas-vindas) |
| `POST` | `/api/setup/apply` | Aplica um modo de setup (`web_free`, `smart_key`, `local_auto`, `import_env`) |
| `POST` | `/api/setup/install_ollama` | Inicia instalação automática do Ollama |
| `GET` | `/api/setup/install_ollama_status` | Acompanha progresso da instalação do Ollama |
| `POST` | `/api/models` | Lista modelos do provedor (incluindo extras `gemini_lite`, `groq_api`, `openrouter_api`) |
| `POST` | `/api/test_provider` | Testa conexão e credenciais de um provedor |
| `POST` | `/api/explain` | Etapa 1: explicação didática (usa `AI_CYCLE` se ativo) |
| `POST` | `/api/formalize` | Etapa 2: formalização e limites (usa `AI_CYCLE` se ativo) |
| `POST` | `/api/lean` | Etapa 3: prova em Lean 4 + verificação (usa `AI_CYCLE` se ativo) |
| `POST` | `/api/followup` | Pergunta de acompanhamento (usa `AI_CYCLE` se ativo) |
| `POST` | `/api/web_prompt` | Gera prompt/URL para a Ponte Conta Web |
| `POST` | `/api/import_web_response` / `/api/web_import` | Importa resposta Markdown/LaTeX (e Lean 4) colada da Conta Web |
| `POST` | `/api/ollama/pull` | Inicia download de `qwen2.5vl:7b` no Ollama |
| `GET` | `/api/ollama/pull_status` | Acompanha progresso do download do Ollama |
| `POST` | `/api/export_tex` | Exporta o caderno para `.tex` |
| `POST` | `/api/export_pdf` | Exporta o caderno para PDF (A4) |
| `POST` | `/api/window/{close,minimize,maximize}` | Controles de janela no Windows |
| `POST` | `/api/shutdown` | Encerra o servidor local |

## Arquitetura do projeto

```text
MathStudyStudio_v3/
├── main.py                         # Servidor HTTP local, rotas e inicialização
├── ai_router.py                    # Roteador async e failover (ai_pool, 8s)
├── config.example.json             # Exemplo de configuração sem chaves pessoais
├── requirements.txt                # Dependências Python
├── abrir_app.bat                   # Inicialização automática com .venv no Windows
├── configurar_lean_mathlib.bat     # Setup opcional do workspace Lean 4 + Mathlib
├── gerar_icone.ps1                 # Utilitário auxiliar de ícone no Windows
├── LEIA_ME.txt                     # Guia rápido em texto simples
├── assets/
│   ├── vellum-icon.svg             # Emblema vetorial oficial
│   ├── vellum-icon-256.png         # Ícone PNG 256×256
│   └── vellum.ico                  # Ícone Windows do executável
├── build/
│   ├── make_icon.py                # Geração dos ícones PNG/ICO via Pillow
│   ├── vellum.spec                 # Receita PyInstaller (--onedir, sem console)
│   ├── installer.iss               # Instalador Inno Setup 6 bilíngue
│   └── gerar_instalador.bat        # Build automatizado do Setup.exe
├── core/
│   ├── ai_cycle.py                 # Ciclo Automático (8s) e provedores Lite/grátis
│   ├── config.py                   # Leitura e gravação atômica de config.json
│   ├── paths.py                    # Recursos empacotados e diretórios graváveis
│   ├── latex_renderer.py           # Conversão Markdown/LaTeX para HTML (sanitizado)
│   ├── lean_runner.py              # Execução e validação de provas Lean 4
│   ├── llm_service.py              # Integração direta Local, API e Web
│   ├── pdf_exporter.py             # Exportação de PDF via Chromium headless
│   ├── setup_assistant.py          # Assistente de setup (probe/apply/Ollama)
│   ├── tex_exporter.py             # Geração de documentos .tex
│   └── url_safety.py               # Validação de base_url contra SSRF
├── tests/
│   ├── test_ai_router.py           # Streaming, timeout, cooldown e fallback Web
│   ├── test_brand_assets.py        # Verificação dos ativos de marca/ícones
│   ├── test_config_paths.py        # Caminhos, migração e round-trip de config
│   ├── test_latex_renderer.py     # Sanitização XSS do renderer Markdown
│   ├── test_llm_language.py        # Prompts e idioma PT-BR/EN
│   ├── test_ollama_pull.py         # Progresso do download do modelo Ollama
│   ├── test_pdf_exporter.py        # Exportação de PDF e sanitização de nomes
│   ├── test_url_safety.py          # Validação de base_url contra SSRF
│   └── test_window_controls.py     # Controles de janela no Windows
└── web/
    ├── index.html                  # Interface principal e orquestração
    ├── css/
    │   ├── studio.css              # Barras, modais, formulários e toasts
    │   ├── book.css                # Livro, mesa, Modo Foco e modo Scan
    │   └── vellum-theme.css        # Paleta oficial, marca e acabamento Vellum
    └── js/
        ├── i18n.js                 # Idioma e traduções PT-BR/EN
        ├── inkEngine.js            # Caneta, marca-texto e borracha em SVG
        ├── sessionStore.js         # Salvamento/restauração via IndexedDB
        ├── providers.js            # Provedores, Ciclo Automático e Ponte Web
        ├── setupWizard.js          # Assistente de setup (zero fricção)
        └── uiFeedback.js           # Notificações e diálogos de confirmação
```

## Armazenamento, segurança e privacidade

- O servidor escuta exclusivamente em `127.0.0.1` e valida `Host`, `Origin` e
  `Content-Type: application/json` nas requisições locais.
- Configuração (`config.json`, `ai_cycle.json`), logs (`app.log`), cache e
  perfil do navegador ficam em `%LOCALAPPDATA%\Vellum` no Windows. Na primeira
  abertura, dados existentes em `%LOCALAPPDATA%\MathStudyStudio` são copiados
  sem sobrescrever arquivos Vellum já existentes.
- Preferências do navegador e cadernos em `MathStudyStudioDB` são migrados para
  os nomes Vellum, mantendo os dados antigos como backup. O idioma é salvo em
  `vellum_lang_v1`.
- Chaves de API ficam armazenadas apenas localmente (`config.json` /
  `ai_cycle.json`, não no `localStorage` do navegador) e são ocultadas
  automaticamente em mensagens de erro (`AIza...`, `AQ....`, `gsk_...`,
  `sk-...`, `Bearer ...`).
- O HTML recebido de provedores é sanitizado com `bleach` antes de entrar no
  caderno (tags permitidas limitadas; atributos bloqueados).
- `base_url` de provedores é validado contra SSRF (apenas hosts públicos para
  provedores de nuvem; redes privadas permitidas apenas para provedores locais).
- Modelos locais (Ollama, LM Studio, Servidor Local) processam tudo na sua
  máquina. APIs e contas Web recebem apenas os trechos/recortes que você enviar.

## Licença

Este projeto é distribuído sob a licença MIT. Consulte [LICENSE](LICENSE).

Contribuições e relatos de problemas são bem-vindos; abra uma issue ou envie
um pull request neste repositório.
