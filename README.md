# MathStudy Studio

Aplicativo local para estudar matematica a partir de PDFs, gerar explicacoes
com IA e trabalhar com formalizacoes em Lean 4.

> O projeto ainda nao tem um executavel publicado. Para usar agora, rode o
> codigo-fonte seguindo as instrucoes abaixo.

## Recursos

- Leitura de PDFs e selecao de formulas/trechos no navegador.
- Explicacao e formalizacao assistidas por IA.
- Exportacao de sessoes para LaTeX.
- Verificacao local de codigo Lean 4 quando Lean esta configurado; tambem ha
  opcao de abrir uma prova no Lean Web.
- Provedores configuraveis no app, incluindo Ollama, LM Studio, APIs Gemini,
  OpenAI e Anthropic, e provedores compativeis com API local.

## Requisitos

- Windows 10/11.
- Python 3.10 ou superior, disponivel como `python` ou `py -3`.
- Acesso a internet para instalar as dependencias. O uso de provedores de IA
  pode exigir internet, uma chave de API ou um servidor local em execucao.
- Lean 4 e Mathlib sao opcionais; sao necessarios para verificacao local de
  provas. O botao Lean Web pode ser usado sem essa instalacao local.

## Executar no Windows

1. Baixe o projeto e extraia a pasta inteira. Nao separe `main.py` das pastas
   `core` e `web`.
2. Execute `abrir_app.bat`. Na primeira execucao, o script cria `.venv` e
   instala as dependencias listadas em `requirements.txt`.
3. No app, abra **Configuracoes** e configure o provedor de IA desejado.
4. Abra ou arraste um PDF para o app, selecione um trecho e escolha a acao de
   estudo.

Mantenha a janela do terminal aberta enquanto estiver usando o app. Feche-a
ou pressione Ctrl+C para encerrar o servidor local.

## Executar manualmente

Abra o PowerShell na pasta do projeto e rode:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python main.py
```

Se o comando `py -3` nao estiver disponivel, crie o ambiente com
`python -m venv .venv`.

## Configuracao e privacidade

As preferencias e chaves configuradas no app sao gravadas em `config.json`
durante a execucao pelo codigo-fonte. Esse arquivo e pessoal: nao o envie ao
GitHub nem compartilhe. O `.gitignore` ja o exclui do Git.

`config.example.json` e apenas um exemplo sem chaves. Copia-lo nao substitui
a configuracao do provedor dentro do app.

No executavel empacotado, a configuracao fica em
`%LOCALAPPDATA%\MathStudyStudio\config.json`, fora da pasta temporaria usada
pelo PyInstaller.

## Lean 4

A verificacao local depende de uma instalacao Lean 4/Mathlib funcional. O
projeto inclui `configurar_lean_mathlib.bat` como auxilio de configuracao;
depois, indique o workspace Lean nas configuracoes do app. Sem Lean local,
use o recurso Lean Web quando apropriado.

## Criar um executavel Windows

Gere o executavel no Windows, de preferencia usando o mesmo ambiente Python
do projeto:

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install pyinstaller
python -m PyInstaller --onefile --name MathStudyStudio --icon web\icon.ico --add-data "web;web" main.py
```

O resultado fica em `dist\MathStudyStudio.exe`. Antes de distribuir, teste o
executavel em uma pasta diferente do projeto: confirme que a interface abre,
que a configuracao continua salva depois de reiniciar e que os recursos do
PDF funcionam. O pacote nao inclui Lean 4; essa dependencia deve ser
documentada separadamente para quem quiser verificacao local.

## Estrutura do projeto

```text
main.py                 Servidor local e rotas do aplicativo
core/                   Configuracao, IA, Lean e exportacao LaTeX
web/                    Interface, icones e recursos web
requirements.txt        Dependencias Python
config.example.json     Exemplo sem segredo
abrir_app.bat           Inicializacao no Windows
```

## Licenca

Este projeto e distribuido sob a licenca MIT. Consulte o arquivo `LICENSE`.
