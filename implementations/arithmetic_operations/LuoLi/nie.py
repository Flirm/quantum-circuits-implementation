"""Escada de Toffoli sem ancila, O(n) portas e profundidade O(log n).

Construção linear de Nie et al. (arXiv:2610.34446), Teorema 1 / Seção 5.
É o Lema 7 citado por Luo & Li.

A escada T_n: para g = 1..n-1, em ordem, x[g] ^= p[g-1] * x[g-1].

Estrutura (Seção 3 do artigo):
  1. escadas locais em blocos de b bits (diretas, profundidade b = O(log n));
  2. atualização dos finais de bloco eta = J^{-1} zeta, com controles
     pi_i = produto dos b controles do bloco i:
       * J = F_in F_out (duas florestas de altura h = ceil(log2(r+2)));
       * cada floresta F = Q1 Q0 com Q^2 = I (Pascal ponderado por produtos);
       * cada Q = I + A aplicado por 4 adições com um registrador emprestado Z (eco);
       * cada adição soma termos Pi(j,i) * fonte_j ao longo de caminhadas curtas,
         calculados no "espaço condicional" H_i (controles do bloco complementados,
         que valem 0 exatamente quando os termos não se anulam), com teste de zero
         e eco no bit emprestado c_i (Figs. 6–8 do artigo);
       * Pi(j,i) = m(j,i) f(j,i): até 4 controles "delegados" originais vezes um bit
         codificado f, produzido pela codificação de intervalos diádicos (Fig. 12);
  3. correção dos interiores (Fig. 2): desfaz a escada interna, injeta o final
     anterior e refaz.
Só usa os 2n-1 fios da escada: todo espaço extra é emprestado (sujo) do interior
dos blocos e devolvido.

Parâmetros: o artigo pede kappa >= 64 e b >= kappa*log n. Aqui b é o menor valor
em que o espaço de fato cabe (b >= 8h - 4), o que faz a construção valer a partir
de n = 13. A profundidade é O(log n), mas com constante muito grande.
"""
from __future__ import annotations

from math import ceil
from typing import Dict, List, Optional, Sequence, Tuple

from .circuito import CCX, CX, Seq, X_camada, inversa, otimizar

Intervalo = Tuple[int, int]          # (j, i] em índices de bloco


def _lam(i: int) -> int:
    return i & -i


def _h(r: int) -> int:
    return (r + 1).bit_length()       # ceil(log2(r + 2))


def _impar(n: int, k: int) -> bool:   # binomial(n, k) mod 2 (Lucas)
    return 0 <= k <= n and (n & k) == k


def _b_minimo(r: int) -> int:
    h = _h(r)
    return max(8 * h - 4, 2 * h + 4, 12)


def parametros(n: int, b: Optional[int] = None) -> Optional[Tuple[int, int]]:
    """(b, r) para uma escada de n bits de dados, ou None se n for pequeno demais."""
    if b is not None:
        r = ceil(n / b) - 1
        if r < 1:
            return None
        if b < _b_minimo(r):
            raise ValueError(f'b = {b} pequeno demais para r = {r}')
        return b, r
    for b in range(12, n):
        r = ceil(n / b) - 1
        if r < 1:
            return None
        if b >= _b_minimo(r):
            return b, r
    return None


