"""Calculator service — pure Python, offline, safe evaluation.

Expressions are evaluated with a restricted ``ast`` walker: only numbers,
+ - * / ** % parentheses, unary minus, and a small allow-list of math
functions are permitted. ``eval()`` on raw user input is NEVER used.
"""
from __future__ import annotations

import ast
import math
import operator
import re
from datetime import date, datetime, timedelta

# ---------------------------------------------------------- safe calculator
_BINOPS = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.Div: operator.truediv, ast.Mod: operator.mod, ast.Pow: operator.pow,
    ast.FloorDiv: operator.floordiv,
}
_UNARYOPS = {ast.UAdd: operator.pos, ast.USub: operator.neg}
_FUNCS = {
    "sqrt": math.sqrt, "abs": abs, "round": round,
    "sin": math.sin, "cos": math.cos, "tan": math.tan,
    "log": math.log10, "ln": math.log, "exp": math.exp,
    "floor": math.floor, "ceil": math.ceil,
}
_CONSTS = {"pi": math.pi, "e": math.e}


def _eval_node(node: ast.AST) -> float:
    if isinstance(node, ast.Expression):
        return _eval_node(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return float(node.value)
    if isinstance(node, ast.BinOp) and type(node.op) in _BINOPS:
        return _BINOPS[type(node.op)](_eval_node(node.left), _eval_node(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARYOPS:
        return _UNARYOPS[type(node.op)](_eval_node(node.operand))
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) \
            and node.func.id in _FUNCS and len(node.args) == 1 and not node.keywords:
        return _FUNCS[node.func.id](_eval_node(node.args[0]))
    if isinstance(node, ast.Name) and node.id in _CONSTS:
        return _CONSTS[node.id]
    raise ValueError("Unsupported expression.")


def safe_calculate(expression: str) -> float:
    """Evaluate an arithmetic expression safely. Raises ValueError on abuse."""
    expr = expression.strip().replace("^", "**").replace("×", "*").replace("÷", "/")
    if not expr or len(expr) > 200:
        raise ValueError("Expression is empty or too long.")
    if not re.fullmatch(r"[0-9+\-*/().% \ta-z]+", expr):
        raise ValueError("Invalid characters in expression.")
    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError as exc:
        raise ValueError(f"Invalid expression: {exc}") from exc
    try:
        return _eval_node(tree)
    except ZeroDivisionError as exc:
        raise ValueError("Division by zero.") from exc
    except (ValueError, OverflowError) as exc:
        raise ValueError(str(exc)) from exc


# -------------------------------------------------------------- percentage
def percentage(part: float, whole: float) -> float:
    """What percent is ``part`` of ``whole``."""
    if whole == 0:
        raise ValueError("Whole cannot be zero.")
    return part / whole * 100


def percent_of(percent: float, whole: float) -> float:
    """``percent``% of ``whole``."""
    return whole * percent / 100


def percent_change(old: float, new: float) -> float:
    if old == 0:
        raise ValueError("Old value cannot be zero.")
    return (new - old) / old * 100


# ------------------------------------------------------------------- age
def _parse_date(s: str) -> date:
    s = s.strip()
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    raise ValueError("Use date format YYYY-MM-DD, e.g. 2000-05-14.")


def age_calc(birthdate: str, on: date | None = None) -> dict:
    """Age in years/months/days plus total days lived."""
    born = _parse_date(birthdate)
    today = on or date.today()
    if born > today:
        raise ValueError("Birth date is in the future.")
    years = today.year - born.year - ((today.month, today.day) < (born.month, born.day))
    months = (today.year - born.year) * 12 + today.month - born.month
    if today.day < born.day:
        months -= 1
    total_days = (today - born).days
    return {"years": years, "months": months, "total_days": total_days,
            "birthdate": born.isoformat(), "today": today.isoformat()}


def bmi(weight_kg: float, height_cm: float) -> dict:
    """Body Mass Index with category."""
    if weight_kg <= 0 or height_cm <= 0:
        raise ValueError("Weight and height must be positive.")
    value = weight_kg / (height_cm / 100) ** 2
    if value < 18.5:
        cat = "Underweight"
    elif value < 25:
        cat = "Normal weight"
    elif value < 30:
        cat = "Overweight"
    else:
        cat = "Obese"
    return {"bmi": round(value, 2), "category": cat}


def date_diff(date1: str, date2: str) -> dict:
    d1, d2 = _parse_date(date1), _parse_date(date2)
    delta = abs((d2 - d1).days)
    return {"days": delta, "weeks": round(delta / 7, 1),
            "months": round(delta / 30.44, 1), "years": round(delta / 365.25, 2),
            "from": d1.isoformat(), "to": d2.isoformat()}


def time_calc(time1: str, time2: str) -> dict:
    """Difference between two HH:MM times (same day)."""
    def _parse(t: str) -> datetime:
        try:
            return datetime.strptime(t.strip(), "%H:%M")
        except ValueError as exc:
            raise ValueError("Use HH:MM format, e.g. 08:30.") from exc
    t1, t2 = _parse(time1), _parse(time2)
    diff = abs(t2 - t1)
    mins = int(diff.total_seconds() // 60)
    return {"hours": mins // 60, "minutes": mins % 60, "total_minutes": mins}


def days_calc(start_date: str, days: int) -> dict:
    """Add (or subtract) days from a date."""
    d = _parse_date(start_date)
    result = d + timedelta(days=days)
    return {"start": d.isoformat(), "days_added": days,
            "result": result.isoformat(), "weekday": result.strftime("%A")}


# ------------------------------------------------------------ unit converters
WEIGHT = {"kg": 1.0, "g": 0.001, "lb": 0.453592, "oz": 0.0283495, "ton": 1000.0}
LENGTH = {"m": 1.0, "km": 1000.0, "cm": 0.01, "mm": 0.001,
          "mile": 1609.34, "yard": 0.9144, "foot": 0.3048, "inch": 0.0254}
VOLUME = {"liter": 1.0, "l": 1.0, "ml": 0.001, "gallon": 3.78541,
          "cup": 0.236588, "m3": 1000.0}
_AREA_BASE = {"m2": 1.0, "km2": 1_000_000.0, "cm2": 0.0001, "hectare": 10_000.0,
              "acre": 4046.86, "ft2": 0.092903, "mile2": 2_589_988.0}

ALIASES = {
    "kilogram": "kg", "kilograms": "kg", "gram": "g", "grams": "g",
    "pound": "lb", "pounds": "lb", "ounce": "oz", "ounces": "oz",
    "kilometer": "km", "kilometers": "km", "meter": "m", "meters": "m",
    "centimeter": "cm", "centimeters": "cm", "millimeter": "mm",
    "miles": "mile", "feet": "foot", "inches": "inch",
    "litre": "liter", "litres": "liter", "liters": "liter",
    "milliliter": "ml", "milliliters": "ml", "millilitre": "ml",
    "gallons": "gallon", "cups": "cup", "sqm": "m2", "sqft": "ft2",
}


def _norm_unit(unit: str) -> str:
    u = unit.strip().lower()
    return ALIASES.get(u, u)


def convert(value: float, from_unit: str, to_unit: str, table: dict) -> float:
    f, t = _norm_unit(from_unit), _norm_unit(to_unit)
    if f not in table or t not in table:
        raise ValueError(f"Unknown unit. Available: {', '.join(sorted(table))}.")
    return value * table[f] / table[t]


def convert_temperature(value: float, from_unit: str, to_unit: str) -> float:
    f, t = _norm_unit(from_unit)[0].upper(), _norm_unit(to_unit)[0].upper()
    if f == t:
        return value
    to_c = {"C": lambda v: v, "F": lambda v: (v - 32) * 5 / 9,
            "K": lambda v: v - 273.15}
    from_c = {"C": lambda v: v, "F": lambda v: v * 9 / 5 + 32,
              "K": lambda v: v + 273.15}
    if f not in to_c or t not in from_c:
        raise ValueError("Temperature units: C, F or K.")
    return from_c[t](to_c[f](value))


def parse_conversion(text: str) -> tuple[float, str, str]:
    """Parse '5 km to miles' / '100 C to F' -> (5.0, 'km', 'miles')."""
    m = re.fullmatch(r"\s*(-?[\d.]+)\s+([A-Za-z0-9^2]+)\s+(?:to|in|->)\s+([A-Za-z0-9^2]+)\s*",
                     text, re.IGNORECASE)
    if not m:
        raise ValueError("Send like: 5 km to miles")
    return float(m.group(1)), m.group(2), m.group(3)


# ------------------------------------------------------------------ area
def area_calc(shape: str, *dims: float) -> dict:
    """Area of rectangle (w,h), circle (r), triangle (base,height), square (side)."""
    shape = shape.strip().lower()
    if shape == "rectangle" and len(dims) == 2:
        return {"shape": shape, "area": dims[0] * dims[1], "unit": "square units"}
    if shape == "square" and len(dims) == 1:
        return {"shape": shape, "area": dims[0] ** 2, "unit": "square units"}
    if shape == "circle" and len(dims) == 1:
        return {"shape": shape, "area": round(math.pi * dims[0] ** 2, 2), "unit": "square units"}
    if shape == "triangle" and len(dims) == 2:
        return {"shape": shape, "area": 0.5 * dims[0] * dims[1], "unit": "square units"}
    raise ValueError("Shapes: rectangle w h | square side | circle radius | triangle base height")


# --------------------------------------------------------------- interest
def interest_calc(principal: float, rate_pct: float, years: float,
                  compound: bool = False) -> dict:
    """Simple interest (default) or yearly compound interest."""
    if principal < 0 or years < 0:
        raise ValueError("Principal and years must not be negative.")
    if compound:
        total = principal * (1 + rate_pct / 100) ** years
    else:
        total = principal * (1 + rate_pct / 100 * years)
    return {"principal": principal, "rate_pct": rate_pct, "years": years,
            "compound": compound, "interest": round(total - principal, 2),
            "total": round(total, 2)}


# --------------------------------------------------------- equation solver
def solve_equation(equation: str) -> dict:
    """Solve linear ax+b=0 (e.g. 2x+6=0) or quadratic ax^2+bx+c=0
    (e.g. x^2-5x+6=0). Coefficients may be written with or without '*'.
    """
    eq = equation.replace(" ", "").replace("**", "^").replace("X", "x")
    if "=" not in eq:
        raise ValueError("Send an equation with '=', e.g. 2x+6=0")
    left, _, right = eq.partition("=")
    try:
        rhs = float(right) if right else 0.0
    except ValueError as exc:
        raise ValueError("Right side must be a number.") from exc

    def _coef(expr: str, power: str) -> float:
        """Coefficient of x^power in a simple polynomial string."""
        total = 0.0
        expr = expr.replace("-", "+-")
        for term in expr.split("+"):
            if not term:
                continue
            if power in term:
                num = term.replace(power, "").replace("*", "")
                if num in ("", "+"):
                    num = "1"
                elif num == "-":
                    num = "-1"
                total += float(num)
        return total

    def _const(expr: str) -> float:
        total = 0.0
        expr = expr.replace("-", "+-")
        for term in expr.split("+"):
            if term and "x" not in term:
                total += float(term)
        return total

    a = _coef(left, "x^2")
    # Coefficient of plain x (terms with x but not x^2).
    b = 0.0
    tmp = left.replace("-", "+-")
    for term in tmp.split("+"):
        if term and "x" in term and "^" not in term:
            num = term.replace("x", "").replace("*", "")
            if num in ("", "+"):
                b += 1.0
            elif num == "-":
                b -= 1.0
            else:
                b += float(num)
    c = _const(left) - rhs

    if a != 0:
        disc = b * b - 4 * a * c
        if disc < 0:
            return {"type": "quadratic", "a": a, "b": b, "c": c,
                    "roots": [], "note": "No real roots (discriminant < 0)."}
        if disc == 0:
            return {"type": "quadratic", "a": a, "b": b, "c": c,
                    "roots": [round(-b / (2 * a), 4)]}
        sq = math.sqrt(disc)
        return {"type": "quadratic", "a": a, "b": b, "c": c,
                "roots": [round((-b + sq) / (2 * a), 4), round((-b - sq) / (2 * a), 4)]}
    if b != 0:
        return {"type": "linear", "a": b, "b": c, "roots": [round(-c / b, 4)]}
    raise ValueError("Could not parse equation. Try 2x+6=0 or x^2-5x+6=0")


# ---- Text-input wrappers used by handlers/tools_handler.py ----
# Handlers pass ONE text string (e.g. "70,175" or "5 km to miles");
# the core functions above take typed arguments. These wrappers parse it.

def _nums(text: str):
    return [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", str(text))]


def calculate(expression: str):
    return safe_calculate(expression)


def percentage_text(text: str):
    n = _nums(text)
    if len(n) < 2:
        raise ValueError("Send e.g. 20,200  (part, whole) or 20% of 200")
    if "%" in str(text) and "of" in str(text).lower():
        return percent_of(n[0], n[1])
    return percentage(n[0], n[1])


def age_calculator(text: str):
    return age_calc(str(text).strip().split(",")[0].strip())


def bmi_calculator(text: str):
    n = _nums(text)
    if len(n) < 2:
        raise ValueError("Send weight,height e.g. 70,175 (kg, cm).")
    return bmi(n[0], n[1])


def date_difference(text: str):
    parts = re.split(r"\s*,\s*|\s+to\s+", str(text).strip())
    if len(parts) < 2:
        raise ValueError("Send two dates e.g. 2020-01-01, 2026-01-01")
    return date_diff(parts[0], parts[1])


def time_calculator(text: str):
    parts = re.split(r"\s*,\s*|\s*-\s*", str(text).strip())
    if len(parts) < 2:
        raise ValueError("Send two times e.g. 08:30, 17:45")
    return time_calc(parts[0], parts[1])


def days_calculator(text: str):
    parts = [p.strip() for p in str(text).split(",")]
    if len(parts) < 2:
        raise ValueError("Send a date and days e.g. 2026-01-01, 30")
    return days_calc(parts[0], int(float(parts[1])))


def _convert_text(text: str, table):
    value, fu, tu = parse_conversion(text)
    if _norm_unit(fu)[0].upper() in "CFK" and _norm_unit(tu)[0].upper() in "CFK" and table is None:
        return convert_temperature(value, fu, tu)
    return convert(value, fu, tu, table)


def unit_converter(text: str):
    value, fu, tu = parse_conversion(text)
    f, t = _norm_unit(fu), _norm_unit(tu)
    if f[0].upper() in "CFK" and t[0].upper() in "CFK":
        return convert_temperature(value, fu, tu)
    for table in (WEIGHT, LENGTH, VOLUME, _AREA_BASE):
        if f in table and t in table:
            return convert(value, fu, tu, table)
    raise ValueError("Unknown units. Try e.g. 5 km to miles")


def weight_converter(text: str):
    value, fu, tu = parse_conversion(text)
    return convert(value, fu, tu, WEIGHT)


def length_converter(text: str):
    value, fu, tu = parse_conversion(text)
    return convert(value, fu, tu, LENGTH)


def temperature_converter(text: str):
    value, fu, tu = parse_conversion(text)
    return convert_temperature(value, fu, tu)


def volume_converter(text: str):
    value, fu, tu = parse_conversion(text)
    return convert(value, fu, tu, VOLUME)


def area_calculator(text: str):
    parts = str(text).strip().split()
    if len(parts) < 2:
        raise ValueError("Send e.g. rectangle 5 4 | circle 3 | square 4")
    return area_calc(parts[0], *[float(x) for x in parts[1:]])


def interest_calculator(text: str):
    n = _nums(text)
    if len(n) < 3:
        raise ValueError("Send principal,rate,years e.g. 1000,5,2")
    return interest_calc(n[0], n[1], n[2], compound=("compound" in str(text).lower()))
