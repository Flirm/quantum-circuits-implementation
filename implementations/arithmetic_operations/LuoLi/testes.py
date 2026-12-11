"""Verificação exaustiva das peças e dos somadores (simulação clássica bit-fatiada).

Como todos os circuitos são permutações da base computacional (portas NCT), checar
todas as entradas da base — inclusive todos os valores das ancilas sujas — prova a
correção também para superposições e para ancilas emaranhadas (linearidade).

Uso (a partir de codigo/):  python -X utf8 -m somador_luo_li.testes [--rapido]
"""
from __future__ import annotations

import random
import sys
import time

from .circuito import casos_todos, fios, simular_fatiado
from .primitivas import carry, escada_cnot, escada_toffoli, escada_um_controle, fanout, mcx
from .somadores import (ancilas_lema10, escada_produto, incremento, incremento_controlado,
                        soma_constante, soma_constante_haner, soma_dois_passos,
                        soma_qq, soma_segmentada)

RNG = random.Random(2612_03014)


def bit(v, i):
    return (v >> i) & 1


def verificar(seq, nq, func, nome=''):
    """Confere seq contra func(entrada:int)->saída:int em todas as 2^nq entradas."""
    usados = fios(seq)
    assert all(0 <= q < nq for q in usados), f'{nome}: fio fora do intervalo'
    estado, mascara = casos_todos(nq)
    saida = simular_fatiado(seq, estado, mascara)
    N = 1 << nq
    esperado = [0] * nq
    for k in range(N):
        y = func(k)
        for q in range(nq):
            if (y >> q) & 1:
                esperado[q] |= 1 << k
    if saida != esperado:
        for k in range(N):
            got = sum(((saida[q] >> k) & 1) << q for q in range(nq))
            if got != func(k):
                raise AssertionError(f'{nome}: entrada {k:0{nq}b} -> {got:0{nq}b}, '
                                     f'esperado {func(k):0{nq}b}')
    return True


def reg(v, ws):
    return sum(bit(v, w) << i for i, w in enumerate(ws))


def put(v, ws, x):
    for i, w in enumerate(ws):
        v = (v & ~(1 << w)) | (((x >> i) & 1) << w)
    return v


# ------------------------------------------------------------------ testes

def t_escada_cnot():
    for n in range(1, 11):
        for modo in ('ingenuo', 'log'):
            w = list(range(n))
            def f(v):
                y, acc = 0, 0
                for i in range(n):
                    acc ^= bit(v, i)
                    y |= acc << i
                return y
            verificar(escada_cnot(w, modo), n, f, f'escada_cnot n={n} {modo}')


def t_fanout():
    for m in range(1, 10):
        for modo in ('ingenuo', 'log'):
            seq = fanout(0, list(range(1, m + 1)), modo)
            verificar(seq, m + 1, lambda v: v ^ (((1 << m) - 1) << 1 if v & 1 else 0),
                      f'fanout m={m} {modo}')


def t_escada_um_controle():
    for s in range(1, 9):
        for _ in range(6):
            ctrls_pos = [RNG.random() < 0.5 for _ in range(s - 1)]
            nctrl = sum(ctrls_pos)
            dados = list(range(s))
            cw = iter(range(s, s + nctrl))
            ctrls = [next(cw) if p else None for p in ctrls_pos]
            ref = escada_toffoli(dados, ctrls)
            for modo in ('ingenuo', 'log'):
                seq = escada_um_controle(dados, ctrls, modo)
                verificar(seq, s + nctrl, lambda v: _sim_ref(ref, v),
                          f'escada_um_controle s={s} {modo}')


def _sim_ref(seq, v):
    from .circuito import simular_base
    return simular_base(seq, v)


def t_mcx():
    for m in range(0, 7):
        for nsujas in range(0, max(m - 1, 1)):
            if m >= 3 and nsujas == 0:
                continue
            ctr = list(range(m))
            neg = [RNG.random() < 0.4 for _ in range(m)]
            t = m
            sujas = list(range(m + 1, m + 1 + nsujas))
            seq = mcx(list(zip(ctr, neg)), t, sujas)
            nq = m + 1 + nsujas
            def f(v):
                p = 1
                for c, ng in zip(ctr, neg):
                    p &= bit(v, c) ^ ng
                return v ^ (p << t)
            verificar(seq, nq, f, f'mcx m={m} sujas={nsujas}')


def t_carry():
    for m in range(1, 7):
        a = list(range(m))
        t = m
        g = list(range(m + 1, 2 * m))
        for c in range(1 << m):
            seq = carry(a, c, t, g)
            verificar(seq, 2 * m, lambda v: v ^ ((reg(v, a) + c >= (1 << m)) << t),
                      f'carry m={m} c={c}')


def _escada_ref(z, v):
    """Definição (Eq. 3): y0 = z0, y_{j+1} = z_{j+1} ^ v_j y_j."""
    y = [z[0]]
    for j in range(len(z) - 1):
        y.append(z[j + 1] ^ (v[j] & y[j]))
    return y


def t_escada_produto():
    for s in range(1, 6):
        for _ in range(8):
            d = [RNG.choice([0, 0, 1, 2, 3]) for _ in range(s - 1)]
            nfat = sum(d)
            nres = sum(max(x - 1, 0) for x in d)
            dados = list(range(s))
            prox = s
            fat = []
            for dj in d:
                fs = []
                for _ in range(dj):
                    fs.append((prox, RNG.random() < 0.4))
                    prox += 1
                fat.append(fs)
            res = list(range(prox, prox + nres))
            nq = prox + nres
            if nq > 16:
                continue
            for modo in ('ingenuo', 'log'):
                seq = escada_produto(dados, fat, res, modo)
                def f(v):
                    z = [bit(v, w) for w in dados]
                    vv = []
                    for fs in fat:
                        p = 1
                        for w, ng in fs:
                            p &= bit(v, w) ^ ng
                        vv.append(p)
                    y = _escada_ref(z, vv)
                    return put(v, dados, sum(b << i for i, b in enumerate(y)))
                verificar(seq, nq, f, f'escada_produto s={s} d={d} {modo}')


