from abc import ABC, abstractmethod
from typing import override

from lmat_cas_client.compiling.antlr.ast.AlgStmtAst import AlgStmt, Symbol
from lmat_cas_client.compiling.antlr.ast.ast_comparer import AExprComparer


class Parameter(ABC):
    @abstractmethod
    def match(self, expr: AlgStmt, expr_comparer: AExprComparer) -> bool:
        pass


class LiteralParameter(Parameter):
    def __init__(self, literal: AlgStmt):
        self.literal = literal

    @override
    def match(self, expr: AlgStmt, expr_comparer: AExprComparer) -> bool:
        return expr_comparer.is_equal(self.literal, expr)


class VariableParameter(Parameter):
    def __init__(self, symbol: Symbol):
        self.symbol = symbol

    @override
    def match(self, expr: AlgStmt, _expr_comparer: AExprComparer) -> bool:
        return True
