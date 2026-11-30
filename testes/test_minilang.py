"""Suíte de testes do compilador MiniLang.

Executar a partir da raiz do repositório:
    python -m unittest discover -s testes -v
ou
    python executar_testes.py
"""

from __future__ import annotations

import glob
import os
import re
import sys
import unittest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)

from compilador import arvore as A                          # noqa: E402
from compilador.codigo import formatar                      # noqa: E402
from compilador.erros import ErroExecucao, Relatorio        # noqa: E402
from compilador.lexico import (FINAIS, Q0, TRANSICOES, CLASSES,  # noqa: E402
                               analisar as lexar)
from compilador.maquina import FonteEntrada, MaquinaVirtual  # noqa: E402
from compilador.pipeline import compilar                    # noqa: E402
from compilador.sintatico import analisar as parsear        # noqa: E402

PROGRAMAS = os.path.join(RAIZ, "testes", "programas")


def ler(caminho: str) -> str:
    with open(caminho, encoding="utf-8") as f:
        return f.read()


def tokens(fonte: str):
    rel = Relatorio()
    toks = lexar(fonte, rel)
    return [(t.tipo, t.lexema) for t in toks[:-1]], rel


def executar(fonte: str, entrada=None, otimizar=True) -> str:
    res = compilar(fonte)
    assert res.ok, [str(d) for d in res.relatorio.erros()]
    saida = []
    cod = res.tac_otimizado if otimizar else res.tac
    MaquinaVirtual(cod, FonteEntrada(entrada or []), saida.append).executar()
    return "\n".join(saida)


def programa(corpo: str, decl: str = "") -> str:
    return f"programa teste;\n{decl}\n{corpo}\nfim.\n"


# =========================================================================
# M1 - Analisador léxico
# =========================================================================
class TestLexico(unittest.TestCase):
    def test_palavras_reservadas(self):
        src = ("programa var inteiro booleano se senão enquanto escreva leia "
               "verdadeiro falso e ou não fim senao nao")
        tipos = [t for t, _ in tokens(src)[0]]
        self.assertEqual(tipos, [
            "PROGRAMA", "VAR", "INTEIRO", "BOOLEANO", "SE", "SENAO",
            "ENQUANTO", "ESCREVA", "LEIA", "VERDADEIRO", "FALSO", "E", "OU",
            "NAO", "FIM", "SENAO", "NAO"])

    def test_identificadores(self):
        toks, rel = tokens("x soma_1 seX fimDeLinha a1b2 ação")
        self.assertFalse(rel.tem_erros())
        self.assertTrue(all(t == "ID" for t, _ in toks))

    def test_operadores_e_delimitadores(self):
        toks, _ = tokens("+ - * / % == != < <= > >= = ( ) { } [ ] ; : , .")
        self.assertEqual([t for t, _ in toks], [
            "MAIS", "MENOS", "MULT", "DIV", "MOD", "IGUAL", "DIFERENTE",
            "MENOR", "MENOR_IGUAL", "MAIOR", "MAIOR_IGUAL", "ATRIB",
            "ABRE_PAR", "FECHA_PAR", "ABRE_CHAVE", "FECHA_CHAVE", "ABRE_COL",
            "FECHA_COL", "PONTO_VIRGULA", "DOIS_PONTOS", "VIRGULA", "PONTO"])

    def test_lookahead_sem_espacos(self):
        toks, _ = tokens("a<=b>=c==d!=f<g>h=k")
        self.assertEqual([t for t, _ in toks if t != "ID"], [
            "MENOR_IGUAL", "MAIOR_IGUAL", "IGUAL", "DIFERENTE", "MENOR",
            "MAIOR", "ATRIB"])

    def test_maior_prefixo_triplo(self):
        # '===' deve virar '==' seguido de '='
        toks, _ = tokens("===")
        self.assertEqual([t for t, _ in toks], ["IGUAL", "ATRIB"])

    def test_comentarios_e_espacos_descartados(self):
        toks, rel = tokens("# só comentário\n  x  # outro\n\t\t# fim")
        self.assertEqual(toks, [("ID", "x")])
        self.assertFalse(rel.tem_erros())

    def test_linha_e_coluna(self):
        rel = Relatorio()
        toks = lexar("programa p;\n  var x\t: inteiro;\n# c\n  fim.", rel)
        pos = {(t.lexema): (t.linha, t.coluna) for t in toks}
        self.assertEqual(pos["programa"], (1, 1))
        self.assertEqual(pos["var"], (2, 3))
        self.assertEqual(pos["x"], (2, 7))
        self.assertEqual(pos[":"], (2, 9))
        self.assertEqual(pos["fim"], (4, 3))

    def test_numeros(self):
        rel = Relatorio()
        toks = lexar("0 42 2147483647", rel)
        self.assertEqual([t.valor for t in toks[:-1]], [0, 42, 2147483647])
        self.assertFalse(rel.tem_erros())

    def test_erro_caractere_com_posicao(self):
        _, rel = tokens("x = 1;\n  y @ 2;")
        e = rel.erros()[0]
        self.assertEqual((e.fase, e.linha, e.coluna), ("lexico", 2, 5))

    def test_erro_exclamacao(self):
        _, rel = tokens("! x")
        self.assertIn("'!' isolado", rel.erros()[0].mensagem)

    def test_erro_numero_malformado(self):
        _, rel = tokens("x = 12abc;")
        self.assertIn("12abc", rel.erros()[0].mensagem)

    def test_continua_apos_erro(self):
        toks, rel = tokens("a $ b ? c")
        self.assertEqual(len(rel.erros()), 2)
        self.assertEqual([l for t, l in toks if t == "ID"], ["a", "b", "c"])

    def test_afd_deterministico_e_completo(self):
        # toda transição leva a um estado conhecido e só há uma por classe
        for estado, trans in TRANSICOES.items():
            for classe, destino in trans.items():
                self.assertIn(classe, CLASSES)
                self.assertIn(destino, TRANSICOES)
        # a partir de q0 toda classe (exceto fim) tem transição
        for c in CLASSES:
            self.assertIn(c, TRANSICOES[Q0], c)
        self.assertNotIn(Q0, FINAIS)


