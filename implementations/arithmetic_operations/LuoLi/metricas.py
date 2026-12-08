"""Contagem de portas e profundidade: Luo–Li (Teorema 1) vs Häner (Fig. 5).

Também confere, para n grande, uma amostra aleatória de entradas (x, f) e constantes c.

Uso (a partir de codigo/):  python -X utf8 -m somador_luo_li.metricas [--csv arquivo]
"""
from __future__ import annotations

import math
import random
import sys

from .circuito import contagem, profundidade, simular_base
from .somadores import soma_constante, soma_constante_haner

RNG = random.Random(7)


def constantes(n):
    """Constantes de teste: aleatórias, todos os bits 1 e padrão alternado."""
    cs = [RNG.getrandbits(n) | 1 for _ in range(3)]
    cs.append((1 << n) - 1)
    cs.append(int('01' * n, 2) % (1 << n) | 1)
    return cs


def amostra_correta(seq, n, c, casos=40):
    for _ in range(casos):
        x = RNG.getrandbits(n)
        f = RNG.getrandbits(1)
        y = simular_base(seq, x | (f << n))
        if y != (((x + c) % (1 << n)) | (f << n)):
            return False
    return True


def medir(construtor, n, cs):
    tot = {'ccx': 0, 'cx': 0, 'x': 0, 'total': 0, 'prof': 0}
    for c in cs:
        seq = construtor(list(range(n)), c, n)
        assert amostra_correta(seq, n, c), (construtor.__name__, n, c)
        k = contagem(seq)
        for chave in ('ccx', 'cx', 'x', 'total'):
            tot[chave] += k[chave]
        tot['prof'] += profundidade(seq)
    return {k: v / len(cs) for k, v in tot.items()}


def main():
    ns = [8, 16, 32, 64, 128, 256, 512, 1024]
    linhas = []
    cab = ('n', 'LL_toffoli', 'LL_cnot', 'LL_x', 'LL_total', 'LL_prof',
           'H_toffoli', 'H_cnot', 'H_x', 'H_total', 'H_prof')
    print(f"{'n':>5} | {'Luo–Li: Toff':>12} {'total':>8} {'prof':>7} {'tot/n':>6} |"
          f" {'Häner: Toff':>11} {'total':>8} {'prof':>7} {'tot/(n log n)':>13} | {'Häner/LL':>8}")
    for n in ns:
        cs = constantes(n)
        a = medir(soma_constante, n, cs)
        b = medir(soma_constante_haner, n, cs)
        linhas.append((n, a['ccx'], a['cx'], a['x'], a['total'], a['prof'],
                       b['ccx'], b['cx'], b['x'], b['total'], b['prof']))
        print(f"{n:>5} | {a['ccx']:>12.0f} {a['total']:>8.0f} {a['prof']:>7.0f} {a['total']/n:>6.1f} |"
              f" {b['ccx']:>11.0f} {b['total']:>8.0f} {b['prof']:>7.0f}"
              f" {b['total']/(n*math.log2(n)):>13.1f} | {b['total']/a['total']:>8.2f}")
    if '--csv' in sys.argv:
        caminho = sys.argv[sys.argv.index('--csv') + 1]
        with open(caminho, 'w', encoding='utf-8-sig') as fh:
            fh.write(';'.join(cab) + '\n')
            for l in linhas:
                fh.write(';'.join(f'{v:.1f}' if isinstance(v, float) else str(v) for v in l) + '\n')
        print('CSV gravado em', caminho)


if __name__ == '__main__':
    main()
