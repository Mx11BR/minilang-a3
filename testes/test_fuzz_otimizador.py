"""Teste diferencial do otimizador: gera programas MiniLang aleatórios (com
semente fixa) e verifica que o código otimizado produz exatamente a mesma
saída (ou o mesmo erro de execução) que o código não otimizado."""

from __future__ import annotations

import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from compilador.erros import ErroExecucao                    # noqa: E402
from compilador.maquina import FonteEntrada, MaquinaVirtual  # noqa: E402
from compilador.pipeline import compilar                     # noqa: E402

INTS = ["a", "b", "c"]
BOOLS = ["p", "q"]


class Gerador:
    def __init__(self, rnd: random.Random) -> None:
        self.r = rnd

    def ei(self, d=0) -> str:
        r = self.r
        if d > 2 or r.random() < 0.3:
            return r.choice(INTS + [str(r.randint(0, 9)), "v[" +
                                    str(r.randint(0, 3)) + "]"])
        k = r.random()
        if k < 0.1:
            return f"-{self.ei(d + 1)}"
        if k < 0.2:
            return f"v[{r.randint(0, 3)}]"
        op = r.choice(["+", "-", "*", "/", "%", "+", "*"])
        return f"({self.ei(d + 1)} {op} {self.ei(d + 1)})"

    def eb(self, d=0) -> str:
        r = self.r
        if d > 2 or r.random() < 0.3:
            return r.choice(BOOLS + ["verdadeiro", "falso"])
        k = r.random()
        if k < 0.35:
            return f"({self.ei(d + 1)} {r.choice(['<', '<=', '>', '>=', '==', '!='])} {self.ei(d + 1)})"
        if k < 0.5:
            return f"não {self.eb(d + 1)}"
        return f"({self.eb(d + 1)} {r.choice(['e', 'ou'])} {self.eb(d + 1)})"

    def cmd(self, d=0) -> str:
        r = self.r
        k = r.random()
        if d > 2 or k < 0.35:
            return f"{r.choice(INTS)} = {self.ei()};"
        if k < 0.45:
            return f"{r.choice(BOOLS)} = {self.eb()};"
        if k < 0.55:
            return f"v[{r.randint(0, 3)}] = {self.ei()};"
        if k < 0.65:
            return f"escreva({self.ei()}, {self.eb()});"
        if k < 0.8:
            s = f"se ({self.eb()}) {self.cmd(d + 1)}"
            if r.random() < 0.5:
                s += f" senão {self.cmd(d + 1)}"
            return s
        if k < 0.9:
            # laço sempre limitado pelo contador k
            return (f"{{ var k : inteiro; k = 0; enquanto (k < {r.randint(0, 3)}"
                    f" e {self.eb()}) {{ {self.cmd(d + 1)} k = k + 1; }} }}")
        return "{ " + " ".join(self.cmd(d + 1) for _ in range(2)) + " }"

    def programa(self) -> str:
        corpo = " ".join(self.cmd() for _ in range(self.r.randint(3, 8)))
        return ("programa f; var a, b, c : inteiro; var p, q : booleano; "
                "var v : inteiro[4]; a = 1; b = 2; c = 3; p = verdadeiro; "
                f"q = falso; {corpo} escreva(a, b, c, p, q, v[0], v[1], v[2],"
                " v[3]); fim.")


def rodar(cod):
    saida = []
    try:
        MaquinaVirtual(cod, FonteEntrada(), saida.append,
                       limite_passos=100000).executar()
        return saida, None
    except ErroExecucao as e:
        return saida, e.mensagem


class TestFuzzOtimizador(unittest.TestCase):
    def test_otimizado_equivale_ao_original(self):
        rnd = random.Random(2026)
        g = Gerador(rnd)
        for i in range(1500):
            src = g.programa()
            res = compilar(src)
            self.assertTrue(res.ok, (src, [str(d) for d in
                                           res.relatorio.erros()]))
            self.assertEqual(rodar(res.tac), rodar(res.tac_otimizado),
                             f"programa #{i}:\n{src}")


if __name__ == "__main__":
    unittest.main()
