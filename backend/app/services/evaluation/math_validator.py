from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Dict, Optional

import sympy as sp
from sympy.parsing.sympy_parser import (
    convert_xor,
    implicit_multiplication_application,
    parse_expr,
    standard_transformations,
)

# Strictly allow-listed mathematical functions and constants; NEVER use eval/exec.
SAFE_SYMPY_LOCALS: Dict[str, Any] = {
    "sin": sp.sin,
    "cos": sp.cos,
    "tan": sp.tan,
    "cot": sp.cot,
    "sec": sp.sec,
    "csc": sp.csc,
    "asin": sp.asin,
    "acos": sp.acos,
    "atan": sp.atan,
    "sinh": sp.sinh,
    "cosh": sp.cosh,
    "tanh": sp.tanh,
    "log": sp.log,
    "ln": sp.log,
    "exp": sp.exp,
    "sqrt": sp.sqrt,
    "Abs": sp.Abs,
    "abs": sp.Abs,
    "pi": sp.pi,
    "e": sp.E,
    "E": sp.E,
    "oo": sp.oo,
    "inf": sp.oo,
    "I": sp.I,
    "Derivative": sp.Derivative,
    "Integral": sp.Integral,
    "diff": sp.diff,
    "integrate": sp.integrate,
}

# Reject dangerous tokens before parsing
FORBIDDEN_PATTERN = re.compile(r"(__|import|eval|exec|open|os\.|sys\.|subprocess|lambda|class|getattr|setattr)", re.IGNORECASE)

TRANSFORMATIONS = standard_transformations + (implicit_multiplication_application, convert_xor)


@dataclass
class MathValidationResult:
    valid: bool
    equivalent: Optional[bool]
    reason: str
    needs_review: bool = False
    simplified_expected: Optional[str] = None
    simplified_student: Optional[str] = None


def _latex_to_sympy_friendly(expr_str: str) -> str:
    """Convert common LaTeX math constructs into restricted SymPy-parseable syntax."""
    s = expr_str.strip()
    s = s.replace("$", "").replace("\\left", "").replace("\\right", "")
    s = s.replace("\\cdot", "*").replace("\\times", "*")
    s = re.sub(r"\\frac\{([^{}]+)\}\{([^{}]+)\}", r"((\1)/(\2))", s)
    s = re.sub(r"\\sqrt\{([^{}]+)\}", r"sqrt(\1)", s)
    s = s.replace("\\pi", "pi").replace("\\infty", "oo")
    for fn in ("sin", "cos", "tan", "sec", "csc", "cot", "log", "ln", "exp"):
        s = s.replace(f"\\{fn}", fn)
    s = s.replace("{", "(").replace("}", ")")
    # Strip trailing constant of integration "+ C" or "+ c" when comparing antiderivatives
    return s


def safe_parse_math(expr_str: str) -> sp.Expr:
    """Parse a mathematical expression using restricted SymPy parsing without arbitrary code execution."""
    if not expr_str or len(expr_str) > 400:
        raise ValueError("Expression is empty or exceeds maximum safe length.")
    if FORBIDDEN_PATTERN.search(expr_str):
        raise ValueError("Expression contains forbidden tokens.")

    cleaned = _latex_to_sympy_friendly(expr_str)
    # Remove LHS like "y =" or "I =" if present
    if "=" in cleaned and cleaned.count("=") == 1:
        cleaned = cleaned.split("=", 1)[1].strip()

    return parse_expr(cleaned, local_dict=SAFE_SYMPY_LOCALS, transformations=TRANSFORMATIONS, evaluate=True)


def check_algebraic_equivalence(
    expected_expr_str: str,
    student_expr_str: str,
    ignore_integration_constant: bool = False,
) -> MathValidationResult:
    """Check whether two mathematical expressions are algebraically/symbolically equivalent."""
    try:
        expected = safe_parse_math(expected_expr_str)
        student = safe_parse_math(student_expr_str)
    except Exception as exc:
        return MathValidationResult(
            valid=False,
            equivalent=None,
            reason=f"Could not reliably parse expression with SymPy: {exc}",
            needs_review=True,
        )

    try:
        diff_expr = sp.simplify(expected - student)
        if diff_expr == 0:
            return MathValidationResult(
                valid=True,
                equivalent=True,
                reason="Expressions are symbolically equivalent.",
                needs_review=False,
                simplified_expected=str(sp.simplify(expected)),
                simplified_student=str(sp.simplify(student)),
            )

        # For indefinite integrals, difference may be a constant (e.g. C or C1 - C2)
        if ignore_integration_constant:
            free_vars = diff_expr.free_symbols
            c_symbols = {s for s in free_vars if s.name.lower() in ("c", "k")}
            remaining_vars = free_vars - c_symbols
            # If derivative of difference w.r.t. all non-constant variables is 0, they differ only by a constant
            if remaining_vars and all(sp.simplify(sp.diff(diff_expr, v)) == 0 for v in remaining_vars):
                return MathValidationResult(
                    valid=True,
                    equivalent=True,
                    reason="Antiderivatives match up to a constant of integration.",
                    needs_review=False,
                    simplified_expected=str(sp.simplify(expected)),
                    simplified_student=str(sp.simplify(student)),
                )
            if not remaining_vars and c_symbols:
                return MathValidationResult(
                    valid=True,
                    equivalent=True,
                    reason="Expressions match up to constant of integration.",
                    needs_review=False,
                )

        # Numerical spot check for expressions that simplify slowly (e.g. trig identities)
        if diff_expr.is_number:
            is_zero = abs(complex(diff_expr.evalf())) < 1e-7
            return MathValidationResult(
                valid=True,
                equivalent=is_zero,
                reason="Numerical evaluation completed." if is_zero else f"Numerical mismatch: difference is {diff_expr.evalf()}",
                needs_review=False,
                simplified_expected=str(expected),
                simplified_student=str(student),
            )

        return MathValidationResult(
            valid=True,
            equivalent=False,
            reason="Expressions are not symbolically equivalent.",
            needs_review=False,
            simplified_expected=str(sp.simplify(expected)),
            simplified_student=str(sp.simplify(student)),
        )
    except Exception as exc:
        return MathValidationResult(
            valid=False,
            equivalent=None,
            reason=f"SymPy equivalence check raised an error: {exc}",
            needs_review=True,
        )


def verify_derivative(func_str: str, wrt_var: str, student_derivative_str: str) -> MathValidationResult:
    try:
        var = sp.Symbol(wrt_var)
        func = safe_parse_math(func_str)
        expected_deriv = sp.diff(func, var)
        return check_algebraic_equivalence(str(expected_deriv), student_derivative_str)
    except Exception as exc:
        return MathValidationResult(valid=False, equivalent=None, reason=f"Derivative check failed: {exc}", needs_review=True)


def verify_integral(integrand_str: str, wrt_var: str, student_integral_str: str) -> MathValidationResult:
    try:
        var = sp.Symbol(wrt_var)
        integrand = safe_parse_math(integrand_str)
        expected_int = sp.integrate(integrand, var)
        return check_algebraic_equivalence(str(expected_int), student_integral_str, ignore_integration_constant=True)
    except Exception as exc:
        return MathValidationResult(valid=False, equivalent=None, reason=f"Integral check failed: {exc}", needs_review=True)
