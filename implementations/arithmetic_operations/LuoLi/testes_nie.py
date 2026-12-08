"""Testes por amostragem do modo 'nie' (escadas de Toffoli de Nie et al.).

A construção de Nie só substitui a escada direta a partir de 13 bits de dados,
o que torna a verificação exaustiva inviável. Aqui cada circuito é simulado
(bit-fatiado) em centenas de entradas da base escolhidas para exercitar os casos
difíceis: controles quase todos iguais a 1 (produtos longos não nulos), zeros
isolados em posições aleatórias, ancilas sujas aleatórias e, nos somadores,
x perto de 2^n - c (vai-um propagando por todo o registrador).

Um circuito NCT é uma permutação da base; a amostragem não é uma prova, mas
qualquer fio emprestado não restaurado ou termo errado aparece com alta
probabilidade nessas entradas.

Uso (a partir de codigo/):  python -X utf8 -m somador_luo_li.testes_nie [--rapido]
"""
from __future__ import annotations

import random
import sys
import time
from typing import Callable, List, Sequence

from .circuito import fios, simular_fatiado
from .nie import escada_nie, parametros
from .primitivas import carry, escada_toffoli, escada_um_controle, mcx
from .somadores import (ancilas_lema10, escada_produto, incremento, incremento_controlado,
                        soma_constante, soma_dois_passos, soma_qq)

RNG = random.Random(2610_34446)
MODO = 'nie'


def bit(v, i):
    return (v >> i) & 1


def reg(v, ws):
    return sum(bit(v, w) << i for i, w in enumerate(ws))


def put(v, ws, x):
    for i, w in enumerate(ws):
        v = (v & ~(1 << w)) | (((x >> i) & 1) << w)
    return v


def verificar_amostras(seq, nq: int, func: Callable[[int], int], entradas: List[int], nome=''):
    usados = fios(seq)
    assert all(0 <= q < nq for q in usados), f'{nome}: fio fora do intervalo'
    K = len(entradas)
    estado = [0] * nq
    for k, v in enumerate(entradas):
        for q in range(nq):
            if (v >> q) & 1:
                estado[q] |= 1 << k
    saida = simular_fatiado(seq, estado, (1 << K) - 1)
    for k, v in enumerate(entradas):
        got = 0
        for q in range(nq):
            if (saida[q] >> k) & 1:
                got |= 1 << q
        if got != func(v):
            raise AssertionError(f'{nome}: falhou na amostra {k}')
    return True


def quase_uns(ws: Sequence[int], v: int, taxa: float) -> int:
    """Põe 1 em cada fio de ws, exceto zeros raros com probabilidade `taxa`."""
    for w in ws:
        v = (v & ~(1 << w)) | ((0 if RNG.random() < taxa else 1) << w)
    return v


TAXAS = (0.0, 0.002, 0.01, 0.03, 0.1, 0.5)


def entradas_controles(nq: int, ctrls: Sequence[int], K: int) -> List[int]:
    out = []
    for k in range(K):
        v = RNG.getrandbits(nq)
        out.append(quase_uns(ctrls, v, TAXAS[k % len(TAXAS)]))
    return out


# ------------------------------------------------------------------ testes

def _escada_ref(dados, ctrls, v):
    for j, c in enumerate(ctrls):
        if bit(v, c) and bit(v, dados[j]):
            v ^= 1 << dados[j + 1]
    return v


def t_escada_nie(tamanhos, K):
    for n in tamanhos:
        dados = list(range(n))
        ctrls = list(range(n, 2 * n - 1))
        seq = escada_nie(dados, ctrls)
        assert parametros(n) is not None
        verificar_amostras(seq, 2 * n - 1, lambda v: _escada_ref(dados, ctrls, v),
                           entradas_controles(2 * n - 1, ctrls, K), f'escada_nie n={n}')
    for n, b in ((150, 30), (300, 44)):          # b acima do mínimo
        dados, ctrls = list(range(n)), list(range(n, 2 * n - 1))
        seq = escada_nie(dados, ctrls, b)
        verificar_amostras(seq, 2 * n - 1, lambda v: _escada_ref(dados, ctrls, v),
                           entradas_controles(2 * n - 1, ctrls, K), f'escada_nie n={n} b={b}')


