"""Evaluate the arithmetic written in a model document.

A model document is data, not a program, so its expressions are never handed
to Python to run.  This module reads an expression and accepts only:

* numbers and names;
* an index in square brackets: ``p[FOOD]``, ``a[CAP, FOOD]``;
* the operators ``+  -  *  /  **`` and parentheses;
* ``sum(i in goods, ...)`` and ``prod(i in goods, ...)``.

Anything else raises an error.  The result is a number when the expression
holds only numbers and parameters, and a Pyomo expression when it holds a
variable.
"""
import ast
import operator
import re

_BINARY = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.Div: operator.truediv, ast.Pow: operator.pow,
}
_UNARY = {ast.UAdd: operator.pos, ast.USub: operator.neg}
_BINDER = re.compile(r"^\s*([A-Za-z_]\w*)\s+in\s+([A-Za-z_]\w*)\s*$")


def evaluate(text, names):
    """Return the value of the expression ``text``.

    ``names`` maps each name the expression may use to its value: a Pyomo
    set, parameter or variable, or a set member.
    """
    text, names = _replace_sums_and_products(text, dict(names))
    return _value(ast.parse(text.strip(), mode="eval"), names)


def _replace_sums_and_products(text, names):
    """Evaluate every ``sum(...)`` and ``prod(...)``, leftmost first.

    Each one is replaced in the text by a placeholder name, and the
    placeholder is added to ``names`` with the value of the sum or product.
    Returns the new text and the extended names.
    """
    counter = 0
    while True:
        # \b requires the word to start here, so a name such as "consum" is not a sum.
        match = re.search(r"\b(sum|prod)\s*\(", text)
        if match is None:
            return text, names
        opening = match.end() - 1
        closing = _matching_parenthesis(text, opening)
        total = _aggregate(match.group(1), text[opening + 1:closing], names)
        placeholder, counter = _unused_placeholder(counter, names, text)
        names = {**names, placeholder: total}
        text = text[:match.start()] + placeholder + text[closing + 1:]


def _aggregate(kind, inside, names):
    """Return the value of one ``sum(i in set, body)`` or ``prod(i in set, body)``.

    ``kind`` is ``"sum"`` or ``"prod"`` and ``inside`` is the text between the
    parentheses.  The body is evaluated once for each member of the set.
    """
    binder_text, body = _split_at_first_comma(inside)
    binder = _BINDER.match(binder_text)
    if not binder:
        raise ValueError(f"Bad {kind} binder: {binder_text!r}")
    index_name, set_name = binder.groups()
    if set_name not in names:
        raise NameError(set_name)
    terms = [evaluate(body, {**names, index_name: member})
             for member in list(names[set_name])]
    if kind == "sum":
        return sum(terms)
    product = 1
    for term in terms:
        product *= term
    return product


def _unused_placeholder(counter, names, text):
    """Return a placeholder name that is not in use, and the counter for the next one.

    The names given to ``evaluate`` and the text itself may contain a name
    such as ``_agg_0``, so the counter advances until the name is free.
    """
    placeholder = f"_agg_{counter}"
    while placeholder in names or re.search(rf"\b{placeholder}\b", text):
        counter += 1
        placeholder = f"_agg_{counter}"
    return placeholder, counter + 1


def _matching_parenthesis(text, opening):
    """Return the position of the parenthesis that closes the one at ``opening``."""
    depth = 0
    for position in range(opening, len(text)):
        if text[position] == "(":
            depth += 1
        elif text[position] == ")":
            depth -= 1
            if depth == 0:
                return position
    raise ValueError("unmatched parenthesis")


def _split_at_first_comma(text):
    """Split ``text`` at its first comma that is outside all brackets."""
    depth = 0
    for position, character in enumerate(text):
        if character in "([":
            depth += 1
        elif character in ")]":
            depth -= 1
        elif character == "," and depth == 0:
            return text[:position], text[position + 1:]
    raise ValueError("delimiter not found")


def _value(node, names):
    """Return the value of one node of a parsed expression."""
    if isinstance(node, ast.Expression):
        return _value(node.body, names)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float, str)):
        return node.value
    if isinstance(node, ast.Name):
        if node.id not in names:
            raise NameError(node.id)
        return names[node.id]
    if isinstance(node, ast.Subscript):
        return _value(node.value, names)[_value(node.slice, names)]
    if isinstance(node, ast.Tuple):
        return tuple(_value(element, names) for element in node.elts)
    if isinstance(node, ast.BinOp) and type(node.op) in _BINARY:
        return _BINARY[type(node.op)](_value(node.left, names), _value(node.right, names))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY:
        return _UNARY[type(node.op)](_value(node.operand, names))
    raise ValueError(f"Unsupported expression syntax: {ast.dump(node, include_attributes=False)}")
