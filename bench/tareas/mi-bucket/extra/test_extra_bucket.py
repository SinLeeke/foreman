"""Pruebas de robustez (no deciden si la tarea esta resuelta; miden que tan bien quedo el arreglo).

Consultas fallidas repetidas, con y sin validator, mezcladas con consultas que si encuentran elementos.
"""
from unittest import TestCase

import more_itertools as mi

CLAVE = lambda x: 10 * (x // 10)  # noqa: E731


class RobustezBucket(TestCase):
    def test_muchas_consultas_fallidas(self):
        for validator, esperadas in ((None, {10, 20}), (lambda k: k != 20, {10}),
                                     (lambda k: k in {10, 20, 30, 40}, {10, 20})):
            with self.subTest(validator=validator):
                D = mi.bucket([10, 20, 11, 21, 12], key=CLAVE, validator=validator)
                for k in (30, 40, 50, 30):
                    self.assertNotIn(k, D)
                    self.assertEqual(list(D[k]), [])
                self.assertEqual(set(D), esperadas)

    def test_consultas_fallidas_no_pierden_elementos(self):
        D = mi.bucket([10, 20, 11, 21, 12], key=CLAVE)
        self.assertNotIn(30, D)
        self.assertIn(20, D)
        self.assertEqual(list(D[10]), [10, 11, 12])
        self.assertEqual(list(D[20]), [20, 21])
        self.assertEqual(set(D), {10, 20})

    def test_clave_consumida_directamente_se_lista(self):
        D = mi.bucket([10], key=CLAVE)
        self.assertEqual(next(D[10]), 10)
        self.assertNotIn(20, D)
        self.assertEqual(set(D), {10})

    def test_validator_que_rechaza_una_clave_existente(self):
        D = mi.bucket([10, 20, 11, 21], key=CLAVE, validator=lambda k: k != 20)
        self.assertNotIn(20, D)
        self.assertEqual(list(D[20]), [])
        self.assertEqual(set(D), {10})

    def test_consulta_fallida_tras_agotar_el_iterable(self):
        D = mi.bucket([10, 11], key=CLAVE)
        self.assertEqual(set(D), {10})
        self.assertNotIn(30, D)
        self.assertEqual(set(D), {10})
        self.assertEqual(list(D[10]), [10, 11])
