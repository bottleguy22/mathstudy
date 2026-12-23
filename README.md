# ∫ MathStudy Studio

**Um caderno de estudos interativo para PDFs de Cálculo, Física e Matemática.**
Selecione uma fórmula, teorema ou passagem do livro e use IA para gerar uma
explicação em LaTeX, explicitar hipóteses e limites, e explorar uma prova em
Lean 4. Organize as respostas e anotações em um caderno que pode ser exportado
para PDF ou LaTeX.

O aplicativo roda localmente no seu computador. Você escolhe entre um modelo
local, sua própria chave de API ou uma conta Web compatível.

## O que o software faz

### Leitura de PDFs

- Abre livros e anotações em PDF no próprio app.
- Permite selecionar um trecho ou recortar uma região da página para usar como
  contexto da sessão de estudo.
- Oferece navegação por página e controles de zoom.

### Estudo em etapas

1. **Explicar:** produz uma explicação passo a passo com fórmulas em LaTeX.
2. **Formalizar e analisar limites:** organiza hipóteses, domínio e condições
   de validade do resultado.
3. **Provar em Lean 4:** gera uma tentativa de prova e permite verificá-la com
   Lean 4 local, quando configurado, ou abrir o código no Lean Web.

Também é possível fazer perguntas de acompanhamento sobre o trecho estudado.
As respostas podem ser organizadas e editadas no caderno.

### IA configurável

- **Modelos locais:** Ollama, LM Studio e servidores compatíveis com a API
  OpenAI local.
- **APIs próprias (BYOK):** Gemini, OpenAI e Anthropic.
- **Conta Web:** fluxo para abrir Gemini, ChatGPT ou Claude no navegador e
  trazer a resposta para o caderno, sem configurar uma chave de API no app.

Disponibilidade, custos e limites dependem do provedor escolhido. Ao usar uma
API ou serviço Web, o conteúdo enviado ao provedor fica sujeito às regras desse
serviço.

### Caderno e exportação

- Organize explicações, fórmulas e notas em páginas de caderno.
- Use caneta, marca-texto, borracha e notas digitadas.
- Ajuste o tema, a tipografia e o zoom da página.
- Exporte o caderno para PDF ou para um arquivo `.tex` editável.

## Instalação no Windows

O executável ainda não está publicado. Enquanto isso, execute o código-fonte:

1. Instale Python 3.10 ou superior.
2. Baixe ou clone este repositório e extraia/mantenha a pasta inteira.
   Não separe `main.py` das pastas `core` e `web`.
3. Dê dois cliques em `abrir_app.bat`. Na primeira execução, ele cria um
   ambiente virtual `.venv` e instala as dependências.
4. No app, abra **Configurações** e configure o provedor de IA.
5. Abra um PDF, selecione uma passagem e escolha a etapa de estudo.

Mantenha a janela do terminal aberta enquanto estiver usando o app. Feche-a ou
pressione Ctrl+C para encerrar o servidor local.

### Instalação manual

No PowerShell:

```powershell
git clone https://github.com/bottleguy22/mathstudy.git
cd mathstudy
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python main.py
```

Se `py -3` não estiver disponível, use `python -m venv .venv`.
O endereço local do app será exibido no terminal.

## Configuração inicial

Abra **Configurações** no app e escolha o provedor:

- Para IA local, inicie Ollama, LM Studio ou seu servidor compatível e
  selecione os modelos disponíveis.
- Para uma API, escolha o provedor, informe sua chave e teste a conexão.
- Para uma conta Web, escolha o serviço e siga o fluxo no navegador.

Lean 4/Mathlib é opcional. Para verificação local de provas, instale e
configure um workspace Lean; o projeto inclui `configurar_lean_mathlib.bat`
como auxílio. Sem Lean local, você ainda pode usar o fluxo Lean Web.

## Privacidade e arquivos locais

- O servidor local escuta em `127.0.0.1`.
- No modo de código-fonte, as configurações são gravadas em `config.json` na
  pasta do projeto. Esse arquivo pode conter chaves pessoais e não deve ser
  compartilhado.
- O `.gitignore` exclui `config.json`, logs, `.venv` e arquivos de build.
- No executável empacotado, as configurações ficam em
  `%LOCALAPPDATA%\MathStudyStudio\config.json`.
- Modelos locais podem processar os dados na sua máquina; APIs e contas Web
  podem enviar os trechos selecionados ao serviço escolhido.

## Gerar um executável Windows

O executável não está incluído nesta versão. Para criar um, no Windows:

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install pyinstaller
python -m PyInstaller --onefile --name MathStudyStudio --icon web\icon.ico --add-data "web;web" main.py
```

O resultado será `dist\MathStudyStudio.exe`. Antes de distribuir, teste-o fora
da pasta do projeto, incluindo a abertura de PDFs e a persistência das
configurações. O executável não inclui Lean 4/Mathlib.

## Estrutura do projeto

```text
main.py                 Servidor local e rotas do aplicativo
core/                   Configuração, IA, Lean e exportação LaTeX
web/                    Interface, ícones e recursos web
requirements.txt        Dependências Python
config.example.json     Exemplo de configuração sem chaves pessoais
abrir_app.bat           Inicialização no Windows
```

## Licença

Este projeto está sob a licença MIT. Consulte [LICENSE](LICENSE).

## Contribuições

Sugestões, relatos de bugs e contribuições são bem-vindos. Abra uma issue ou
envie um pull request neste repositório.
