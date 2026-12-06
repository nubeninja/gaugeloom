"""A tiny, safe expression evaluator for `applies_when` and follow-up rules.

Grammar:  expr := and ('or' and)* ; and := not ('and' not)* ; not := 'not' not | cmp
          cmp  := atom (('=='|'!='|'>'|'>='|'<'|'<='|'in') atom)?
          atom := number | 'string' | "string" | name(.name)* | true | false | null | '(' expr ')'

Names resolve against a dict. An unknown name raises, so a typo in the bank fails loudly
instead of silently skipping a question. Python's eval is never used.
"""

from __future__ import annotations

import re
from typing import Any

_TOKEN = re.compile(r"\s*(?:(?P<num>-?\d+(?:\.\d+)?)|(?P<str>'[^']*'|\"[^\"]*\")|(?P<op>==|!=|>=|<=|>|<|\(|\))|(?P<name>[A-Za-z_][\w.]*))")


class PredicateError(ValueError):
    pass


def _tokens(src: str) -> list[tuple[str, str]]:
    out, pos = [], 0
    src = src.strip()
    while pos < len(src):
        m = _TOKEN.match(src, pos)
        if not m or m.end() == pos:
            raise PredicateError(f"bad token at {pos} in {src!r}")
        kind = m.lastgroup
        out.append((kind, m.group(kind)))
        pos = m.end()
    return out


class _Parser:
    def __init__(self, src: str, names: dict[str, Any]):
        self.toks = _tokens(src)
        self.i = 0
        self.names = names
        self.src = src

    def peek(self) -> tuple[str, str] | None:
        return self.toks[self.i] if self.i < len(self.toks) else None

    def take(self) -> tuple[str, str]:
        t = self.peek()
        if t is None:
            raise PredicateError(f"unexpected end of {self.src!r}")
        self.i += 1
        return t

    def is_word(self, word: str) -> bool:
        t = self.peek()
        return t is not None and t[0] == "name" and t[1] == word

    def parse(self) -> Any:
        v = self.expr()
        if self.peek() is not None:
            raise PredicateError(f"trailing input in {self.src!r}")
        return v

    def expr(self) -> Any:
        v = self.and_()
        while self.is_word("or"):
            self.take()
            rhs = self.and_()
            v = bool(v) or bool(rhs)
        return v

    def and_(self) -> Any:
        v = self.not_()
        while self.is_word("and"):
            self.take()
            rhs = self.not_()
            v = bool(v) and bool(rhs)
        return v

    def not_(self) -> Any:
        if self.is_word("not"):
            self.take()
            return not bool(self.not_())
        return self.cmp()

    def cmp(self) -> Any:
        left = self.atom()
        t = self.peek()
        if t and (t[0] == "op" and t[1] in ("==", "!=", ">", ">=", "<", "<=") or (t[0] == "name" and t[1] == "in")):
            op = self.take()[1]
            right = self.atom()
            try:
                if op == "==":
                    return left == right
                if op == "!=":
                    return left != right
                if op == "in":
                    return right is not None and left in right
                if left is None or right is None:
                    return False
                return {">": left > right, ">=": left >= right, "<": left < right, "<=": left <= right}[op]
            except TypeError as exc:
                raise PredicateError(f"cannot compare {left!r} {op} {right!r} in {self.src!r}") from exc
        return left

    def atom(self) -> Any:
        kind, val = self.take()
        if kind == "num":
            return float(val) if "." in val else int(val)
        if kind == "str":
            return val[1:-1]
        if kind == "op" and val == "(":
            v = self.expr()
            if self.take() != ("op", ")"):
                raise PredicateError(f"missing ) in {self.src!r}")
            return v
        if kind == "name":
            if val in ("true", "false", "null"):
                return {"true": True, "false": False, "null": None}[val]
            cur: Any = self.names
            for part in val.split("."):
                if isinstance(cur, dict) and part in cur:
                    cur = cur[part]
                else:
                    raise PredicateError(f"unknown name {val!r} in {self.src!r}")
            return cur
        raise PredicateError(f"unexpected {val!r} in {self.src!r}")


def evaluate(src: str | None, names: dict[str, Any]) -> bool:
    if not src or not str(src).strip():
        return True
    return bool(_Parser(str(src), names).parse())
