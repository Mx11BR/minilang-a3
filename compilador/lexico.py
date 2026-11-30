"""Analisador léxico da MiniLang dirigido por tabela (AFD).

O reconhecedor é um Autômato Finito Determinístico M = (Q, Σ, δ, q0, F):

* Σ é particionado em CLASSES de caracteres (letra, dígito, '=', '<', ...),
  o que reduz a tabela de transição sem alterar a linguagem reconhecida;
* δ é a tabela TRANSICOES[estado][classe] -> estado;
* F (estados finais) é o dicionário FINAIS[estado] -> categoria do token.

O driver aplica a regra do *maior prefixo* (maximal munch): avança no AFD
enquanto houver transição e, ao travar, devolve o último estado final visitado.
É isso que resolve o lookahead de '=' / '==', '<' / '<=', '>' / '>=' e '!='.

Alguns estados finais são "estados de erro" (ERRO_*): eles fazem parte do
próprio AFD e permitem reportar o erro com posição exata e continuar a análise
(recuperação em modo pânico de 1 caractere ou do lexema malformado).
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from typing import Dict, List, Optional

from .erros import Relatorio

INT_MAX = 2_147_483_647   # inteiros da MiniLang: 32 bits com sinal

# ---------------------------------------------------------------------------
# Palavras reservadas (identificadores que coincidem com elas viram keywords)
# As formas sem acento são aceitas como sinônimos por conveniência de teclado.
# ---------------------------------------------------------------------------
PALAVRAS_RESERVADAS = {
    "programa": "PROGRAMA", "var": "VAR", "inteiro": "INTEIRO",
    "booleano": "BOOLEANO", "se": "SE", "senão": "SENAO", "senao": "SENAO",
    "enquanto": "ENQUANTO", "escreva": "ESCREVA", "leia": "LEIA",
    "verdadeiro": "VERDADEIRO", "falso": "FALSO", "e": "E", "ou": "OU",
    "não": "NAO", "nao": "NAO", "fim": "FIM",
}


@dataclass
class Token:
    tipo: str        # categoria (ID, NUM, SE, MAIS, ...)
    lexema: str
    linha: int
    coluna: int
    valor: Optional[int] = None   # valor numérico de NUM

    def __repr__(self) -> str:
        return f"Token({self.tipo}, {self.lexema!r}, {self.linha}:{self.coluna})"


# ---------------------------------------------------------------------------
# Alfabeto particionado em classes
# ---------------------------------------------------------------------------
SIMBOLOS_SIMPLES = {
    "+": "MAIS", "-": "MENOS", "*": "MULT", "/": "DIV", "%": "MOD",
    "(": "ABRE_PAR", ")": "FECHA_PAR", "{": "ABRE_CHAVE", "}": "FECHA_CHAVE",
    "[": "ABRE_COL", "]": "FECHA_COL", ";": "PONTO_VIRGULA",
    ":": "DOIS_PONTOS", ",": "VIRGULA", ".": "PONTO",
}

CLASSES = ["letra", "digito", "_", "=", "<", ">", "!", "#", "espaco",
           "nova_linha"] + list(SIMBOLOS_SIMPLES) + ["outro"]


def classe_de(c: str) -> str:
    """Função que mapeia um caractere para sua classe do alfabeto."""
    if c in "0123456789":
        return "digito"
    if c.isalpha():                     # inclui letras acentuadas (não, senão)
        return "letra"
    if c in (" ", "\t", "\r", "\f", "\v"):
        return "espaco"
    if c == "\n":
        return "nova_linha"
    if c in "_=<>!#" or c in SIMBOLOS_SIMPLES:
        return c
    return "outro"


# ---------------------------------------------------------------------------
# Estados e tabela de transição δ
# ---------------------------------------------------------------------------
Q0 = "q0"
TRANSICOES: Dict[str, Dict[str, str]] = {
    Q0: {
        "letra": "q_id", "digito": "q_num", "espaco": "q_esp",
        "nova_linha": "q_esp", "#": "q_coment", "=": "q_atrib",
        "<": "q_menor", ">": "q_maior", "!": "q_excl", "_": "q_erro_car",
        "outro": "q_erro_car",
        **{s: "q_" + nome.lower() for s, nome in SIMBOLOS_SIMPLES.items()},
    },
    # identificadores: letra (letra | dígito | _)*
    "q_id": {"letra": "q_id", "digito": "q_id", "_": "q_id"},
    # números: dígito+ ; letra/_ logo após dígitos => número malformado
    "q_num": {"digito": "q_num", "letra": "q_num_mal", "_": "q_num_mal"},
    "q_num_mal": {"letra": "q_num_mal", "digito": "q_num_mal", "_": "q_num_mal"},
    # espaços em branco e quebras de linha (descartados)
    "q_esp": {"espaco": "q_esp", "nova_linha": "q_esp"},
    # comentário: '#' seguido de qualquer coisa até o fim da linha (descartado)
    "q_coment": {c: "q_coment" for c in CLASSES if c != "nova_linha"},
    # operadores com lookahead de 1 caractere
    "q_atrib": {"=": "q_igual"},
    "q_menor": {"=": "q_menor_igual"},
    "q_maior": {"=": "q_maior_igual"},
    "q_excl": {"=": "q_diferente"},
}
for _s, _nome in SIMBOLOS_SIMPLES.items():
    TRANSICOES["q_" + _nome.lower()] = {}
for _q in ("q_igual", "q_menor_igual", "q_maior_igual", "q_diferente",
           "q_erro_car"):
    TRANSICOES[_q] = {}

# F: estado final -> categoria. Categorias iniciadas por '_' são descartadas;
# categorias iniciadas por 'ERRO' geram diagnóstico léxico.
FINAIS: Dict[str, str] = {
    "q_id": "ID", "q_num": "NUM", "q_esp": "_ESPACO", "q_coment": "_COMENTARIO",
    "q_atrib": "ATRIB", "q_igual": "IGUAL", "q_menor": "MENOR",
    "q_menor_igual": "MENOR_IGUAL", "q_maior": "MAIOR",
    "q_maior_igual": "MAIOR_IGUAL", "q_diferente": "DIFERENTE",
    "q_excl": "ERRO_EXCL", "q_num_mal": "ERRO_NUM", "q_erro_car": "ERRO_CAR",
    **{"q_" + nome.lower(): nome for nome in SIMBOLOS_SIMPLES.values()},
}


def delta(estado: str, c: str) -> Optional[str]:
    return TRANSICOES.get(estado, {}).get(classe_de(c))


# ---------------------------------------------------------------------------
# Driver do AFD (maior prefixo + rastreamento de linha/coluna)
# ---------------------------------------------------------------------------
class AnalisadorLexico:
    def __init__(self, fonte: str, relatorio: Relatorio) -> None:
        self.fonte = fonte
        self.rel = relatorio
        self.pos = 0
        self.linha = 1
        self.coluna = 1

    def _avancar_posicao(self, texto: str) -> None:
        for c in texto:
            if c == "\n":
                self.linha += 1
                self.coluna = 1
            else:
                self.coluna += 1
        self.pos += len(texto)

    def proximo_lexema(self):
        """Executa o AFD a partir de self.pos; devolve (categoria, lexema)."""
        estado = Q0
        i = self.pos
        ultimo_final = None      # (categoria, posição final)
        while i < len(self.fonte):
            prox = delta(estado, self.fonte[i])
            if prox is None:
                break
            estado = prox
            i += 1
            if estado in FINAIS:
                ultimo_final = (FINAIS[estado], i)
        if ultimo_final is None:        # não ocorre com a tabela atual
            return "ERRO_CAR", self.fonte[self.pos]
        cat, fim = ultimo_final
        return cat, self.fonte[self.pos:fim]

    def tokens(self) -> List[Token]:
        lista: List[Token] = []
        while self.pos < len(self.fonte):
            lin, col = self.linha, self.coluna
            cat, lexema = self.proximo_lexema()
            self._avancar_posicao(lexema)
            if cat.startswith("_"):
                continue                       # espaço ou comentário
            if cat == "ERRO_CAR":
                if lexema == "_":
                    msg = "identificador não pode começar com '_'"
                else:
                    nome = unicodedata.name(lexema, "")
                    extra = (f" ({nome})" if nome and not lexema.isprintable()
                             else "")
                    msg = f"caractere inválido '{lexema}'{extra}"
                self.rel.erro("lexico", lin, col, msg)
                lista.append(Token("INVALIDO", lexema, lin, col))
                continue
            if cat == "ERRO_EXCL":
                self.rel.erro("lexico", lin, col,
                              "símbolo '!' isolado; use '!=' (diferente) ou "
                              "'não' (negação lógica)")
                lista.append(Token("INVALIDO", lexema, lin, col))
                continue
            if cat == "ERRO_NUM":
                self.rel.erro("lexico", lin, col,
                              f"número malformado '{lexema}' (identificador "
                              f"não pode começar com dígito)")
                lista.append(Token("INVALIDO", lexema, lin, col))
                continue
            tok = Token(cat, lexema, lin, col)
            if cat == "ID":
                tok.tipo = PALAVRAS_RESERVADAS.get(lexema, "ID")
            elif cat == "NUM":
                tok.valor = int(lexema)
                if tok.valor > INT_MAX:
                    self.rel.erro("lexico", lin, col,
                                  f"literal inteiro '{lexema}' excede o "
                                  f"limite de {INT_MAX}")
                    tok.valor = INT_MAX
            lista.append(tok)
        lista.append(Token("EOF", "", self.linha, self.coluna))
        return lista


def analisar(fonte: str, relatorio: Relatorio) -> List[Token]:
    return AnalisadorLexico(fonte, relatorio).tokens()


def tabela_afd_texto() -> str:
    """Gera a tabela de transição do AFD em texto (opção --afd do CLI)."""
    colunas = ["letra", "digito", "_", "=", "<", ">", "!", "#", "espaco",
               "nova_linha", "simples", "outro"]
    estados = list(TRANSICOES)
    larg = max(len(e) for e in estados) + 3
    linhas = ["Tabela de transição δ do AFD léxico ('-' = sem transição;"
              " 'simples' = + - * / % ( ) { } [ ] ; : , .)",
              ""]
    cab = "estado".ljust(larg) + "".join(c[:10].ljust(12) for c in colunas) \
        + "final?"
    linhas.append(cab)
    linhas.append("-" * len(cab))
    for e in estados:
        t = TRANSICOES[e]
        cel = []
        for c in colunas:
            if c == "simples":
                destinos = {t.get(s) for s in SIMBOLOS_SIMPLES}
                if destinos == {None}:
                    cel.append("-")
                elif len(destinos) == 1:
                    cel.append(destinos.pop())
                else:
                    cel.append("q_<símbolo>")
            else:
                cel.append(t.get(c) or "-")
        marca = ("* " if e == Q0 else "  ") + e
        final = FINAIS.get(e, "não")
        linhas.append(marca.ljust(larg) + "".join(x[:11].ljust(12) for x in cel)
                      + final)
    linhas.append("")
    linhas.append("* = estado inicial; q_<símbolo> = um estado final próprio "
                  "para cada símbolo simples (q_mais, q_abre_par, ...).")
    return "\n".join(linhas)
