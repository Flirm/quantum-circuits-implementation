# Somador de constante de Luo & Li — implementação e verificação

Implementação do somador de constante de **J. Luo e L. Li**, *A linear-size, logarithmic-depth
quantum constant adder with one dirty ancilla*, arXiv:2612.03014v1. Para comparação, inclui
também o somador recursivo de **Häner, Roetteler e Svore** (arXiv:1611.07995, Fig. 5).

Os autores não publicaram código: o artigo não aponta para nenhum repositório. Tudo aqui
foi escrito a partir do texto e das figuras.

O circuito calcula `|x⟩|f⟩ → |x + c mod 2ⁿ⟩|f⟩`, em que `c` é uma constante clássica e `f` é
**uma ancila suja**. Ele usa só portas X, CNOT e Toffoli em n + 1 qubits.

## O que está implementado

| Peça do artigo | Função | Fidelidade |
|---|---|---|
| Eqs. 6–9, dois passes (zeros e uns de `c`) | `somadores.soma_dois_passos` | exata |
| Lema 9, Tabela 3 / Fig. 7 (soma segmentada, 7 passos) | `somadores.soma_segmentada` | exata |
| Lema 8, escada controlada por produto (expansão + 3 rodadas) | `somadores.escada_produto` | exata |
| Lema 8, 1º parágrafo (blocos + prefixos + fanout) | `primitivas.escada_um_controle` | exata |
| Teorema 1, Fig. 8 / Eq. 11 (uma divisão ao meio) | `somadores.soma_constante` | exata |
| Lema 2, fanout | `primitivas.fanout` | O(n) portas, profundidade O(log n) |
| Lema 6, escada de CNOT | `primitivas.escada_cnot` (Brent–Kung em lugar) | O(n) portas, profundidade O(log n) |
| Lema 7, escada de Toffoli (Nie et al.) | `nie.escada_nie` (modo `'nie'`); `primitivas.escada_toffoli` (modos `'log'`/`'ingenuo'`) | **exata** no modo `'nie'`: Teorema 1 de Nie et al., sem ancila, O(n) portas, profundidade O(log n). Nos outros modos, escada direta |
| Lema 3, NOT multicontrolado com 1 suja | `primitivas.mcx` (Barenco 7.2/7.3, com as quatro varreduras do V escritas como escadas de Toffoli) | **substituta** de Nie–Zi–Sun; no modo `'nie'`, mesmas cotas (O(m) portas, profundidade O(log m), 1 suja) |
| Lema 4, comparador com constante (Vandaele) | `primitivas.carry` (CARRY de Häner, Fig. 2–3, escrito como escadas de Toffoli) | **substituta**; no modo `'nie'`, mesmas cotas (m−1 sujas, como no uso da Fig. 8) |
| Lema 5, incremento controlado (Vandaele) | `somadores.incremento_controlado` (subtração dupla de Gidney + divisão em metades) | **substituta**; no modo `'nie'`, mesmas cotas |

Há três modos, passados como último argumento de cada construção:
- `'ingenuo'`: tudo sequencial;
- `'log'` (padrão): escadas de CNOT e fanout em profundidade log, escadas de Toffoli
  diretas. Profundidade total O(n), com constante pequena;
- `'nie'`: escadas de Toffoli de Nie et al. (`nie.py`) em todo lugar. É a versão com as
  cotas do artigo: O(n) portas, profundidade O(log n) e uma ancila suja.

O C^kX, o CARRY e o incremento não seguem Vandaele nem Nie–Zi–Sun. Eles foram reescritos
como escadas de Toffoli mais camadas paralelas, de modo que herdam a profundidade da
escada. Todas as peças são exatas: só tomam emprestados fios ociosos do próprio
registrador ou `f` e os devolvem intactos.

### A escada de Nie (`nie.py`)

Segue a Seção 5 de arXiv:2610.34446:
- blocos de b bits com escadas locais diretas;
- atualização dos finais de bloco por J = F_in·F_out, duas florestas com caminhos de no
  máximo h = ⌈log₂(r+2)⌉ arestas;
- cada floresta como Q₁Q₀ (Pascal ponderado, Q² = I) e cada Q por um eco de 4 adições
  com um registrador Z emprestado;
