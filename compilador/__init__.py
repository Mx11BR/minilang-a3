"""Compilador MiniLang - UNIFACS 2026.2 - Teoria da Computação e Compiladores (A3).

Pipeline: léxico (AFD) -> sintático (descendente recursivo + AST)
          -> semântico (tabela de símbolos, tipos) -> código de três endereços
          -> otimizador -> máquina virtual (interpretador de TAC).
"""

__version__ = "1.0.0"
