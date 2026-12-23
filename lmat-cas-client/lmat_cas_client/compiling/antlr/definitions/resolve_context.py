from __future__ import annotations

from attrs import frozen

from lmat_cas_client.compiling.antlr.ast.AlgStmtAst import (
    AlgStmt,
    ApplyFunc,
    SubscriptOp,
    Symbol,
)


# TODO: override equality comparison,
# this could store comparator? that would make sense maybe???
@frozen
class ResolveContext:
    head: Symbol
    parameters: tuple[AlgStmt, ...]
    subscripts: tuple[AlgStmt, ...]

    @staticmethod
    def create_from_expr(expr: AlgStmt) -> ResolveContext:
        match ResolveContext.try_create_from_expr(expr):
            case None:
                raise ValueError(
                    f"{ResolveContext} could not be created from expression: {expr}"
                )
            case resolve_context:
                return resolve_context

    @staticmethod
    def try_create_from_expr(expr: AlgStmt) -> ResolveContext | None:
        match expr:
            # lone symbol: x
            case Symbol() as head:
                return ResolveContext(head, parameters=(), subscripts=())
            # subscripted symbol: x_i
            case SubscriptOp(val=Symbol() as head, sub=subscript):
                return ResolveContext(head, parameters=(), subscripts=subscript.slots)

            # function call: f(x)
            case ApplyFunc(operand=Symbol() as head, args=parameters):
                return ResolveContext(head, parameters, subscripts=())
            # function call with subscripted symbol: f_i(x)
            case ApplyFunc(
                operand=SubscriptOp(val=Symbol() as head, sub=subscript),
                args=parameters,
            ):
                return ResolveContext(head, parameters, subscripts=subscript.slots)
            case _:
                return None
