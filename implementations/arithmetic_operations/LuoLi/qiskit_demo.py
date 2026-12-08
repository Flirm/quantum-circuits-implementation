"""Monta o somador no Qiskit, confere o operador e executa no Aer.

Três verificações:
  1. Operator: para n pequeno, a matriz do circuito é exatamente U_c ⊗ I (todas as c).
  2. Superposição + ancila suja emaranhada: o registrador x fica emaranhado com uma
     cópia de referência e a ancila f com outro qubit de referência; depois do somador,
     toda medida deve satisfazer x_saida = x_ref + c e f = f_ref.
  3. Estados da base para n grande (simulador matrix_product_state).
  4. No modo 'nie': superposição emaranhada com n = 28 (MPS), tamanho em que as
     escadas de Nie já estão ativas (com statevector, n <= 10, elas não entram).
E grava o circuito em OpenQASM 2.

Uso (a partir de codigo/, com o venv):
  .venv/Scripts/python -X utf8 -m somador_luo_li.qiskit_demo [--n 8] [--c 173] [--metodo luo-li|haner]
                                                     [--modo log|nie]
"""
from __future__ import annotations

import argparse
import os
import random

import numpy as np
from qiskit import ClassicalRegister, QuantumCircuit, QuantumRegister, qasm2, transpile
from qiskit.quantum_info import Operator
from qiskit_aer import AerSimulator

from .circuito import contagem, profundidade
from .somadores import soma_constante, soma_constante_haner

CONSTRUTORES = {'luo-li': soma_constante, 'haner': soma_constante_haner}


MODO = 'log'


def portas(n, c, metodo):
    return CONSTRUTORES[metodo](list(range(n)), c, n, MODO)


def para_qiskit(seq, n, nome='soma_const'):
    """QuantumCircuit com x (n qubits, LSB = x[0]) e a ancila suja f."""
    x = QuantumRegister(n, 'x')
    f = QuantumRegister(1, 'f')
    qc = QuantumCircuit(x, f, name=nome)
    fio = list(x) + [f[0]]
    for p in seq:
        if p[0] == 'x':
            qc.x(fio[p[1]])
        elif p[0] == 'cx':
            qc.cx(fio[p[1]], fio[p[2]])
        else:
            qc.ccx(fio[p[1]], fio[p[2]], fio[p[3]])
    return qc


def matriz_esperada(n, c):
    """Permutação |x, f> -> |x+c mod 2^n, f> na ordem little-endian do Qiskit."""
    N = 1 << (n + 1)
    M = np.zeros((N, N))
    for v in range(N):
        x, f = v & ((1 << n) - 1), v >> n
        M[((x + c) % (1 << n)) | (f << n), v] = 1
    return Operator(M)


def checar_operador(nmax=6, metodo='luo-li'):
    for n in range(1, nmax + 1):
        for c in range(1 << n):
            qc = para_qiskit(portas(n, c, metodo), n)
            if not Operator(qc).equiv(matriz_esperada(n, c)):
                raise AssertionError(f'Operator difere: n={n} c={c}')
    print(f'  ok  Operator(circuito) == U_c ⊗ I para todo c, n = 1..{nmax} ({metodo})')


def checar_superposicao(n, c, metodo='luo-li', shots=2000):
    """x em superposição uniforme emaranhado com x_ref; f sujo emaranhado com f_ref."""
    x = QuantumRegister(n, 'x')
    f = QuantumRegister(1, 'f')
    xr = QuantumRegister(n, 'xref')
    fr = QuantumRegister(1, 'fref')
    mx, mf = ClassicalRegister(n, 'mx'), ClassicalRegister(1, 'mf')
    mxr, mfr = ClassicalRegister(n, 'mxref'), ClassicalRegister(1, 'mfref')
    qc = QuantumCircuit(x, f, xr, fr, mx, mf, mxr, mfr)
    qc.h(xr)
    qc.h(fr)
    qc.cx(xr, x)
    qc.cx(fr, f)
    qc.compose(para_qiskit(portas(n, c, metodo), n), qubits=list(x) + [f[0]], inplace=True)
    qc.measure(x, mx)
    qc.measure(f, mf)
    qc.measure(xr, mxr)
    qc.measure(fr, mfr)
    sim = AerSimulator(method='statevector')
    res = sim.run(transpile(qc, sim), shots=shots, seed_simulator=1).result().get_counts()
    vistos = 0
    for chave, cnt in res.items():
        mfr_b, mxr_b, mf_b, mx_b = chave.split()       # registradores em ordem inversa
        xo, xref = int(mx_b, 2), int(mxr_b, 2)
        if xo != (xref + c) % (1 << n) or mf_b != mfr_b:
            raise AssertionError(f'medida inconsistente: {chave}')
        vistos += 1
    print(f'  ok  superposição emaranhada, n={n}, c={c}: {shots} medidas, '
          f'{vistos} resultados distintos, todos com x = x_ref + c e f = f_ref ({metodo})')