def t_escada_um_controle(K):
    for s in (30, 60):
        dados = list(range(s))
        ctrls = []
        w = s
        for j in range(s - 1):
            if RNG.random() < 0.3:
                ctrls.append(None)
            else:
                ctrls.append(w)
                w += 1
        nq = w
        reais = [c for c in ctrls if c is not None]
        seq = escada_um_controle(dados, ctrls, MODO)

        def f(v):
            for j, c in enumerate(ctrls):
                if (c is None or bit(v, c)) and bit(v, dados[j]):
                    v ^= 1 << dados[j + 1]
            return v
        verificar_amostras(seq, nq, f, entradas_controles(nq, reais, K), f'um_controle s={s}')


def t_mcx(K):
    for m in (15, 24, 40):
        for nsujas in (1, m - 2):
            ctr = list(range(m))
            neg = [RNG.random() < 0.3 for _ in range(m)]
            t = m
            sujas = list(range(m + 1, m + 1 + nsujas))
            nq = m + 1 + nsujas
            seq = mcx(list(zip(ctr, neg)), t, sujas, MODO)

            def f(v):
                p = 1
                for c, ng in zip(ctr, neg):
                    p &= bit(v, c) ^ ng
                return v ^ (p << t)
            ents = []
            for v in entradas_controles(nq, ctr, K):
                for c, ng in zip(ctr, neg):      # "quase uns" no valor efetivo
                    if ng:
                        v ^= 1 << c
                ents.append(v)
            verificar_amostras(seq, nq, f, ents, f'mcx m={m} sujas={nsujas}')


def _perto(n: int, alvo: int) -> int:
    return (alvo + RNG.randint(-3, 3)) % (1 << n)


def entradas_registro(nq: int, Xr: Sequence[int], c: int, K: int) -> List[int]:
    n = len(Xr)
    out = []
    for k in range(K):
        v = RNG.getrandbits(nq)
        tipo = k % 4
        if tipo == 0:
            x = _perto(n, -c)                    # vai-um por tudo
        elif tipo == 1:
            x = _perto(n, (1 << n) - 1)
        elif tipo == 2:
            a, b = sorted(RNG.sample(range(n + 1), 2))
            x = ((1 << b) - (1 << a)) ^ RNG.getrandbits(n) & RNG.getrandbits(n) & RNG.getrandbits(n)
            x %= 1 << n
        else:
            x = RNG.getrandbits(n)
        out.append(put(v, Xr, x))
    return out


def t_carry(K):
    for m in (14, 20, 33):
        a = list(range(m))
        t = m
        g = list(range(m + 1, 2 * m))
        for _ in range(3):
            c = RNG.getrandbits(m) | 1
            seq = carry(a, c, t, g, MODO)
            verificar_amostras(seq, 2 * m, lambda v: v ^ ((reg(v, a) + c >= (1 << m)) << t),
                               entradas_registro(2 * m, a, c, K), f'carry m={m} c={c}')


def t_escada_produto(K):
    for s, dmax in ((20, 3), (40, 2)):
        dados = list(range(s))
        w = s
        fat = []
        for j in range(s - 1):
            d = RNG.randint(0, dmax)
            fat.append([(w + i, RNG.random() < 0.3) for i in range(d)])
            w += d
        nres = sum(max(len(f) - 1, 0) for f in fat)
        res = list(range(w, w + nres))
        nq = w + nres
        seq = escada_produto(dados, fat, res, MODO)

        def f(v):
            for j, fs in enumerate(fat):
                p = 1
                for q, ng in fs:
                    p &= bit(v, q) ^ ng
                if p and bit(v, dados[j]):
                    v ^= 1 << dados[j + 1]
            return v
        ents = []
        todos = [q for fs in fat for q, _ in fs]
        for v in entradas_controles(nq, todos, K):
            for fs in fat:
                for q, ng in fs:
                    if ng:
                        v ^= 1 << q
            ents.append(v)
        verificar_amostras(seq, nq, f, ents, f'escada_produto s={s}')