def t_soma_segmentada():
    for s in range(1, 5):
        for _ in range(8):
            fj = [RNG.choice([0, 0, 1, 2]) for _ in range(s - 1)]
            A = list(range(s))
            B = list(range(s, 2 * s))
            prox = 2 * s
            q = []
            for x in fj:
                q.append([(prox + i, RNG.random() < 0.5) for i in range(x)])
                prox += x
            tipo = RNG.choice(['none', 'const1', 'fat'])
            if tipo == 'none':
                k = None
            elif tipo == 'const1':
                k = 1
            else:
                dk = RNG.choice([1, 2, 3])
                k = [(prox + i, RNG.random() < 0.5) for i in range(dk)]
                prox += dk
            K = sum(fj)
            res = list(range(prox, prox + K))
            nq = prox + K
            if nq > 16:
                continue
            seq = soma_segmentada(A, B, q, k, res)
            def f(v):
                a = [bit(v, w) for w in A]
                y = [bit(v, w) for w in B]
                qq = []
                for fs in q:
                    p = 1
                    for w, ng in fs:
                        p &= bit(v, w) ^ ng
                    qq.append(p)
                if k is None:
                    kv = 0
                elif k == 1:
                    kv = 1
                else:
                    kv = 1
                    for w, ng in k:
                        kv &= bit(v, w) ^ ng
                # segmentos e soma com carry
                out = []
                rho = kv
                for j in range(s):
                    out.append(a[j] ^ y[j] ^ rho)
                    cout = (a[j] & y[j]) | (a[j] & rho) | (y[j] & rho)
                    rho = (qq[j] & cout) if j < s - 1 else 0
                return put(v, B, sum(b << i for i, b in enumerate(out)))
            verificar(seq, nq, f, f'soma_segmentada s={s} f={fj} k={tipo}')


def t_soma_qq_incremento():
    for s in range(1, 7):
        A, B = list(range(s)), list(range(s, 2 * s))
        verificar(soma_qq(A, B), 2 * s,
                  lambda v: put(v, B, (reg(v, B) + reg(v, A)) % (1 << s)), f'soma_qq s={s}')
        R, g = list(range(s)), list(range(s, 2 * s))
        verificar(incremento(R, g), 2 * s,
                  lambda v: put(v, R, (reg(v, R) + 1) % (1 << s)), f'incremento s={s}')


def t_incremento_controlado():
    for h in range(1, 8):
        for nliv in range(1, h + 3):
            H = list(range(h))
            f = h
            liv = list(range(h + 1, h + 1 + nliv))
            nq = h + 1 + nliv
            if nq > 16:
                continue
            seq = incremento_controlado(H, f, liv)
            verificar(seq, nq, lambda v: put(v, H, (reg(v, H) + bit(v, f)) % (1 << h)),
                      f'incremento_controlado h={h} livres={nliv}')


def t_lema10(nmax):
    for n in range(1, nmax + 1):
        Xr = list(range(n))
        for c in range(1 << n):
            m = ancilas_lema10(n, c)
            assert m <= n
            res = list(range(n, n + m))
            seq = soma_dois_passos(Xr, c, res)
            verificar(seq, n + m, lambda v: put(v, Xr, (reg(v, Xr) + c) % (1 << n)),
                      f'Lema 10 n={n} c={c}')


def t_teorema1(nmax, construtor, nome):
    for n in range(1, nmax + 1):
        Xr = list(range(n))
        for c in range(1 << n):
            seq = construtor(Xr, c, n)
            verificar(seq, n + 1, lambda v: put(v, Xr, (reg(v, Xr) + c) % (1 << n)),
                      f'{nome} n={n} c={c}')


def main():
    rapido = '--rapido' in sys.argv
    nmax = 7 if rapido else 10
    testes = [
        ('escada de CNOT (Lema 6)', t_escada_cnot),
        ('fanout (Lema 2)', t_fanout),
        ('escada de um controle por blocos (Lema 8, 1º parágrafo)', t_escada_um_controle),
        ('NOT multicontrolado com sujas (Lema 3)', t_mcx),
        ('CARRY de Häner (Lema 4)', t_carry),
        ('escada controlada por produto (Lema 8)', t_escada_produto),
        ('soma segmentada (Lema 9, Tabela 3)', t_soma_segmentada),
        ('soma q-q e incremento', t_soma_qq_incremento),
        ('incremento controlado (Lema 5)', t_incremento_controlado),
        (f'Lema 10, todo c, n <= {min(nmax, 8)}', lambda: t_lema10(min(nmax, 8))),
        (f'Teorema 1 (Luo–Li), todo c e x, n <= {nmax}',
         lambda: t_teorema1(nmax, soma_constante, 'Teorema 1')),
        (f'Häner (Fig. 5), todo c e x, n <= {nmax}',
         lambda: t_teorema1(nmax, soma_constante_haner, 'Häner')),
    ]
    for nome, fn in testes:
        t0 = time.time()
        fn()
        print(f'  ok  {nome}  ({time.time() - t0:.1f} s)')
    print('Todos os testes passaram.')


if __name__ == '__main__':
    main()