class _Ctx:
    """Fios e geometria de uma escada particionada em blocos."""

    def __init__(self, x: Sequence[int], p: Sequence[int], b: int, r: int):
        self.x, self.p, self.b, self.r = list(x), list(p), b, r
        n = len(x)
        self.b0 = n - r * b
        assert 1 <= self.b0 <= b
        self.h = _h(r)
        self.nH = b - 4
        # registrador emprestado Z_j (j = 0..r-1) no primeiro bit do interior do bloco j+1
        self.Z = [self.interior(j + 1)[0] for j in range(r)]
        self.zeta = [self.bloco(i)[-1] for i in range(r + 1)]
        self._pecas()

    # --- geometria
    def bloco(self, i: int) -> List[int]:
        if i == 0:
            return self.x[:self.b0]
        s = self.b0 + (i - 1) * self.b
        return self.x[s:s + self.b]

    def interior(self, i: int) -> List[int]:
        return self.bloco(i)[:-1]

    def ctl(self, i: int, t: int) -> int:          # controle p_{i,t}, t = 1..b
        g = self.b0 + (i - 1) * self.b + (t - 1)
        return self.p[g - 1]

    def ctls_bloco(self, i: int) -> List[int]:
        return [self.ctl(i, t) for t in range(1, self.b + 1)]

    def D(self, i: int, q: int) -> int:            # delegados: 4 últimos controles
        return self.ctl(i, self.b - 4 + q)

    def H(self, i: int) -> List[int]:
        return [self.ctl(i, t) for t in range(1, self.nH + 1)]

    def recursos(self, i: int) -> Tuple[int, int, List[int]]:
        """(c_i, w_i, bits livres para a e v) no interior do bloco i."""
        it = self.interior(i)
        return it[1], it[2], it[3:]

    # --- intervalos diádicos (Seção 5.3, Eqs. 33–34)
    def _pecas(self) -> None:
        self.pecas: List[Intervalo] = []
        ini = 0
        for k in reversed(range(self.r.bit_length())):
            if (self.r >> k) & 1:
                self.pecas.append((ini, ini + (1 << k)))
                ini += 1 << k
        self.fim_peca: Dict[Intervalo, int] = {}
        for j0, s in self.pecas:
            pilha = [(j0, s)]
            while pilha:
                j, i = pilha.pop()
                self.fim_peca[(j, i)] = s
                if i - j > 1:
                    mid = (j + i) // 2
                    pilha += [(j, mid), (mid, i)]

    def par(self, I: Intervalo) -> Tuple[int, int]:
        j, i = I
        s = self.fim_peca[I]
        if i - j == 1:
            return self.D(i, 3), self.D(i, 4)
        k = j + 1 + ((i - j) // 2 if i < s else 0)
        return self.D(k, 1), self.D(k, 2)

    def herdado(self, I: Intervalo) -> List[int]:
        j, i = I
        return [self.D(j + 1, 1), self.D(j + 1, 2)] if i < self.fim_peca[I] else []

    def m(self, I: Intervalo) -> List[int]:        # delegados (valores originais)
        return list(self.par(I)) + self.herdado(I)

    def f(self, I: Intervalo) -> int:              # bit codificado
        return self.par(I)[0]


# ---------------------------------------------------------------- codificação E

def _codificacao(ctx: _Ctx) -> Seq:
    """E: deixa Pi(I) = m(I) * f(I) para todo intervalo diádico I (Fig. 12)."""
    from .primitivas import mcx

    def B(I: Intervalo) -> Seq:
        j, i = I
        u, u2 = ctx.par(I)
        if i - j == 1:
            escolhidos = {ctx.D(i, 3), ctx.D(i, 4)} | set(ctx.herdado(I))
            cs = [w for w in ctx.ctls_bloco(i) if w not in escolhidos]
            return mcx([(w, False) for w in cs], u, ctx.interior(i) + [u2])
        mid = (j + i) // 2
        L, R = (j, mid), (mid, i)
        l1, l2 = ctx.par(L)
        r1, r2 = ctx.par(R)
        livres = ctx.interior(i)
        s: Seq = mcx([(w, False) for w in (l1, l2, r1, r2)], u2, livres)
        s += X_camada([l1, l2, r1, r2])
        s += B(L) + B(R)
        s += mcx([(w, False) for w in (u2, l1, r1)], u, livres)
        return s

    seq: Seq = []
    for P in ctx.pecas:
        seq += X_camada(ctx.par(P)) + B(P)
    return seq


# ---------------------------------------------------------------- caminhadas

class _Caminhada:
    def __init__(self, bloco: int, arestas: List[Intervalo],
                 paradas: List[Tuple[int, int, int]]):
        self.bloco = bloco
        self.arestas = arestas          # arestas[k] = intervalo atravessado no passo k+1
        self.paradas = paradas          # (k, fonte, destino) dos termos com coeficiente ímpar
        self.a: List[int] = []          # bits emprestados: um por parada
        self.v: List[int] = []          # buffers da floresta de entrada: um por parada


def _graus(ctx: _Ctx, floresta: str) -> Dict[int, int]:
    r, h = ctx.r, ctx.h
    if floresta == 'out':
        return {i: bin(i).count('1') for i in range(r + 1)}
    d = {}
    for j in range(1, r + 1):
        k, x = 0, j
        while x + _lam(x) <= r:
            x += _lam(x)
            k += 1
        d[j] = h - k
    return d


def _coef(fator: int, d_alvo: int, d_fonte: int) -> bool:
    if fator == 0:
        return _impar(d_alvo, d_fonte)
    return d_fonte >= 1 and _impar(d_alvo - 1, d_fonte - 1)


def _caminhadas(ctx: _Ctx, floresta: str, fator: int, tipo: str) -> List[_Caminhada]:
    """tipo 'AZ': zeta += A Z;  tipo 'DA': Z += D A zeta (linha i vai para Z_{i-1})."""
    r = ctx.r
    d = _graus(ctx, floresta)
    ws: List[_Caminhada] = []
    if floresta == 'out':
        for i in range(1, r + 1):
            arestas, paradas, x = [], [], i
            while x > 0:
                y = x - _lam(x)
                arestas.append((y, x))
                if _coef(fator, d[i], d[y]):
                    if tipo == 'AZ':
                        paradas.append((len(arestas) - 1, ctx.Z[y], ctx.zeta[i]))
                    else:
                        paradas.append((len(arestas) - 1, ctx.zeta[y], ctx.Z[i - 1]))
                x = y
            if paradas:
                ws.append(_Caminhada(i, arestas, paradas))
    else:
        for j in range(1, r + 1):
            arestas, paradas, x = [], [], j
            while x + _lam(x) <= r:
                y = x + _lam(x)
                arestas.append((x, y))
                if _coef(fator, d[y], d[j]):
                    if tipo == 'AZ':
                        paradas.append((len(arestas) - 1, ctx.Z[j], ctx.zeta[y]))
                    else:
                        paradas.append((len(arestas) - 1, ctx.zeta[j], ctx.Z[y - 1]))
                x = y
            if paradas:
                ws.append(_Caminhada(j + 1, arestas, paradas))
    for w in ws:
        _, _, livres = ctx.recursos(w.bloco)
        npar = len(w.paradas)
        assert 2 * npar <= len(livres), 'interior do bloco pequeno demais'
        w.a = livres[:npar]
        w.v = livres[npar:2 * npar]
    return ws


def _U(ctx: _Ctx, w: _Caminhada):
    """Produtos corridos M_k dos delegados originais, no espaço H (suposto zero)."""
    slots = iter(ctx.H(w.bloco))
    copias, loc, R = [], [], []
    acc = None
    for I in w.arestas:
        for dw in ctx.m(I):
            c = next(slots)
            copias.append((dw, c))
            if acc is None:
                acc = c
            else:
                t = next(slots)
                loc += CCX(acc, c, t)
                acc = t
        R.append(acc)
    return copias, loc, R


def _V(ctx: _Ctx, w: _Caminhada, destinos: List[int]):
    """Termos a_k * F_k * fonte_k no espaço H; devolve (cópias, portas, [(slot, destino)])."""
    slots = iter(ctx.H(w.bloco))
    copias, loc, F = [], [], []
    acc = None
    for I in w.arestas:
        c = next(slots)
        copias.append((ctx.f(I), c))
        if acc is None:
            acc = c
        else:
            t = next(slots)
            loc += CCX(acc, c, t)
            acc = t
        F.append(acc)
    fonte_slot: Dict[int, int] = {}
    grupos: Dict[int, List[int]] = {}
    for (k, fonte, _), a, dst in zip(w.paradas, w.a, destinos):
        if fonte not in fonte_slot:
            s = next(slots)
            copias.append((fonte, s))
            fonte_slot[fonte] = s
        t1, t2 = next(slots), next(slots)
        loc += CCX(a, F[k], t1) + CCX(t1, fonte_slot[fonte], t2)
        grupos.setdefault(dst, []).append(t2)
    saidas = []
    for dst, termos in grupos.items():
        if len(termos) == 1:
            saidas.append((termos[0], dst))
        else:
            s = next(slots)
            for t in termos:
                loc += CX(t, s)
            saidas.append((s, dst))
    return copias, loc, saidas


def _copias(copias: Dict[int, List[int]]) -> Seq:
    from .primitivas import fanout
    s: Seq = []
    for src, alvos in copias.items():
        s += fanout(src, alvos, 'log')
    return s


def _meio(ctx: _Ctx, ws: List[_Caminhada], fase: str, destinos) -> Seq:
    """Um lado do eco do estágio M (fase 'M') ou F (fase 'F'), Figs. 6–7.

    Complementa H, calcula no espaço H (U ou V), soma com controle c_i e desfaz.
    O estágio completo é meio + T + meio, onde T alterna cada c_i por chi_i.
    """
    copias: Dict[int, List[int]] = {}
    loc: Seq = []
    somas: Seq = []
    # complementa H de todos os blocos (não só dos que têm caminhada): assim as camadas
    # de X na fronteira entre estágios consecutivos se cancelam na otimização final
    Hs = [q for i in range(1, ctx.r + 1) for q in ctx.H(i)]
    for w, dsts in zip(ws, destinos):
        c, _, _ = ctx.recursos(w.bloco)
        if fase == 'M':
            cp, lc, R = _U(ctx, w)
            for (k, _, _), a in zip(w.paradas, w.a):
                somas += CCX(c, R[k], a)
        else:
            cp, lc, saidas = _V(ctx, w, dsts)
            for s, dst in saidas:
                somas += CCX(c, s, dst)
        for src, t in cp:
            copias.setdefault(src, []).append(t)
        loc += lc
    U = _copias(copias) + loc
    return X_camada(Hs) + U + somas + inversa(U) + X_camada(Hs)


def _testes_zero(ctx: _Ctx) -> Seq:
    """T: c_i ^= chi_i = prod(H_i) em todos os blocos, emprestando o próprio bloco."""
    from .primitivas import mcx
    s: Seq = []
    for i in range(1, ctx.r + 1):
        c, ww, _ = ctx.recursos(i)
        livres = [ww] + [q for q in ctx.interior(i) if q not in (c, ww)]             + [ctx.D(i, q) for q in range(1, 5)]
        s += mcx([(q, False) for q in ctx.H(i)], c, livres)
    return s


def _finais(ctx: _Ctx) -> Seq:
    """eta = J^{-1} zeta nos finais de bloco (Seções 5.1–5.3).

    J^{-1} = F_out^{-1} F_in^{-1}; F^{-1} = Q0 Q1; cada Q pelas 4 adições do eco (17).
    Cada adição é a Fig. 8: estágios M (lê delegados originais) e F (lê bits
    codificados), duas vezes cada, para cancelar o valor inicial das palavras a.
    Otimizações exatas em relação ao texto:
      * cada estágio é meio + T + meio, e o T seguinte já serve ao próximo estágio
        (o eco só exige que c_i mude por chi_i entre as duas cópias);
      * a ordem M,F,M,F ou F,M,F,M segue o estado atual da codificação, o que
        poupa uma aplicação de E por adição.
    """
    E = _codificacao(ctx)
    Ei = inversa(E)
    T = _testes_zero(ctx)
    seq: Seq = []
    st = {'cod': False, 'ntog': 0}

    def estado(cod: bool) -> None:
        nonlocal seq
        if st['cod'] != cod:
            seq += E if cod else Ei
            st['cod'] = cod

    def estagio(meio: Seq) -> None:
        nonlocal seq
        seq += meio + T + meio
        st['ntog'] += 1

    def fig8(mM: Seq, mF: Seq) -> None:
        ordem = 'FMFM' if st['cod'] else 'MFMF'
        for fs in ordem:
            estado(fs == 'F')
            estagio(mF if fs == 'F' else mM)

    from .primitivas import escada_cnot
    for floresta in ('in', 'out'):
        for fator in (1, 0):
            for tipo in ('AZ', 'DA', 'AZ', 'DA'):
                ws = _caminhadas(ctx, floresta, fator, tipo)
                if not ws:
                    continue
                if floresta == 'out':
                    dest = [[q[2] for q in w.paradas] for w in ws]
                    fig8(_meio(ctx, ws, 'M', dest), _meio(ctx, ws, 'F', dest))
                    continue
                # floresta de entrada: cada parada soma num buffer v; paridades (Fig. 14)
                dest = [list(w.v) for w in ws]
                grupos: Dict[int, List[int]] = {}
                for w in ws:
                    for (_, _, alvo), v in zip(w.paradas, w.v):
                        grupos.setdefault(alvo, []).append(v)
                par: Seq = []
                for alvo, vs in grupos.items():
                    lad = escada_cnot(vs)
                    par += lad + CX(vs[-1], alvo) + inversa(lad)
                mM, mF = _meio(ctx, ws, 'M', dest), _meio(ctx, ws, 'F', dest)
                fig8(mM, mF)
                seq += par
                fig8(mM, mF)
                seq += par
    estado(False)
    if st['ntog'] % 2:
        seq += T
    return seq


# ---------------------------------------------------------------- escada completa

def _direta(dados: Sequence[int], ctrls: Sequence[int]) -> Seq:
    g: Seq = []
    for j, v in enumerate(ctrls):
        g += CCX(dados[j], v, dados[j + 1])
    return g


LIMIAR = 13
"""Tamanho mínimo para usar a construção de Nie (abaixo dele, escada direta).

13 é o menor n em que o espaço cabe. Pelas medições (metricas_nie.py), a construção
só fica mais rasa que a escada direta (profundidade n-1) por volta de n = 65 000;
use LIMIAR = 65_000 para ter, na prática, a menor profundidade das duas.
"""


def escada_nie(dados: Sequence[int], ctrls: Sequence[int], b: Optional[int] = None) -> Seq:
    """Escada T_n sem ancila (Nie et al., Teorema 1). Cai na escada direta se n < LIMIAR."""
    n = len(dados)
    assert len(ctrls) == max(n - 1, 0)
    fios = list(dados) + list(ctrls)
    if any(c is None for c in ctrls) or len(set(fios)) != len(fios):
        raise ValueError('escada_nie exige controles em fios distintos dos dados')
    pr = parametros(n, b) if n >= LIMIAR else None
    if pr is None:
        return _direta(dados, ctrls)
    b, r = pr
    ctx = _Ctx(dados, ctrls, b, r)
    seq: Seq = []
    # 1. escadas locais (sem o controle de entrada de cada bloco)
    seq += _direta(ctx.bloco(0), [ctx.p[g - 1] for g in range(1, ctx.b0)])
    for i in range(1, r + 1):
        seq += _direta(ctx.bloco(i), [ctx.ctl(i, t) for t in range(2, b + 1)])
    # 2. finais
    seq += _finais(ctx)
    # 3. correção dos interiores (Fig. 2)
    for i in range(1, r + 1):
        dentro = ctx.interior(i)
        cs = [ctx.ctl(i, t) for t in range(2, b)]
        lad = _direta(dentro, cs)
        seq += inversa(lad) + CCX(ctx.ctl(i, 1), ctx.zeta[i - 1], dentro[0]) + lad
    return otimizar(seq)
