from decimal import Decimal

import pytest

from app.domains.billing.formula import FormulaError, evaluate_formula

VALUES = {
    "area": Decimal("89.50"),
    "unit_price": Decimal("2.30"),
    "months": Decimal("12"),
    "fixed": Decimal("300"),
    "shared": Decimal("15.5"),
}


def test_area_times_unit_price() -> None:
    assert evaluate_formula("area * unit_price", VALUES) == Decimal("205.85")


def test_precedence_and_parentheses() -> None:
    assert evaluate_formula("area * unit_price + fixed", VALUES) == Decimal("505.85")
    assert evaluate_formula("(area + shared) * unit_price", VALUES) == Decimal("241.50")
    assert evaluate_formula("fixed - area * 2", VALUES) == Decimal("121.00")


def test_decimal_arithmetic_has_no_float_drift() -> None:
    assert evaluate_formula("0.1 + 0.2", {}) == Decimal("0.3")


def test_unary_minus_and_months() -> None:
    assert evaluate_formula("-fixed + area * unit_price * months", VALUES) == Decimal("2170.20")


def test_division() -> None:
    assert evaluate_formula("fixed / months", VALUES) == Decimal("25")


def test_division_by_zero_is_rejected() -> None:
    with pytest.raises(FormulaError, match="除以 0"):
        evaluate_formula("fixed / 0", VALUES)


def test_unknown_variable_is_rejected() -> None:
    with pytest.raises(FormulaError, match="不支持的变量"):
        evaluate_formula("price * area", VALUES)


def test_unsupported_character_is_rejected() -> None:
    with pytest.raises(FormulaError, match="不支持的字符"):
        evaluate_formula("area ^ 2", VALUES)


def test_missing_closing_parenthesis() -> None:
    with pytest.raises(FormulaError, match="右括号"):
        evaluate_formula("(area + 1", VALUES)


def test_empty_expression_is_rejected() -> None:
    with pytest.raises(FormulaError, match="不能为空"):
        evaluate_formula("   ", VALUES)


def test_expression_length_limit() -> None:
    with pytest.raises(FormulaError, match="长度"):
        evaluate_formula("1+" * 300 + "1", {})


def test_nesting_limit() -> None:
    expression = "(" * 25 + "1" + ")" * 25
    with pytest.raises(FormulaError, match="嵌套"):
        evaluate_formula(expression, {})


def test_missing_variable_value() -> None:
    with pytest.raises(FormulaError, match="没有取值"):
        evaluate_formula("area * 2", {"unit_price": Decimal("1")})


# ---- residents / vehicles：按人、按车计费的扩展变量 ----


def test_residents_variable() -> None:
    """按人计费：每多一位住户加收固定金额。"""

    values = {**VALUES, "residents": Decimal("3")}
    assert evaluate_formula("area * unit_price + residents * 10", values) == Decimal("235.85")


def test_vehicles_variable() -> None:
    """按车计费：每辆车加收停车管理费。"""

    values = {**VALUES, "vehicles": Decimal("2")}
    assert evaluate_formula("area * unit_price + vehicles * 50", values) == Decimal("305.85")


def test_residents_and_vehicles_together() -> None:
    values = {
        **VALUES,
        "residents": Decimal("2"),
        "vehicles": Decimal("1"),
    }
    assert evaluate_formula(
        "area * unit_price + residents * 10 + vehicles * 50", values
    ) == Decimal("275.85")


def test_zero_residents_and_vehicles_are_valid() -> None:
    """未登记居住人数或没有车辆时按 0 计算，不应报缺值错误。"""

    values = {**VALUES, "residents": Decimal("0"), "vehicles": Decimal("0")}
    expression = "area * unit_price + residents * 10 + vehicles * 50"
    assert evaluate_formula(expression, values) == Decimal("205.85")


def test_all_allowed_variables_are_documented() -> None:
    """变量白名单必须与取值方使用的名称一致，避免公式能写但算不出值。"""

    from app.domains.billing.formula import ALLOWED_VARIABLES

    assert frozenset(
        {"area", "unit_price", "months", "fixed", "shared", "residents", "vehicles"}
    ) == ALLOWED_VARIABLES