- cada adição pela Fig. 8 do artigo: estágios M e F, com teste de zero e eco num bit
  emprestado, no "espaço condicional" H_i;
- codificação dos intervalos diádicos, com delegados nos 4 últimos controles de cada bloco;
- buffers e paridades na floresta de entrada (Fig. 14) e correção dos interiores (Fig. 2).

Diferenças em relação ao texto, todas exatas:
- b é o menor valor em que o espaço cabe (b ≥ 8h − 4), em vez de b ≥ 64·log n. Com isso
  a construção vale a partir de n = 13;
- os testes de zero são compartilhados entre estágios consecutivos, porque o eco só
  exige que c_i mude por χ_i entre as duas cópias de cada estágio;
- a ordem dos estágios (M,F,M,F ou F,M,F,M) segue o estado da codificação, o que poupa
  uma aplicação de E por adição;
- as camadas de X que complementam H se cancelam na fronteira entre estágios.

`nie.LIMIAR` (padrão 13) é o tamanho a partir do qual a construção é usada.

O somador do Häner usa as mesmas primitivas. A comparação abaixo isola, portanto, a
diferença de estrutura: recursão em log₂n níveis no Häner contra uma única divisão
envolvendo o Lema 10 no Luo–Li.

## Verificação

Todo circuito NCT é uma permutação da base computacional. Basta então conferir todas as
entradas da base, incluindo todos os valores das ancilas sujas, para provar a correção em
qualquer estado. Pela linearidade, isso vale também para superposições e para ancilas
emaranhadas com o resto do sistema.

- `testes.py` (biblioteca padrão; simulação "bit-fatiada", todas as entradas de uma vez):
  - cada lema separadamente, com todas as entradas;
  - Lema 10: todo `c`, com n ≤ 8;
  - Teorema 1 e Häner: todo `c` e todo `x`, nos dois valores de `f`, com n ≤ 10.
  - Uma checagem de mutação confirma que o teste pega erros: uma porta removida, um `c`
    errado ou a ancila não restaurada fazem o teste falhar.
- `testes_nie.py` (modo `'nie'`): a escada de Nie só entra a partir de 13 bits, o que
  torna a verificação exaustiva inviável. Cada peça é simulada em centenas de entradas
  da base, escolhidas para os casos difíceis:
  - controles quase todos 1 (produtos longos não nulos), com zeros isolados;
  - ancilas sujas aleatórias;
  - `x` perto de 2ⁿ − c, para o vai-um percorrer o registrador inteiro.

  O teste cobre a escada de Nie (n até 512, também com b forçado), o C^kX, o CARRY, os
  Lemas 5, 8, 9 e 10 e o Teorema 1 com n = 28 e 48. Num teste de mutação (uma porta
  removida ao acaso), a escada com n = 130 e o somador com n = 40 falharam nos 60
  mutantes de 60.
- `qiskit_demo.py` (venv com Qiskit):
  1. `Operator(circuito)` é exatamente `U_c ⊗ I` para todo `c` com n ≤ 6;
  2. `x` em superposição uniforme emaranhado com um registrador de referência, e `f`
     emaranhado com outro qubit de referência. Em 2000 medidas no Aer, todas satisfazem
     `x = x_ref + c` e `f = f_ref`;
  3. entradas da base com n = 32 e n = 64 no Aer (`matrix_product_state`);
  4. o circuito é gravado em OpenQASM 2 em `resultados/`;
  5. não há teste de superposição no Aer MPS: ele cai com falha de segmentação (Aer 0.18.4,
     Windows) já com n = 12. Como o circuito só tem X, CNOT e Toffoli, é uma permutação
     da base: a correção nos estados da base (item 3, em que as escadas de Nie entram no
     modo `'nie'`) já implica a do operador. Em n ≤ 16 os modos `'log'` e `'nie'` dão o
     mesmo circuito, então o item 2 não exercita as escadas de Nie.

## Custo medido

Modo `'log'` (escadas de Toffoli diretas). Média sobre 5 constantes por n: 3 aleatórias, todos os bits 1 e o padrão alternado. Uma
passada final cancela pares de portas idênticas adjacentes. Dados completos em
`resultados/metricas.csv`.

