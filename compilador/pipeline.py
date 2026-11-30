"""Orquestra as fases do compilador: léxico -> sintático -> semântico ->
TAC -> otimização. Usado pelo CLI (minilang.py) e pelos testes."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Counter, List, Optional

from . import codigo, lexico, otimizador, semantico, sintatico
from .arvore import Programa
from .codigo import Instr
from .erros import Relatorio
from .lexico import Token
from .semantico import TabelaSimbolos


@dataclass
class Resultado:
    relatorio: Relatorio
    tokens: List[Token] = field(default_factory=list)
    ast: Optional[Programa] = None
    tabela: Optional[TabelaSimbolos] = None
    tac: Optional[List[Instr]] = None
    tac_otimizado: Optional[List[Instr]] = None
    estatisticas: Optional[Counter] = None

    @property
    def ok(self) -> bool:
        return not self.relatorio.tem_erros()


def compilar(fonte: str, otimizar: bool = True) -> Resultado:
    rel = Relatorio()
    res = Resultado(rel)
    # Fase 1 - análise léxica (erros são reportados e a análise continua)
    res.tokens = lexico.analisar(fonte, rel)
    # Fase 2 - análise sintática + AST (roda mesmo com erros léxicos, para
    # que erros de fases diferentes apareçam numa única execução)
    res.ast = sintatico.analisar(res.tokens, rel)
    if rel.tem_erros():
        return res
    # Fase 3 - análise semântica (tabela de símbolos + AST anotada)
    res.tabela = semantico.analisar(res.ast, rel)
    if rel.tem_erros():
        return res
    # Fase 4 - back-end: código de três endereços e otimização
    res.tac = codigo.gerar(res.ast)
    if otimizar:
        res.tac_otimizado, res.estatisticas = otimizador.otimizar(res.tac)
    return res
