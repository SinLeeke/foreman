"""Pruebas de robustez (no deciden si la tarea esta resuelta; miden que tan bien quedo el arreglo).

300 rangos con pasos decimales al azar (semilla fija): len, in, index, count y el acceso por posicion
deben coincidir con los elementos que el rango produce. Con tipos exactos nada debe cambiar.
"""
import random
from decimal import Decimal
from fractions import Fraction
from unittest import TestCase

import more_itertools as mi


def rangos_flotantes(n=300, semilla=1247):
    rnd = random.Random(semilla)
    casos = []
    while len(casos) < n:
        start = round(rnd.uniform(-100, 100), rnd.choice([1, 2, 3, 6]))
        step = round(rnd.uniform(0.05, 7), rnd.choice([1, 2, 3, 6])) * rnd.choice([1, -1])
        if not step:
            continue
        # La mitad termina justo en un borde (start + step * k): ahi es donde len() se desfasa.
        k = rnd.randint(0, 40)
        stop = start + step * k if rnd.random() < 0.5 else start + step * k + rnd.uniform(-0.5, 0.5) * step
        casos.append((start, stop, step))
    return casos


class RobustezNumericRange(TestCase):
    def test_len_y_posiciones_coinciden_con_lo_producido(self):
        for args in rangos_flotantes():
            with self.subTest(args=args):
                r = mi.numeric_range(*args)
                items = list(r)
                self.assertEqual(len(r), len(items))
                for i, v in enumerate(items):
                    self.assertEqual(r[i], v)
                    self.assertEqual(r[i - len(items)], v)

    def test_cada_elemento_es_miembro_y_se_ubica(self):
        for args in rangos_flotantes():
            with self.subTest(args=args):
                r = mi.numeric_range(*args)
                for i, v in enumerate(r):
                    self.assertIn(v, r)
                    self.assertEqual(r.index(v), i)
                    self.assertEqual(r.count(v), 1)

    def test_lo_que_no_produce_no_es_miembro(self):
        for args in rangos_flotantes(100):
            with self.subTest(args=args):
                r = mi.numeric_range(*args)
                items = list(r)
                intermedios = [(a + b) / 2 for a, b in zip(items, items[1:])]
                fuera = [items[0] - args[2], items[-1] + args[2]] if items else [args[0]]
                for v in intermedios + fuera:
                    self.assertNotIn(v, r)
                    self.assertEqual(r.count(v), 0)
                    self.assertRaises(ValueError, r.index, v)

    def test_enteros_igual_que_range(self):
        rnd = random.Random(7)
        for _ in range(300):
            start, stop = rnd.randint(-50, 50), rnd.randint(-50, 50)
            step = rnd.choice([-7, -3, -1, 1, 2, 5])
            with self.subTest(start=start, stop=stop, step=step):
                r, esperado = mi.numeric_range(start, stop, step), range(start, stop, step)
                self.assertEqual(list(r), list(esperado))
                self.assertEqual(len(r), len(esperado))
                for v in range(-60, 61):
                    self.assertEqual(v in r, v in esperado)
                    if v in esperado:
                        self.assertEqual(r.index(v), esperado.index(v))

    def test_fraction_y_decimal_exactos(self):
        for tipo, valores in ((Fraction, (Fraction(1, 3), Fraction(17, 2), Fraction(2, 7))),
                              (Decimal, (Decimal("0.1"), Decimal("3.05"), Decimal("0.15")))):
            start, stop, step = valores
            with self.subTest(tipo=tipo.__name__):
                r = mi.numeric_range(start, stop, step)
                esperados = []
                v = start
                while v < stop:
                    esperados.append(v)
                    v += step
                self.assertEqual(list(r), esperados)
                self.assertEqual(len(r), len(esperados))
                for i, v in enumerate(esperados):
                    self.assertIn(v, r)
                    self.assertEqual(r.index(v), i)
                self.assertNotIn(start + step / 2, r)