| n | Luo–Li: Toffoli | total | profundidade | total/n | Häner: Toffoli | total | profundidade | Häner/Luo–Li |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 8 | 128 | 543 | 304 | 68 | 100 | 464 | 273 | 0,85 |
| 32 | 996 | 2 749 | 1 071 | 86 | 1 189 | 5 017 | 2 250 | 1,82 |
| 128 | 4 365 | 11 647 | 3 512 | 91 | 8 261 | 33 914 | 13 182 | 2,91 |
| 512 | 18 303 | 47 708 | 12 984 | 93 | 46 874 | 188 167 | 66 356 | 3,94 |
| 1024 | 36 278 | 94 879 | 25 511 | 93 | 108 527 | 434 101 | 147 805 | 4,58 |

- **Portas:** o Luo–Li fica em cerca de 92 portas por bit, ou seja, é linear. No Häner,
  total/(n log₂ n) sobe devagar, de 19 para 42. A razão entre os dois cresce com n,
  como O(log n) prevê.
- **Profundidade:** com escadas de Toffoli diretas, o Luo–Li tem profundidade ≈ 25n,
  linear. O Häner implementado aqui é a versão **serial** da Seção 2.1 do artigo: as duas
  metades compartilham `f` e rodam em sequência, e a profundidade medida cresce como
  n log n. A cota O(n) é da versão de baixa profundidade da Seção 2.3. Essa versão usa
  n/2 ancilas sujas ou, com uma só, faz **uma** rodada da Fig. 5 e depois roda `+c_L`
  emprestando `x_H` e `+c_H` emprestando `r_L`. Ou seja, a casca de uma divisão só da
  Fig. 8 do Luo–Li já está no Häner. A novidade do Luo–Li é o que vai dentro de cada
  metade: o Lema 10, com O(n) portas e profundidade O(log n), no lugar do somador
  recursivo do Häner, com O(n log n) portas.

## Custo medido no modo `'nie'`

Dados completos em `resultados/metricas_nie_escada.csv` e `metricas_nie_somador.csv`.

**Escada de Toffoli T_n sozinha** (Nie et al. contra a escada direta, de profundidade n − 1):

| n | b | r | h | portas | portas/n | profundidade | prof./log₂n | direta |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 64 | 20 | 3 | 3 | 23 953 | 374 | 7 107 | 1 184 | 63 |
| 256 | 28 | 9 | 4 | 178 965 | 699 | 18 027 | 2 253 | 255 |
| 1024 | 36 | 28 | 5 | 742 125 | 725 | 24 428 | 2 443 | 1 023 |
| 2048 | 44 | 46 | 6 | 1 524 057 | 744 | 30 820 | 2 802 | 2 047 |
| 4096 | 52 | 78 | 7 | 3 262 885 | 797 | 37 290 | 3 108 | 4 095 |
| 8192 | 60 | 136 | 8 | 6 919 683 | 845 | 43 913 | 3 378 | 8 191 |

- **Profundidade:** de 1024 a 8192, cada duplicação de n soma cerca de 6,5 mil camadas.
  É o comportamento O(log n): quando h aumenta de 1, b aumenta de 8 e as escadas locais,
  os testes de zero e a codificação ficam um pouco mais fundos. A constante é enorme.
  Extrapolando a reta, a escada de Nie só fica mais rasa que a direta por volta de
  **n ≈ 60–65 mil bits**.
- **Portas:** cerca de 700–850 por bit. A razão ainda sobe devagar porque duas parcelas
  só chegam ao teto quando r cresce: a fração de blocos com caminhada e r·h/n
  (≈ h/b, que tende a 1/8). As duas são limitadas, então o total é O(n), como no artigo.

**Somador do Teorema 1 inteiro** (mesmas constantes c nos dois modos):

| n | `'log'`: portas | profundidade | `'nie'`: portas | profundidade |
|---:|---:|---:|---:|---:|
| 16 | 1 294 | 614 | 1 294 | 614 |
| 32 | 2 780 | 1 107 | 32 224 | 21 179 |
| 64 | 5 912 | 2 035 | 227 704 | 110 533 |
| 128 | 12 452 | 3 818 | 889 872 | 299 260 |
| 256 | 24 802 | 7 135 | 2 897 830 | 589 224 |
| 512 | 50 592 | 13 924 | 7 540 582 | 938 666 |