def checar_base_grande(n, c, metodo='luo-li', casos=8):
    seq = portas(n, c, metodo)
    rng = random.Random(3)
    sim = AerSimulator(method='matrix_product_state')
    for _ in range(casos):
        xv, fv = rng.getrandbits(n), rng.getrandbits(1)
        qc = QuantumCircuit(n + 1, n + 1)
        for i in range(n):
            if (xv >> i) & 1:
                qc.x(i)
        if fv:
            qc.x(n)
        qc.compose(para_qiskit(seq, n), inplace=True)
        qc.measure(range(n + 1), range(n + 1))
        out = sim.run(qc, shots=1, seed_simulator=1).result().get_counts()
        y = int(next(iter(out)), 2)
        assert y == (((xv + c) % (1 << n)) | (fv << n)), (xv, fv, y)
    print(f'  ok  {casos} entradas da base, n={n}, c aleatório de {n} bits, Aer MPS ({metodo})')


def checar_superposicao_mps(n, c, metodo='luo-li', shots=300):
    """Como checar_superposicao, mas com x_i e sua referência lado a lado (MPS)."""
    seq = portas(n, c, metodo)
    nq = 2 * n + 2
    pos = [2 * i for i in range(n)] + [2 * n]         # x_i -> 2i, f -> 2n
    qc = QuantumCircuit(nq, nq)
    for i in range(n + 1):
        qc.h(pos[i])
        qc.cx(pos[i], pos[i] + 1)
    sub = para_qiskit(seq, n)
    qc.compose(sub, qubits=pos, inplace=True)
    qc.measure(range(nq), range(nq))
    sim = AerSimulator(method='matrix_product_state')
    out = sim.run(qc, shots=shots, seed_simulator=7).result().get_counts()
    for chave in out:
        b = int(chave, 2)
        x = sum(((b >> (2 * i)) & 1) << i for i in range(n))
        xr = sum(((b >> (2 * i + 1)) & 1) << i for i in range(n))
        f, fr = (b >> (2 * n)) & 1, (b >> (2 * n + 1)) & 1
        assert x == (xr + c) % (1 << n) and f == fr, (x, xr, f, fr)
    print(f'  ok  superposição emaranhada, n={n}, {len(seq)} portas, {shots} medidas, '
          f'{len(out)} resultados distintos, Aer MPS ({metodo}, modo {MODO})')


def main():
    global MODO
    ap = argparse.ArgumentParser()
    ap.add_argument('--n', type=int, default=8)
    ap.add_argument('--c', type=int, default=None)
    ap.add_argument('--metodo', default='luo-li', choices=CONSTRUTORES)
    ap.add_argument('--modo', default='log', choices=('log', 'nie'))
    ap.add_argument('--saida', default=os.path.join(os.path.dirname(__file__), 'resultados'))
    a = ap.parse_args()
    MODO = a.modo
    n = a.n
    c = a.c if a.c is not None else random.Random(n).getrandbits(n) | 1
    seq = portas(n, c, a.metodo)
    qc = para_qiskit(seq, n, f'soma_{a.metodo}_n{n}_c{c}')
    k = contagem(seq)
    print(f'Circuito {a.metodo} (modo {MODO}): n = {n}, c = {c} ({n + 1} qubits: x[0..{n - 1}] e f)')
    print(f'  portas: {k["ccx"]} Toffoli, {k["cx"]} CNOT, {k["x"]} X (total {k["total"]});'
          f' profundidade {profundidade(seq)} (Qiskit: {qc.depth()})')
    os.makedirs(a.saida, exist_ok=True)
    suf = '' if MODO == 'log' else f'_{MODO}'
    arq = os.path.join(a.saida, f'soma_{a.metodo}{suf}_n{n}_c{c}.qasm')
    with open(arq, 'w', encoding='utf-8') as fh:
        fh.write(qasm2.dumps(qc))
    print('  OpenQASM 2 gravado em', arq)
    print('Verificações:')
    checar_operador(6, a.metodo)
    checar_superposicao(min(n, 10), c % (1 << min(n, 10)), a.metodo)
    rng = random.Random(11)
    for nn in (32, 64):
        checar_base_grande(nn, rng.getrandbits(nn) | 1, a.metodo)
    if MODO == 'nie':
        checar_superposicao_mps(28, rng.getrandbits(28) | 1, a.metodo)


if __name__ == '__main__':
    main()
