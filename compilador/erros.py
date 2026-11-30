"""Representação e coleta de diagnósticos (erros e avisos) de todas as fases."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List

FASES = {
    "lexico": "léxico",
    "sintatico": "sintático",
    "semantico": "semântico",
    "execucao": "execução",
}


@dataclass
class Diagnostico:
    fase: str          # chave de FASES
    linha: int
    coluna: int
    mensagem: str
    aviso: bool = False

    def __str__(self) -> str:
        tipo = "aviso" if self.aviso else "erro"
        return (f"[{tipo} {FASES[self.fase]}] linha {self.linha}, "
                f"coluna {self.coluna}: {self.mensagem}")


class Relatorio:
    """Acumula diagnósticos para que o compilador continue após um erro."""

    def __init__(self) -> None:
        self.itens: List[Diagnostico] = []

    def erro(self, fase: str, linha: int, coluna: int, msg: str) -> None:
        self.itens.append(Diagnostico(fase, linha, coluna, msg))

    def aviso(self, fase: str, linha: int, coluna: int, msg: str) -> None:
        self.itens.append(Diagnostico(fase, linha, coluna, msg, aviso=True))

    def erros(self, fase: str = None) -> List[Diagnostico]:
        return [d for d in self.itens
                if not d.aviso and (fase is None or d.fase == fase)]

    def avisos(self) -> List[Diagnostico]:
        return [d for d in self.itens if d.aviso]

    def tem_erros(self, fase: str = None) -> bool:
        return bool(self.erros(fase))

    def ordenados(self) -> List[Diagnostico]:
        ordem = list(FASES)
        return sorted(self.itens,
                      key=lambda d: (ordem.index(d.fase), d.linha, d.coluna))


class ErroExecucao(Exception):
    """Erro detectado pela máquina virtual durante a execução."""

    def __init__(self, linha: int, mensagem: str) -> None:
        super().__init__(mensagem)
        self.linha = linha
        self.mensagem = mensagem

    def __str__(self) -> str:
        return f"[erro execução] linha {self.linha}: {self.mensagem}"