# =========================================================================
# M2 - Analisador sintático + AST
# =========================================================================
class TestSintatico(unittest.TestCase):
    def ast(self, src):
        rel = Relatorio()
        prog = parsear(lexar(src, rel), rel)
        self.assertFalse(rel.tem_erros(), [str(d) for d in rel.itens])
        return prog

    def expr(self, texto):
        prog = self.ast(programa(f"x = {texto};"))
        return prog.itens[0].expr

    def test_precedencia_mult_sobre_soma(self):
        e = self.expr("1 + 2 * 3")
        self.assertEqual(e.op, "+")
        self.assertEqual(e.dir.op, "*")

    def test_associatividade_esquerda(self):
        e = self.expr("10 - 4 - 3")       # (10 - 4) - 3
        self.assertEqual(e.op, "-")
        self.assertIsInstance(e.esq, A.BinOp)
        self.assertEqual(e.dir.valor, 3)

    def test_precedencia_logica(self):
        e = self.expr("a ou b e não c")   # a ou (b e (não c))
        self.assertEqual(e.op, "ou")
        self.assertEqual(e.dir.op, "e")
        self.assertEqual(e.dir.dir.op, "não")

    def test_relacional_abaixo_de_aritmetico(self):
        e = self.expr("a + 1 < b * 2")
        self.assertEqual(e.op, "<")

    def test_parenteses(self):
        e = self.expr("(1 + 2) * 3")
        self.assertEqual(e.op, "*")
        self.assertEqual(e.esq.op, "+")

    def test_dangling_else_associa_ao_se_mais_proximo(self):
        prog = self.ast(programa(
            "se (a) se (b) x = 1; senão x = 2;"))
        externo = prog.itens[0]
        self.assertIsNone(externo.senao)               # externo sem senão
        self.assertIsInstance(externo.entao, A.Se)
        self.assertIsNotNone(externo.entao.senao)       # interno com senão

    def test_dangling_else_com_chaves(self):
        prog = self.ast(programa(
            "se (a) { se (b) x = 1; } senão x = 2;"))
        self.assertIsNotNone(prog.itens[0].senao)

    def test_ast_navegavel(self):
        prog = self.ast(programa(
            "enquanto (i < 10) { v[i] = i * 2; i = i + 1; }"))
        laco = prog.itens[0]
        self.assertIsInstance(laco, A.Enquanto)
        atrib = laco.corpo.itens[0]
        self.assertIsInstance(atrib.alvo, A.Indexacao)
        self.assertEqual(atrib.alvo.nome, "v")
        texto = A.imprimir(prog)
        self.assertIn("Enquanto", texto)
        self.assertIn("Indexacao v[]", texto)

    def test_declaracoes(self):
        prog = self.ast("programa p; var a, b : inteiro; var v : inteiro[5]; "
                        "fim.")
        nomes = [(d.nome, d.tipo_base, d.tamanho) for d in prog.itens]
        self.assertEqual(nomes, [("a", "inteiro", None),
                                 ("b", "inteiro", None), ("v", "inteiro", 5)])

    def test_recuperacao_multiplos_erros(self):
        rel = Relatorio()
        parsear(lexar(programa("x = (1;\ny = 2 +;\nescreva(x y);\nz = 1;"),
                      rel), rel)
        self.assertEqual(len(rel.erros("sintatico")), 3)


