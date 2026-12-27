# mypy: disable-error-code="override"
from itertools import chain
from typing import Iterable, cast, override

from attr import frozen
from lark import Tree, v_args
from sympy import Symbol

from lmat_cas_client.compiling.definition.EmptyResolver import EmptyResolver
from lmat_cas_client.compiling.transforming.cas_expr.UndefinedAtomsTransformer import (
    SymbolStrat,
    UndefinedAtomsTransformer,
)
from lmat_cas_client.compiling.transforming.Ir import ir_strat
from lmat_cas_client.compiling.transforming.TransformerRunner import TransformerRunner
from lmat_cas_client.math_lib.units import UnitUtils


@frozen
class _SymbolSeq:
    symbols: tuple[Symbol, ...]


@frozen
class _Braced:
    content: Symbol | _SymbolSeq | set[Symbol]


def _unwrap_deps(
    item: Symbol | _SymbolSeq | _Braced | set[Symbol] | None,
) -> set[Symbol]:
    match item:
        case None:
            return set()
        case Symbol():
            return {item}
        case _SymbolSeq():
            return set(item.symbols)
        case _Braced():
            return _unwrap_deps(item.content)
        case set():
            return {e for e in item if isinstance(e, Symbol)}
        case _:
            return set()


def _resolve_braced_as_unit(braced: _Braced) -> set[Symbol]:
    match braced.content:
        case Symbol():
            if UnitUtils.symbols_to_unit((braced.content.name,)) is not None:
                return set()
            return {braced.content}
        case _SymbolSeq():
            if (
                UnitUtils.symbols_to_unit(tuple(s.name for s in braced.content.symbols))
                is not None
            ):
                return set()
            return set(braced.content.symbols)
        case _:
            return _unwrap_deps(braced.content)


_NO_UNIT_ARG_INDICES: dict[str, frozenset[int]] = {
    "exponentiation": frozenset({1}),
    "trig_function": frozenset({1, 2}),
    "frac": frozenset({0, 1}),
    "binom": frozenset({0, 1}),
    "sqrt": frozenset({1}),
    "conjugate": frozenset({0}),
    "log_implicit_base": frozenset({1, 2}),
    "log_explicit_base": frozenset({1, 2, 3}),
    "log_explicit_base_exponent_first": frozenset({1, 2, 3}),
    "exponential": frozenset({0, 1}),
    "factorial": frozenset({0}),
    "percent": frozenset({0}),
    "permille": frozenset({0}),
    "limit": frozenset({3}),
    "real_part": frozenset({0, 1}),
    "imaginary_part": frozenset({0, 1}),
    "argument": frozenset({0, 1}),
    "sign": frozenset({0, 1}),
    "diff_symbol_exponent": frozenset({1}),
    "derivative_symbols_first": frozenset({0, 2}),
    "derivative_func_first": frozenset({0}),
    "derivative_phys_symbols_first": frozenset({2}),
    "derivative_prime": frozenset({0}),
    "integral_lower_bound_first": frozenset({0, 1}),
    "integral_upper_bound_first": frozenset({0, 1}),
    "sum_start_iter_first": frozenset({3, 4}),
    "sum_end_iter_first": frozenset({0, 4}),
    "product_start_iter_first": frozenset({3, 4}),
    "product_end_iter_first": frozenset({0, 4}),
    "determinant": frozenset({0, 1}),
    "trace": frozenset({0, 1}),
    "adjugate": frozenset({0, 1}),
    "rref": frozenset({0, 1}),
    "unitvec": frozenset({0, 1}),
    "gradient": frozenset({0}),
    "hessian": frozenset({0}),
    "jacobian": frozenset({0}),
    "modulo": frozenset({0, 1}),
    "complement_indexing": frozenset({0}),
    "standard_indexing": frozenset({0}),
}


