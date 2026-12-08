"""Somador de constante de Luo & Li (arXiv:2612.03014) e de Häner et al. (arXiv:1611.07995).

Circuitos NCT (X, CNOT, Toffoli) representados como listas de portas:
    ('x', t), ('cx', c, t), ('ccx', c1, c2, t)
Qubits são inteiros; o bit menos significativo de um registrador é o índice 0 da lista.
"""
