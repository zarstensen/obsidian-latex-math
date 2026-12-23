from abc import ABC, abstractmethod
from enum import Enum
from typing import Any

import attrs

from lmat_cas_client.compiling.antlr.ast.AlgStmtAst import (
    AlgStmt,
    AmbigApplyFunc,
    ApplyFunc,
    ExpOp,
    Factorial,
    MultOp,
    Percent,
    Permille,
    SubscriptOp,
)
from lmat_cas_client.compiling.antlr.ast.ast_comparer import AExprComparer
from lmat_cas_client.compiling.antlr.ast.AstNode import AstNode, visit_children
from lmat_cas_client.compiling.antlr.definitions.definition_store import DefinitionStore
from lmat_cas_client.compiling.antlr.definitions.resolve_context import ResolveContext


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


class Evaluator(ABC):
    @abstractmethod
    def make_comparer(self, definition_store: DefinitionStore) -> AExprComparer:
        pass

    def evaluate(
        self, algebraic_statement: AlgStmt, definition_store: DefinitionStore
    ) -> Any:
        return self._evaluate(
            self.resolve_ambiguous_calls(algebraic_statement, definition_store)[0],
            definition_store,
        )

    # TODO: IN DA FUTURE, this should just be a separate evaluator / transformer / whatever...
    # but this stays here just to get stuff working
    def resolve_ambiguous_calls(
        self, expr: AlgStmt, definition_store: DefinitionStore
    ) -> tuple[AlgStmt, AmbigCallResolution]:
        """
        Given an AlgStmt AST and a Scope which it should be transformed in,
        this function recursively resolves all AmbigApplyFunc nodes in the AST.
        """
        match expr:
            # handle case where we actually need to resolve an ambiguity.
            case AmbigApplyFunc(ctx, ApplyFunc(operand=func, args=args)):
                resolve_context = ResolveContext.try_create_from_expr(
                    expr.apply_func_candidate
                )

                if (
                    resolve_context is not None
                    and len(resolve_context.parameters) >= 1
                    and definition_store.find_first_matching_definition(
                        resolve_context, self.make_comparer(definition_store)
                    )
                    is not None
                ):
                    return (
                        ApplyFunc(ctx, func, args),
                        AmbigCallResolution.BubbleUp,
                    )

                # the func expr could not be resolved to a function definition,
                # so it is resolved to a multipication instead.
                # i.e. (1 + 1)(x) becomes (1 + 1) * x and f(x) becomes f * x
                assert len(args) == 1
                return (MultOp(ctx, func, args[0]), AmbigCallResolution.ImplicitMult)

            # handle case where a postfix operator is appled to an ambiguous expression.
            # the operator should be applied to the right most side of a potential multiplication resolution.
            # e.x.
            # f(x)_i
            # ImplicitMult -> f * (x)_i
            # BubbleUp -> (f(x))_i
            case (
                ExpOp(_, val, _)
                | SubscriptOp(_, val, _)
                | Factorial(_, val)
                | Percent(_, val)
                | Permille(_, val)
            ):
                # select which field we need to pick the AmbigCallResolution from.
                # e.g. in ExpOp its base, as this is the field which is ambiguous (e.g. f(x)^y is ambig where as y^{f(x)} is not )
                match expr:
                    case ExpOp():
                        ambig_field = attrs.fields(ExpOp).base
                    case SubscriptOp():
                        ambig_field = attrs.fields(SubscriptOp).val
                    case Factorial() | Percent() | Permille():
                        ambig_field = attrs.fields(type(expr)).operand

                # resolve ambiguity and keep the resolution enum
                unambig_val, strat = self.resolve_ambiguous_calls(val, definition_store)
                assert isinstance(unambig_val, AlgStmt)

                # resolve ambiguities in the rest of the expr
                unambig_expr = visit_children(
                    expr,
                    lambda c: self.resolve_ambiguous_calls(c, definition_store)[0],
                    {ambig_field},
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
                        assert isinstance(unambig_val, MultOp)
                        return (
                            MultOp(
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
                    visit_children(
                        node,
                        lambda c: self.resolve_ambiguous_calls(c, definition_store)[0],
                    ),
                    AmbigCallResolution.BubbleUp,
                )

    @abstractmethod
    def evaluate(
        self, algebraic_statement: AlgStmt, definition_store: DefinitionStore
    ) -> Any:
        pass
