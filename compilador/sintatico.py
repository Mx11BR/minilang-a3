"""Analisador sintático descendente recursivo (LL(1)) com construção de AST.

Gramática (EBNF) — ver também docs/gramatica.ebnf:

    programa    = "programa" ID ";" { item } "fim" "." ;
    item        = declaracao | comando ;
    declaracao  = "var" ID { "," ID } ":" tipo ";" ;
    tipo        = ( "inteiro" | "booleano" ) [ "[" NUM "]" ] ;      (extensão B)
    comando     = atribuicao | condicional | repeticao | escrita
                | leitura | bloco ;
    bloco       = "{" { item } "}" ;
    atribuicao  = variavel "=" expressao ";" ;
    condicional = "se" "(" expressao ")" comando [ "senão" comando ] ;
    repeticao   = "enquanto" "(" expressao ")" comando ;
    escrita     = "escreva" "(" expressao { "," expressao } ")" ";" ;
    leitura     = "leia" "(" variavel ")" ";" ;
    variavel    = ID [ "[" expressao "]" ] ;
    expressao   = exp_ou ;
    exp_ou      = exp_e { "ou" exp_e } ;
    exp_e       = exp_nao { "e" exp_nao } ;
    exp_nao     = "não" exp_nao | exp_rel ;
    exp_rel     = exp_soma [ ( "==" | "!=" | "<" | "<=" | ">" | ">=" ) exp_soma ] ;
    exp_soma    = exp_mult { ( "+" | "-" ) exp_mult } ;
    exp_mult    = exp_unaria { ( "*" | "/" | "%" ) exp_unaria } ;
    exp_unaria  = "-" exp_unaria | primario ;
    primario    = NUM | "verdadeiro" | "falso" | variavel | "(" expressao ")" ;

Precedência (menor -> maior): ou < e < não < relacionais < + - < * / % < - unário.
Binários aritméticos e lógicos são associativos à esquerda (laços `{ }` que
constroem a árvore para a esquerda); relacionais são não associativos.

Dangling else: a regra `condicional` é ambígua; resolvemos associando o
`senão` ao `se` mais próximo — o parser consome o `senão` de forma gulosa.

Recuperação de erros: modo pânico. Ao encontrar um erro, ele é registrado e
os tokens são descartados até um ponto de sincronização (';', '}', 'fim' ou
início de comando), permitindo reportar vários erros numa só execução.
"""

from __future__ import annotations

from typing import List, Optional

from . import arvore as A
from .erros import Relatorio
from .lexico import Token

DESCRICAO = {
    "ID": "identificador", "NUM": "número", "EOF": "fim do arquivo",
    "PONTO_VIRGULA": "';'", "DOIS_PONTOS": "':'", "VIRGULA": "','",
    "PONTO": "'.'", "ABRE_PAR": "'('", "FECHA_PAR": "')'",
    "ABRE_CHAVE": "'{'", "FECHA_CHAVE": "'}'", "ABRE_COL": "'['",
    "FECHA_COL": "']'", "ATRIB": "'='",
}

OPS_REL = {"IGUAL": "==", "DIFERENTE": "!=", "MENOR": "<",
           "MENOR_IGUAL": "<=", "MAIOR": ">", "MAIOR_IGUAL": ">="}
OPS_SOMA = {"MAIS": "+", "MENOS": "-"}
OPS_MULT = {"MULT": "*", "DIV": "/", "MOD": "%"}

INICIO_COMANDO = {"ID", "SE", "ENQUANTO", "ESCREVA", "LEIA", "ABRE_CHAVE",
                  "VAR"}
SINCRONIZACAO = INICIO_COMANDO | {"FECHA_CHAVE", "FIM", "EOF"}


def descrever(tok: Token) -> str:
    if tok.tipo == "EOF":
        return "fim do arquivo"
    return f"'{tok.lexema}'"


class ErroSintatico(Exception):
    pass


