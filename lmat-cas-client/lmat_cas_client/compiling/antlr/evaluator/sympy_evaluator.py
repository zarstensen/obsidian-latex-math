from typing import Any, cast, override

import sympy as sp

from lmat_cas_client.compiling.antlr.ast.AlgStmtAst import (
    Abs,
    AddOp,
    AExpr,
    AlgStmt,
    ApplyFunc,
    Binom,
    Ceil,
    Conjugate,
    Derangements,
    DetMatrix,
    Differential,
    DivOp,
    DotProd,
    EvalAt,
    ExpOp,
    Factorial,
    Floor,
    Integral,
    Ir,
    Limit,
    Matrix,
    ModOp,
    MultOp,
    Norm,
    Number,
    Parens,
    Percent,
    Permille,
    Permutations,
    Product,
    Rel,
    Root,
    SubOp,
    Subscript,
    SubscriptOp,
    Sum,
    Symbol,
    SympyConstant,
    SympyValue,
    System,
    UnaryMinusOp,
    UnitVec,
    UPlusOp,
    XProdOp,
)
from lmat_cas_client.compiling.antlr.ast.ast_comparer import AExprComparer
from lmat_cas_client.compiling.antlr.definitions.definition_store import DefinitionStore
from lmat_cas_client.compiling.antlr.definitions.resolve_context import ResolveContext
from lmat_cas_client.compiling.antlr.evaluation.AlgStmtTransformer import CasExprV2
from lmat_cas_client.compiling.antlr.evaluator.sympy_ast_comparer import (
    SympyAExprComparer,
)
from lmat_cas_client.compiling.transforming.LatexMatrix import MutableLatexMatrix
from lmat_cas_client.LmatLatexPrinter import lmat_latex
from lmat_cas_client.math_lib import Functions, MatrixUtils

from .evaluator import Evaluator