@v_args(inline=True)
class DependenciesTransformer(UndefinedAtomsTransformer):
    """
    Transforms an AST produced from latex_math_grammar.lark into a set of undefined symbol and function names present in the AST.
    This set of symbols and functions can be interpreted as the dependencies of the equation the AST represents.
    """

    def __init__(self):
        UndefinedAtomsTransformer.__init__(self, EmptyResolver())

    @override
    def transform(self, tree: Tree) -> set[str]:
        res: set[Symbol] | _SymbolSeq | _Braced | Symbol = super().transform(tree)
        match res:
            case _Braced():
                return {symbol.name for symbol in _resolve_braced_as_unit(res)}
            case _:
                return {symbol.name for symbol in _unwrap_deps(res)}

    @override
    def __default__(self, data, children, _meta) -> set[Symbol]:
        symbols: set[Symbol] = set()
        no_unit_indices = _NO_UNIT_ARG_INDICES.get(data, ())

        for i, child in enumerate(children):
            match child:
                case Symbol():
                    symbols.add(child)
                case _SymbolSeq():
                    symbols.update(child.symbols)
                case _Braced():
                    if i in no_unit_indices:
                        symbols.update(_unwrap_deps(child))
                    else:
                        symbols.update(_resolve_braced_as_unit(child))
                case set() if all(isinstance(e, Symbol) for e in child):
                    symbols.update(child)

        return symbols

    @override
    def combine_symbol(self, *symbols: Symbol) -> Symbol:
        return super().combine_symbol(*symbols).as_symbol().value

    def implicit_multiplication(
        self, *children: Symbol | _SymbolSeq | _Braced | set[Symbol]
    ) -> _SymbolSeq | set[Symbol]:
        if children and all(isinstance(child, Symbol) for child in children):
            return _SymbolSeq(cast(tuple[Symbol, ...], children))

        return self.__default__(None, children, None)

    @override
    def parenthesees_expression(
        self, content: Symbol | _SymbolSeq | _Braced | set[Symbol] | None = None
    ) -> Symbol | _SymbolSeq | set[Symbol]:
        match content:
            case None:
                return set()
            case _Braced():
                return _resolve_braced_as_unit(content)
            case _:
                return content

    @override
    def brackets_expression(
        self, content: Symbol | _SymbolSeq | _Braced | set[Symbol] | None = None
    ) -> Symbol | _SymbolSeq | set[Symbol]:
        match content:
            case None:
                return set()
            case _Braced():
                return _resolve_braced_as_unit(content)
            case _:
                return content

    @override
    def braces_expression(
        self, content: Symbol | _SymbolSeq | _Braced | set[Symbol] | None = None
    ) -> _Braced | set[Symbol]:
        match content:
            case None:
                return set()
            case Symbol() | _SymbolSeq():
                return _Braced(content)
            case _Braced():
                return _resolve_braced_as_unit(content)
            case _:
                return content

    @override
    @ir_strat(func_head=SymbolStrat)
    def maybe_function_application(
        self, func_name: Symbol, func_args: Iterable[Symbol]
    ) -> set[Symbol]:
        # include both the function itself, and all arguments to the function as dependencies.
        # e.g. f(x, 1, y) should produce { f, x, y }

        return set([func_name, *func_args])

    @v_args(inline=False)
    def list_of_expressions(
        self, expr_deps: Iterable[Symbol | _SymbolSeq | _Braced | set[Symbol]]
    ) -> set[Symbol]:
        # convert single symbols into an iterable so chain.from_iterable can work with them.
        # this happens when a symbol rule is the last rule in one of the expressions.
        return set(
            filter(
                lambda s: isinstance(s, Symbol),
                chain.from_iterable(
                    (
                        (
                            _resolve_braced_as_unit(expr_symbols)
                            if isinstance(expr_symbols, _Braced)
                            else expr_symbols.symbols
                            if isinstance(expr_symbols, _SymbolSeq)
                            else expr_symbols
                            if isinstance(expr_symbols, Iterable)
                            else [expr_symbols]
                        )
                        for expr_symbols in expr_deps
                    )
                ),
            )
        )


type DepsTransformer = TransformerRunner[[], set[str]]

dependencies_transformer_runner = TransformerRunner[[], set[str]](
    DependenciesTransformer
)

__all__ = ["dependencies_transformer_runner"]
