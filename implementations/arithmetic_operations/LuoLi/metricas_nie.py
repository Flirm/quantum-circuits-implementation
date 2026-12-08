"""Custos do modo 'nie': escada de Toffoli de Nie sozinha e somador do Luo–Li inteiro.

1. Escada T_n: direta (n-1 Toffolis, profundidade n-1) vs Nie et al. (Teorema 1).
2. Somador do Teorema 1 (Luo–Li) nos modos 'log' (escadas diretas) e 'nie'.

Uso (a partir de codigo/):
  python -X utf8 -m somador_luo_li.metricas_nie [--escada 13,64,...] [--somador 16,32,...]
                                                [--csv-escada arq] [--csv-somador arq]
"""
from __future__ import annotations

import math
import random
import sys
import time

from .circuito import contagem, profundidade
from .nie import _h, escada_nie, parametros
from .somadores import soma_constante

RNG = random.Random(11)


def _lista(arg, padrao):
    if arg in sys.argv:
        return [int(v) for v in sys.argv[sys.argv.index(arg) + 1].split(',')]
    return padrao


def _csv(arg, cab, linhas):
    if arg in sys.argv:
        caminho = sys.argv[sys.argv.index(arg) + 1]
        with open(caminho, 'w', encoding='utf-8-sig') as fh:
            fh.write(';'.join(cab) + '\n')
            for l in linhas:
                fh.write(';'.join(f'{v:.2f}' if isinstance(v, float) else str(v) for v in l) + '\n')
        print('CSV gravado em', caminho)


def escada():
    ns = _lista('--escada', [13, 32, 64, 128, 256, 512, 1024, 2048, 4096])
    print('Escada de Toffoli T_n: direta vs Nie et al.')
    print(f"{'n':>6} {'b':>4} {'r':>5} {'h':>3} | {'portas':>9} {'portas/n':>8} {'prof':>7}"
          f" {'prof/log2n':>10} | {'direta: prof':>12}")
    linhas = []
    for n in ns:
        t0 = time.time()
        b, r = parametros(n)
        seq = escada_nie(list(range(n)), list(range(n, 2 * n - 1)))
        tot, d = len(seq), profundidade(seq)
        del seq
        linhas.append((n, b, r, _h(r), tot, tot / n, d, d / math.log2(n), n - 1))
        print(f'{n:>6} {b:>4} {r:>5} {_h(r):>3} | {tot:>9} {tot / n:>8.0f} {d:>7}'
              f' {d / math.log2(n):>10.0f} | {n - 1:>12}   ({time.time() - t0:.0f} s)', flush=True)
    _csv('--csv-escada', ('n', 'b', 'r', 'h', 'portas', 'portas_por_n', 'prof',
                          'prof_por_log2n', 'prof_direta'), linhas)


def somador():
    ns = _lista('--somador', [16, 32, 64, 128, 256])
    print('\nSomador do Luo–Li (Teorema 1): escadas diretas (modo log) vs Nie (modo nie)')
    print(f"{'n':>5} | {'log: portas':>11} {'prof':>7} | {'nie: portas':>11} {'prof':>8}"
          f" {'portas/n':>8} {'prof/log2n':>10}")
    linhas = []
    for n in ns:
        c = RNG.getrandbits(n) | 1
        a = soma_constante(list(range(n)), c, n, 'log')
        la, da = len(a), profundidade(a)
        del a
        t0 = time.time()
        b = soma_constante(list(range(n)), c, n, 'nie')
        k = contagem(b)
        db = profundidade(b)
        del b
        linhas.append((n, la, da, k['total'], k['ccx'], db, k['total'] / n, db / math.log2(n)))
        print(f'{n:>5} | {la:>11} {da:>7} | {k["total"]:>11} {db:>8} {k["total"] / n:>8.0f}'
              f' {db / math.log2(n):>10.0f}   ({time.time() - t0:.0f} s)', flush=True)
    _csv('--csv-somador', ('n', 'log_portas', 'log_prof', 'nie_portas', 'nie_toffoli',
                           'nie_prof', 'nie_portas_por_n', 'nie_prof_por_log2n'), linhas)


if __name__ == '__main__':
    if '--somador' not in sys.argv or '--escada' in sys.argv:
        escada()
    if '--escada' not in sys.argv or '--somador' in sys.argv:
        somador()