def t_soma_qq_incremento(K):
    for s in (16, 30):
        A, B = list(range(s)), list(range(s, 2 * s))
        seq = soma_qq(A, B, MODO)
        ents = []
        for _ in range(K):
            a = RNG.getrandbits(s)
            b = _perto(s, -a) if RNG.random() < 0.5 else RNG.getrandbits(s)
            ents.append(put(put(0, A, a), B, b))
        verificar_amostras(seq, 2 * s, lambda v: put(v, B, (reg(v, A) + reg(v, B)) % (1 << s)),
                           ents, f'soma_qq s={s}')
        R, g = list(range(s)), list(range(s, 2 * s))
        seq = incremento(R, g, MODO)
        verificar_amostras(seq, 2 * s, lambda v: put(v, R, (reg(v, R) + 1) % (1 << s)),
                           entradas_registro(2 * s, R, 1, K), f'incremento s={s}')


def t_incremento_controlado(K):
    for h, nliv in ((20, 1), (20, 25), (35, 1)):
        H = list(range(h))
        f = h
        livres = list(range(h + 1, h + 1 + nliv))
        nq = h + 1 + nliv
        seq = incremento_controlado(H, f, livres, MODO)
        ents = [v | (1 << f) if k % 3 else v for k, v in
                enumerate(entradas_registro(nq, H, 1, K))]
        verificar_amostras(seq, nq, lambda v: put(v, H, (reg(v, H) + bit(v, f)) % (1 << h)),
                           ents, f'incremento_controlado h={h} livres={nliv}')


def t_lema10(K, tamanhos):
    for n in tamanhos:
        Xr = list(range(n))
        for _ in range(3):
            c = RNG.getrandbits(n)
            m = ancilas_lema10(n, c)
            res = list(range(n, n + m))
            seq = soma_dois_passos(Xr, c, res, MODO)
            verificar_amostras(seq, n + m, lambda v: put(v, Xr, (reg(v, Xr) + c) % (1 << n)),
                               entradas_registro(n + m, Xr, c, K), f'Lema 10 n={n} c={c}')


def t_teorema1(K, tamanhos):
    for n in tamanhos:
        Xr = list(range(n))
        cs = [RNG.getrandbits(n) | 1, (1 << n) - 1, 1 << (n // 2), RNG.getrandbits(n)]
        for c in cs:
            seq = soma_constante(Xr, c, n, MODO)
            verificar_amostras(seq, n + 1, lambda v: put(v, Xr, (reg(v, Xr) + c) % (1 << n)),
                               entradas_registro(n + 1, Xr, c, K), f'Teorema 1 n={n} c={c}')


def main():
    rapido = '--rapido' in sys.argv
    K = 128 if rapido else 384
    testes = [
        ('escada de Toffoli de Nie (Lema 7)',
         lambda: t_escada_nie((13, 25, 64, 130) if rapido else (13, 25, 64, 130, 263, 512), K)),
        ('escada de um controle por blocos', lambda: t_escada_um_controle(K)),
        ('NOT multicontrolado (V em escadas)', lambda: t_mcx(K)),
        ('CARRY de Häner (em escadas)', lambda: t_carry(K)),
        ('escada controlada por produto (Lema 8)', lambda: t_escada_produto(K)),
        ('soma q-q e incremento', lambda: t_soma_qq_incremento(K)),
        ('incremento controlado (Lema 5)', lambda: t_incremento_controlado(K)),
        ('Lema 10', lambda: t_lema10(K, (24,) if rapido else (24, 40))),
        ('Teorema 1 (Luo–Li)', lambda: t_teorema1(K, (28,) if rapido else (28, 48))),
    ]
    for nome, fn in testes:
        t0 = time.time()
        fn()
        print(f'  ok  {nome}  ({time.time() - t0:.1f} s)', flush=True)
    print('Todos os testes do modo nie passaram.')


if __name__ == '__main__':
    main()
