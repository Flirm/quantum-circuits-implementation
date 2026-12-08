"""Primitivas citadas pelo artigo (Lemas 2–7), em versões simples e exatas.

O artigo de Luo & Li importa estas peças de outros trabalhos:
  Lema 2 (fanout), Lema 3 (NOT multicontrolado, 1 suja), Lema 4 (comparador),
  Lema 5 (incremento controlado), Lema 6 (escada de CNOT), Lema 7 (escada de Toffoli).
Aqui:
  * escada de CNOT e fanout têm versão de profundidade O(log n) (Brent–Kung em lugar,
    sem ancila) e versão ingênua;
  * escada de Toffoli: direta (profundidade O(n)) nos modos 'ingenuo' e 'log';
    no modo 'nie', a construção sem ancila de Nie et al. (nie.py), com O(n) portas
    e profundidade O(log n);
  * NOT multicontrolado (V de Barenco) e CARRY (Häner) são reescritos como
    escadas de Toffoli mais camadas paralelas, de modo que herdam a profundidade
    da escada: O(n) nos modos 'ingenuo'/'log', O(log n) no modo 'nie'.
Todas respeitam a regra das ancilas sujas: só usam fios emprestados e os devolvem intactos.

Fatores de controle: pares (fio, negado). negado=True significa controle em |0>.
"""
from __future__ import annotations

from typing import List, Optional, Sequence, Tuple

from .circuito import CCX, CX, X, Seq, X_camada, inversa

Fator = Tuple[int, bool]


# ---------------------------------------------------------------- escadas de CNOT (Lema 6)

def escada_cnot(w: Sequence[int], modo: str = 'log') -> Seq:
    """Escada de CNOT direta: w_j <- XOR_{i<=j} w_i (prefixos de XOR), sem ancila."""
    n = len(w)
    if n <= 1:
        return []
    if modo == 'ingenuo':
        return [('cx', w[j], w[j + 1]) for j in range(n - 1)]
    # Brent–Kung em lugar: subida e descida, < 2n CNOTs, profundidade <= 2 log2 n
    g: Seq = []
    d = 1
    while d < n:
        for i in range(2 * d - 1, n, 2 * d):
            g.append(('cx', w[i - d], w[i]))
        d *= 2
    d //= 2
    while d >= 1:
        for i in range(3 * d - 1, n, 2 * d):
            g.append(('cx', w[i - d], w[i]))
        d //= 2
    return g


def escada_cnot_inv(w: Sequence[int], modo: str = 'log') -> Seq:
    return inversa(escada_cnot(w, modo))


# ---------------------------------------------------------------- fanout (Lema 2)

def fanout(b: int, alvos: Sequence[int], modo: str = 'log') -> Seq:
    """alvos_i ^= b para todo i; alvos com valores arbitrários, sem ancila.

    Versão log: diferenças (escada inversa), um CNOT no primeiro alvo e prefixos.
    """
    alvos = list(alvos)
    if not alvos:
        return []
    if modo == 'ingenuo' or len(alvos) <= 2:
        return [('cx', b, t) for t in alvos]
    return escada_cnot_inv(alvos, modo) + CX(b, alvos[0]) + escada_cnot(alvos, modo)


# ---------------------------------------------------------------- escada de Toffoli (Lema 7)

def escada_toffoli(dados: Sequence[int], ctrls: Sequence[Optional[int]]) -> Seq:
    """Escada direta T_v: para j = 0..s-2, dados[j+1] ^= v_j * dados[j] (dados[j] já atualizado).

    ctrls[j] é o fio de v_j, ou None para passo incondicional (CNOT).
    Versão sequencial: O(s) portas, profundidade O(s).
    """
    assert len(ctrls) == max(len(dados) - 1, 0)
    g: Seq = []
    for j, v in enumerate(ctrls):
        if v is None:
            g += CX(dados[j], dados[j + 1])
        else:
            g += CCX(dados[j], v, dados[j + 1])
    return g


def escada(dados: Sequence[int], ctrls: Sequence[Optional[int]], modo: str = 'log') -> Seq:
    """Escada T_v: direta, ou de Nie et al. no modo 'nie' (controles em fios distintos)."""
    if modo == 'nie' and ctrls and all(c is not None for c in ctrls):
        fios = list(dados) + list(ctrls)
        if len(set(fios)) == len(fios):
            from .nie import escada_nie
            return escada_nie(dados, ctrls)
    return escada_toffoli(dados, ctrls)


def escada_um_controle(dados: Sequence[int], ctrls: Sequence[Optional[int]],
                       modo: str = 'log') -> Seq:
    """Escada com no máximo um controle por passo, pela decomposição em blocos do Lema 8.

    Blocos = trechos ligados por passos incondicionais. Prefixos de XOR dentro dos blocos
    (Lema 6, em paralelo), escada de Toffoli sobre os finais de bloco (Lema 7) e
    correção dos demais fios de cada bloco por fanout (Lema 2).
    Em modo 'ingenuo' devolve a escada sequencial.
    """
    s = len(dados)
    if modo == 'ingenuo' or s <= 2:
        return escada_toffoli(dados, ctrls)
    blocos: List[List[int]] = [[dados[0]]]
    w_entrada: List[Optional[int]] = [None]
    for j, v in enumerate(ctrls):
        if v is None:
            blocos[-1].append(dados[j + 1])
        else:
            blocos.append([dados[j + 1]])
            w_entrada.append(v)
    g: Seq = []
    for bl in blocos:                          # prefixos locais (em paralelo)
        g += escada_cnot(bl, modo)
    finais = [bl[-1] for bl in blocos]
    g += escada(finais, w_entrada[1:], modo)    # escada nos finais (Lema 7)
    for i in range(1, len(blocos)):             # correção dos fios não finais do bloco i
        bl = blocos[i]
        if len(bl) < 2:
            continue
        tmp, outros = bl[0], bl[1:-1]
        f = fanout(tmp, outros, modo)
        g += f + CCX(w_entrada[i], finais[i - 1], tmp) + f
    return g


