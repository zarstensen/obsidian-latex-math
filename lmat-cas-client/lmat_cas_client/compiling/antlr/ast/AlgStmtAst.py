from __future__ import annotations

from abc import ABC
from enum import Enum
from typing import Union

import sympy as sp
from antlr4 import ParserRuleContext
from attrs import frozen

from .AstNode import AstNode


class CombinatorialOpId(Enum):
    Permutations = "P"
    Combinations = "C"


def combOpFromId(ctx: ParserRuleContext, n: AExpr, kr: AExpr, op: CombinatorialOpId):
    match op:
        case CombinatorialOpId.Permutations:
            return Permutations(ctx, n, kr)
        case CombinatorialOpId.Combinations:
            return Binom(ctx, n, kr)

# ======== misc ========

@frozen
class AmbigApplyFunc(AstNode):
    apply_func_candidate: ApplyFunc


Ir = AmbigApplyFunc


# ======== relational ========


@frozen
class RelationalOp(AstNode, ABC):
    lhs: AExpr
    rhs: AExpr | Rel


@frozen
class Eq(RelationalOp):
    pass


@frozen
class Neq(RelationalOp):
    pass


@frozen
class Lt(RelationalOp):
    pass


@frozen
class Lte(RelationalOp):
    pass


@frozen
class Gt(RelationalOp):
    pass


@frozen
class Gte(RelationalOp):
    pass


Rel = Eq | Neq | Lt | Lte | Gt | Gte

# ======== arithmetic expression ========


@frozen
class ABinOp(AstNode, ABC):
    lhs: AExpr
    rhs: AExpr


@frozen
class AUnaryOp(AstNode, ABC):
    operand: AExpr


@frozen
class Symbol(AstNode):
    name: str


@frozen
class Number(AstNode):
    number: str


@frozen
class ApplyFunc(AUnaryOp):
    args: tuple[AExpr, ...]


@frozen
class ExpOp(AstNode):
    base: AExpr
    exponent: AExpr


SubscriptSlot = Union["AExpr", tuple[Union["AExpr", None], Union["AExpr", None]], None]


@frozen
class SubscriptForm:
    """
    Represents the form of the subscript of some symbol.
    Specifically, this stores the brackets at the start / end of the subscript as well as the delimiters used in the subscript.
    """

    brackets: tuple[str | None, str | None] = (None, None)
    slot_seps: tuple[str, ...] = ()


@frozen
class Subscript(AstNode):
    # TODO: visit_children does not catch this?
    slots: tuple[SubscriptSlot, ...]
    form: SubscriptForm


@frozen
class SubscriptOp(AstNode):
    val: AExpr
    sub: Subscript


@frozen
class MultOp(ABinOp):
    pass


@frozen
class XProdOp(ABinOp):
    pass


@frozen
class ModOp(ABinOp):
    pass


@frozen
class DivOp(AstNode):
    num: AExpr
    denom: AExpr


@frozen
class AddOp(ABinOp):
    pass


@frozen
class SubOp(ABinOp):
    pass


@frozen
class UnaryMinusOp(AUnaryOp):
    pass


@frozen
class UPlusOp(AUnaryOp):
    pass


@frozen
class Sum(AstNode):
    expr: AExpr
    var: AExpr
    range: tuple[AExpr, AExpr]


@frozen
class Product(AstNode):
    expr: AExpr
    var: AExpr
    range: tuple[AExpr, AExpr]


@frozen
class Integral(AstNode):
    integrand: AExpr
    diff: AExpr
    bounds: tuple[AExpr, AExpr] | None


@frozen
class Differential(AstNode):
    differentiand: AExpr
    # TODO: visit_children does not catch this?
    differentials: list[tuple[AExpr, AExpr | None]]


class LimitDir(Enum):
    POSITIVE = "+"
    NEGATIVE = "-"
    BOTH = "+-"


@frozen
class Limit(AstNode):
    expr: AExpr
    var: AExpr
    poa: AExpr
    dir: LimitDir


@frozen
class EvalAt(AstNode):
    expr: AExpr
    # TODO: visit_children does not catch this?
    subs_start: tuple[tuple[AExpr, AExpr], ...]
    subs_end: tuple[tuple[AExpr, AExpr], ...] | None


@frozen
class Factorial(AUnaryOp):
    pass


@frozen
class Percent(AUnaryOp):
    pass


@frozen
class Permille(AUnaryOp):
    pass


PostfixOp = ExpOp | SubscriptOp | Factorial | Percent | Permille


@frozen
class Binom(AstNode):
    n: AExpr
    k: AExpr


@frozen
class Permutations(AstNode):
    n: AExpr
    r: AExpr


@frozen
class Derangements(AstNode):
    n: AExpr


@frozen
class Parens(AUnaryOp):
    pass


@frozen
class Abs(AUnaryOp):
    pass


@frozen
class Norm(AUnaryOp):
    pass


@frozen
class Floor(AUnaryOp):
    pass


@frozen
class Ceil(AUnaryOp):
    pass


@frozen
class DotProd(ABinOp):
    pass


@frozen
class Root(AstNode):
    op: AExpr
    index: AExpr | None


@frozen
class Conjugate(AUnaryOp):
    pass


@frozen
class UnitVec(AUnaryOp):
    pass


@frozen
class Matrix(AstNode):
    # TODO: visit_children does not catch this?
    elements: list[list[AExpr]]
    beg_cmd: str
    end_cmd: str


@frozen
class DetMatrix(AstNode):
    # TODO: visit_children does not catch this?
    elements: list[list[AExpr]]


SympyValue = sp.Basic | sp.MatrixBase


@frozen
class SympyConstant(AstNode):
    """
    Use this node to inject sympy values into the AST.
    This is usefull for cosntants (like infinity),
    or avoiding repeating computations multiple times.
    """

    value: SympyValue


AExpr = (
    Symbol
    | Number
    | ApplyFunc
    | ExpOp
    | SubscriptOp
    | MultOp
    | XProdOp
    | ModOp
    | DivOp
    | AddOp
    | SubOp
    | UnaryMinusOp
    | UPlusOp
    | Sum
    | Product
    | Integral
    | Differential
    | Limit
    | EvalAt
    | Factorial
    | Percent
    | Permille
    | Binom
    | Permutations
    | Derangements
    | Parens
    | Abs
    | Norm
    | Floor
    | Ceil
    | DotProd
    | Root
    | Conjugate
    | UnitVec
    | Matrix
    | DetMatrix
    | SympyConstant
    | Ir
)

# ======== System ========


@frozen
class AExprEntry(AstNode):
    a_expr: AExpr


@frozen
class RelEntry(AstNode):
    rel: Rel


SystemEntry = AExprEntry | RelEntry


@frozen
class SystemEnv(AstNode):
    elems: list[SystemEntry]


@frozen
class AndChain(AstNode):
    elems: list[SystemEntry]


System = SystemEnv | AndChain

AlgStmt = System | AExpr | Rel
