"""Nós da Árvore Sintática Abstrata (AST) da MiniLang.

Cada nó guarda linha/coluna de origem (para mensagens de erro) e o campo
`tipo`, preenchido pelo analisador semântico (AST anotada com tipos).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Union


@dataclass
class No:
    linha: int
    coluna: int

    def __post_init__(self) -> None:
        self.tipo: Optional[str] = None       # anotação semântica


# ----------------------------- Declarações ---------------------------------
@dataclass
class DeclVar(No):
    nome: str
    tipo_base: str                 # 'inteiro' | 'booleano'
    tamanho: Optional[int] = None  # extensão B: vetor[tamanho]


# ------------------------------ Comandos -----------------------------------
@dataclass
class Programa(No):
    nome: str
    itens: List[No]


@dataclass
class Bloco(No):
    itens: List[No]


@dataclass
class Atribuicao(No):
    alvo: "Union[Var, Indexacao]"
    expr: No


@dataclass
class Se(No):
    cond: No
    entao: No
    senao: Optional[No] = None


@dataclass
class Enquanto(No):
    cond: No
    corpo: No


@dataclass
class Escreva(No):
    args: List[No]


@dataclass
class Leia(No):
    alvo: "Union[Var, Indexacao]"


# ----------------------------- Expressões ----------------------------------
@dataclass
class BinOp(No):
    op: str          # + - * / % == != < <= > >= e ou
    esq: No
    dir: No


@dataclass
class UnOp(No):
    op: str          # '-' (negativo) | 'não'
    expr: No


@dataclass
class Literal(No):
    valor: Union[int, bool]


@dataclass
class Var(No):
    nome: str

    def __post_init__(self) -> None:
        super().__post_init__()
        self.simbolo = None      # ligado pelo semântico


@dataclass
class Indexacao(No):
    nome: str
    indice: No

    def __post_init__(self) -> None:
        super().__post_init__()
        self.simbolo = None


# --------------------------- Impressão da AST -------------------------------
def _rotulo(n: No) -> str:
    t = f"  : {n.tipo}" if getattr(n, "tipo", None) else ""
    if isinstance(n, Programa):
        return f"Programa '{n.nome}'"
    if isinstance(n, DeclVar):
        tam = f"[{n.tamanho}]" if n.tamanho is not None else ""
        return f"DeclVar {n.nome} : {n.tipo_base}{tam}"
    if isinstance(n, Bloco):
        return "Bloco"
    if isinstance(n, Atribuicao):
        return "Atribuicao ="
    if isinstance(n, Se):
        return "Se"
    if isinstance(n, Enquanto):
        return "Enquanto"
    if isinstance(n, Escreva):
        return "Escreva"
    if isinstance(n, Leia):
        return "Leia"
    if isinstance(n, BinOp):
        return f"BinOp '{n.op}'{t}"
    if isinstance(n, UnOp):
        return f"UnOp '{n.op}'{t}"
    if isinstance(n, Literal):
        v = n.valor
        txt = ("verdadeiro" if v else "falso") if isinstance(v, bool) else v
        return f"Literal {txt}{t}"
    if isinstance(n, Var):
        return f"Var {n.nome}{t}"
    if isinstance(n, Indexacao):
        return f"Indexacao {n.nome}[]{t}"
    return type(n).__name__


def _filhos(n: No):
    if isinstance(n, (Programa, Bloco)):
        return [(None, i) for i in n.itens]
    if isinstance(n, Atribuicao):
        return [("alvo", n.alvo), ("expr", n.expr)]
    if isinstance(n, Se):
        f = [("cond", n.cond), ("então", n.entao)]
        if n.senao is not None:
            f.append(("senão", n.senao))
        return f
    if isinstance(n, Enquanto):
        return [("cond", n.cond), ("corpo", n.corpo)]
    if isinstance(n, Escreva):
        return [(None, a) for a in n.args]
    if isinstance(n, Leia):
        return [("alvo", n.alvo)]
    if isinstance(n, BinOp):
        return [(None, n.esq), (None, n.dir)]
    if isinstance(n, UnOp):
        return [(None, n.expr)]
    if isinstance(n, Indexacao):
        return [("índice", n.indice)]
    return []


def imprimir(n: No, prefixo: str = "", ultimo: bool = True,
             papel: Optional[str] = None, raiz: bool = True) -> str:
    """Desenha a AST como árvore de texto (com tipos inferidos, se houver)."""
    rot = (f"{papel}: " if papel else "") + _rotulo(n) + \
        f"   <{n.linha}:{n.coluna}>"
    linhas = [rot if raiz else prefixo + ("└── " if ultimo else "├── ") + rot]
    filhos = _filhos(n)
    novo_pref = "" if raiz else prefixo + ("    " if ultimo else "│   ")
    for i, (p, f) in enumerate(filhos):
        linhas.append(imprimir(f, novo_pref, i == len(filhos) - 1, p, False))
    return "\n".join(linhas)


def para_dict(n: No):
    """Converte a AST em dicionário (exportação JSON / inspeção)."""
    d = {"no": type(n).__name__, "linha": n.linha, "coluna": n.coluna}
    for k, v in vars(n).items():
        if k in ("linha", "coluna", "simbolo"):
            continue
        if isinstance(v, No):
            d[k] = para_dict(v)
        elif isinstance(v, list):
            d[k] = [para_dict(x) if isinstance(x, No) else x for x in v]
        else:
            d[k] = v
    return d