# ---------------------------------------------------------------- NOT multicontrolado (Lema 3)

def _vchain(x: Sequence[int], gs: Sequence[int], t: int, modo: str = 'log') -> Seq:
    """Barenco et al. (1995), Lema 7.2: C^m X com m-2 ancilas sujas, 4(m-2) Toffolis.

    As quatro varreduras do V são escadas de Toffoli sobre D = (g_1..g_{m-2}, t) com
    controles x_3..x_m: inversa(T) A2 T inversa(T') A2 T', onde T' omite t e
    A2 = Toffoli(x_1, x_2 -> g_1). Com escadas de Nie, a profundidade é O(log m).
    """
    m = len(x)
    assert m >= 3 and len(gs) >= m - 2
    D = list(gs[:m - 2]) + [t]
    ctr = list(x[2:])
    A2 = CCX(x[0], x[1], D[0])
    T = escada(D, ctr, modo)
    T2 = escada(D[:-1], ctr[:-1], modo)
    return inversa(T) + A2 + T + inversa(T2) + A2 + T2


def mcx(fatores: Sequence[Fator], alvo: int, livres: Sequence[int], modo: str = 'log') -> Seq:
    """alvo ^= produto dos fatores, emprestando fios de `livres`.

    m <= 2: X, CNOT ou Toffoli. m >= 3: Barenco 7.2 se houver m-2 sujas;
    senão Barenco 7.3, que basta com uma única suja.
    """
    pos = [w for w, _ in fatores]
    assert alvo not in pos and len(set(pos)) == len(pos)
    neg = [w for w, n in fatores if n]
    livres = [w for w in livres if w not in pos and w != alvo]
    m = len(pos)
    if m == 0:
        nucleo = X(alvo)
    elif m == 1:
        nucleo = CX(pos[0], alvo)
    elif m == 2:
        nucleo = CCX(pos[0], pos[1], alvo)
    elif len(livres) >= m - 2:
        nucleo = _vchain(pos, livres, alvo, modo)
    elif livres:
        a = livres[0]
        m1 = (m + 1) // 2
        c1, c2 = pos[:m1], pos[m1:]
        p1 = mcx([(w, False) for w in c1], a, list(c2) + [alvo], modo)
        p2 = mcx([(w, False) for w in c2] + [(a, False)], alvo, list(c1), modo)
        nucleo = p1 + p2 + p1 + p2
    else:
        raise ValueError(f'C^{m}X sem nenhuma ancila suja disponível')
    return X_camada(neg) + nucleo + X_camada(neg)


# ---------------------------------------------------------------- CARRY (Lema 4 / Häner Fig. 2)

def carry(a: Sequence[int], c: int, t: int, g: Sequence[int], modo: str = 'log') -> Seq:
    """t ^= vai-um de (a + c), isto é, t ^= [a >= 2^m - c], com m-1 ancilas sujas g.

    Construção de Häner et al. (2017, Fig. 2–3): o carry r_i fica codificado como a
    alternância do fio sujo G_i. Com G_m = t:
        P(0) = [CNOT a_0 -> G_1 se c_0 = 1]
        P(i) = T_i  P(i-1)  T_i  [CNOT a_i -> G_{i+1} se c_i = 1]
    onde T_i = Toffoli(G_i, a_i ou ~a_i -> G_{i+1}), com a_i negado se c_i = 1.
    P(m-1) escreve r_m em t e alterna G_1..G_{m-1}; P(m-2) desfaz essas alternâncias.
    Desenrolado, P(i) = inversa(T) + injeções + T, com T a escada de Toffoli sobre
    G_1..G_{i+1} controlada por a_1..a_i (as injeções comutam com a escada).
    """
    m = len(a)
    if c % (1 << m) == 0:
        return []
    assert len(g) >= m - 1, (m, len(g))
    G = list(g[:m - 1]) + [t]                  # G[i-1] guarda r_i (i = 1..m)
    cb = [(c >> i) & 1 for i in range(m)]

    def inj(i: int) -> Seq:
        return CX(a[i], G[i]) if cb[i] else []

    def P(i: int) -> Seq:
        injs: Seq = []
        for k in range(i + 1):
            injs += inj(k)
        if i == 0:
            return injs
        neg = X_camada([a[k] for k in range(1, i + 1) if cb[k]])
        T = neg + escada(G[:i + 1], [a[k] for k in range(1, i + 1)], modo) + neg
        return inversa(T) + injs + T

    seq = P(m - 1)
    if m >= 2:
        seq += P(m - 2)
    return seq
