"""Geração de código intermediário de três endereços (TAC) a partir da AST
anotada.

Formato das instruções (no máximo três endereços: destino e dois operandos):

    x = a                     copia
    t1 = a op b               binária   (+ - * / % == != < <= > >= )
    t1 = op a                 unária    (- não)
    L1:                       rótulo
    goto L1                   desvio incondicional
    se_falso a goto L1        desvio condicional
    se_verdadeiro a goto L1   desvio condicional (curto-circuito de 'ou')
    leia x                    entrada
    escreva a                 saída (um valor; separados por espaço)
    nova_linha                termina a linha de saída de um `escreva`
    aloca v, 10               reserva 10 posições de inteiro para o vetor v
    verifica_limite i, 10     erro de execução se i < 0 ou i >= 10
    t2 = v[t1]                carga indexada (t1 = deslocamento em bytes)
    v[t1] = a                 armazenamento indexado
    fim                       encerra o programa

Operadores `e`/`ou` são avaliados em curto-circuito (com desvios), o que
evita, por exemplo, divisão por zero em `x != 0 e 10 / x > 1`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Union

from . import arvore as A

TAM_INTEIRO = 4    # bytes por elemento de vetor (cálculo de endereço)


@dataclass(frozen=True)
class Const:
    valor: Union[int, bool]

    def __str__(self) -> str:
        if isinstance(self.valor, bool):
            return "verdadeiro" if self.valor else "falso"
        return str(self.valor)


Operando = Union[Const, str]


@dataclass
class Instr:
    op: str                       # copia, bin, un, rotulo, goto, se_falso, ...
    dst: Optional[str] = None
    a: Optional[Operando] = None
    b: Optional[Operando] = None
    oper: Optional[str] = None    # operador de bin/un
    rotulo: Optional[str] = None
    linha: int = 0                # linha do fonte (erros de execução)

    def usos(self) -> List[str]:
        """Nomes lidos pela instrução."""
        nomes = []
        for x in (self.a, self.b):
            if isinstance(x, str):
                nomes.append(x)
        return nomes

    def __str__(self) -> str:
        o = self.op
        if o == "copia":
            return f"{self.dst} = {self.a}"
        if o == "bin":
            return f"{self.dst} = {self.a} {self.oper} {self.b}"
        if o == "un":
            return f"{self.dst} = {self.oper} {self.a}"
        if o == "rotulo":
            return f"{self.rotulo}:"
        if o == "goto":
            return f"goto {self.rotulo}"
        if o == "se_falso":
            return f"se_falso {self.a} goto {self.rotulo}"
        if o == "se_verdadeiro":
            return f"se_verdadeiro {self.a} goto {self.rotulo}"
        if o == "leia":
            return f"leia {self.dst}"
        if o == "escreva":
            return f"escreva {self.a}"
        if o == "nova_linha":
            return "nova_linha"
        if o == "aloca":
            return f"aloca {self.dst}, {self.a}"
        if o == "verifica_limite":
            return f"verifica_limite {self.a}, {self.b}"
        if o == "carrega":
            return f"{self.dst} = {self.rotulo}[{self.a}]"
        if o == "armazena":
            return f"{self.rotulo}[{self.a}] = {self.b}"
        if o == "fim":
            return "fim"
        return f"<{o}>"


def formatar(codigo: List[Instr], numerar: bool = True) -> str:
    linhas = []
    n = 0
    for ins in codigo:
        if ins.op == "rotulo":
            linhas.append(str(ins))
        else:
            n += 1
            pref = f"{n:4d}:   " if numerar else "    "
            linhas.append(pref + str(ins))
    return "\n".join(linhas)


class GeradorTAC:
    def __init__(self) -> None:
        self.codigo: List[Instr] = []
        self.n_temp = 0
        self.n_rot = 0

    # ------------------------------------------------------------ auxiliares
    def temp(self) -> str:
        self.n_temp += 1
        return f"t{self.n_temp}"

    def rot(self) -> str:
        self.n_rot += 1
        return f"L{self.n_rot}"

    def emit(self, **kw) -> Instr:
        ins = Instr(**kw)
        self.codigo.append(ins)
        return ins

    # -------------------------------------------------------------- comandos
    def gerar(self, prog: A.Programa) -> List[Instr]:
        for it in prog.itens:
            self.cmd(it)
        self.emit(op="fim", linha=prog.linha)
        return self.codigo

    def cmd(self, n: A.No) -> None:
        getattr(self, "c_" + type(n).__name__)(n)

    def c_DeclVar(self, d: A.DeclVar) -> None:
        s = d.simbolo
        if d.tamanho is not None:
            self.emit(op="aloca", dst=s.nome_tac, a=Const(s.tamanho),
                      linha=d.linha)
        else:   # MiniLang inicializa variáveis com 0 / falso
            v = Const(False) if d.tipo_base == "booleano" else Const(0)
            self.emit(op="copia", dst=s.nome_tac, a=v, linha=d.linha)

    def c_Bloco(self, b: A.Bloco) -> None:
        for it in b.itens:
            self.cmd(it)

    def c_Atribuicao(self, a: A.Atribuicao) -> None:
        valor = self.expr(a.expr)
        if isinstance(a.alvo, A.Indexacao):
            desloc = self.endereco(a.alvo)
            self.emit(op="armazena", rotulo=a.alvo.simbolo.nome_tac, a=desloc,
                      b=valor, linha=a.linha)
        else:
            self.emit(op="copia", dst=a.alvo.simbolo.nome_tac, a=valor,
                      linha=a.linha)

    def c_Se(self, s: A.Se) -> None:
        cond = self.expr(s.cond)
        l_senao = self.rot()
        self.emit(op="se_falso", a=cond, rotulo=l_senao, linha=s.linha)
        self.cmd(s.entao)
        if s.senao is None:
            self.emit(op="rotulo", rotulo=l_senao)
            return
        l_fim = self.rot()
        self.emit(op="goto", rotulo=l_fim, linha=s.linha)
        self.emit(op="rotulo", rotulo=l_senao)
        self.cmd(s.senao)
        self.emit(op="rotulo", rotulo=l_fim)

    def c_Enquanto(self, e: A.Enquanto) -> None:
        l_ini, l_fim = self.rot(), self.rot()
        self.emit(op="rotulo", rotulo=l_ini)
        cond = self.expr(e.cond)
        self.emit(op="se_falso", a=cond, rotulo=l_fim, linha=e.linha)
        self.cmd(e.corpo)
        self.emit(op="goto", rotulo=l_ini, linha=e.linha)
        self.emit(op="rotulo", rotulo=l_fim)

    def c_Escreva(self, e: A.Escreva) -> None:
        for arg in e.args:
            v = self.expr(arg)
            self.emit(op="escreva", a=v, linha=e.linha)
        self.emit(op="nova_linha", linha=e.linha)

    def c_Leia(self, l: A.Leia) -> None:
        s = l.alvo.simbolo
        if isinstance(l.alvo, A.Indexacao):
            desloc = self.endereco(l.alvo)
            t = self.temp()
            self.emit(op="leia", dst=t, a=Const(s.tipo_elem), linha=l.linha)
            self.emit(op="armazena", rotulo=s.nome_tac, a=desloc, b=t,
                      linha=l.linha)
        else:
            self.emit(op="leia", dst=s.nome_tac, a=Const(s.tipo),
                      linha=l.linha)

    # ------------------------------------------------------------ expressões
    def endereco(self, ix: A.Indexacao) -> Operando:
        """Cálculo de endereço: deslocamento = índice * tamanho(inteiro),
        precedido da checagem de limites 0 <= índice < tamanho."""
        s = ix.simbolo
        i = self.expr(ix.indice)
        self.emit(op="verifica_limite", a=i, b=Const(s.tamanho),
                  rotulo=s.nome_tac, linha=ix.linha)
        t = self.temp()
        self.emit(op="bin", dst=t, a=i, b=Const(TAM_INTEIRO), oper="*",
                  linha=ix.linha)
        return t

    def expr(self, e: A.No) -> Operando:
        if isinstance(e, A.Literal):
            return Const(e.valor)
        if isinstance(e, A.Var):
            return e.simbolo.nome_tac
        if isinstance(e, A.Indexacao):
            desloc = self.endereco(e)
            t = self.temp()
            self.emit(op="carrega", dst=t, rotulo=e.simbolo.nome_tac, a=desloc,
                      linha=e.linha)
            return t
        if isinstance(e, A.UnOp):
            v = self.expr(e.expr)
            t = self.temp()
            self.emit(op="un", dst=t, a=v, oper=e.op, linha=e.linha)
            return t
        if isinstance(e, A.BinOp):
            if e.op in ("e", "ou"):
                return self.curto_circuito(e)
            a = self.expr(e.esq)
            b = self.expr(e.dir)
            t = self.temp()
            self.emit(op="bin", dst=t, a=a, b=b, oper=e.op, linha=e.linha)
            return t
        raise AssertionError(e)

    def curto_circuito(self, e: A.BinOp) -> str:
        t = self.temp()
        l_fim = self.rot()
        a = self.expr(e.esq)
        self.emit(op="copia", dst=t, a=a, linha=e.linha)
        salto = "se_falso" if e.op == "e" else "se_verdadeiro"
        self.emit(op=salto, a=t, rotulo=l_fim, linha=e.linha)
        b = self.expr(e.dir)
        self.emit(op="copia", dst=t, a=b, linha=e.linha)
        self.emit(op="rotulo", rotulo=l_fim)
        return t


def gerar(prog: A.Programa) -> List[Instr]:
    return GeradorTAC().gerar(prog)


# ---------------------------------------------------------------------------
# Semântica dos operadores (compartilhada pela máquina virtual e pelo
# otimizador, garantindo que o "constant folding" calcule exatamente o
# mesmo que a execução).
# ---------------------------------------------------------------------------
def _div_trunc(a: int, b: int) -> int:
    """Divisão inteira truncada em direção a zero (como em C/Java)."""
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b >= 0) else -q


def avaliar_bin(oper: str, a, b):
    if oper == "+":
        return a + b
    if oper == "-":
        return a - b
    if oper == "*":
        return a * b
    if oper == "/":
        if b == 0:
            raise ZeroDivisionError
        return _div_trunc(a, b)
    if oper == "%":
        if b == 0:
            raise ZeroDivisionError
        return a - b * _div_trunc(a, b)
    if oper == "==":
        return a == b
    if oper == "!=":
        return a != b
    if oper == "<":
        return a < b
    if oper == "<=":
        return a <= b
    if oper == ">":
        return a > b
    if oper == ">=":
        return a >= b
    raise ValueError(oper)


def avaliar_un(oper: str, a):
    if oper == "-":
        return -a
    if oper == "não":
        return not a
    raise ValueError(oper)
