"""Construções de Luo & Li (arXiv:2612.03014) e, para comparação, de Häner et al. (2017).

Numeração das peças segue o artigo:
  escada_produto ........ Lema 8  (escadas controladas por produto, três rodadas)
  soma_segmentada ....... Lema 9  (Tabela 3 / Fig. 7)
  soma_dois_passos ...... Lema 10 (Seção 3.1: passes nos zeros e nos uns de c)
  soma_constante ........ Teorema 1 (Fig. 8: uma divisão ao meio, 1 ancila suja)
  soma_constante_haner .. Häner, Roetteler, Svore (Fig. 5, recursiva), para comparação

Cada função devolve uma lista de portas NCT e só usa os fios recebidos.
"""
from __future__ import annotations

from typing import List, Optional, Sequence

from .circuito import CCX, CX, X, Seq, X_camada, inversa, otimizar
from .primitivas import (Fator, carry, escada, escada_toffoli, escada_um_controle, fanout, mcx)


# ---------------------------------------------------------------- Lema 8

def escada_produto(dados: Sequence[int], fatores: Sequence[Sequence[Fator]],
                   reserva: Sequence[int], modo: str = 'log') -> Seq:
    """Escada direta T_v com v_j = produto de fatores[j] (Lema 8).

    Passos com d_j >= 2 fatores são expandidos numa cadeia com d_j - 1 ancilas sujas
    tiradas de `reserva`; depois vêm as três rodadas do artigo:
      1. insere a contribuição inicial eta das ancilas no extremo direito;
      2. roda a escada de um controle sobre a cadeia expandida inteira;
      3. restaura as ancilas com a inversa da escada local.
    Fatores negados viram camadas de X antes e depois (são só controles).
    """
    s = len(dados)
    assert len(fatores) == max(s - 1, 0)
    neg = sorted({w for fs in fatores for w, n in fs if n})
    cadeia: List[int] = [dados[0]] if s else []
    ctrls: List[Optional[int]] = []
    expandidos = []                       # (esquerda, ancilas, gammas, direita)
    livres = list(reserva)
    usados_ctrl = {w for fs in fatores for w, _ in fs}
    assert not usados_ctrl & set(dados)
    livres = [w for w in livres if w not in usados_ctrl and w not in dados]
    for j in range(s - 1):
        gam = [w for w, _ in fatores[j]]
        d = len(gam)
        if d == 0:
            ctrls.append(None)
            cadeia.append(dados[j + 1])
        elif d == 1:
            ctrls.append(gam[0])
            cadeia.append(dados[j + 1])
        else:
            if len(livres) < d - 1:
                raise ValueError('reserva de ancilas sujas insuficiente no Lema 8')
            hs, livres = livres[:d - 1], livres[d - 1:]
            cadeia += hs + [dados[j + 1]]
            ctrls += gam
            expandidos.append((dados[j], hs, gam, dados[j + 1]))

    r1: Seq = []
    r3: Seq = []
    for esq, hs, gam, dir_ in expandidos:
        local = escada(hs, gam[1:-1], modo)                   # h_i -> h_{i+1} com gamma_{i+1}
        r1 += local + CCX(hs[-1], gam[-1], dir_) + inversa(local)
        r3 += inversa(escada([esq] + hs, gam[:-1], modo))    # desfaz a escada local
    r2 = escada_um_controle(cadeia, ctrls, modo)
    return X_camada(neg) + r1 + r2 + r3 + X_camada(neg)


def escada_produto_inv(dados, fatores, reserva, modo='log') -> Seq:
    return inversa(escada_produto(dados, fatores, reserva, modo))


# ---------------------------------------------------------------- Lema 9

def _xor_k(alvo: int, k, emprestar: Sequence[int], modo: str = 'log') -> Seq:
    """alvo ^= k, com k = None (zero), 0/1 constante, ou lista de fatores (produto)."""
    if k is None or k == 0:
        return []
    if k == 1:
        return X(alvo)
    return mcx(k, alvo, emprestar, modo)


