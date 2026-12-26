# Vellum

**Um ambiente desktop local para estudar Cálculo, Física e demonstrações matemáticas.**

A interface simula um livro aberto sobre uma mesa de estudos: leia um PDF à
esquerda e construa um caderno interativo à direita, com explicações em LaTeX,
análise de rigor e verificação formal em Lean 4.

[![Baixar instalador para Windows](https://img.shields.io/badge/Windows-Baixar%20instalador-263B55?logo=windows)](https://github.com/bottleguy22/mathstudy/releases/latest)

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

Na primeira abertura, o assistente ajuda a escolher entre Conta Web, API ou IA
Local. Edge ou Chrome permitem abrir o app em uma janela dedicada; se não forem
encontrados, o app abre no navegador padrão e mostra uma explicação.

### Opções de IA

- **Conta Web:** use Gemini, ChatGPT ou Claude no navegador, sem chave de API.
- **Conta via API:** informe e teste uma chave do Gemini no assistente; as
  configurações completas também oferecem OpenAI e Anthropic.
- **IA Local:** conecte ao Ollama, LM Studio ou outro servidor local compatível.
  Se o Ollama estiver instalado, o assistente pode baixar o modelo recomendado
  `qwen2.5vl:7b` e mostrar o progresso. O download inicial requer internet,
  espaço em disco e recursos de hardware adequados.

Disponibilidade, custos e limites dependem do provedor escolhido. Ao usar uma
API ou serviço Web, o trecho enviado fica sujeito às regras desse serviço.

## Principais recursos

### Livro e caderno lado a lado

- Interface em português ou inglês, com detecção inicial pelo idioma do navegador
  e respostas da IA no idioma selecionado.
- Leia o PDF na página esquerda e escreva no caderno da página direita.
- Use os controles de página e zoom para navegar pelo livro.
- Abra em uma janela dedicada de navegador quando Edge ou Chrome estiver
  disponível; o navegador padrão é usado como alternativa.
- Ative o **Modo Foco** com `F` para ocultar as barras durante a leitura.
- Use **☀ Scan** para clarear fundos cinza ou amarelados de páginas digitalizadas.

### Captura híbrida: texto e imagem

- **Auto:** detecta se a página contém texto selecionável ou se é uma imagem
  digitalizada.
- **Selecionar Texto:** arraste sobre o texto do PDF para selecioná-lo ou
  enviá-lo como contexto.
- **Recortar Foto:** selecione uma região para capturar gráficos, diagramas e
  fórmulas complexas.

### Estudo em etapas

1. **Explicar:** apresenta uma explicação didática com fórmulas em LaTeX.
2. **Formalizar & Limites:** organiza hipóteses e validade e analisa casos-limite.
3. **Provar em Lean 4:** gera uma tentativa de prova e permite verificá-la com
   Lean 4 local ou abrir o código no Lean Web.

Use também a barra de dúvidas abaixo do caderno para fazer perguntas sobre o
trecho estudado. As respostas podem ser organizadas e editadas no próprio
caderno.

### Caderno interativo e exportação

- Caneta, marca-texto e borracha vetoriais em SVG, sem pixelização no zoom.
- Adicione notas editáveis, mova áreas do caderno e desfaça ações com `Ctrl+Z`.
- Escolha entre seis temas de página e cinco fontes.
- O salvamento automático por livro guarda notas, traços e a última página lida
  no IndexedDB do navegador.
- Exporte o caderno para PDF ou para um arquivo `.tex` editável.

## Atalhos de teclado

| Atalho | Ação |
| :--- | :--- |
| `F` | Alternar o Modo Foco |
| `Esc` | Sair do Modo Foco ou fechar configurações abertas |
| `←` / `→` | Página anterior / próxima do PDF |
| `Alt + 1` | Executar **Explicar** |
| `Alt + 2` | Executar **Formalizar & Limites** |
| `Alt + 3` | Executar **Provar em Lean 4** |
| `Ctrl + Scroll` | Ajustar o zoom do PDF ou do caderno |
| `Ctrl + Z` | Desfazer o último traço ou movimento no caderno |
| `F11` | Alternar a tela cheia do navegador |

## Para desenvolvedores

### Requisitos

- Python 3.10 ou superior.
- Microsoft Edge ou Google Chrome é recomendado; o app pode usar o navegador
  padrão como alternativa.
- **Opcional:** Inno Setup 6 para compilar o instalador.
- **Opcional:** Ollama, LM Studio e/ou Lean 4/Mathlib, conforme o fluxo de estudo.

### Executar pelo código-fonte

```powershell
git clone https://github.com/bottleguy22/mathstudy.git
cd mathstudy
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python main.py
```

Se `py -3` não estiver disponível, crie o ambiente com `python -m venv .venv`.
Também é possível iniciar pelo `abrir_app.bat`, que prepara o ambiente virtual
e instala as dependências na primeira execução. Ao rodar pelo código-fonte,
mantenha o terminal aberto enquanto usar o app.

### Rodízio automático de IAs

O menu do motor de IA permite selecionar **Rodízio Automático (5s)**. O modo
tenta os provedores habilitados em `ai_pool.providers` na ordem configurada,
aplicando cooldown temporário quando um provedor falha. Se nenhum responder,
o caderno oferece uma ponte para ChatGPT, Gemini e Claude Web.

O bloco `ai_pool` já é criado com valores padrão no `config.json`; use
`config.example.json` como referência para configurar provedores. Insira as
chaves de API somente no `config.json` do usuário, não no arquivo de exemplo.
O tempo para receber o primeiro texto de cada provedor é limitado a 5 segundos
por padrão e pode ser ajustado em `timeout_sec`; `strategy` aceita `priority`
ou `round_robin`. O status e o comando para limpar cooldowns aparecem no menu
do motor enquanto o rodízio está ativo.

### Gerar o executável e o instalador

Com o ambiente `.venv` preparado, instale o Inno Setup 6 e execute:

```bat
build\gerar_instalador.bat
```

O script instala PyInstaller no `.venv` se necessário, gera a pasta portátil
`dist\Vellum` sem janela de console e, quando o Inno Setup 6 está
disponível, compila `dist\Vellum_Setup.exe`. Se o compilador Inno não
estiver instalado, a pasta portátil ainda será criada. Lean 4/Mathlib não está
incluído no instalador.
O emblema vetorial da interface e do favicon fica em
`assets\vellum-icon.svg`. Para gerar os ícones PNG e ICO do Windows, instale
Pillow no ambiente virtual e execute:

```powershell
.\.venv\Scripts\python.exe -m pip install Pillow
.\.venv\Scripts\python.exe build\make_icon.py
```

## Arquitetura do projeto

```text
Vellum/
├── main.py                     # Servidor HTTP local e inicialização do app
├── ai_router.py                # Adaptadores de IA, streaming e failover
├── config.example.json         # Exemplo de configuração sem chaves pessoais
├── requirements.txt            # Dependências Python
├── assets/
│   ├── vellum-icon.svg         # Emblema vetorial oficial
│   └── vellum.ico              # Ícone do executável, gerado pelo script
├── build/
│   ├── make_icon.py            # Geração dos ícones PNG/ICO do Windows
│   ├── vellum.spec             # Receita PyInstaller (--onedir, sem console)
│   ├── installer.iss           # Instalador Inno Setup 6 bilíngue
│   └── gerar_instalador.bat    # Geração automatizada do Setup.exe
├── core/
│   ├── paths.py                # Recursos empacotados e caminhos graváveis
│   ├── config.py               # Leitura e persistência atômica da configuração
│   ├── latex_renderer.py       # Conversão Markdown/LaTeX para HTML
│   ├── lean_runner.py          # Execução e validação de provas Lean 4
│   ├── llm_service.py          # Integração com provedores Local, API e Web
│   ├── pdf_exporter.py         # Exportação de PDF via navegador headless
│   └── tex_exporter.py         # Geração de documentos LaTeX
├── tests/
│   ├── test_ai_router.py       # Streaming, timeout, cooldown e fallback Web
│   ├── test_config_paths.py    # Caminhos, migração e gravação da configuração
│   └── test_ollama_pull.py     # Progresso do download do modelo Ollama
└── web/
    ├── index.html              # Interface e orquestração do app
    ├── css/
    │   ├── studio.css          # Tema, barras, modais e notificações
    │   ├── book.css            # Livro, mesa, Modo Foco e clareamento
    │   └── vellum-theme.css    # Paleta oficial, marca e acabamento Vellum
    └── js/
        ├── i18n.js              # Idioma da interface e traduções PT-BR/EN
        ├── inkEngine.js        # Caneta e marca-texto em SVG
        ├── sessionStore.js     # Salvamento e restauração via IndexedDB
        ├── providers.js        # Provedores, rodízio e Ponte Conta Web
        └── uiFeedback.js       # Notificações e diálogos de confirmação
```

## Armazenamento, segurança e privacidade

- O servidor escuta exclusivamente em `127.0.0.1` e valida os cabeçalhos de
  origem das requisições locais.
- Configuração (`config.json`), logs (`app.log`), cache e perfil do navegador
  ficam em `%LOCALAPPDATA%\Vellum` no Windows. Na primeira abertura, dados e
  configurações existentes em `%LOCALAPPDATA%\MathStudyStudio` são copiados sem
  sobrescrever arquivos Vellum já existentes. Preferências do navegador e
  cadernos em `MathStudyStudioDB` são migrados para os nomes Vellum; os dados
  antigos são mantidos como cópia de segurança.
- O idioma escolhido é salvo em `vellum_lang_v1`; preferências da chave antiga
  `vellum_lang` são migradas automaticamente.
- Chaves de API são armazenadas localmente no arquivo de configuração e
  ocultadas nas mensagens de erro exibidas pela interface.
- O HTML recebido de provedores é sanitizado antes de ser inserido no caderno.
- Modelos locais processam os dados na máquina. APIs e contas Web podem receber
  os trechos enviados, de acordo com o provedor escolhido.

## Licença

Este projeto é distribuído sob a licença MIT. Consulte [LICENSE](LICENSE).

Contribuições e relatos de problemas são bem-vindos; abra uma issue ou envie
um pull request neste repositório.
