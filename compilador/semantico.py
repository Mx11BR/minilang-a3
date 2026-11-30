"""Análise semântica: tabela de símbolos com escopos, verificação de tipos e
anotação da AST com os tipos inferidos.

A MiniLang é livre de contexto apenas na sintaxe: regras como "toda variável
deve ser declarada antes do uso" ou "os dois lados de '+' devem ser inteiros"
dependem de contexto e por isso são verificadas aqui, percorrendo a AST com a
tabela de símbolos (gramática de atributos implementada como visitante).

Erros verificados:
  * variável não declarada (inclusive em `leia`) e redeclaração no mesmo escopo;
  * incompatibilidade de tipos em atribuição e em operadores;
  * condição de `se`/`enquanto` não booleana;
  * uso incorreto de operadores aritméticos/lógicos/relacionais;
  * extensão B: vetor sem índice, índice não inteiro, indexação de escalar,
    tamanho inválido e índice constante fora dos limites.
Avisos: variável lida antes de ser inicializada (análise de atribuição
definida, bônus), variável declarada e nunca usada, divisão por zero constante.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set

from . import arvore as A
from .erros import Relatorio

INTEIRO, BOOLEANO, VETOR, ERRO = "inteiro", "booleano", "vetor", "erro"
ARITMETICOS = {"+", "-", "*", "/", "%"}
RELACIONAIS = {"<", "<=", ">", ">="}
IGUALDADE = {"==", "!="}
LOGICOS = {"e", "ou"}


@dataclass(eq=False)
class Simbolo:
    nome: str
    tipo: str                    # inteiro | booleano | vetor
    escopo: str
    nivel: int
    linha: int
    coluna: int
    tamanho: Optional[int] = None    # vetores
    tipo_elem: Optional[str] = None  # vetores: inteiro
    nome_tac: str = ""               # nome único usado no código gerado
    usado: bool = False

    def tipo_txt(self) -> str:
        if self.tipo == VETOR:
            return f"vetor[{self.tamanho}] de {self.tipo_elem}"
        return self.tipo


class Escopo:
    def __init__(self, nome: str, nivel: int, pai: "Optional[Escopo]") -> None:
        self.nome = nome
        self.nivel = nivel
        self.pai = pai
        self.simbolos: Dict[str, Simbolo] = {}

    def buscar_local(self, nome: str) -> Optional[Simbolo]:
        return self.simbolos.get(nome)

    def buscar(self, nome: str) -> Optional[Simbolo]:
        e = self
        while e is not None:
            if nome in e.simbolos:
                return e.simbolos[nome]
            e = e.pai
        return None


class TabelaSimbolos:
    """Pilha de escopos + registro histórico de todos os símbolos."""

    def __init__(self) -> None:
        self.atual: Optional[Escopo] = None
        self.todos: List[Simbolo] = []
        self._nomes_tac: Set[str] = set()
        self._cont_blocos = 0

    def entrar(self, linha: int = 0) -> None:
        if self.atual is None:
            nome = "global"
        else:
            self._cont_blocos += 1
            nome = f"bloco{self._cont_blocos}@L{linha}"
        nivel = 0 if self.atual is None else self.atual.nivel + 1
        self.atual = Escopo(nome, nivel, self.atual)

    def sair(self) -> None:
        self.atual = self.atual.pai

    def declarar(self, s: Simbolo) -> None:
        nome = s.nome
        k = 1
        while nome in self._nomes_tac:      # sombreamento -> nome único
            nome = f"{s.nome}_{k}"
            k += 1
        s.nome_tac = nome
        self._nomes_tac.add(nome)
        self.atual.simbolos[s.nome] = s
        self.todos.append(s)

    def buscar(self, nome: str) -> Optional[Simbolo]:
        return self.atual.buscar(nome)

    def formatar(self) -> str:
        cab = ["Nome", "Tipo", "Escopo", "Nível", "Declarado em", "Nome TAC"]
        linhas = [[s.nome, s.tipo_txt(), s.escopo, str(s.nivel),
                   f"{s.linha}:{s.coluna}", s.nome_tac] for s in self.todos]
        larg = [max(len(c), *(len(l[i]) for l in linhas)) if linhas else len(c)
                for i, c in enumerate(cab)]
        sep = "+" + "+".join("-" * (w + 2) for w in larg) + "+"
        out = [sep, "| " + " | ".join(c.ljust(w) for c, w in zip(cab, larg))
               + " |", sep]
        for l in linhas:
            out.append("| " + " | ".join(c.ljust(w) for c, w in zip(l, larg))
                       + " |")
        out.append(sep)
        return "\n".join(out)


class AnalisadorSemantico:
    def __init__(self, relatorio: Relatorio) -> None:
        self.rel = relatorio
        self.tabela = TabelaSimbolos()
        # análise de atribuição definida (variáveis certamente inicializadas)
        self.inicializadas: Set[Simbolo] = set()
        self._avisados: Set[Simbolo] = set()

    def erro(self, no: A.No, msg: str) -> None:
        self.rel.erro("semantico", no.linha, no.coluna, msg)

    def aviso(self, no: A.No, msg: str) -> None:
        self.rel.aviso("semantico", no.linha, no.coluna, msg)

    # ------------------------------------------------------------- entrada
    def analisar(self, prog: A.Programa) -> TabelaSimbolos:
        self.tabela.entrar()
        self.itens(prog.itens)
        self._verificar_nao_usadas(self.tabela.atual)
        self.tabela.sair()
        return self.tabela

    def itens(self, itens: List[A.No]) -> None:
        for it in itens:
            self.visitar(it)

    def visitar(self, no: A.No) -> None:
        getattr(self, "v_" + type(no).__name__)(no)

    def _verificar_nao_usadas(self, escopo: Escopo) -> None:
        for s in escopo.simbolos.values():
            if not s.usado and s.tipo != ERRO:
                self.rel.aviso("semantico", s.linha, s.coluna,
                               f"variável '{s.nome}' declarada e nunca usada")

    # ---------------------------------------------------------- declaração
    def v_DeclVar(self, d: A.DeclVar) -> None:
        existente = self.tabela.atual.buscar_local(d.nome)
        if existente is not None:
            self.erro(d, f"variável '{d.nome}' já declarada neste escopo "
                         f"(linha {existente.linha}, coluna {existente.coluna})")
            return
        esc = self.tabela.atual
        if d.tamanho is not None:                      # extensão B
            if d.tipo_base != INTEIRO:
                self.erro(d, f"vetor '{d.nome}': a extensão implementada "
                             f"permite apenas vetores de inteiros")
            if d.tamanho <= 0:
                self.erro(d, f"vetor '{d.nome}' deve ter tamanho maior que 0")
            s = Simbolo(d.nome, VETOR, esc.nome, esc.nivel, d.linha, d.coluna,
                        tamanho=max(d.tamanho, 1), tipo_elem=INTEIRO)
            d.tipo = s.tipo_txt()
        else:
            s = Simbolo(d.nome, d.tipo_base, esc.nome, esc.nivel, d.linha,
                        d.coluna)
            d.tipo = d.tipo_base
        self.tabela.declarar(s)
        d.simbolo = s

    # ------------------------------------------------------------ comandos
    def v_Bloco(self, b: A.Bloco) -> None:
        self.tabela.entrar(b.linha)
        self.itens(b.itens)
        self._verificar_nao_usadas(self.tabela.atual)
        self.tabela.sair()

    def v_Atribuicao(self, a: A.Atribuicao) -> None:
        t_expr = self.expr(a.expr)
        t_alvo = self.alvo(a.alvo)
        if t_alvo == VETOR:
            self.erro(a.alvo, f"não é possível atribuir ao vetor "
                              f"'{a.alvo.nome}' inteiro; use um índice")
        elif ERRO not in (t_alvo, t_expr) and t_alvo != t_expr:
            self.erro(a, f"tipos incompatíveis na atribuição: "
                         f"'{a.alvo.nome}' é {t_alvo}, mas a expressão é "
                         f"{t_expr}")
        self._marcar_inicializada(a.alvo)
        a.tipo = t_alvo

    def _condicao(self, cond: A.No, comando: str) -> None:
        t = self.expr(cond)
        if t not in (BOOLEANO, ERRO):
            self.erro(cond, f"condição do '{comando}' deve ser booleano, "
                            f"encontrado {t}")

    def v_Se(self, s: A.Se) -> None:
        self._condicao(s.cond, "se")
        antes = set(self.inicializadas)
        self.visitar(s.entao)
        depois_entao = self.inicializadas
        self.inicializadas = set(antes)
        if s.senao is not None:
            self.visitar(s.senao)
        # só está certamente inicializada se foi em ambos os caminhos
        self.inicializadas = depois_entao & self.inicializadas

    def v_Enquanto(self, e: A.Enquanto) -> None:
        self._condicao(e.cond, "enquanto")
        antes = set(self.inicializadas)
        self.visitar(e.corpo)
        self.inicializadas = antes     # o corpo pode executar zero vezes

    def v_Escreva(self, e: A.Escreva) -> None:
        for arg in e.args:
            t = self.expr(arg)
            if t == VETOR:
                self.erro(arg, "não é possível escrever um vetor inteiro; "
                               "use um índice")

    def v_Leia(self, l: A.Leia) -> None:
        t = self.alvo(l.alvo, " (usada em 'leia')")
        if t == VETOR:
            self.erro(l.alvo, f"'leia' não aceita o vetor '{l.alvo.nome}' "
                              f"sem índice")
        self._marcar_inicializada(l.alvo)

    def _marcar_inicializada(self, alvo: A.No) -> None:
        s = getattr(alvo, "simbolo", None)
        if s is not None and isinstance(alvo, A.Var):
            self.inicializadas.add(s)

    # ---------------------------------------------------- variáveis / alvos
    def _resolver(self, no, contexto: str) -> Optional[Simbolo]:
        s = self.tabela.buscar(no.nome)
        if s is None:
            self.erro(no, f"variável '{no.nome}' não declarada{contexto}")
            # insere símbolo de erro para não repetir a mensagem em cascata
            esc = self.tabela.atual
            s = Simbolo(no.nome, ERRO, esc.nome, esc.nivel, no.linha,
                        no.coluna)
            esc.simbolos[no.nome] = s
            return s
        s.usado = True
        return s

    def alvo(self, no: A.No, ctx: str = "") -> str:
        """Tipo de um alvo de atribuição/leia (Var ou Indexacao)."""
        if isinstance(no, A.Var):
            s = self._resolver(no, ctx)
            no.simbolo = s
            no.tipo = s.tipo if s.tipo != VETOR else s.tipo_txt()
            return s.tipo
        return self._indexacao(no, ctx)

    def _indexacao(self, no: A.Indexacao, ctx: str = "") -> str:
        s = self._resolver(no, ctx)
        no.simbolo = s
        t_idx = self.expr(no.indice)
        if t_idx not in (INTEIRO, ERRO):
            self.erro(no.indice, f"índice do vetor '{no.nome}' deve ser "
                                 f"inteiro, encontrado {t_idx}")
        if s.tipo == ERRO:
            no.tipo = ERRO
            return ERRO
        if s.tipo != VETOR:
            self.erro(no, f"'{no.nome}' é {s.tipo} e não pode ser indexado")
            no.tipo = ERRO
            return ERRO
        k = _constante(no.indice)
        if isinstance(k, int) and not isinstance(k, bool) \
                and not 0 <= k < s.tamanho:
            self.erro(no.indice, f"índice {k} fora dos limites do vetor "
                                 f"'{no.nome}' [0..{s.tamanho - 1}]")
        no.tipo = s.tipo_elem
        return s.tipo_elem

    # ----------------------------------------------------------- expressões
    def expr(self, e: A.No) -> str:
        t = self._expr(e)
        e.tipo = t if t != VETOR else e.tipo
        return t

    def _expr(self, e: A.No) -> str:
        if isinstance(e, A.Literal):
            return BOOLEANO if isinstance(e.valor, bool) else INTEIRO
        if isinstance(e, A.Var):
            s = self._resolver(e, "")
            e.simbolo = s
            if s.tipo == VETOR:
                e.tipo = s.tipo_txt()
                return VETOR
            if s.tipo != ERRO and s not in self.inicializadas \
                    and s not in self._avisados:
                self._avisados.add(s)
                self.aviso(e, f"variável '{e.nome}' pode estar sendo lida "
                              f"antes de ser inicializada")
            return s.tipo
        if isinstance(e, A.Indexacao):
            return self._indexacao(e)
        if isinstance(e, A.UnOp):
            t = self.expr(e.expr)
            if e.op == "-":
                if t not in (INTEIRO, ERRO):
                    self.erro(e, f"operador '-' unário requer inteiro, "
                                 f"encontrado {t}")
                    return ERRO
                return INTEIRO if t != ERRO else ERRO
            if t not in (BOOLEANO, ERRO):
                self.erro(e, f"operador 'não' requer booleano, encontrado {t}")
                return ERRO
            return BOOLEANO if t != ERRO else ERRO
        if isinstance(e, A.BinOp):
            te, td = self.expr(e.esq), self.expr(e.dir)
            op = e.op
            if ERRO in (te, td):
                return ERRO
            if VETOR in (te, td):
                self.erro(e, f"operador '{op}' não se aplica a um vetor sem "
                             f"índice")
                return ERRO
            if op in ARITMETICOS:
                if te != INTEIRO or td != INTEIRO:
                    self.erro(e, f"operador aritmético '{op}' requer operandos "
                                 f"inteiros, encontrado {te} {op} {td}")
                    return ERRO
                if op in ("/", "%") and _constante(e.dir) == 0 \
                        and not isinstance(_constante(e.dir), bool):
                    self.aviso(e.dir, "divisão por zero (constante)")
                return INTEIRO
            if op in RELACIONAIS:
                if te != INTEIRO or td != INTEIRO:
                    self.erro(e, f"operador relacional '{op}' requer operandos "
                                 f"inteiros, encontrado {te} {op} {td}")
                    return ERRO
                return BOOLEANO
            if op in IGUALDADE:
                if te != td:
                    self.erro(e, f"operador '{op}' compara tipos diferentes: "
                                 f"{te} e {td}")
                    return ERRO
                return BOOLEANO
            if op in LOGICOS:
                if te != BOOLEANO or td != BOOLEANO:
                    self.erro(e, f"operador lógico '{op}' requer operandos "
                                 f"booleanos, encontrado {te} {op} {td}")
                    return ERRO
                return BOOLEANO
        raise AssertionError(f"nó inesperado: {e}")


def _constante(e: A.No):
    """Valor de um literal inteiro (opcionalmente negado), senão None."""
    if isinstance(e, A.Literal):
        return e.valor
    if isinstance(e, A.UnOp) and e.op == "-" and isinstance(e.expr, A.Literal) \
            and not isinstance(e.expr.valor, bool):
        return -e.expr.valor
    return None


def analisar(prog: A.Programa, relatorio: Relatorio) -> TabelaSimbolos:
    return AnalisadorSemantico(relatorio).analisar(prog)
