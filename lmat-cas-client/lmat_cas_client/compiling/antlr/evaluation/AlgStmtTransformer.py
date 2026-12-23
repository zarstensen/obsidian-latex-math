# mypy: disable-error-code=operator
from enum import Enum
from typing import cast

import attrs
import sympy as sp

# HELLO FROM THE PAST:
# the next step is to figure out a clean API for this, its not great that you have to impicitly know that you have to first reolve IR things before passing
# to a_expr_2_sympy, but variable resolving is fine to not do?
# ideally just pass to a_expr_2_sympy and it somehow just works...

from lmat_cas_client.compiling.antlr.ast.AlgStmtAst import SympyValue
from lmat_cas_client.compiling.antlr.ast.AstNode import (
    AstNode,
    LocRange,
    ctx_to_loc,
    visit_children,
)
from lmat_cas_client.compiling.antlr.evaluation.Scope import (
    LiteralParam,
    Scope,
    Signature,
)
from lmat_cas_client.compiling.transforming.LatexMatrix import (
    MutableLatexMatrix,
)
from lmat_cas_client.LmatLatexPrinter import lmat_latex
from lmat_cas_client.math_lib import Functions, MatrixUtils

from ..ast import AlgStmtAst as Ast

ExprEntry = tuple[sp.Basic | sp.MatrixBase, LocRange]

# TODO: rename to CasExpr when old one is no longer needed
CasExprV2 = tuple[ExprEntry, ...]


def literal_sp_comparer(scope: Scope) -> LiteralParam.EqChecker:
    """
    Check if 2 literal parameters are considered equal, in the context of the given scope.
    This checks if their transformed sympy values are equal.
    """
    return lambda la, lb: (
        a_expr_2_sympy(la.literal, scope) == a_expr_2_sympy(lb.literal, scope)
    )


class AmbigCallResolution(Enum):
    """
    TEST
    """

    BubbleUp = 0
    """
    TEST2
    """

    ImplicitMult = 1
    """
    TEST3
    """


def a_expr_resolve_ambig_calls(
    expr: Ast.AlgStmt, scope: Scope
) -> tuple[Ast.AlgStmt, AmbigCallResolution]:
    """
    Given an AlgStmt AST and a Scope which it should be transformed in,
    this function recursively resolves all AmbigApplyFunc nodes in the AST.
    """
    match expr:
        # handle case where we actually need to resolve an ambiguity.
        case Ast.AmbigApplyFunc(ctx, Ast.ApplyFunc(_, func, args)):
            # first check if func is an AExpr whic could potentially have a definition
            signature = Signature.from_a_expr(expr.apply_func_candidate)

            if signature is not None:
                # now check if it has a definition and that definition is a function.
                resolved_binding_id = scope.resolve(
                    signature, literal_sp_comparer(scope)
                )

                if (
                    resolved_binding_id is not None
                    and len(scope.get_binding(resolved_binding_id)[0].arg_params) >= 1
                ):
                    # it is, so resolve it to an ApplyFunc
                    return (
                        Ast.ApplyFunc(ctx, func, args),
                        AmbigCallResolution.BubbleUp,
                    )

            # the func expr could not be resolved to a function definition,
            # so it is resolved to a multipication instead.
            # i.e. (1 + 1)(x) becomes (1 + 1) * x and f(x) becomes f * x
            assert len(args) == 1
            return (Ast.MultOp(ctx, func, args[0]), AmbigCallResolution.ImplicitMult)

        # handle case where a postfix operator is appled to an ambiguous expression.
        # the operator should be applied to the right most side of a potential multiplication resolution.
        # e.x.
        # f(x)_i
        # ImplicitMult -> f * (x)_i
        # BubbleUp -> (f(x))_i
        case (
            Ast.ExpOp(_, val, _)
            | Ast.SubscriptOp(_, val, _)
            | Ast.Factorial(_, val)
            | Ast.Percent(_, val)
            | Ast.Permille(_, val)
        ):
            # select which field we need to pick the AmbigCallResolution from.
            # e.g. in ExpOp its base, as this is the field which is ambiguous (e.g. f(x)^y is ambig where as y^{f(x)} is not )
            match expr:
                case Ast.ExpOp():
                    ambig_field = attrs.fields(Ast.ExpOp).base
                case Ast.SubscriptOp():
                    ambig_field = attrs.fields(Ast.SubscriptOp).val
                case Ast.Factorial() | Ast.Percent() | Ast.Permille():
                    ambig_field = attrs.fields(type(expr)).operand

            # resolve ambiguity and keep the resolution enum
            unambig_val, strat = a_expr_resolve_ambig_calls(val, scope)
            assert isinstance(unambig_val, Ast.AlgStmt)

            # resolve ambiguities in the rest of the expr
            unambig_expr = visit_children(
                expr, lambda c: a_expr_resolve_ambig_calls(c, scope)[0], {ambig_field}
            )

            match strat:
                case AmbigCallResolution.BubbleUp:
                    # in this case, the operand should be applied to the entire unambig_expr,
                    # as it was resolved to not be a binary expr (implicit multiplication)
                    # so we just inject the resolved value into the unambig_expr
                    return (
                        attrs.evolve(
                            unambig_expr,
                            **{ambig_field.name: unambig_val},
                        ),
                        AmbigCallResolution.BubbleUp,
                    )
                case AmbigCallResolution.ImplicitMult:
                    # in this case, the operand should be applied to the rhs of unambig_expr,
                    # as it was resolved to be a binary expr (implicit multiplication)
                    assert isinstance(unambig_val, Ast.MultOp)
                    return (
                        Ast.MultOp(
                            expr.ctx,
                            unambig_val.lhs,
                            attrs.evolve(
                                unambig_expr,
                                **{ambig_field.name: unambig_val.rhs},
                            ),
                        ),
                        AmbigCallResolution.BubbleUp,
                    )

        case AstNode(_) as node:
            return (
                visit_children(node, lambda c: a_expr_resolve_ambig_calls(c, scope)[0]),
                AmbigCallResolution.BubbleUp,
            )