class SympyEvaluator(Evaluator):
    @override
    def make_comparer(self, definition_store: DefinitionStore) -> AExprComparer:
        return SympyAExprComparer(self, definition_store)

    @override
    def _evaluate(
        self, algebraic_statement: AlgStmt, definition_store: DefinitionStore
    ) -> Any:
        match algebraic_statement:
            case _ if isinstance(algebraic_statement, AExpr):
                return self._evaluate_arithmetic_expression(
                    algebraic_statement, definition_store
                )
            case _ if isinstance(algebraic_statement, Rel):
                pass
            case _ if isinstance(algebraic_statement, System):
                pass

        assert False, f"unreachable\n{algebraic_statement}"
        return None

    # TODO: is this needed? is it not just subscript which needs all this extra logic?
    def _symbol_2_str(self, symbol: Symbol, subscript: Subscript | None):
        match (symbol, subscript):
            case Symbol(name=name), None:
                return name
            case Symbol(name=head_name), Subscript(slots=slots, form=form):
                slot_strs: list[str] = []

                for slot in slots:
                    match slot:
                        case expr if isinstance(expr, AlgStmt):
                            slot_strs.append(
                                lmat_latex(
                                    self._evaluate_arithmetic_expression(
                                        slot, DefinitionStore.empty()
                                    )
                                )
                            )
                        case None:
                            slot_strs.append("")
                        case _:
                            raise ValueError(
                                "Range slices is unsupported in this context"
                            )
                subscript_str = "".join(
                    slot + sep for slot, sep in zip(slot_strs, (*form.slot_seps, ""))
                )

                return f"{head_name}_{{{form.brackets[0] or ''}{subscript_str}{form.brackets[1] or ''}}}"
        assert False, "unreachable"

    def _try_substitute_arithmetic_expression(
        self, expr: AExpr, definition_store: DefinitionStore
    ) -> AExpr | None:
        match ResolveContext.try_create_from_expr(expr):
            case None:
                return None
            case resolve_context:
                pass

        definition_store.find_first_matching_definition(
            resolve_context, self.make_comparer(definition_store)
        )

        return None

    def _evaluate_arithmetic_expression(
        self, expr: AExpr, definition_store: DefinitionStore
    ) -> SympyValue:
        ev = self._evaluate_arithmetic_expression

        # TODO: rethink if this recursive call should be here or in try substitute...
        match self._try_substitute_arithmetic_expression(expr, definition_store):
            case None:
                pass
            case subbed_expr:
                return self._evaluate_arithmetic_expression(
                    subbed_expr, definition_store
                )

        # TODO: scope should not be here, it should be in a_expr_subs
        match expr:
            case ApplyFunc():
                assert False, "Cannot handle ApplyFunc without definitions"

            case SubscriptOp(val=Symbol() as symbol, sub=subscript):
                return sp.Symbol(self._symbol_2_str(symbol, subscript))

            case SubscriptOp(_, expr, subscript):
                # TODO: there should be 2 different subscripts, 1 for indexing, 1 for actual subcripts...
                assert False
                return None

            case Symbol():
                return sp.Symbol(self._symbol_2_str(expr, None))

            case Number(number=number_str):
                if "." in number_str:
                    return sp.Float(number_str)
                else:
                    return sp.Integer(number_str)

            case Matrix(elements=elems, beg_cmd=beg_cmd, end_cmd=end_cmd):
                return MutableLatexMatrix(
                    [
                        [ev(element, definition_store) for element in row]
                        for row in elems
                    ],
                    env_begin=beg_cmd,
                    env_end=end_cmd,
                )

            case DetMatrix(elements=elems):
                return sp.Matrix(
                    [
                        [ev(element, definition_store) for element in row]
                        for row in elems
                    ]
                ).det()

            case ExpOp(base=base, exponent=exp):
                return ev(base, definition_store) ** ev(exp, definition_store)

            case MultOp(lhs=lhs, rhs=rhs):
                return ev(lhs, definition_store) * ev(rhs, definition_store)

            case XProdOp(lhs=lhs, rhs=rhs):
                return MatrixUtils.ensure_matrix(ev(lhs, definition_store)).cross(
                    ev(rhs, definition_store)
                )

            case DotProd(lhs=lhs, rhs=rhs):
                return MatrixUtils.ensure_matrix(ev(lhs, definition_store)).dot(
                    ev(rhs, definition_store), conjugate_convention="right"
                )

            case DivOp(num=lhs, denom=rhs):
                return ev(lhs, definition_store) / ev(rhs, definition_store)

            case ModOp(lhs=lhs, rhs=rhs):
                return sp.Mod(ev(lhs, definition_store), ev(rhs, definition_store))

            case AddOp(lhs=lhs, rhs=rhs):
                return ev(lhs, definition_store) + ev(rhs, definition_store)

            case SubOp(lhs=lhs, rhs=rhs):
                return ev(lhs, definition_store) - ev(rhs, definition_store)

            case UPlusOp(operand=op):
                return +ev(op, definition_store)

            case UnaryMinusOp(operand=op):
                return -ev(op, definition_store)

            case Parens(operand=expr):
                return ev(expr, definition_store)

            case Abs(operand=expr):
                evd_expr = ev(expr, definition_store)

                if MatrixUtils.is_matrix(evd_expr):
                    return cast(sp.MatrixBase, evd_expr).det()

                return sp.Abs(evd_expr)

            case Norm(operand=expr):
                return MatrixUtils.ensure_matrix(ev(expr, definition_store)).norm()

            case UnitVec(operand=expr):
                return MatrixUtils.ensure_matrix(
                    ev(expr, definition_store)
                ).normalized()

            case Floor(operand=expr):
                return sp.floor(ev(expr, definition_store))

            case Ceil(operand=expr):
                return sp.ceiling(ev(expr, definition_store))

            case Conjugate(operand=expr):
                return sp.conjugate(ev(expr, definition_store))

            case Binom(n=n, k=k):
                return sp.binomial(ev(n, definition_store), ev(k, definition_store))

            case Permutations(n=n, r=r):
                return Functions.permutations(
                    cast(sp.Expr, ev(n, definition_store)),
                    cast(sp.Expr, ev(r, definition_store)),
                )

            case Derangements(n=n):
                return Functions.derangements(cast(sp.Expr, ev(n, definition_store)))

            case Factorial(operand=expr):
                return sp.factorial(ev(expr, definition_store))

            case Percent(operand=expr):
                return sp.Mul(cast(sp.Expr, ev(expr, definition_store)), 100**-1)

            case Permille(operand=expr):
                return sp.Mul(cast(sp.Expr, ev(expr, definition_store)), 1000**-1)

            case Sum(expr=expr, var=var, range=range):
                start, end = range

                return sp.Sum(
                    ev(
                        expr,
                        definition_store.remove_all_matching_definitions(
                            ResolveContext.create_from_expr(var),
                            self.make_comparer(definition_store),
                        ),
                    ),
                    (
                        ev(var, DefinitionStore.empty()),
                        ev(start, definition_store),
                        ev(end, definition_store),
                    ),
                )

            case Product(expr=expr, var=var, range=range):
                start, end = range

                return sp.Product(
                    ev(
                        expr,
                        definition_store.remove_all_matching_definitions(
                            ResolveContext.create_from_expr(var),
                            self.make_comparer(definition_store),
                        ),
                    ),
                    (
                        ev(var, definition_store),
                        ev(start, definition_store),
                        ev(end, definition_store),
                    ),
                )

            case Integral(integrand=expr, diff=diff, bounds=None):
                return sp.integrate(
                    ev(expr, definition_store), ev(diff, DefinitionStore.empty())
                )

            case Integral(integrand=expr, diff=diff, bounds=bounds):
                assert bounds is not None
                start, end = bounds
                return sp.integrate(
                    ev(expr, definition_store),
                    (
                        ev(diff, DefinitionStore.empty()),
                        ev(start, definition_store),
                        ev(end, definition_store),
                    ),
                )

            case Differential(differentiand=expr, differentials=diffs):
                return sp.diff(
                    ev(expr, definition_store),
                    (
                        (
                            ev(diff, DefinitionStore.empty()),
                            ev(deg, definition_store) if deg is not None else 1,
                        )
                        for diff, deg in diffs
                    ),
                )

            case Limit(expr=expr, var=var, poa=point_of_approach, dir=dir):
                return sp.limit(
                    ev(
                        expr,
                        definition_store.remove_all_matching_definitions(
                            ResolveContext.create_from_expr(var),
                            self.make_comparer(definition_store),
                        ),
                    ),
                    ev(var, DefinitionStore.empty()),
                    ev(point_of_approach, definition_store),
                    dir.value,
                )

            case EvalAt(_, _, _, _):
                # TODO: implement
                assert False
                return None

            case Root(op=expr, index=None):
                return sp.sqrt(ev(expr, definition_store))

            case Root(op=expr, index=index):
                assert index is not None
                return sp.root(ev(expr, definition_store), ev(index, definition_store))

            case SympyConstant(value=val):
                return val

            case ir if isinstance(ir, Ir):
                assert False, "Cannot evaluate if Ir object is present in AST"
                return None
        assert False, f"unreachable\n{expr}"