# =========================================================================
# M3 - Analisador semântico
# =========================================================================
class TestSemantico(unittest.TestCase):
    def erros(self, src):
        return [d for d in compilar(src).relatorio.erros("semantico")]

    def test_tabela_de_simbolos(self):
        res = compilar("programa p;\nvar x : inteiro;\n{ var x : booleano; "
                       "x = verdadeiro; escreva(x); }\nx = 1; escreva(x);\nfim.")
        self.assertTrue(res.ok)
        simbolos = [(s.nome, s.tipo, s.escopo, s.nivel, s.linha)
                    for s in res.tabela.todos]
        self.assertEqual(simbolos[0], ("x", "inteiro", "global", 0, 2))
        self.assertEqual(simbolos[1][:2], ("x", "booleano"))
        self.assertEqual(simbolos[1][3], 1)
        self.assertNotEqual(res.tabela.todos[0].nome_tac,
                            res.tabela.todos[1].nome_tac)

    def test_ast_anotada_com_tipos(self):
        res = compilar(programa("b = x + 1 > 2;", "var x : inteiro; "
                                "var b : booleano;"))
        expr = res.ast.itens[2].expr
        self.assertEqual(expr.tipo, "booleano")
        self.assertEqual(expr.esq.tipo, "inteiro")

    def test_nao_declarada(self):
        e = self.erros(programa("x = 1;"))
        self.assertIn("não declarada", e[0].mensagem)

    def test_redeclaracao(self):
        e = self.erros(programa("", "var x : inteiro; var x : inteiro;"))
        self.assertIn("já declarada", e[0].mensagem)

    def test_sombreamento_permitido(self):
        self.assertEqual(self.erros(programa(
            "x = 1; { var x : booleano; x = falso; escreva(x); } escreva(x);",
            "var x : inteiro;")), [])

    def test_incompatibilidade(self):
        e = self.erros(programa("x = verdadeiro;", "var x : inteiro;"))
        self.assertIn("incompatíveis", e[0].mensagem)

    def test_condicao_nao_booleana(self):
        e = self.erros(programa("x = 1; enquanto (x) x = 0;",
                                "var x : inteiro;"))
        self.assertIn("deve ser booleano", e[0].mensagem)

    def test_operadores(self):
        e = self.erros(programa("b = b + 1; x = x e b; b = não x;",
                                "var x : inteiro; var b : booleano;"))
        self.assertEqual(len(e), 3)

    def test_leia_nao_declarada(self):
        e = self.erros(programa("leia(z);"))
        self.assertIn("leia", e[0].mensagem)

    def test_bonus_lida_antes_de_inicializar(self):
        rel = compilar(programa("escreva(x); x = 1; escreva(x);",
                                "var x : inteiro;")).relatorio
        avisos = [a for a in rel.avisos() if "inicializada" in a.mensagem]
        self.assertEqual(len(avisos), 1)
        self.assertEqual(avisos[0].linha, 3)

    def test_inicializacao_nos_dois_ramos(self):
        rel = compilar(programa("leia(c); se (c) x = 1; senão x = 2; "
                                "escreva(x);",
                                "var x : inteiro; var c : booleano;")).relatorio
        self.assertFalse([a for a in rel.avisos()
                          if "inicializada" in a.mensagem])

    def test_vetor_checagens(self):
        e = self.erros(programa("v[3] = 1; v[falso] = 1; x = v; x[0] = 1;",
                                "var v : inteiro[3]; var x : inteiro;"))
        self.assertEqual(len(e), 4)


