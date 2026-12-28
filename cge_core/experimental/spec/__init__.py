"""An experimental way to write a model as a Markdown file.

    document = parse_file("model.cge.md")     read the ``cge`` blocks
    validate_document(document)               check that the statements agree
    model = compile_document(document)        build the Pyomo model

The explanation in the file is ignored; only the fenced ``cge`` blocks are the
model.  The language may change before version 1.0.
"""
from .compiler import compile_document
from .errors import CGESpecError
from .parser import parse_file, parse_text
from .validation import validate_document

__all__ = [
    "CGESpecError", "parse_file", "parse_text", "validate_document",
    "compile_document",
]
