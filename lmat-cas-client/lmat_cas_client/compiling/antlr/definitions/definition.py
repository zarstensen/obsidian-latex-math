from attrs import frozen

from lmat_cas_client.compiling.antlr.ast.AlgStmtAst import AlgStmt, Symbol
from lmat_cas_client.compiling.antlr.ast.ast_comparer import AExprComparer

from .parameter import Parameter
from .resolve_context import ResolveContext


@frozen
class Definition:
    head: Symbol
    body: AlgStmt
    parameters: list[Parameter]
    subscripts: list[Parameter]

    def match(self, resolve_context: ResolveContext, expr_comparer: AExprComparer) -> bool:
        if len(self.parameters) != len(resolve_context.parameters) or len(
            self.subscripts
        ) != len(resolve_context.subscripts):
            return False

        return (
            self.head == resolve_context.head
            and all(
                parameter.match(expr, expr_comparer)
                for (parameter, expr) in zip(
                    self.parameters, resolve_context.parameters, strict=True
                )
            )
            and all(
                subscript.match(expr, expr_comparer)
                for (subscript, expr) in zip(
                    self.subscripts, resolve_context.subscripts, strict=True
                )
            )
        )