def soma_segmentada(A: Sequence[int], B: Sequence[int], q: Sequence[Sequence[Fator]],
                    k, reserva: Sequence[int], modo: str = 'log') -> Seq:
    """B_S += A_S (mod 2^|S|) em cada segmento S, mais carry-in k no segmento mais baixo.

    q[j] = fatores de q_j (q_j = 1 junta as posições j e j+1). A é preservado.
    Os sete passos da Tabela 3:
      1 B ^= A   2 A <- L_q A ^ k e0   3 A <- T_{qB} A   4 B ^= A
      5 A <- L_{q~B} A   6 A <- T_q (A ^ k e0)   7 B ^= A
    """
    s = len(A)
    assert len(B) == s and len(q) == max(s - 1, 0)
    camada = [p for j in range(s) for p in CX(A[j], B[j])]
    qB = [list(q[j]) + [(B[j], False)] for j in range(s - 1)]
    qnB = [list(q[j]) + [(B[j], True)] for j in range(s - 1)]
    xk = _xor_k(A[0], k, [B[0]], modo)
    seq: Seq = []
    seq += camada                                                # 1
    seq += escada_produto_inv(A, q, reserva, modo) + xk          # 2
    seq += escada_produto(A, qB, reserva, modo)                  # 3
    seq += camada                                                # 4
    seq += escada_produto_inv(A, qnB, reserva, modo)             # 5
    seq += xk + escada_produto(A, q, reserva, modo)              # 6
    seq += camada                                                # 7
    return seq


def soma_qq(A: Sequence[int], B: Sequence[int], modo: str = 'log') -> Seq:
    """B += A (mod 2^s) sem ancila: Lema 9 com um único segmento e k = 0."""
    return soma_segmentada(A, B, [[] for _ in range(len(A) - 1)], None, [], modo)


# ---------------------------------------------------------------- Lema 10

def ancilas_lema10(n: int, c: int) -> int:
    """Número de ancilas sujas que soma_dois_passos usa (max_passes s + K)."""
    m = 0
    for bit in (0, 1):
        alvos = [i for i in range(n) if (c >> i) & 1 == bit]
        if alvos:
            K = sum(alvos[j + 1] - alvos[j] - 1 for j in range(len(alvos) - 1))
            m = max(m, len(alvos) + K)
    return m


def soma_dois_passos(Xr: Sequence[int], c: int, reserva: Sequence[int],
                     modo: str = 'log') -> Seq:
    """Xr += c (mod 2^n) com até n ancilas sujas (Lema 10).

    Passo 1: posições com c_i = 0 (incrementos segmentados, circuito invertido,
             carry-in k = prod_{i<i0} (1 ^ x_i)).
    Passo 2: posições com c_i = 1 (decrementos segmentados, k = 0).
    Segmento: q_j = prod_{i no intervalo F_j} (1 ^ z_i)  (Eq. 9).
    """
    n = len(Xr)
    c %= 1 << n
    seq: Seq = []
    for bit in (0, 1):
        alvos = [i for i in range(n) if (c >> i) & 1 == bit]
        if not alvos:
            continue
        s = len(alvos)
        B = [Xr[i] for i in alvos]
        q = [[(Xr[i], True) for i in range(alvos[j] + 1, alvos[j + 1])] for j in range(s - 1)]
        K = sum(len(f) for f in q)
        if len(reserva) < s + K:
            raise ValueError(f'Lema 10 precisa de {s + K} ancilas sujas; há {len(reserva)}')
        A = list(reserva[:s])
        res_escada = list(reserva[s:s + K])
        if bit == 0:
            k = [(Xr[i], True) for i in range(alvos[0])]     # lista vazia = constante 1
            if not k:
                k = 1
        else:
            k = None
        passe = (soma_segmentada(A, B, q, k, res_escada, modo) + X_camada(A)
                 + soma_segmentada(A, B, q, None, res_escada, modo) + X_camada(A))
        seq += inversa(passe) if bit == 0 else passe
    return seq


# ---------------------------------------------------------------- incrementos

def incremento(R: Sequence[int], g: Sequence[int], modo: str = 'log') -> Seq:
    """R += 1 com |R| ancilas sujas g: R - g - ~g = R + 1 (Gidney; Häner et al. Seção 2.1)."""
    R = list(R)
    if len(R) == 1:
        return X(R[0])
    gg = list(g[:len(R)])
    assert len(gg) == len(R), 'incremento precisa de |R| ancilas sujas'
    soma = soma_qq(gg, R, modo)
    return X_camada(R) + soma + X_camada(gg) + soma + X_camada(R) + X_camada(gg)


