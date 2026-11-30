#!/usr/bin/env python3
"""Gera docs/afd.dot a partir da tabela de transição real do léxico
(compilador/lexico.py). Renderizar com:  dot -Tpng docs/afd.dot -o docs/afd.png
"""
import os
import sys
from collections import defaultdict

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)
from compilador.lexico import FINAIS, Q0, SIMBOLOS_SIMPLES, TRANSICOES  # noqa

ROTULO_CLASSE = {"letra": "letra", "digito": "dígito", "espaco": "espaço",
                 "nova_linha": "\\\\n", "outro": "outro"}
SIMPLES = {"q_" + n.lower() for n in SIMBOLOS_SIMPLES.values()}


def nome(estado):
    return "q_simples" if estado in SIMPLES else estado


def main():
    arestas = defaultdict(list)
    for origem, trans in TRANSICOES.items():
        if origem in SIMPLES:
            continue
        for classe, destino in trans.items():
            if destino in SIMPLES:
                arestas[(origem, "q_simples")].append(classe)
            else:
                arestas[(origem, destino)].append(ROTULO_CLASSE.get(classe,
                                                                     classe))
    linhas = ["digraph AFD {", "  rankdir=TB;", "  dpi=200;", "  nodesep=0.12;", "  ranksep=0.9;",
              '  node [fontname="Helvetica", fontsize=10, margin=0.02];',
              '  edge [fontname="Helvetica", fontsize=10];',
              '  inicio [shape=point];', f"  inicio -> {Q0};"]
    estados = {nome(e) for e in TRANSICOES}
    for e in sorted(estados):
        if e == "q_simples":
            rot = "q_simples\\n(um estado final\\npor símbolo)\\nMAIS, MENOS, ..."
            linhas.append(f'  q_simples [shape=doublecircle, label="{rot}"];')
            continue
        final = FINAIS.get(e)
        if final is None:
            linhas.append(f'  {e} [shape=circle];')
        else:
            cor = ', color="#b03030", fontcolor="#b03030"' \
                if final.startswith("ERRO") else ""
            linhas.append(f'  {e} [shape=doublecircle, label="{e}\\n{final}"{cor}];')
    for (o, d), classes in arestas.items():
        if o == "q_coment" and d == "q_coment":
            rot = "qualquer\\nexceto \\\\n"
        elif d == "q_simples":
            rot = " ".join(SIMBOLOS_SIMPLES)
        else:
            rot = ", ".join(classes)
        rot = rot.replace('"', '\\"')
        linhas.append(f'  {o} -> {d} [label="{rot}"];')
    linhas.append("}")
    with open(os.path.join(RAIZ, "docs", "afd.dot"), "w",
              encoding="utf-8") as f:
        f.write("\n".join(linhas) + "\n")
    print("docs/afd.dot gerado")


if __name__ == "__main__":
    main()
