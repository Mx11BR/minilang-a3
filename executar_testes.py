#!/usr/bin/env python3
"""Atalho: executa toda a suíte de testes (python executar_testes.py)."""
import os
import sys
import unittest

if __name__ == "__main__":
    raiz = os.path.dirname(os.path.abspath(__file__))
    suite = unittest.defaultTestLoader.discover(os.path.join(raiz, "testes"))
    r = unittest.TextTestRunner(verbosity=2).run(suite)
    sys.exit(0 if r.wasSuccessful() else 1)