class AnalisadorSintatico:
    def __init__(self, tokens: List[Token], relatorio: Relatorio) -> None:
        self.toks = tokens
        self.i = 0
        self.rel = relatorio

    # ----------------------------------------------------------- utilitários
    @property
    def atual(self) -> Token:
        return self.toks[self.i]

    def anterior(self) -> Token:
        return self.toks[self.i - 1] if self.i > 0 else self.toks[0]

    def ver(self, *tipos: str) -> bool:
        return self.atual.tipo in tipos

    def avancar(self) -> Token:
        t = self.atual
        if t.tipo != "EOF":
            self.i += 1
        return t

    def erro(self, msg: str, tok: Optional[Token] = None,
             linha: int = None, coluna: int = None) -> ErroSintatico:
        tok = tok or self.atual
        # Um token INVALIDO já gerou erro léxico: o erro sintático causado por
        # ele é suprimido (evita mensagem em cascata), mas a recuperação ocorre.
        if self.atual.tipo != "INVALIDO":
            self.rel.erro("sintatico", linha or tok.linha,
                          coluna or tok.coluna, msg)
        return ErroSintatico(msg)

    def esperar(self, tipo: str, contexto: str = "") -> Token:
        if self.atual.tipo == tipo:
            return self.avancar()
        esperado = DESCRICAO.get(tipo, f"'{tipo.lower()}'")
        msg = f"esperado {esperado}{contexto}, encontrado {descrever(self.atual)}"
        if tipo == "FECHA_PAR" and self.atual.tipo == "ATRIB":
            msg += " (para comparar use '==')"
        if tipo in ("PONTO_VIRGULA", "PONTO") and self.i > 0:
            # posição logo após o último token: mais útil que a do próximo
            ant = self.anterior()
            raise self.erro(msg, linha=ant.linha,
                            coluna=ant.coluna + len(ant.lexema))
        raise self.erro(msg)

    def _ponto_seguro(self) -> bool:
        t = self.atual
        if t.tipo == "ID":
            # um identificador só é início provável de comando se for o
            # primeiro token da linha (evita erros em cascata)
            return self.i == 0 or self.anterior().linha < t.linha
        return t.tipo in SINCRONIZACAO

    def sincronizar(self, inicio: int) -> None:
        """Modo pânico: descarta tokens até um ponto seguro."""
        while not self._ponto_seguro():
            if self.ver("PONTO_VIRGULA"):
                self.avancar()
                return
            self.avancar()
        if self.i == inicio and not self.ver("FECHA_CHAVE", "FIM", "EOF"):
            self.avancar()     # garante progresso

    # ------------------------------------------------------------- programa
    def programa(self) -> Optional[A.Programa]:
        nome = "?"
        ini = self.atual
        try:
            self.esperar("PROGRAMA", " no início do arquivo")
            nome = self.esperar("ID", " (nome do programa)").lexema
            self.esperar("PONTO_VIRGULA", " após o nome do programa")
        except ErroSintatico:
            while not self._ponto_seguro() and not self.ver("PONTO_VIRGULA"):
                self.avancar()
            if self.ver("PONTO_VIRGULA"):
                self.avancar()
        itens = self.itens(fim={"FIM", "EOF"})
        try:
            if self.ver("EOF"):
                ant = self.anterior()
                raise self.erro("esperado 'fim.' para encerrar o programa, "
                                "encontrado fim do arquivo", linha=ant.linha,
                                coluna=ant.coluna + len(ant.lexema))
            self.esperar("FIM")
            self.esperar("PONTO", " após 'fim'")
            if not self.ver("EOF"):
                self.erro(f"conteúdo após 'fim.': {descrever(self.atual)}")
        except ErroSintatico:
            pass
        return A.Programa(ini.linha, ini.coluna, nome, itens)

    def itens(self, fim: set) -> List[A.No]:
        lista: List[A.No] = []
        while not self.ver(*fim, "EOF"):
            if self.ver("FECHA_CHAVE"):        # '}' fora de qualquer bloco
                self.erro("'}' sem '{' correspondente")
                self.avancar()
                continue
            inicio = self.i
            try:
                if self.ver("VAR"):
                    lista.extend(self.declaracao())
                else:
                    lista.append(self.comando())
            except ErroSintatico:
                self.sincronizar(inicio)
        return lista

    # ---------------------------------------------------------- declaração
    def declaracao(self) -> List[A.DeclVar]:
        self.esperar("VAR")
        nomes = [self.esperar("ID", " na declaração")]
        while self.ver("VIRGULA"):
            self.avancar()
            nomes.append(self.esperar("ID", " após ','"))
        self.esperar("DOIS_PONTOS", " antes do tipo")
        if not self.ver("INTEIRO", "BOOLEANO"):
            raise self.erro(f"tipo esperado ('inteiro' ou 'booleano'), "
                            f"encontrado {descrever(self.atual)}")
        tipo = self.avancar().lexema
        tamanho = None
        if self.ver("ABRE_COL"):
            self.avancar()
            tok = self.esperar("NUM", " (tamanho do vetor)")
            tamanho = tok.valor
            self.esperar("FECHA_COL", " após o tamanho do vetor")
        self.esperar("PONTO_VIRGULA", " após a declaração")
        return [A.DeclVar(t.linha, t.coluna, t.lexema, tipo, tamanho)
                for t in nomes]

    # ------------------------------------------------------------- comandos
    def comando(self) -> A.No:
        t = self.atual
        if t.tipo == "ID":
            return self.atribuicao()
        if t.tipo == "SE":
            return self.condicional()
        if t.tipo == "ENQUANTO":
            return self.repeticao()
        if t.tipo == "ESCREVA":
            return self.escrita()
        if t.tipo == "LEIA":
            return self.leitura()
        if t.tipo == "ABRE_CHAVE":
            return self.bloco()
        if t.tipo == "SENAO":
            raise self.erro("'senão' sem 'se' correspondente")
        if t.tipo == "VAR":
            raise self.erro("declaração não permitida aqui")
        raise self.erro(f"comando inválido iniciado por {descrever(t)}")

    def bloco(self) -> A.Bloco:
        abre = self.esperar("ABRE_CHAVE")
        itens = self.itens(fim={"FECHA_CHAVE", "FIM"})
        if not self.ver("FECHA_CHAVE"):
            raise self.erro(f"esperado '}}' para fechar o bloco aberto na "
                            f"linha {abre.linha}, encontrado "
                            f"{descrever(self.atual)}")
        self.avancar()
        return A.Bloco(abre.linha, abre.coluna, itens)

    def atribuicao(self) -> A.Atribuicao:
        alvo = self.variavel()
        tok = self.atual
        if tok.tipo == "IGUAL":
            raise self.erro("'==' é comparação; para atribuir use '='")
        self.esperar("ATRIB", f" após '{alvo.nome}' (atribuição)")
        expr = self.expressao()
        self.esperar("PONTO_VIRGULA", " após a atribuição")
        return A.Atribuicao(tok.linha, tok.coluna, alvo, expr)

    def condicional(self) -> A.Se:
        t = self.esperar("SE")
        self.esperar("ABRE_PAR", " após 'se'")
        cond = self.expressao()
        self.esperar("FECHA_PAR", " após a condição do 'se'")
        entao = self.comando()
        senao = None
        # Dangling else: o 'senão' pertence ao 'se' mais interno ainda aberto.
        if self.ver("SENAO"):
            self.avancar()
            senao = self.comando()
        return A.Se(t.linha, t.coluna, cond, entao, senao)

    def repeticao(self) -> A.Enquanto:
        t = self.esperar("ENQUANTO")
        self.esperar("ABRE_PAR", " após 'enquanto'")
        cond = self.expressao()
        self.esperar("FECHA_PAR", " após a condição do 'enquanto'")
        corpo = self.comando()
        return A.Enquanto(t.linha, t.coluna, cond, corpo)

    def escrita(self) -> A.Escreva:
        t = self.esperar("ESCREVA")
        self.esperar("ABRE_PAR", " após 'escreva'")
        args = [self.expressao()]
        while self.ver("VIRGULA"):
            self.avancar()
            args.append(self.expressao())
        self.esperar("FECHA_PAR", " após os argumentos de 'escreva'")
        self.esperar("PONTO_VIRGULA", " após 'escreva(...)'")
        return A.Escreva(t.linha, t.coluna, args)

    def leitura(self) -> A.Leia:
        t = self.esperar("LEIA")
        self.esperar("ABRE_PAR", " após 'leia'")
        if not self.ver("ID"):
            raise self.erro(f"'leia' exige uma variável, encontrado "
                            f"{descrever(self.atual)}")
        alvo = self.variavel()
        self.esperar("FECHA_PAR", " após a variável de 'leia'")
        self.esperar("PONTO_VIRGULA", " após 'leia(...)'")
        return A.Leia(t.linha, t.coluna, alvo)

    def variavel(self):
        t = self.esperar("ID")
        if self.ver("ABRE_COL"):
            self.avancar()
            indice = self.expressao()
            self.esperar("FECHA_COL", " após o índice")
            return A.Indexacao(t.linha, t.coluna, t.lexema, indice)
        return A.Var(t.linha, t.coluna, t.lexema)

    # ----------------------------------------------------------- expressões
    def expressao(self) -> A.No:
        return self.exp_ou()

    def exp_ou(self) -> A.No:
        esq = self.exp_e()
        while self.ver("OU"):
            op = self.avancar()
            esq = A.BinOp(op.linha, op.coluna, "ou", esq, self.exp_e())
        return esq

    def exp_e(self) -> A.No:
        esq = self.exp_nao()
        while self.ver("E"):
            op = self.avancar()
            esq = A.BinOp(op.linha, op.coluna, "e", esq, self.exp_nao())
        return esq

    def exp_nao(self) -> A.No:
        if self.ver("NAO"):
            op = self.avancar()
            return A.UnOp(op.linha, op.coluna, "não", self.exp_nao())
        return self.exp_rel()

    def exp_rel(self) -> A.No:
        esq = self.exp_soma()
        if self.atual.tipo in OPS_REL:
            op = self.avancar()
            esq = A.BinOp(op.linha, op.coluna, OPS_REL[op.tipo], esq,
                          self.exp_soma())
            if self.atual.tipo in OPS_REL:
                raise self.erro("operadores relacionais não são associativos; "
                                "use 'e'/'ou' para combinar comparações")
        return esq

    def exp_soma(self) -> A.No:
        esq = self.exp_mult()
        while self.atual.tipo in OPS_SOMA:
            op = self.avancar()
            esq = A.BinOp(op.linha, op.coluna, OPS_SOMA[op.tipo], esq,
                          self.exp_mult())
        return esq

    def exp_mult(self) -> A.No:
        esq = self.exp_unaria()
        while self.atual.tipo in OPS_MULT:
            op = self.avancar()
            esq = A.BinOp(op.linha, op.coluna, OPS_MULT[op.tipo], esq,
                          self.exp_unaria())
        return esq

    def exp_unaria(self) -> A.No:
        if self.ver("MENOS"):
            op = self.avancar()
            return A.UnOp(op.linha, op.coluna, "-", self.exp_unaria())
        return self.primario()

    def primario(self) -> A.No:
        t = self.atual
        if t.tipo == "NUM":
            self.avancar()
            return A.Literal(t.linha, t.coluna, t.valor)
        if t.tipo in ("VERDADEIRO", "FALSO"):
            self.avancar()
            return A.Literal(t.linha, t.coluna, t.tipo == "VERDADEIRO")
        if t.tipo == "ID":
            return self.variavel()
        if t.tipo == "ABRE_PAR":
            self.avancar()
            e = self.expressao()
            self.esperar("FECHA_PAR", " para fechar a expressão")
            return e
        raise self.erro(f"expressão esperada, encontrado {descrever(t)}")


def analisar(tokens: List[Token], relatorio: Relatorio) -> A.Programa:
    return AnalisadorSintatico(tokens, relatorio).programa()
