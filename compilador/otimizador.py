"""Otimizador de código de três endereços.

Passes aplicados repetidamente até não haver mais mudanças (ponto fixo):

 1. Propagação de constantes e de cópias (local a cada bloco básico);
 2. Dobramento de constantes (constant folding): `t1 = 2 * 3` -> `t1 = 6`;
 3. Simplificações algébricas: x+0, 0+x, x-0, x*1, 1*x, x/1 -> x ; x*0 -> 0;
 4. Dobramento de desvios: `se_falso verdadeiro goto L` é removido e
    `se_falso falso goto L` vira `goto L`;
 5. Eliminação de checagens de limite com índice constante válido;
 6. Eliminação de código inalcançável (após `goto`/`fim`);
 7. Simplificação de saltos (goto para o rótulo seguinte, saltos encadeados)
    e remoção de rótulos não referenciados;
 8. Eliminação de código morto: definições de temporários e variáveis cujo
    valor nunca é lido em nenhum ponto do programa;
 9. Coalescência de cópias: `t1 = a + b ; x = t1` -> `x = a + b`;
10. Eliminação local de atribuições mortas: `x = 0 ; leia x` -> `leia x`
    (valor sobrescrito no mesmo bloco básico antes de ser lido).

Divisões por zero entre constantes não são dobradas: o erro é preservado para
a execução, mantendo a semântica do programa original.
"""

from __future__ import annotations

from collections import Counter
from typing import Dict, List, Tuple

from .codigo import Const, Instr, avaliar_bin, avaliar_un

DEFINEM = {"copia", "bin", "un", "leia", "carrega"}
SALTOS = {"goto", "se_falso", "se_verdadeiro"}


def _eh_temp(nome) -> bool:
    return isinstance(nome, str) and nome.startswith("t") and nome[1:].isdigit()


def _eh_int(c) -> bool:
    return isinstance(c, Const) and isinstance(c.valor, int) \
        and not isinstance(c.valor, bool)