# =========================================================================
# M4 - Back-end (TAC, otimização, execução) e extensão B
# =========================================================================
class TestBackend(unittest.TestCase):
    def test_tac_tres_enderecos(self):
        res = compilar(programa("x = 1 + 2 * y;", "var x, y : inteiro;"))
        texto = formatar(res.tac)
        self.assertIn("t1 = 2 * y", texto)
        self.assertIn("t2 = 1 + t1", texto)

    def test_dobramento_de_constantes(self):
        res = compilar(programa("x = 2 * 3 + 4; escreva(x);",
                                "var x : inteiro;"))
        texto = formatar(res.tac_otimizado)
        self.assertIn("escreva 10", texto)
        self.assertLess(len(res.tac_otimizado), len(res.tac))

    def test_codigo_morto_por_condicao_constante(self):
        res = compilar(programa("se (falso) escreva(1); escreva(2);"))
        self.assertNotIn("escreva 1", formatar(res.tac_otimizado))

    def test_divisao_por_zero_constante_preservada(self):
        res = compilar(programa("escreva(1 / 0);"))
        with self.assertRaises(ErroExecucao):
            MaquinaVirtual(res.tac_otimizado, FonteEntrada(), print).executar()

    def test_divisao_truncada(self):
        self.assertEqual(executar(programa("escreva(-7 / 2, -7 % 2, 7 / -2);")),
                         "-3 -1 -3")

    def test_curto_circuito(self):
        self.assertEqual(executar(programa(
            "x = 0; se (x != 0 e 1 / x > 0) escreva(1); senão escreva(0);",
            "var x : inteiro;")), "0")

    def test_vetor_limites_em_execucao(self):
        src = programa("leia(i); v[i] = 1;", "var v : inteiro[2]; "
                       "var i : inteiro;")
        with self.assertRaises(ErroExecucao) as ctx:
            executar(src, ["2"])
        self.assertIn("fora dos limites", str(ctx.exception))

    def test_calculo_de_endereco(self):
        res = compilar(programa("leia(i); v[i] = 5;",
                                "var v : inteiro[4]; var i : inteiro;"))
        texto = formatar(res.tac)
        self.assertIn("verifica_limite i, 4", texto)
        self.assertIn("= i * 4", texto)

    def test_escopo_em_execucao(self):
        self.assertEqual(executar(programa(
            "x = 1; { var x : inteiro; x = 2; escreva(x); } escreva(x);",
            "var x : inteiro;")), "2\n1")


# =========================================================================
# Bateria de programas (arquivos em testes/programas)
# =========================================================================
class TestProgramas(unittest.TestCase):
    def test_validos(self):
        arquivos = sorted(glob.glob(os.path.join(PROGRAMAS, "validos",
                                                 "*.mini")))
        self.assertGreater(len(arquivos), 5)
        for arq in arquivos:
            base = arq[:-5]
            with self.subTest(programa=os.path.basename(arq)):
                entrada = ler(base + ".entrada").split() \
                    if os.path.exists(base + ".entrada") else []
                esperado = ler(base + ".saida").strip()
                fonte = ler(arq)
                # otimizado e não otimizado devem produzir a MESMA saída
                self.assertEqual(executar(fonte, list(entrada)), esperado)
                self.assertEqual(executar(fonte, list(entrada), False),
                                 esperado)
                avisos = re.findall(r"# AVISO: (\w+) (\d+):(\d+)", fonte)
                obtidos = {(d.fase, str(d.linha), str(d.coluna)) for d in
                           compilar(fonte).relatorio.avisos()
                           if "inicializada" in d.mensagem}
                self.assertEqual(set(avisos), obtidos)

    def test_invalidos_compilacao(self):
        for fase in ("lexicos", "sintaticos", "semanticos"):
            arquivos = sorted(glob.glob(os.path.join(PROGRAMAS, "invalidos",
                                                     fase, "*.mini")))
            self.assertGreater(len(arquivos), 3)
            for arq in arquivos:
                with self.subTest(programa=f"{fase}/{os.path.basename(arq)}"):
                    fonte = ler(arq)
                    esperados = set(re.findall(
                        r"# ESPERADO: (\w+) (\d+):(\d+)", fonte))
                    self.assertTrue(esperados, "arquivo sem # ESPERADO")
                    res = compilar(fonte)
                    obtidos = {(d.fase, str(d.linha), str(d.coluna))
                               for d in res.relatorio.erros()}
                    self.assertFalse(res.ok)
                    self.assertEqual(obtidos, esperados)

    def test_invalidos_execucao(self):
        arquivos = sorted(glob.glob(os.path.join(PROGRAMAS, "invalidos",
                                                 "execucao", "*.mini")))
        for arq in arquivos:
            with self.subTest(programa=os.path.basename(arq)):
                fonte = ler(arq)
                entrada = re.search(r"# ENTRADA: (.*)", fonte).group(1).split()
                linha = int(re.search(r"# ESPERADO: execucao (\d+)",
                                      fonte).group(1))
                for otimizar in (True, False):
                    with self.assertRaises(ErroExecucao) as ctx:
                        executar(fonte, list(entrada), otimizar)
                    self.assertEqual(ctx.exception.linha, linha)


if __name__ == "__main__":
    unittest.main(verbosity=2)
