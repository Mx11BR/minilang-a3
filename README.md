# MiniLang — compilador completo

**UNIFACS 2026.2 · Teoria da Computação e Compiladores · Avaliação A3**

Compilador da linguagem imperativa **MiniLang**, escrito em Python puro (sem dependências), com:

| Fase | Implementação | Arquivo |
|---|---|---|
| Léxico | AFD dirigido por tabela, maior prefixo, linha/coluna, recuperação | `compilador/lexico.py` |
| Sintático | Descendente recursivo LL(1), AST navegável, modo pânico, dangling else | `compilador/sintatico.py`, `compilador/arvore.py` |
| Semântico | Tabela de símbolos com escopos, tipos, AST anotada, bônus de inicialização | `compilador/semantico.py` |
| Back-end | Código de três endereços (TAC) | `compilador/codigo.py` |
| Otimização | Dobramento/propagação de constantes, código morto, saltos, checagem de limites… | `compilador/otimizador.py` |
| Execução | Máquina virtual que interpreta o TAC | `compilador/maquina.py` |

**Extensão obrigatória escolhida: B — vetores unidimensionais de inteiros**
(tipo composto `inteiro[N]`, cálculo de endereço `índice × 4` e checagem de limites em compilação e em execução).

## Requisitos

Python 3.8 ou superior. Nenhuma biblioteca externa é necessária.

## Como executar

```bash
# compila e executa (a entrada de 'leia' pode vir de --entrada ou do teclado)
python minilang.py exemplos/fatorial.mini --entrada "5"

# ver cada fase do compilador
python minilang.py exemplos/vetor.mini --entrada "5 3 9 1 7" --tokens --ast --simbolos --tac

# demonstração da otimização (TAC antes/depois + estatísticas)
python minilang.py exemplos/otimizacao.mini --entrada "3" --comparar

# tabela de transição do AFD léxico
python minilang.py --afd

# programa com erros (léxico + sintático, com recuperação)
python minilang.py exemplos/erros.mini
```

Opções: `--tokens`, `--ast`, `--ast-json ARQ`, `--simbolos`, `--tac`, `--tac-original`,
`--comparar`, `-O0/--sem-otimizacao`, `--nao-executar`, `--entrada "v1 v2 ..."`, `--afd`.

Códigos de saída: `0` sucesso · `1` erro de compilação · `2` erro de execução · `3` uso incorreto.

## Testes

```bash
python executar_testes.py
# ou
python -m unittest discover -s testes -v
```

* `testes/test_minilang.py` — testes unitários de cada fase + bateria de programas;
* `testes/test_fuzz_otimizador.py` — 1500 programas aleatórios: saída otimizada = saída original;
* `testes/programas/validos/` — programas válidos com `.entrada` e `.saida` esperadas;
* `testes/programas/invalidos/{lexicos,sintaticos,semanticos,execucao}/` — cada arquivo traz
  no fim comentários `# ESPERADO: fase linha:coluna` com os erros exatos esperados.

## A linguagem

```
# comentário até o fim da linha
programa exemplo;
var n, i : inteiro;
var ok : booleano;
var v : inteiro[10];          # extensão B

leia(n);
i = 0;
enquanto (i < n e i < 10) {
    v[i] = i * i;
    i = i + 1;
}
se (n > 0) escreva(v[n - 1]); senão escreva(0);
fim.
```

* Palavras reservadas: `programa var inteiro booleano se senão enquanto escreva leia verdadeiro falso e ou não fim`
  (as formas `senao` e `nao` também são aceitas).
* Operadores: `+ - * / %`, `== != < <= > >=`, `e ou não`, atribuição `=`.
* Precedência (menor → maior): `ou` < `e` < `não` < relacionais < `+ -` < `* / %` < `-` unário.
* `/` e `%` truncam em direção a zero (como C/Java). `e`/`ou` usam curto-circuito.
* Blocos `{ ... }` abrem um novo escopo e podem declarar variáveis locais (sombreamento permitido).
* Variáveis são inicializadas com `0`/`falso`; ler antes de atribuir gera **aviso**.
* `escreva(a, b, c)` imprime os valores separados por espaço e quebra a linha.

Gramática completa: [`docs/gramatica.ebnf`](docs/gramatica.ebnf) ·
AFD: [`docs/afd.png`](docs/afd.png) e [`docs/tabela_afd.txt`](docs/tabela_afd.txt)
(gerados a partir da tabela real do léxico por `docs/gerar_afd.py`).

## Formato das mensagens de erro

```
[erro léxico] linha 7, coluna 8: caractere inválido '@'
[erro sintático] linha 8, coluna 11: esperado ')' após a condição do 'se', encontrado '{'
[erro semântico] linha 11, coluna 4: tipos incompatíveis na atribuição: 'ok' é booleano, mas a expressão é inteiro
[aviso semântico] linha 7, coluna 9: variável 'x' pode estar sendo lida antes de ser inicializada
[erro execução] linha 5: índice 7 fora dos limites do vetor 'v' [0..2]
```

## Estrutura

```
minilang.py              CLI
compilador/              fases do compilador
exemplos/                programas de demonstração
testes/                  suíte de testes
docs/                    relatório, gramática, AFD e notas de marco
```

## Entregáveis em `docs/`

| Arquivo | Conteúdo |
|---|---|
| `Relatorio_A3_MiniLang.pdf` / `.docx` | Relatório técnico (modelo UNIFACS) |
| `NOTAS_DE_MARCO.md` | Nota de uma página com o estado de cada marco (M1–M4) |
| `gramatica.ebnf` | Gramática da MiniLang em EBNF (com a resolução do dangling else) |
| `afd.png`, `tabela_afd.txt` | Diagrama e tabela de transição do AFD léxico |
| `pipeline.png` | Visão geral das fases do compilador |
| `gerar_afd.py`, `*.dot` | Geram os diagramas a partir da tabela real do léxico |

## Equipe

| Integrante | RA |
|---|---|
| Ian Davi Menezes Alves Bomfim | 12723134435 |
| Rafael Teixeira Queiroz de Carvalho | 12723129558 |
| Allan Oliveira Teran Jaime | 12723134433 |
| Leonardo Calheira Marchesini | 12723130959 |
| Emerson de Aquino Souza Amorim Santos | 12723133775 |
| Marx Lenin Muniz Vigas | 12723128113 |

## Uso de IA generativa

Declarado no relatório (seção "Ferramentas e uso de IA"): o assistente Claude (Anthropic) foi
usado como apoio na escrita de código, testes e documentação; todo o código foi revisado e
testado pela equipe, e cada integrante é responsável por explicar qualquer trecho.
