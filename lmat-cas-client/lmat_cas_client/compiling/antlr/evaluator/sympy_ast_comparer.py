from typing import override

from lmat_cas_client.compiling.antlr.ast.AlgStmtAst import AExpr
from lmat_cas_client.compiling.antlr.ast.ast_comparer import AExprComparer
from lmat_cas_client.compiling.antlr.definitions.definition_store import DefinitionStore
from lmat_cas_client.compiling.antlr.evaluation.AlgStmtTransformer import CasExprV2
from lmat_cas_client.compiling.antlr.evaluator.evaluator import Evaluator


class SympyAExprComparer(AExprComparer):
    def __init__(self, sympy_evaluator: Evaluator, definition_store: DefinitionStore):
        self.sympy_evaluator = sympy_evaluator
        self.definition_store = definition_store

    @override
    def is_equal(self, left: AExpr, right: AExpr):
        left_cas_expr: CasExprV2 = self.sympy_evaluator.evaluate(
            left, self.definition_store
        )
        right_cas_expr: CasExprV2 = self.sympy_evaluator.evaluate(
            right, self.definition_store
        )

        if len(left_cas_expr) != len(right_cas_expr):
            return False

        left_sympy_values = (sympy_value for sympy_value, _ in left_cas_expr)
        right_sympy_values = (sympy_value for sympy_value, _ in right_cas_expr)

        return all(
            left_sympy_val == right_sympy_val
			for left_sympy_val, right_sympy_val in
            zip(left_sympy_values, right_sympy_values, strict=True)
        )