- Em n = 16 nenhuma escada chega a 13 bits, e os dois modos coincidem.
- Nos tamanhos medidos, o modo `'nie'` ainda está longe do regime assintótico: a cada
  duplicação, mais escadas passam do limiar e b cresce. O somador encadeia cerca de 50
  escadas em série (Lemas 8–10, incremento, CARRY, C^kX). Com a profundidade da escada
  medida acima, o modo `'nie'` só ficaria mais raso que o `'log'` (≈ 25n) por volta de
  **n ≈ 10⁵ bits**. Isso é uma extrapolação: circuitos desse tamanho (bilhões de portas)
  não cabem na memória desta implementação.
- **Conclusão prática:** a construção cumpre as cotas O(n) e O(log n) do artigo, com
  uma ancila suja. Nos tamanhos medidos (n = 32 a 512), porém, a versão com escadas
  diretas é de 19 a 83 vezes mais rasa. Pela extrapolação, ela continua mais rasa em
  todos os tamanhos de criptografia (n ≤ 4096). O ganho de profundidade do Luo–Li é
  assintótico.

## Uso

Rodar a partir da raiz do repositório. Testes e métricas usam só a biblioteca
padrão (testado com Python 3.11). O `qiskit_demo.py` precisa de Qiskit e Qiskit Aer, nas versões de
`requirements.txt` desta pasta:

```powershell
python -m venv .venv
.venv/Scripts/python -m pip install -r implementations/arithmetic_operations/LuoLi/requirements.txt
```

```powershell
python -X utf8 -m implementations.arithmetic_operations.LuoLi.testes            # bateria completa (~3 min); --rapido para n <= 7
python -X utf8 -m implementations.arithmetic_operations.LuoLi.metricas --csv implementations/arithmetic_operations/LuoLi/resultados/metricas.csv
python -X utf8 -m implementations.arithmetic_operations.LuoLi.testes_nie        # modo nie, por amostragem (~5 s)
python -X utf8 -m implementations.arithmetic_operations.LuoLi.metricas_nie --csv-escada implementations/arithmetic_operations/LuoLi/resultados/metricas_nie_escada.csv --csv-somador implementations/arithmetic_operations/LuoLi/resultados/metricas_nie_somador.csv
.venv/Scripts/python -X utf8 -m implementations.arithmetic_operations.LuoLi.qiskit_demo --n 8 --c 173            # Luo–Li
.venv/Scripts/python -X utf8 -m implementations.arithmetic_operations.LuoLi.qiskit_demo --n 8 --c 173 --metodo haner
.venv/Scripts/python -X utf8 -m implementations.arithmetic_operations.LuoLi.qiskit_demo --n 32 --modo nie       # escadas de Nie
```

Para usar em outro código:

```python
from implementations.arithmetic_operations.LuoLi.somadores import soma_constante
from implementations.arithmetic_operations.LuoLi.qiskit_demo import para_qiskit
seq = soma_constante(list(range(n)), c, n)   # qubits 0..n-1 = x (LSB primeiro), n = f
seq = soma_constante(list(range(n)), c, n, 'nie')   # com as escadas de Nie
qc = para_qiskit(seq, n)                      # QuantumCircuit com registradores x e f
```

## Arquivos

- `circuito.py` — portas NCT, inversa, contagem, profundidade, simulação bit-fatiada,
  cancelamento de pares adjacentes.
- `primitivas.py` — escadas de CNOT e de Toffoli, fanout, NOT multicontrolado, CARRY.
- `nie.py` — escada de Toffoli sem ancila de Nie et al. (Teorema 1).
- `somadores.py` — Lemas 8, 9 e 10, incrementos, Teorema 1 e o somador do Häner.
- `testes.py`, `metricas.py`, `qiskit_demo.py` — verificação, custos e Qiskit.
- `testes_nie.py`, `metricas_nie.py` — o mesmo para o modo `'nie'`.
- `resultados/` — QASM gerado, `metricas.csv` e `metricas_nie_*.csv`.
- `requirements.txt` — versões de Qiskit e Qiskit Aer usadas no `qiskit_demo.py`.
- `somador_luo-li_vs_haner.pdf` — explicação dos dois somadores, medições e o que se aproveita
  na escala de RSA e ECC.