class Otimizador:
    def __init__(self) -> None:
        self.contagem: Counter = Counter()

    # ------------------------------------------------------------ pass 1-5
    def propagar_e_dobrar(self, cod: List[Instr]) -> List[Instr]:
        consts: Dict[str, Const] = {}
        copias: Dict[str, str] = {}
        saida: List[Instr] = []

        def subst(x):
            if isinstance(x, str):
                if x in copias:
                    x = copias[x]
                    self.contagem["propagação de cópias"] += 1
                if x in consts:
                    self.contagem["propagação de constantes"] += 1
                    return consts[x]
            return x

        for ins in cod:
            if ins.op == "rotulo":           # início de bloco básico
                consts.clear()
                copias.clear()
                saida.append(ins)
                continue
            if ins.op != "leia":
                ins.a = subst(ins.a)
                ins.b = subst(ins.b)

            # --- dobramento e simplificação ---
            if ins.op == "bin":
                self._simplificar_bin(ins)
            elif ins.op == "un" and isinstance(ins.a, Const):
                v = avaliar_un(ins.oper, ins.a.valor)
                ins.op, ins.a, ins.oper = "copia", Const(v), None
                self.contagem["dobramento de constantes"] += 1
            elif ins.op in ("se_falso", "se_verdadeiro") \
                    and isinstance(ins.a, Const):
                salta = (not ins.a.valor) if ins.op == "se_falso" \
                    else bool(ins.a.valor)
                self.contagem["dobramento de desvios"] += 1
                if not salta:
                    continue                 # desvio nunca ocorre
                ins.op, ins.a = "goto", None
            elif ins.op == "verifica_limite" and _eh_int(ins.a) \
                    and 0 <= ins.a.valor < ins.b.valor:
                self.contagem["checagem de limite eliminada"] += 1
                continue

            # --- atualização dos fatos ---
            if ins.op in DEFINEM and ins.dst is not None:
                d = ins.dst
                consts.pop(d, None)
                copias.pop(d, None)
                for k in [k for k, v in copias.items() if v == d]:
                    del copias[k]
                if ins.op == "copia":
                    if isinstance(ins.a, Const):
                        consts[d] = ins.a
                    elif ins.a != d:
                        copias[d] = ins.a
            saida.append(ins)
        return saida

    def _simplificar_bin(self, ins: Instr) -> None:
        a, b, op = ins.a, ins.b, ins.oper
        if isinstance(a, Const) and isinstance(b, Const):
            try:
                v = avaliar_bin(op, a.valor, b.valor)
            except ZeroDivisionError:
                return                       # preserva o erro de execução
            ins.op, ins.a, ins.b, ins.oper = "copia", Const(v), None, None
            self.contagem["dobramento de constantes"] += 1
            return
        res = None
        if op == "+" and _eh_int(b) and b.valor == 0:
            res = a
        elif op == "+" and _eh_int(a) and a.valor == 0:
            res = b
        elif op == "-" and _eh_int(b) and b.valor == 0:
            res = a
        elif op in ("*", "/") and _eh_int(b) and b.valor == 1:
            res = a
        elif op == "*" and _eh_int(a) and a.valor == 1:
            res = b
        elif op == "*" and ((_eh_int(a) and a.valor == 0)
                            or (_eh_int(b) and b.valor == 0)):
            res = Const(0)
        if res is not None:
            ins.op, ins.a, ins.b, ins.oper = "copia", res, None, None
            self.contagem["simplificação algébrica"] += 1

    # ---------------------------------------------------------------- pass 6
    def remover_inalcancavel(self, cod: List[Instr]) -> List[Instr]:
        saida, morto = [], False
        for ins in cod:
            if ins.op == "rotulo":
                morto = False
            if morto:
                self.contagem["código inalcançável removido"] += 1
                continue
            saida.append(ins)
            if ins.op in ("goto", "fim"):
                morto = True
        return saida

    # ---------------------------------------------------------------- pass 7
    def simplificar_saltos(self, cod: List[Instr]) -> List[Instr]:
        # saltos encadeados: goto L1 ... L1: goto L2  =>  goto L2
        destino = {}
        for i, ins in enumerate(cod):
            if ins.op == "rotulo" and i + 1 < len(cod) \
                    and cod[i + 1].op == "goto":
                destino[ins.rotulo] = cod[i + 1].rotulo
        for ins in cod:
            if ins.op in SALTOS:
                vistos = set()
                while ins.rotulo in destino and ins.rotulo not in vistos:
                    vistos.add(ins.rotulo)
                    ins.rotulo = destino[ins.rotulo]
                    self.contagem["saltos encadeados"] += 1
        # salto para o rótulo imediatamente seguinte
        saida = []
        for i, ins in enumerate(cod):
            if ins.op in SALTOS:
                j = i + 1
                proximos = set()
                while j < len(cod) and cod[j].op == "rotulo":
                    proximos.add(cod[j].rotulo)
                    j += 1
                if ins.rotulo in proximos:
                    self.contagem["salto redundante removido"] += 1
                    continue
            saida.append(ins)
        # rótulos não referenciados
        usados = {i.rotulo for i in saida if i.op in SALTOS}
        final = []
        for ins in saida:
            if ins.op == "rotulo" and ins.rotulo not in usados:
                continue
            final.append(ins)
        return final

    # ---------------------------------------------------------------- pass 8
    def eliminar_temporarios_mortos(self, cod: List[Instr]) -> List[Instr]:
        usos = Counter(u for ins in cod for u in ins.usos())
        saida = []
        for ins in cod:
            if ins.op in ("copia", "bin", "un", "carrega") \
                    and usos[ins.dst] == 0:
                pode_falhar = ins.op == "bin" and ins.oper in ("/", "%")
                if not pode_falhar:
                    chave = ("temporário morto eliminado" if _eh_temp(ins.dst)
                             else "atribuição a variável nunca lida")
                    self.contagem[chave] += 1
                    continue
            saida.append(ins)
        return saida

    # ---------------------------------------------------------------- pass 9
    def coalescer_copias(self, cod: List[Instr]) -> List[Instr]:
        usos = Counter(u for ins in cod for u in ins.usos())
        defs = Counter(ins.dst for ins in cod
                       if ins.op in DEFINEM and ins.dst is not None)
        saida: List[Instr] = []
        for ins in cod:
            ant = saida[-1] if saida else None
            if (ins.op == "copia" and _eh_temp(ins.a) and ant is not None
                    and ant.op in ("bin", "un", "carrega", "copia")
                    and ant.dst == ins.a and usos[ins.a] == 1
                    and defs[ins.a] == 1):
                ant.dst = ins.dst
                ant.linha = ins.linha
                self.contagem["coalescência de cópias"] += 1
                continue
            saida.append(ins)
        return saida

    # --------------------------------------------------------------- pass 10
    def eliminar_atribuicoes_mortas(self, cod: List[Instr]) -> List[Instr]:
        remover = set()
        pendente: Dict[str, int] = {}     # var -> índice da def ainda não lida
        for k, ins in enumerate(cod):
            if ins.op == "rotulo" or ins.op in SALTOS or ins.op == "fim":
                pendente.clear()            # fronteira de bloco básico
                continue
            for u in ins.usos():
                pendente.pop(u, None)
            if ins.op in DEFINEM and ins.dst is not None:
                ant = pendente.get(ins.dst)
                if ant is not None:
                    remover.add(ant)
                    self.contagem["atribuição morta eliminada"] += 1
                pode_falhar = (ins.op == "bin" and ins.oper in ("/", "%")) \
                    or ins.op == "leia"
                if not pode_falhar:
                    pendente[ins.dst] = k
                else:
                    pendente.pop(ins.dst, None)
        return [i for k, i in enumerate(cod) if k not in remover]

    # ---------------------------------------------------------------- driver
    def otimizar(self, cod: List[Instr]) -> List[Instr]:
        cod = [Instr(**vars(i)) for i in cod]       # não altera o original
        for _ in range(50):
            antes = [str(i) for i in cod]
            cod = self.propagar_e_dobrar(cod)
            cod = self.remover_inalcancavel(cod)
            cod = self.simplificar_saltos(cod)
            cod = self.eliminar_temporarios_mortos(cod)
            cod = self.coalescer_copias(cod)
            cod = self.eliminar_atribuicoes_mortas(cod)
            if [str(i) for i in cod] == antes:
                break
        return cod


def otimizar(cod: List[Instr]) -> Tuple[List[Instr], Counter]:
    o = Otimizador()
    return o.otimizar(cod), o.contagem
