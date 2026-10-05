"""Runs every module's self_check() under pytest, so one `pytest` command covers them.

Each module stays runnable on its own with `python -m <module>` as before.
"""

import importlib

import pytest

MODULES = [
    "src.parsing.vtt",
    "src.parsing.txt",
    "src.parsing.docx",
    "src.parsing.transcript",
    "src.retrieval.chunking",
    "src.retrieval.dense",
    "src.retrieval.hybrid",
    "src.generation.prompt",
    "src.generation.citations",
    "eval.metrics",
]


@pytest.mark.parametrize("module", MODULES)
def test_self_check(module):
    importlib.import_module(module).self_check()
