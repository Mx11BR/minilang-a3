#!/usr/bin/env python3
"""MiniLang - compilador de linha de comando.

Uso:  python minilang.py ARQUIVO.mini [opções]

Exemplos:
  python minilang.py exemplos/fatorial.mini --entrada "5"
  python minilang.py exemplos/otimizacao.mini --comparar
  python minilang.py exemplos/vetor.mini --tokens --ast --simbolos --tac
  python minilang.py --afd
"""

from __future__ import annotations

import argparse
import io
import json
import sys

from compilador import __version__
from compilador.arvore import imprimir, para_dict
from compilador.codigo import formatar
from compilador.erros import ErroExecucao
from compilador.lexico import tabela_afd_texto
from compilador.maquina import FonteEntrada, MaquinaVirtual
from compilador.pipeline import compilar


def _utf8() -> None:
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except (AttributeError, io.UnsupportedOperation):
            pass


def ler_fonte(caminho: str) -> str:
    with open(caminho, "rb") as f:
        dados = f.read()
    try:
        return dados.decode("utf-8-sig")
    except UnicodeDecodeError:
        return dados.decode("latin-1")


def contar(cod) -> int:
    return sum(1 for i in cod if i.op != "rotulo")


def secao(titulo: str) -> None:
    print(f"\n===== {titulo} " + "=" * max(0, 60 - len(titulo)))


def main(argv=None) -> int:
    _utf8()
    p = argparse.ArgumentParser(
        prog="minilang",
        description="Compilador MiniLang (léxico, sintático, semântico, "
                    "TAC, otimização e execução).")
    p.add_argument("arquivo", nargs="?", help="programa fonte (.mini)")
    p.add_argument("--tokens", action="store_true", help="lista os tokens")
    p.add_argument("--ast", action="store_true",
                   help="imprime a AST anotada com tipos")
    p.add_argument("--ast-json", metavar="ARQ",
                   help="exporta a AST em JSON para ARQ")
    p.add_argument("--simbolos", action="store_true",
                   help="imprime a tabela de símbolos")
    p.add_argument("--tac", action="store_true",
                   help="imprime o código de três endereços (otimizado)")
    p.add_argument("--tac-original", action="store_true",
                   help="imprime o código de três endereços sem otimização")
    p.add_argument("--comparar", action="store_true",
                   help="mostra o TAC antes/depois da otimização")
    p.add_argument("-O0", "--sem-otimizacao", dest="sem_otimizacao",
                   action="store_true", help="executa o código não otimizado")
    p.add_argument("--nao-executar", action="store_true",
                   help="apenas compila (não executa)")
    p.add_argument("--entrada", metavar="VALORES",
                   help="valores para 'leia' separados por espaço")
    p.add_argument("--afd", action="store_true",
                   help="imprime a tabela de transição do AFD léxico")
    p.add_argument("--versao", action="version",
                   version=f"MiniLang {__version__}")
    args = p.parse_args(argv)

    if args.afd:
        print(tabela_afd_texto())
        if not args.arquivo:
            return 0
    if not args.arquivo:
        p.print_usage()
        return 3
    try:
        fonte = ler_fonte(args.arquivo)
    except OSError as e:
        print(f"erro: não foi possível ler '{args.arquivo}': {e}",
              file=sys.stderr)
        return 3

    res = compilar(fonte)

    if args.tokens:
        secao("TOKENS")
        print(f"{'linha:col':<10} {'categoria':<15} lexema")
        for t in res.tokens:
            pos = f"{t.linha}:{t.coluna}"
            print(f"{pos:<10} {t.tipo:<15} {t.lexema}")

    for d in res.relatorio.ordenados():
        print(d, file=sys.stderr)
    if not res.ok:
        n = len(res.relatorio.erros())
        print(f"\nCompilação falhou: {n} erro(s).", file=sys.stderr)
        if args.ast and res.ast is not None:
            secao("AST (parcial)")
            print(imprimir(res.ast))
        return 1

    if args.ast:
        secao("AST ANOTADA")
        print(imprimir(res.ast))
    if args.ast_json:
        with open(args.ast_json, "w", encoding="utf-8") as f:
            json.dump(para_dict(res.ast), f, ensure_ascii=False, indent=2)
    if args.simbolos:
        secao("TABELA DE SÍMBOLOS")
        print(res.tabela.formatar())
    if args.tac_original or args.comparar:
        secao(f"TAC ORIGINAL ({contar(res.tac)} instruções)")
        print(formatar(res.tac))
    if args.tac or args.comparar:
        secao(f"TAC OTIMIZADO ({contar(res.tac_otimizado)} instruções)")
        print(formatar(res.tac_otimizado))
    if args.comparar:
        secao("OTIMIZAÇÕES APLICADAS")
        for nome, qtd in sorted(res.estatisticas.items()):
            print(f"  {nome:<32} {qtd:>4}")
        n0, n1 = contar(res.tac), contar(res.tac_otimizado)
        red = 100 * (n0 - n1) / n0 if n0 else 0
        print(f"  instruções: {n0} -> {n1} ({red:.1f}% menor)")

    if args.nao_executar:
        return 0
    cod = res.tac if args.sem_otimizacao else res.tac_otimizado
    valores = args.entrada.split() if args.entrada else None
    entrada = FonteEntrada(valores, interativo=args.entrada is None)
    if any((args.tokens, args.ast, args.simbolos, args.tac, args.tac_original,
            args.comparar)):
        secao("EXECUÇÃO")
    try:
        vm = MaquinaVirtual(cod, entrada)
        passos = vm.executar()
    except ErroExecucao as e:
        print(e, file=sys.stderr)
        return 2
    if args.comparar:
        vm0 = MaquinaVirtual(res.tac, FonteEntrada(
            args.entrada.split() if args.entrada else []), lambda s: None)
        try:
            vm0.executar()
            print(f"\n(instruções executadas: sem otimização = {vm0.passos}, "
                  f"com otimização = {passos})")
        except ErroExecucao:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
