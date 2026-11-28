"""Pruebas de robustez (no deciden si la tarea esta resuelta; miden que tan bien quedo el arreglo).

Comparan cada corte de peekable con el corte de una lista y vigilan que no se consuma de mas.
"""
from itertools import product
from unittest import TestCase

import more_itertools as mi


class Vigilado:
    """Iterador 0, 1, 2... que falla si se le piden mas de limite + 1 elementos."""

    def __init__(self, limite):
        self.i, self.limite = 0, limite

    def __iter__(self):
        return self

    def __next__(self):
        if self.i > self.limite:
            raise AssertionError(f"consumio mas alla del indice {self.limite}")
        self.i += 1
        return self.i - 1


class RobustezPeekable(TestCase):
    def test_todos_los_cortes_iguales_a_una_lista(self):
        datos = list(range(12))
        valores = [None, -15, -12, -5, -1, 0, 1, 5, 11, 12, 20]
        for start, stop, step in product(valores, valores, [None, -3, -2, -1, 1, 2]):
            corte = slice(start, stop, step)
            with self.subTest(corte=corte):
                p = mi.peekable(iter(datos))
                self.assertEqual(p[corte], datos[corte])
                self.assertEqual(list(p), datos)  # cortar no consume elementos

    def test_paso_negativo_sin_stop_consume_lo_minimo(self):
        for start in range(6):
            for step in (-1, -2, -3):
                with self.subTest(start=start, step=step):
                    p = mi.peekable(Vigilado(start))
                    self.assertEqual(p[start::step], list(range(start + 1))[::step])
                    self.assertEqual(next(p), 0)

    def test_paso_negativo_sin_stop_con_cache_previa(self):
        p = mi.peekable(Vigilado(6))
        p.peek()
        p.prepend("a")
        self.assertEqual(p[3::-1], [2, 1, 0, "a"])
        self.assertEqual(next(p), "a")

    def test_start_mayor_que_el_largo(self):
        p = mi.peekable(iter(range(3)))
        self.assertEqual(p[10::-1], [2, 1, 0])
        self.assertEqual(list(p), [0, 1, 2])
