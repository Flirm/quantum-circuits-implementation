"""Infraestrutura: portas NCT, inversa, contagem, profundidade e simulação bit-fatiada."""
from __future__ import annotations

from typing import Iterable, List, Sequence, Tuple

Porta = Tuple  # ('x', t) | ('cx', c, t) | ('ccx', a, b, t)
Seq = List[Porta]


def X(t: int) -> Seq:
    return [('x', t)]


def CX(c: int, t: int) -> Seq:
    assert c != t, (c, t)
    return [('cx', c, t)]


def CCX(a: int, b: int, t: int) -> Seq:
    assert len({a, b, t}) == 3, (a, b, t)
    return [('ccx', a, b, t)]


def X_camada(ws: Iterable[int]) -> Seq:
    return [('x', w) for w in ws]


def inversa(seq: Sequence[Porta]) -> Seq:
    """Todas as portas NCT são involuções: a inversa é a sequência ao contrário."""
    return list(reversed(seq))


def qubits(p: Porta) -> Tuple[int, ...]:
    return tuple(p[1:])


def contagem(seq: Sequence[Porta]) -> dict:
    c = {'x': 0, 'cx': 0, 'ccx': 0}
    for p in seq:
        c[p[0]] += 1
    c['total'] = len(seq)
    return c


def profundidade(seq: Sequence[Porta]) -> int:
    """Profundidade ASAP: portas na mesma camada agem em fios disjuntos."""
    nivel: dict = {}
    d = 0
    for p in seq:
        qs = qubits(p)
        l = 1 + max((nivel.get(q, 0) for q in qs), default=0)
        for q in qs:
            nivel[q] = l
        d = max(d, l)
    return d


def fios(seq: Sequence[Porta]) -> set:
    s = set()
    for p in seq:
        s.update(qubits(p))
    return s


def simular_fatiado(seq: Sequence[Porta], estado: List[int], mascara: int) -> List[int]:
    """Simula todas as entradas ao mesmo tempo.

    estado[q] é um inteiro cujo bit k é o valor do qubit q no caso de teste k.
    """
    s = list(estado)
    for p in seq:
        op = p[0]
        if op == 'x':
            s[p[1]] ^= mascara
        elif op == 'cx':
            s[p[2]] ^= s[p[1]]
        else:
            s[p[3]] ^= s[p[1]] & s[p[2]]
    return s


def simular_base(seq: Sequence[Porta], entrada: int) -> int:
    """Simula um único estado da base (inteiro com um bit por qubit)."""
    v = entrada
    for p in seq:
        op = p[0]
        if op == 'x':
            v ^= 1 << p[1]
        elif op == 'cx':
            if (v >> p[1]) & 1:
                v ^= 1 << p[2]
        else:
            if (v >> p[1]) & 1 and (v >> p[2]) & 1:
                v ^= 1 << p[3]
    return v


def casos_todos(nq: int) -> Tuple[List[int], int]:
    """Estado bit-fatiado com todas as 2^nq entradas da base (caso k = entrada k)."""
    N = 1 << nq
    mascara = (1 << N) - 1
    estado = []
    for q in range(nq):
        # bit k do inteiro = bit q de k
        v = 0                                # padrão 0^(2^q) 1^(2^q) repetido
        passo = 1 << (q + 1)
        for inicio in range(0, N, passo):
            v |= ((1 << (1 << q)) - 1) << (inicio + (1 << q))
        estado.append(v)
    return estado, mascara


def ler_caso(estado: List[int], qs: Sequence[int], k: int) -> int:
    """Valor inteiro do registrador qs (LSB primeiro) no caso k."""
    v = 0
    for i, q in enumerate(qs):
        v |= ((estado[q] >> k) & 1) << i
    return v


def _chave(p: Porta):
    if p[0] == 'ccx':
        return ('ccx', frozenset(p[1:3]), p[3])
    return p


def otimizar(seq: Sequence[Porta]) -> Seq:
    """Cancela pares de portas idênticas adjacentes (nenhuma porta entre elas toca seus fios).

    Como todas as portas NCT são involuções, o par vira identidade. Usa uma pilha por
    qubit, então cancelamentos em cascata (X X dentro de X X) também saem.
    """
    out: List = []
    pilha: dict = {}
    for p in seq:
        qs = qubits(p)
        topos = {pilha[q][-1] if pilha.get(q) else None for q in qs}
        if len(topos) == 1:
            j = next(iter(topos))
            if j is not None and _chave(out[j]) == _chave(p) and set(qubits(out[j])) == set(qs):
                out[j] = None
                for q in qs:
                    pilha[q].pop()
                continue
        out.append(p)
        for q in qs:
            pilha.setdefault(q, []).append(len(out) - 1)
    return [p for p in out if p is not None]