def try_substitute_a_expr(
    expr: Ast.AlgStmt, scope: Scope, lit_eq_checker: LiteralParam.EqChecker
) -> Ast.AlgStmt:
    """
    Try to substitute the given AExpr with a binding in the given scope.
    If no such binding can be found, the original expression is returned.
    """
    # get the signature for the potential substitution target
    # something something have to evaluate first
    signature = Signature.from_a_expr(expr)

    # expression cannot be translated to a binding signature,
    # so we cant event attempt to search for a binding.
    if signature is None:
        return expr

    # now search if the given signature has a binding in the scope
    resolved_binding_id = scope.resolve(signature, lit_eq_checker)

    if resolved_binding_id is None:
        return expr

    # a binding has been found for the expression at this point
    # now we need to transform its bound value, and introduce new bindings in the scope,
    # coming from binding the signature to the resolved binding.
    binding_signature, bound_val = scope.get_binding(resolved_binding_id)

    bindings = binding_signature.bind(signature, lit_eq_checker)

    binding_ids = scope.register(bindings)

    # we call a_expr_2_sympy and memoize the result.
    # this greatly improves performance for recursive bindings with multiple recursive variables.
    sp_expr = a_expr_2_sympy(bound_val, scope)

    scope.unregister(binding_ids)

    sp_const = Ast.SympyConstant(bound_val.ctx, sp_expr)

    if not isinstance(bound_val, Ast.SympyConstant):
        scope.register_single((binding_signature, sp_const), resolved_binding_id)

    return sp_const


# Transform an Ast.AlgStmt into a CasExpr,
# this is basically a wrapper around the 3 main transformers (a_expr_2_cas_expr, rel_2_cas_expr, system_2_cas_rel_2_cas_expr, system_2_cas_expr),
# and picks the correct function to call, based on the type of expr.
def alg_stmt_2_cas_expr(expr: Ast.AlgStmt, scope: Scope) -> CasExprV2:
    match expr:
        case _ if isinstance(expr, Ast.AlgStmt):
            return a_expr_2_cas_expr(expr, scope)
        case _ if isinstance(expr, Ast.Rel):
            return rel_2_cas_expr(expr, scope)
        case _ if isinstance(expr, Ast.System):
            return system_2_cas_expr(expr, scope)

    assert False, f"unreachable\n{expr}"


# Transform an Ast.System into a CasExpr
def system_2_cas_expr(sys: Ast.System, scope: Scope) -> CasExprV2:
    def ev(elems: list[Ast.SystemEntry], scope: Scope) -> CasExprV2:
        if len(elems) == 0:
            return ()

        e: CasExprV2

        match elems[0]:
            case Ast.RelEntry(_, rel):
                e = rel_2_cas_expr(rel, scope)
            case Ast.AExprEntry(_, a_expr):
                e = a_expr_2_cas_expr(a_expr, scope)

        return (*e, *ev(elems[1:], scope))

    return ev(sys.elems, scope)