def incremento_controlado(H: Sequence[int], f: int, livres: Sequence[int],
                          modo: str = 'log') -> Seq:
    """H += f (Lema 5), emprestando fios de `livres`.

    Se houver |H|+1 sujas: incremento do registrador (f, H) com f como bit baixo,
    seguido de X(f). Senão divide H = (H_lo, H_hi) e usa uma suja d com o mesmo
    truque da Fig. 8 para somar f * [H_lo = 11...1] em H_hi.
    """
    H = list(H)
    livres = [w for w in livres if w not in H and w != f]
    h = len(H)
    if h == 1:
        return CX(f, H[0])
    if len(livres) >= h + 1:
        return incremento([f] + H, livres, modo) + X(f)
    if not livres:
        raise ValueError('incremento controlado sem ancila suja')
    a = (h + 1) // 2
    Hlo, Hhi = H[:a], H[a:]
    d, outros = livres[0], livres[1:]
    inc_hi = incremento_controlado(Hhi, d, outros + Hlo + [f], modo)
    fan = fanout(d, Hhi, modo)
    e = mcx([(f, False)] + [(w, False) for w in Hlo], d, outros + Hhi, modo)
    passo_a = inc_hi + fan + e + inc_hi + e + fan
    passo_b = incremento_controlado(Hlo, f, livres + Hhi, modo)
    return passo_a + passo_b


def _correcao_carry(L, H, cL, f, modo) -> Seq:
    """H += [L >= 2^l - cL] com f sujo (Fig. 8 do Luo–Li = Fig. 5 do Häner).

    +1(H|f)  fanout(f->H)  CARRY(L->f)  +1(H|f)  CARRY(L->f)  fanout(f->H)
    """
    inc = incremento_controlado(H, f, L, modo)
    fan = fanout(f, H, modo)
    car = carry(L, cL, f, H, modo)
    return inc + fan + car + inc + car + fan


# ---------------------------------------------------------------- Teorema 1

def soma_constante(Xr: Sequence[int], c: int, f: int, modo: str = 'log',
                   otimizado: bool = True) -> Seq:
    """Xr += c (mod 2^n) com uma ancila suja f (Teorema 1, Fig. 8, Eq. 11).

    Uma única divisão ao meio, sem recursão:
      H += r (correção do carry, omitida se cL = 0);  L += cL (Lema 10, empresta H e f);
      H += cH (Lema 10, empresta L e f).
    """
    n = len(Xr)
    c %= 1 << n
    if n == 1:
        return X(Xr[0]) if c & 1 else []
    l = n // 2
    L, H = list(Xr[:l]), list(Xr[l:])
    cL, cH = c & ((1 << l) - 1), c >> l
    seq: Seq = []
    if cL:
        seq += _correcao_carry(L, H, cL, f, modo)
    seq += soma_dois_passos(L, cL, H + [f], modo)
    seq += soma_dois_passos(H, cH, L + [f], modo)
    return otimizar(seq) if otimizado else seq


# ---------------------------------------------------------------- Häner (comparação)

def soma_constante_haner(Xr: Sequence[int], c: int, f: int, modo: str = 'log',
                         otimizado: bool = True) -> Seq:
    """Xr += c com uma ancila suja f, pela recursão de Häner et al. (Fig. 5).

    Mesma correção do carry, mas cada metade é somada chamando o próprio
    algoritmo de novo (log2 n níveis). Parte baixa com ceil(n/2) bits.
    """
    n = len(Xr)
    c %= 1 << n
    if n == 1:
        return X(Xr[0]) if c & 1 else []
    l = (n + 1) // 2
    L, H = list(Xr[:l]), list(Xr[l:])
    cL, cH = c & ((1 << l) - 1), c >> l
    seq: Seq = []
    if cL:
        seq += _correcao_carry(L, H, cL, f, modo)
    seq += soma_constante_haner(L, cL, f, modo, False)
    seq += soma_constante_haner(H, cH, f, modo, False)
    return otimizar(seq) if otimizado else seq
