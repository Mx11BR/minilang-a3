"""Máquina virtual que interpreta o código de três endereços.

Memória: um dicionário nome -> valor para escalares e temporários e um
dicionário nome -> lista para vetores. O endereço de `v[i]` é calculado pelo
código gerado como deslocamento = i * 4 bytes; a VM converte o deslocamento em
posição (deslocamento // 4) após a instrução `verifica_limite`.
"""

from __future__ import annotations

from typing import Callable, Dict, List, Optional

from .codigo import TAM_INTEIRO, Const, Instr, avaliar_bin, avaliar_un
from .erros import ErroExecucao


class FonteEntrada:
    """Fornece valores para `leia` a partir de uma lista ou de input()."""

    def __init__(self, valores: Optional[List[str]] = None,
                 interativo: bool = False) -> None:
        self.valores = list(valores or [])
        self.interativo = interativo

    def proximo(self, linha: int) -> str:
        if self.valores:
            return self.valores.pop(0)
        if self.interativo:
            try:
                partes = input("> ").split()
            except EOFError:
                partes = []
            if partes:
                self.valores = partes[1:]
                return partes[0]
        raise ErroExecucao(linha, "entrada esgotada: 'leia' não recebeu valor")


class MaquinaVirtual:
    def __init__(self, codigo: List[Instr], entrada: FonteEntrada,
                 escrever: Callable[[str], None] = print,
                 limite_passos: int = 10_000_000) -> None:
        self.cod = codigo
        self.entrada = entrada
        self.escrever = escrever
        self.limite_passos = limite_passos
        self.mem: Dict[str, object] = {}
        self.vetores: Dict[str, List[int]] = {}
        self.rotulos = {i.rotulo: k for k, i in enumerate(codigo)
                        if i.op == "rotulo"}
        self.passos = 0

    def valor(self, x, linha: int):
        if isinstance(x, Const):
            return x.valor
        if x not in self.mem:
            raise ErroExecucao(linha, f"variável '{x}' sem valor")
        return self.mem[x]

    @staticmethod
    def texto(v) -> str:
        if isinstance(v, bool):
            return "verdadeiro" if v else "falso"
        return str(v)

    def executar(self) -> int:
        pc = 0
        buffer: List[str] = []
        cod = self.cod
        while pc < len(cod):
            ins = cod[pc]
            pc += 1
            self.passos += 1
            if self.passos > self.limite_passos:
                raise ErroExecucao(ins.linha, f"limite de {self.limite_passos} "
                                   f"passos excedido (laço infinito?)")
            op = ins.op
            if op == "copia":
                self.mem[ins.dst] = self.valor(ins.a, ins.linha)
            elif op == "bin":
                a = self.valor(ins.a, ins.linha)
                b = self.valor(ins.b, ins.linha)
                try:
                    self.mem[ins.dst] = avaliar_bin(ins.oper, a, b)
                except ZeroDivisionError:
                    raise ErroExecucao(ins.linha, "divisão por zero") from None
            elif op == "un":
                self.mem[ins.dst] = avaliar_un(ins.oper,
                                               self.valor(ins.a, ins.linha))
            elif op == "rotulo":
                pass
            elif op == "goto":
                pc = self.rotulos[ins.rotulo]
            elif op == "se_falso":
                if not self.valor(ins.a, ins.linha):
                    pc = self.rotulos[ins.rotulo]
            elif op == "se_verdadeiro":
                if self.valor(ins.a, ins.linha):
                    pc = self.rotulos[ins.rotulo]
            elif op == "leia":
                self.mem[ins.dst] = self._ler(ins)
            elif op == "escreva":
                buffer.append(self.texto(self.valor(ins.a, ins.linha)))
            elif op == "nova_linha":
                self.escrever(" ".join(buffer))
                buffer = []
            elif op == "aloca":
                self.vetores[ins.dst] = [0] * ins.a.valor
            elif op == "verifica_limite":
                i = self.valor(ins.a, ins.linha)
                n = self.valor(ins.b, ins.linha)
                if not 0 <= i < n:
                    raise ErroExecucao(ins.linha, f"índice {i} fora dos "
                                       f"limites do vetor '{ins.rotulo}' "
                                       f"[0..{n - 1}]")
            elif op == "carrega":
                desloc = self.valor(ins.a, ins.linha)
                self.mem[ins.dst] = self.vetores[ins.rotulo][desloc // TAM_INTEIRO]
            elif op == "armazena":
                desloc = self.valor(ins.a, ins.linha)
                self.vetores[ins.rotulo][desloc // TAM_INTEIRO] = \
                    self.valor(ins.b, ins.linha)
            elif op == "fim":
                break
            else:
                raise ErroExecucao(ins.linha, f"instrução desconhecida {op}")
        return self.passos

    def _ler(self, ins: Instr):
        tipo = ins.a.valor if isinstance(ins.a, Const) else "inteiro"
        bruto = self.entrada.proximo(ins.linha)
        if tipo == "booleano":
            if bruto in ("verdadeiro", "falso"):
                return bruto == "verdadeiro"
            raise ErroExecucao(ins.linha, f"entrada '{bruto}' não é booleano "
                               f"(use verdadeiro/falso)")
        try:
            return int(bruto)
        except ValueError:
            raise ErroExecucao(ins.linha, f"entrada '{bruto}' não é um "
                               f"inteiro válido") from None