# Transform an Ast.Rel into a CasExpr,
# The CasExpr may contain multiple sympy relations, in the c that rel,
# contains chained relations (e.g. a < b < c becomes, a < b and b < c in the CasExpr)
def rel_2_cas_expr(rel: Ast.Rel, scope: Scope) -> CasExprV2:
    ev = a_expr_2_sympy

    remaining_rels = None

    # A relation may have another relation
    # as its rhs argument (e.g. when chaining relations: a < (b < c))
    # in this case, the relation should be seen as 2 relations, of the form a < b and b < c, in the same system.
    # we keep track of this scenario here.
    if isinstance(rel.rhs, Ast.Rel):
        remaining_rels = rel.rhs
        # new rhs is the lhs of the rhs relation.
        rhs = rel.rhs.lhs
    else:
        rhs = rel.rhs

    sp_rel: sp.Basic

    with sp.evaluate(False):
        match rel:
            case Ast.Eq(_, lhs, _):
                sp_rel = sp.Eq(ev(lhs, scope), ev(rhs, scope))
            case Ast.Neq(_, lhs, _):
                sp_rel = sp.Ne(ev(lhs, scope), ev(rhs, scope))
            case Ast.Lt(_, lhs, _):
                sp_rel = sp.Lt(ev(lhs, scope), ev(rhs, scope))
            case Ast.Lte(_, lhs, _):
                sp_rel = sp.Le(ev(lhs, scope), ev(rhs, scope))
            case Ast.Gt(_, lhs, _):
                sp_rel = sp.Gt(ev(lhs, scope), ev(rhs, scope))
            case Ast.Gte(_, lhs, _):
                sp_rel = sp.Ge(ev(lhs, scope), ev(rhs, scope))

    entry = (sp_rel, ctx_to_loc(rel.ctx))

    if remaining_rels is not None:
        return (entry, *rel_2_cas_expr(remaining_rels, scope))
    else:
        return (entry,)


# Transform an Ast.AExpr into a CasExpr
def a_expr_2_cas_expr(expr: Ast.AlgStmt, scope: Scope) -> CasExprV2:
    return ((a_expr_2_sympy(expr, scope), ctx_to_loc(expr.ctx)),)


def symbol_2_str(symbol: Ast.Symbol, subscript: Ast.Subscript | None):
    match (symbol, subscript):
        case Ast.Symbol(_, name), None:
            return name
        case Ast.Symbol(_, head_name), Ast.Subscript(_, slots, form):
            slot_strs: list[str] = []

            for slot in slots:
                match slot:
                    case expr if isinstance(expr, Ast.AlgStmt):
                        slot_strs.append(lmat_latex(a_expr_2_sympy(slot, Scope())))
                    case None:
                        slot_strs.append("")
                    case _:
                        raise ValueError("Range slices is unsupported in this context")
            subscript_str = "".join(
                slot + sep for slot, sep in zip(slot_strs, (*form.slot_seps, ""))
            )

            return f"{head_name}_{{{form.brackets[0] or ''}{subscript_str}{form.brackets[1] or ''}}}"
    assert False, "unreachable"


