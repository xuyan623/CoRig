"""Make source-tree resources importable without per-resource SDK registration."""
from catalog import BUILTIN, INSTALLED

__path__.extend((str(BUILTIN), str(INSTALLED)))
