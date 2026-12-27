# mypy: disable-error-code="arg-type"
import lmat_cas_client.math_lib.units.UnitDefinitions as units
from lmat_cas_client.command_handlers.ConvertUnitsHandler import *
from lmat_cas_client.command_handlers.EvalHandler import *
from lmat_cas_client.command_handlers.SolveHandler import *
from lmat_cas_client.compiling.Compiler import (
    LatexToCasExprCompiler,
    LatexToDefStoreCompiler,
)
from lmat_cas_client.math_lib.units.UnitUtils import auto_convert
from sympy import *


## Tests the unit conversions.
class TestUnitConversion:
    expr_compiler = LatexToCasExprCompiler()
    store_compiler = LatexToDefStoreCompiler()

    def test_single_term_to_derived_unit(self):
        handler = EvalHandler(self.expr_compiler, self.store_compiler)
        result = handler.handle({"expression": "{kg} * {m} / {s}^2", "environment": {}})

        assert result.sympy_expr == units.newton

    def test_single_term_to_base_units(self):
        handler = EvalHandler(self.expr_compiler, self.store_compiler)
        result = handler.handle({"expression": "{J} / {m} * {s}^2", "environment": {}})

        assert result.sympy_expr == units.kilogram * units.meter

    def test_multiple_terms(self):
        handler = EvalHandler(self.expr_compiler, self.store_compiler)
        result = handler.handle({
            "expression": "{J} / {m} * {s}^2 + {kg} * {m} / {s}^2",
            "environment": {},
        })

        assert result.sympy_expr == units.kilogram * units.meter + units.newton

    def test_explicit_conversion(self):
        handler = ConvertUnitsHandler(self.expr_compiler, self.store_compiler)
        result = handler.handle({
            "expression": "7.2 * {km} / {h}",
            "target_units": ["m", "s"],
            "environment": {},
        })

        assert result.sympy_expr == 2.0 * units.meter / units.second

        result = handler.handle({
            "expression": "10 {gee}",
            "target_units": ["m", "s"],
            "environment": {},
        })
        assert (
            result.sympy_expr - 98.06650 * units.meter / (units.seconds**2)
            < 1e-15 * units.meter / units.seconds**2
        )

    def test_solve_conversion(self):
        handler = SolveHandler(self.expr_compiler, self.store_compiler)
        result = handler.handle({
            "expression": "2 x = 50 {kg}",
            "environment": {},
            "symbols": ["x"],
        })

        assert result.solution == FiniteSet(25 * units.kilogram)

    def test_units_in_matrix(self):
        handler = EvalHandler(self.expr_compiler, self.store_compiler)
        result = handler.handle({
            "expression": r"""
                {km}
                \begin{bmatrix}
                1 {km} \\
                2 {s}/{km} \\
                3 {N}
                \end{bmatrix}
            """,
            "environment": {},
        })

        assert result.sympy_expr == Matrix([
            units.kilometer**2,
            2 * units.second,
            3000 * units.joule,
        ])

    def test_units_not_in_system(self):
        not_a_unit = symbols("NotAUnit")

        handler = EvalHandler(self.expr_compiler, self.store_compiler)
        result = handler.handle({"expression": "{NotAUnit}", "environment": {}})

        assert result.sympy_expr == not_a_unit

    def test_simplification(self):
        handler = EvalHandler(self.expr_compiler, self.store_compiler)
        result = handler.handle({"expression": r"\sqrt{ {s}^2 }", "environment": {}})

        assert result.sympy_expr == units.second

    def test_brace_units(self):
        handler = EvalHandler(self.expr_compiler, self.store_compiler)
        result = handler.handle({
            "expression": r"\frac{{kg}\,{m}^{2}}{{s}^2}",
            "environment": {},
        })
        assert result.sympy_expr == units.joule

    def test_physical_constants(self):
        handler = EvalHandler(self.expr_compiler, self.store_compiler)
        result = handler.handle({
            "expression": r"5 {gee} \cdot (10 {minutes})^2",
            "environment": {},
        })
        assert result.sympy_expr == 17651970.0 * units.meters

        handler = EvalHandler(self.expr_compiler, self.store_compiler)
        result = handler.handle({"expression": r"{R}", "environment": {}})
        assert simplify(
            result.sympy_expr
            - 8.31446
            * units.kg
            * units.m**2
            / (units.kelvin * units.mol * units.second**2)
        ) < 1e-4 * units.kg * units.m**2 / (units.kelvin * units.mol * units.second**2)

    def test_preprocessed_quantity_names(self):
        handler = EvalHandler(self.expr_compiler, self.store_compiler)
        result = handler.handle({
            "expression": r"{e_0} \cdot \frac{{\mu_0}}{{avogadro_{constant}}} + {\ohm}",
            "environment": {},
        })
        assert simplify(result.sympy_expr) == auto_convert(
            units.e0 * units.u0 / units.avogadro_constant + units.ohm
        )

    def test_custom_quanteties(self):
        handler = EvalHandler(self.expr_compiler, self.store_compiler)
        result = handler.handle({
            "expression": r"{m_p} \cdot 5.97863739847862 \cdot 10^{26}",
            "environment": {},
        })
        assert abs(simplify(result.sympy_expr) - 1 * units.kg) < 1e-13 * units.kg

    def test_cancel_units(self):
        handler = EvalHandler(self.expr_compiler, self.store_compiler)
        result = handler.handle({
            "expression": r"\frac{{J}{s}^2}{{kg}{m}^2}",
            "environment": {},
        })
        assert abs(simplify(result.sympy_expr) - 1) < 1e-13

    def test_multi_symbol_latex_units_issue_225(self):
        handler = EvalHandler(self.expr_compiler, self.store_compiler)

        result = handler.handle({
            "expression": r"\frac{10{V}}{100 {m \ohm}}",
            "environment": {},
        })
        assert result.sympy_expr == 100 * units.ampere
        assert result.getResponsePayload()[1]["evaluated_expression"] == r"100 \, {A}"

        result = handler.handle({
            "expression": r"10 {mV} / 1000 {\mu V}",
            "environment": {},
        })
        assert result.sympy_expr == 10

    def test_multi_symbol_latex_unit_siblings(self):
        handler = EvalHandler(self.expr_compiler, self.store_compiler)

        cases = [
            (r"\frac{5{V}}{1 {k\ohm}}", units.ampere / 200),
            (r"\frac{1{MV}}{1 {M\ohm}}", units.ampere),
            (r"\frac{1{\mu V}}{1 {\mu\ohm}}", units.ampere),
            (r"\frac{10{V}}{10 {\Omega}}", units.ampere),
            (r"\frac{10{V}}{100 {m \Omega}}", 100 * units.ampere),
            (r"\frac{1{k \Omega}}{1000 {\Omega}}", 1),
            (r"\frac{1{da \ohm}}{10 {\ohm}}", 1),
            (r"\frac{1000 {\mu m}}{1 {mm}}", 1),
            (r"\frac{1000 {\mu s}}{1 {ms}}", 1),
            (r"\frac{1000 {\mu A}}{1 {mA}}", 1),
            (r"1 {\mu F} \cdot 1 {M\Omega}", units.second),
            (r"\frac{1000 {\mu g}}{1 {mg}}", 1),
            (r"1 {\mu Hz} \cdot 1 {Ms}", 1),
            (r"\frac{1000 {\mu Pa}}{1 {mPa}}", 1),
            (r"\frac{{m \ohm}^2}{{\ohm}^2}", Rational(1, 1_000_000)),
            (r"\frac{{\mu V}^2}{{mV}^2}", Rational(1, 1_000_000)),
        ]

        for expression, expected in cases:
            result = handler.handle({"expression": expression, "environment": {}})
            assert result.sympy_expr == expected, expression

    def test_multi_symbol_latex_unit_formatting_and_conversion(self):
        eval_handler = EvalHandler(self.expr_compiler, self.store_compiler)
        conv_handler = ConvertUnitsHandler(self.expr_compiler, self.store_compiler)

        # Ensure LaTeX output preserves valid spacing after \mu (never {\muV}).
        mu_v = eval_handler.handle({"expression": r"1 {\mu V}", "environment": {}})
        assert mu_v.getResponsePayload()[1]["evaluated_expression"] == r"{\mu V}"

        conv_mu_v = conv_handler.handle({
            "expression": r"1 {V}",
            "target_units": [r"\mu V"],
            "environment": {},
        })
        assert conv_mu_v.getResponsePayload()[1]["evaluated_expression"] == (
            r"1000000 \, {\mu V}"
        )

        milliohm = UnitUtils.str_to_unit(r"m \ohm")
        assert milliohm is not None

        conv_m_ohm = conv_handler.handle({
            "expression": r"1 {\Omega}",
            "target_units": [r"m \ohm"],
            "environment": {},
        })
        assert conv_m_ohm.sympy_expr == 1000 * milliohm

    def test_multi_symbol_latex_units_with_variable_definitions(self):
        handler = EvalHandler(self.expr_compiler, self.store_compiler)
        milliohm = UnitUtils.str_to_unit(r"m \ohm")
        assert milliohm is not None

        result = handler.handle({
            "expression": r"\frac{10{V}}{100 {m \ohm}}",
            "environment": {"definitionsv2": [r"m := 5", r"V := 2"]},
        })
        assert result.sympy_expr == 100 * units.ampere

        # Defining a variable with the same name as a unit prefix must not be cyclic.
        result = handler.handle({
            "expression": r"m + 100 {m \ohm}",
            "environment": {"definitionsv2": [r"m := 100 {m \ohm}"]},
        })
        assert result.sympy_expr == 200 * milliohm

        # Delimited units inside function calls and non-NoUnitStrat slots resolve as units.
        result = handler.handle({
            "expression": r"\det({m \ohm})",
            "environment": {},
        })
        assert result.sympy_expr == milliohm

        result = handler.handle({
            "expression": r"m",
            "environment": {"definitionsv2": [r"m := \det({m \ohm})"]},
        })
        assert result.sympy_expr == milliohm

        result = handler.handle({
            "expression": r"m",
            "environment": {"definitionsv2": [r"m := \sum_{k=1}^{5} ({m \ohm})"]},
        })
        assert result.sympy_expr == 5 * milliohm

        result = handler.handle({
            "expression": r"m",
            "environment": {"definitionsv2": [r"m := \frac{\dd {m}}{\dd x}"]},
        })
        assert result.sympy_expr == 0

        result = handler.handle({
            "expression": r"\nabla({km} x)",
            "environment": {},
        })
        assert result.sympy_expr == Matrix([units.kilometer])