# Transform an Ast.AExpr into a sympy expression,
# Substituting variables defined in the given scope along the way.
def a_expr_2_sympy(expr: Ast.AlgStmt, s: Scope) -> sp.Basic | sp.MatrixBase:
    ev = a_expr_2_sympy

    def ev_omit_definition(expr: Ast.AlgStmt, var: Ast.AlgStmt, s: Scope):

        var_signature = Signature.from_a_expr(var)
        assert (
            var_signature is not None
        )  # TODO: this should *technically* be an exception

        # if the variable has a definition, make sure it is not used when evaluating the expression
        var_binding_id = s.register_single((var_signature, None))
        sp_expr = ev(expr, s)
        s.unregister_single(var_binding_id)

        return sp_expr

    expr = try_substitute_a_expr(expr, s, literal_sp_comparer(s))

    # TODO: scope should not be here, it should be in a_expr_subs
    match expr:
        case Ast.ApplyFunc(_, _, _):
            assert False, "Cannot handle ApplyFunc without definitions"

        case Ast.SubscriptOp(_, Ast.Symbol() as symbol, subscript):
            return sp.Symbol(symbol_2_str(symbol, subscript))

        case Ast.SubscriptOp(_, expr, subscript):
            # TODO: check if expr is indexable, if not raise / assert
            # wait no...
            assert False
            return None

        case Ast.Symbol():
            return sp.Symbol(symbol_2_str(expr, None))

        case Ast.Number(_, n_str):
            if "." in n_str:
                return sp.Float(n_str)
            else:
                return sp.Integer(n_str)

        case Ast.Matrix(_, elems, beg_cmd, end_cmd):
            return MutableLatexMatrix(
                [[ev(e, s) for e in r] for r in elems],
                env_begin=beg_cmd,
                env_end=end_cmd,
            )

        case Ast.DetMatrix(_, elems):
            return sp.Matrix([[ev(e, s) for e in r] for r in elems]).det()

        case Ast.ExpOp(_, base, exp):
            return ev(base, s) ** ev(exp, s)

        case Ast.MultOp(_, lhs, rhs):
            return ev(lhs, s) * ev(rhs, s)

        case Ast.XProdOp(_, lhs, rhs):
            return MatrixUtils.ensure_matrix(ev(lhs, s)).cross(ev(rhs, s))

        case Ast.DotProd(_, lhs, rhs):
            return MatrixUtils.ensure_matrix(ev(lhs, s)).dot(
                ev(rhs, s), conjugate_convention="right"
            )

        case Ast.DivOp(_, lhs, rhs):
            return ev(lhs, s) / ev(rhs, s)

        case Ast.ModOp(_, lhs, rhs):
            return sp.Mod(ev(lhs, s), ev(rhs, s))

        case Ast.AddOp(_, lhs, rhs):
            return ev(lhs, s) + ev(rhs, s)

        case Ast.SubOp(_, lhs, rhs):
            return ev(lhs, s) - ev(rhs, s)

        case Ast.UPlusOp(_, op):
            return +ev(op, s)

        case Ast.UnaryMinusOp(_, op):
            return -ev(op, s)

        case Ast.Parens(_, expr):
            return ev(expr, s)

        case Ast.Abs(_, expr):
            evd_expr = ev(expr, s)

            if MatrixUtils.is_matrix(evd_expr):
                return cast(sp.MatrixBase, evd_expr).det()

            return sp.Abs(evd_expr)

        case Ast.Norm(_, expr):
            return MatrixUtils.ensure_matrix(ev(expr, s)).norm()

        case Ast.UnitVec(_, expr):
            return MatrixUtils.ensure_matrix(ev(expr, s)).normalized()

        case Ast.Floor(_, expr):
            return sp.floor(ev(expr, s))

        case Ast.Ceil(_, expr):
            return sp.ceiling(ev(expr, s))

        case Ast.Conjugate(_, expr):
            return sp.conjugate(ev(expr, s))

        case Ast.Binom(_, n, k):
            return sp.binomial(ev(n, s), ev(k, s))

        case Ast.Permutations(_, n, r):
            return Functions.permutations(
                cast(sp.Expr, ev(n, s)), cast(sp.Expr, ev(r, s))
            )

        case Ast.Derangements(_, n):
            return Functions.derangements(cast(sp.Expr, ev(n, s)))

        case Ast.Factorial(_, expr):
            return sp.factorial(ev(expr, s))

        case Ast.Percent(_, expr):
            return sp.Mul(cast(sp.Expr, ev(expr, s)), 100**-1)

        case Ast.Permille(_, expr):
            return sp.Mul(cast(sp.Expr, ev(expr, s)), 1000**-1)

        case Ast.Sum(_, expr, var, bounds):
            start, end = bounds

            return sp.Sum(
                ev_omit_definition(expr, var, s),
                (ev(var, Scope()), ev(start, s), ev(end, s)),
            )

        case Ast.Product(_, expr, var, bounds):
            start, end = bounds

            return sp.Product(
                ev_omit_definition(expr, var, s), (ev(var, s), ev(start, s), ev(end, s))
            )

        case Ast.Integral(_, expr, diff, None):
            return sp.integrate(ev(expr, s), ev(diff, Scope()))

        case Ast.Integral(_, expr, diff, bounds):
            assert bounds is not None
            start, end = bounds
            return sp.integrate(
                ev(expr, s), (ev(diff, Scope()), ev(start, s), ev(end, s))
            )

        case Ast.Differential(_, expr, diffs):
            return sp.diff(
                ev(expr, s),
                (
                    (ev(diff, Scope()), ev(deg, s) if deg is not None else 1)
                    for diff, deg in diffs
                ),
            )

        case Ast.Limit(_, expr, var, point_of_approach, dir):
            return sp.limit(
                ev_omit_definition(expr, var, s),
                ev(var, Scope()),
                ev(point_of_approach, s),
                dir.value,
            )

        case Ast.EvalAt(_, _, _, _):
            # TODO: implement
            assert False
            return None

        case Ast.Root(_, expr, None):
            return sp.sqrt(ev(expr, s))

        case Ast.Root(_, expr, index):
            assert index is not None
            return sp.root(ev(expr, s), ev(index, s))

        case Ast.SympyConstant(_, val):
            return val

        case ir if isinstance(ir, Ast.Ir):
            assert False, "Cannot evaluate if Ir object is present in AST"
            return None
    assert False, f"unreachable\n{expr}"
