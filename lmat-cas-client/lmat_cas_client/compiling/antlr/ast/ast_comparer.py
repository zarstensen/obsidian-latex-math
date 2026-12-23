from abc import ABC, abstractmethod

from .AlgStmtAst import AExpr


class AExprComparer(ABC):
	@abstractmethod
	def is_equal(self, left: AExpr, right: AExpr) -> bool:
		pass
