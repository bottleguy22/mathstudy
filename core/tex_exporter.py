import re
from datetime import datetime


def _escape_tex_title(text: str) -> str:
    return (
        text.replace("\\", r"\textbackslash{}")
        .replace("_", r"\_")
        .replace("%", r"\%")
        .replace("&", r"\&")
        .replace("#", r"\#")
    )


def _format_inline_md(line: str) -> str:
    # Preserva trechos matematicos inline $...$ enquanto converte **negrito**
    parts = re.split(r"(\$(?:\\.|[^$])+\$)", line)
    out = []
    for i, part in enumerate(parts):
        if i % 2 == 1:
            out.append(part)
        else:
            out.append(re.sub(r"\*\*(.+?)\*\*", r"\\textbf{\1}", part))
    return "".join(out)


def _md_to_basic_latex(md_text: str) -> str:
    lines = md_text.splitlines()
    out = []
    in_code = False

    for line in lines:
        if line.strip().startswith("```"):
            if not in_code:
                in_code = True
                out.append(r"\begin{verbatim}")
            else:
                in_code = False
                out.append(r"\end{verbatim}")
            continue

        if in_code:
            out.append(line)
            continue

        if line.startswith("### "):
            out.append(r"\subsubsection*{" + _format_inline_md(line[4:].strip()) + "}")
        elif line.startswith("## "):
            out.append(r"\subsection*{" + _format_inline_md(line[3:].strip()) + "}")
        elif line.startswith("# "):
            out.append(r"\section*{" + _format_inline_md(line[2:].strip()) + "}")
        elif line.startswith("> "):
            out.append(r"\begin{notabox}" + _format_inline_md(line[2:].strip()) + r"\end{notabox}")
        else:
            out.append(_format_inline_md(line))

    if in_code:
        out.append(r"\end{verbatim}")
    return "\n".join(out)


def export_session_to_tex(sections: list[dict], pdf_name: str = "Estudo") -> str:
    now = datetime.now().strftime("%d/%m/%Y %H:%M")
    safe_pdf_name = _escape_tex_title(pdf_name)
    body_parts = []
    for sec in sections:
        title = _escape_tex_title(sec.get("title", "Seção"))
        md_content = sec.get("md", "")
        body_parts.append(f"\\section{{{title}}}\n" + _md_to_basic_latex(md_content))

    body = "\n\n\\vspace{0.6em}{\\color{khaki}\\hrule height 0.5pt}\\vspace{0.8em}\n\n".join(body_parts)
    return rf"""\documentclass[11pt,a4paper]{{article}}
\usepackage[utf8]{{inputenc}}
\usepackage[T1]{{fontenc}}
\usepackage[brazil]{{babel}}

% Tipografia academica refinada (Palatino + matematica harmonizada)
\usepackage{{newpxtext,newpxmath}}
\usepackage{{microtype}}
\usepackage{{amsmath, amsthm}}
\usepackage[margin=2.4cm, headheight=14pt]{{geometry}}
\usepackage{{xcolor}}
\usepackage{{titlesec}}
\usepackage{{fancyhdr}}
\usepackage[most]{{tcolorbox}}
\usepackage{{hyperref}}

% Paleta: Deep Lyon Blue, Dull Blue Violet, Ivory Buff e Khaki
\definecolor{{lyonblue}}{{HTML}}{{1C2E4A}}
\definecolor{{blueviolet}}{{HTML}}{{5E6B9C}}
\definecolor{{ivorybuff}}{{HTML}}{{F4EDE0}}
\definecolor{{ivorypaper}}{{HTML}}{{F8F4EB}}
\definecolor{{khaki}}{{HTML}}{{A6925A}}
\definecolor{{inktext}}{{HTML}}{{1F2531}}

% Descomente a linha abaixo se quiser o fundo da pagina em Ivory Buff tambem no PDF:
% \pagecolor{{ivorypaper}}
\color{{inktext}}

% Cabecalhos e secoes
\titleformat{{\section}}
  {{\Large\bfseries\color{{lyonblue}}}}
  {{\thesection.}}{{0.5em}}{{}}
  [{{\color{{khaki}}\titlerule[0.8pt]}}]

\titleformat{{\subsection}}
  {{\large\bfseries\color{{lyonblue}}}}
  {{}}{{0pt}}{{}}

\titleformat{{\subsubsection}}
  {{\normalsize\bfseries\color{{blueviolet}}}}
  {{}}{{0pt}}{{}}

\pagestyle{{fancy}}
\fancyhf{{}}
\fancyhead[L]{{\small\scshape\color{{lyonblue}}Caderno de Estudo — {safe_pdf_name}}}
\fancyhead[R]{{\small\color{{blueviolet}}\thepage}}
\renewcommand{{\headrulewidth}}{{0.4pt}}
\renewcommand{{\headrule}}{{\hbox to\headwidth{{\color{{khaki}}\leaders\hrule height \headrulewidth\hfill}}}}

% Caixa elegante para teoremas, intuicoes e perguntas
\newtcolorbox{{notabox}}{{
  breakable,
  enhanced,
  colback=ivorybuff,
  colframe=ivorybuff,
  borderline west={{3pt}}{{0pt}}{{blueviolet}},
  boxrule=0pt,
  arc=2pt,
  left=12pt,
  right=12pt,
  top=8pt,
  bottom=8pt,
  before skip=10pt,
  after skip=10pt
}}

\hypersetup{{
  colorlinks=true,
  linkcolor=lyonblue,
  urlcolor=blueviolet,
  citecolor=khaki
}}

\setlength{{\parindent}}{{0pt}}
\setlength{{\parskip}}{{0.55em}}
\linespread{{1.14}}

\title{{\color{{lyonblue}}\textbf{{Caderno de Estudo}}\\[0.35em]\large\itshape\color{{blueviolet}}{safe_pdf_name}}}
\author{{\color{{inktext}}MathStudy Studio}}
\date{{\small\color{{khaki}}{now}}}

\begin{{document}}
\maketitle
\vspace{{-0.6em}}{{\color{{lyonblue}}\hrule height 1.2pt}}\vspace{{2pt}}{{\color{{khaki}}\hrule height 0.5pt}}\vspace{{1.2em}}

{body}

\end{{document}}
"""
