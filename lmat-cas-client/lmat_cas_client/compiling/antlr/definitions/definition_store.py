from __future__ import annotations

from collections.abc import Iterable, Iterator

from lmat_cas_client.compiling.antlr.ast.ast_comparer import AExprComparer

from .definition import Definition
from .resolve_context import ResolveContext


class DefinitionStore:
    @staticmethod
    def empty() -> DefinitionStore:
        return DefinitionStore()

    def __init__(self, definitions: Iterable[Definition] | None = None):
        self.definitions = tuple(definitions) if definitions is not None else ()

    def find_first_matching_definition(
        self, resolve_context: ResolveContext, expr_comparer: AExprComparer
    ) -> Definition | None:

        match next(
            self._find_matching_definition_indices(resolve_context, expr_comparer), None
        ):
            case None:
                return None
            case index:
                return self.definitions[index]

    def remove_first_matching_definition(
        self, resolve_context: ResolveContext, expr_comparer: AExprComparer
    ) -> DefinitionStore:
        match next(
            self._find_matching_definition_indices(resolve_context, expr_comparer), None
        ):
            case None:
                return DefinitionStore(self.definitions)
            case index:
                return DefinitionStore(
                    self.definitions[:index] + self.definitions[index + 1 :]
                )

    def remove_all_matching_definitions(
        self, resolve_context: ResolveContext, expr_comparer: AExprComparer
    ) -> DefinitionStore:
        indexes_to_exclude = set(
            self._find_matching_definition_indices(resolve_context, expr_comparer)
        )

        return DefinitionStore(
            definition
            for index, definition in enumerate(self.definitions)
            if index not in indexes_to_exclude
        )

    def _find_matching_definition_indices(
        self, resolve_context: ResolveContext, expr_comparer: AExprComparer
    ) -> Iterator[int]:

        for index, definition in reversed(list(enumerate(self.definitions))):
            if definition.match(resolve_context, expr_comparer):
                yield index
