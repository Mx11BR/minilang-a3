# Notas de marco — MiniLang (A3 · 2026.2)

**Extensão escolhida:** B — vetores unidimensionais de inteiros.
**Abordagem:** implementação manual em Python (sem geradores de analisadores).
**Execução:** `python minilang.py ARQUIVO.mini` · **Testes:** `python executar_testes.py`

## M1 — Analisador léxico (concluído)
- AFD dirigido por tabela em `compilador/lexico.py` (`TRANSICOES`, `FINAIS`), com a regra do maior prefixo.
- Lookahead `=`/`==`, `<`/`<=`, `>`/`>=` e `!=`. Comentários `#` e espaços são descartados. Linha e coluna em todo token.
- Erros léxicos com posição (caractere inválido, `!` isolado, número malformado, literal grande), com continuação da análise.
- Documentação do AFD: `docs/afd.png` (diagrama), `docs/tabela_afd.txt` e `python minilang.py --afd` (tabela de transição).
- Testes: `TestLexico` e `testes/programas/invalidos/lexicos/` (6 programas).

## M2 — Analisador sintático e AST (concluído)
- Gramática EBNF em `docs/gramatica.ebnf`. Parser descendente recursivo LL(1) em `compilador/sintatico.py`.
- AST navegável (`compilador/arvore.py`), impressa com `--ast` e exportada com `--ast-json`.
- Precedência e associatividade na própria gramática. Relacionais não associativos.
- Dangling else: o `senão` se associa ao `se` mais próximo (consumo guloso em `condicional()`), documentado na gramática e no relatório.
- Recuperação em modo pânico: vários erros por execução.
- Testes: `TestSintatico` e `testes/programas/invalidos/sintaticos/` (11 programas).

## M3 — Analisador semântico (concluído)
- Tabela de símbolos com identificador, tipo, escopo, nível e posição de declaração (`--simbolos`).
- Erros: variável não declarada, redeclaração, incompatibilidade de tipos, condição não booleana, uso incorreto de operadores, `leia` em identificador não declarado e as regras de vetor.
- AST anotada com os tipos inferidos (visível em `--ast`).
- Bônus: aviso de variável lida antes de ser inicializada (análise de atribuição definida).
- Testes: `TestSemantico` e `testes/programas/invalidos/semanticos/` (13 programas).

## M4 — Back-end, otimização e extensão (concluído)
- Código de três endereços (`compilador/codigo.py`, `--tac`) executado por uma máquina virtual (`compilador/maquina.py`).
- Otimizações (`compilador/otimizador.py`) com exemplo antes/depois: `python minilang.py exemplos/otimizacao.mini --entrada "3" --comparar` (37 → 8 instruções).
- Extensão B: cálculo de endereço (`índice × 4`) e checagem de limites em compilação e em execução (`exemplos/vetor.mini`).
- Testes: `TestBackend`, programas válidos com saída esperada, erros de execução e teste diferencial do otimizador (1.500 programas).
- Relatório técnico: `docs/Relatorio_A3_MiniLang.pdf`.

**Pendências:** nenhuma das exigidas. Fora do escopo (ver seção 5.7 do relatório): estouro aritmético de 32 bits e exibição gráfica da AST.
