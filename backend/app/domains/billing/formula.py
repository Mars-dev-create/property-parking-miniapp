"""物业费自定义公式的解析与求值。

只支持白名单变量、四则运算和括号，使用 Decimal 计算；不使用 eval/exec，
避免任意代码执行。金额换算成“分”由调用方决定，这里保持 Decimal 精度。
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

ALLOWED_VARIABLES: frozenset[str] = frozenset(
    {
        "area",  # 户号建筑面积（rooms.area_sqm）
        "unit_price",  # 单价，由请求体传入
        "months",  # 计费月数
        "fixed",  # 固定附加金额
        "shared",  # 公摊金额
        "residents",  # 居住人数（rooms.resident_count，未登记按 0）
        "vehicles",  # 该户有效车辆数（room_vehicle_bindings）
    }
)
MAX_EXPRESSION_LENGTH = 500
MAX_DEPTH = 20


class FormulaError(ValueError):
    """公式非法或无法求值时抛出。"""


@dataclass(frozen=True)
class _Token:
    kind: str
    value: str
    position: int


def _tokenize(expression: str) -> list[_Token]:
    if not expression.strip():
        raise FormulaError("公式不能为空")
    if len(expression) > MAX_EXPRESSION_LENGTH:
        raise FormulaError(f"公式长度不能超过 {MAX_EXPRESSION_LENGTH} 个字符")

    tokens: list[_Token] = []
    index = 0
    while index < len(expression):
        char = expression[index]
        if char.isspace():
            index += 1
            continue
        if char in "+-*/()":
            tokens.append(_Token(char, char, index))
            index += 1
            continue
        if char.isdigit() or char == ".":
            start = index
            seen_dot = False
            while index < len(expression) and (
                expression[index].isdigit() or expression[index] == "."
            ):
                if expression[index] == ".":
                    if seen_dot:
                        raise FormulaError(f"小数点重复（位置 {index + 1}）")
                    seen_dot = True
                index += 1
            literal = expression[start:index]
            if literal == ".":
                raise FormulaError(f"数字格式不正确（位置 {start + 1}）")
            tokens.append(_Token("number", literal, start))
            continue
        if char.isalpha() or char == "_":
            start = index
            while index < len(expression) and (
                expression[index].isalnum() or expression[index] == "_"
            ):
                index += 1
            name = expression[start:index]
            if name not in ALLOWED_VARIABLES:
                allowed = "、".join(sorted(ALLOWED_VARIABLES))
                raise FormulaError(f"不支持的变量 {name}（位置 {start + 1}），可用变量：{allowed}")
            tokens.append(_Token("variable", name, start))
            continue
        raise FormulaError(f"不支持的字符 {char!r}（位置 {index + 1}）")
    if not tokens:
        raise FormulaError("公式不能为空")
    return tokens


class _Parser:
    def __init__(self, tokens: list[_Token], values: dict[str, Decimal]) -> None:
        self._tokens = tokens
        self._values = values
        self._index = 0
        self._depth = 0

    def parse(self) -> Decimal:
        result = self._expression()
        if self._index != len(self._tokens):
            token = self._tokens[self._index]
            raise FormulaError(f"多余的内容（位置 {token.position + 1}）")
        return result

    def _peek(self) -> _Token | None:
        if self._index >= len(self._tokens):
            return None
        return self._tokens[self._index]

    def _expression(self) -> Decimal:
        value = self._term()
        while True:
            token = self._peek()
            if token is None or token.kind not in ("+", "-"):
                return value
            self._index += 1
            right = self._term()
            value = value + right if token.kind == "+" else value - right

    def _term(self) -> Decimal:
        value = self._factor()
        while True:
            token = self._peek()
            if token is None or token.kind not in ("*", "/"):
                return value
            self._index += 1
            right = self._factor()
            if token.kind == "*":
                value = value * right
            else:
                if right == 0:
                    raise FormulaError("公式出现除以 0")
                value = value / right

    def _factor(self) -> Decimal:
        token = self._peek()
        if token is None:
            raise FormulaError("公式不完整")
        if token.kind in ("+", "-"):
            self._index += 1
            value = self._factor()
            return -value if token.kind == "-" else value
        if token.kind == "(":
            self._depth += 1
            if self._depth > MAX_DEPTH:
                raise FormulaError(f"括号嵌套不能超过 {MAX_DEPTH} 层")
            self._index += 1
            value = self._expression()
            closing = self._peek()
            if closing is None or closing.kind != ")":
                raise FormulaError(f"缺少右括号（位置 {token.position + 1}）")
            self._index += 1
            self._depth -= 1
            return value
        if token.kind == "number":
            self._index += 1
            try:
                return Decimal(token.value)
            except InvalidOperation as error:  # pragma: no cover - 词法已限制
                raise FormulaError(f"数字格式不正确（位置 {token.position + 1}）") from error
        if token.kind == "variable":
            self._index += 1
            value = self._values.get(token.value)
            if value is None:
                raise FormulaError(f"变量 {token.value} 没有取值")
            return value
        raise FormulaError(f"公式不完整（位置 {token.position + 1}）")


def evaluate_formula(expression: str, values: dict[str, Decimal]) -> Decimal:
    """按给定变量计算表达式，返回未取整的 Decimal 结果。"""

    tokens = _tokenize(expression)
    unknown = set(values) - ALLOWED_VARIABLES
    if unknown:
        raise FormulaError(f"不支持的变量：{', '.join(sorted(unknown))}")
    return _Parser(tokens, values).parse()


def validate_formula(expression: str) -> None:
    """只校验语法和变量，不要求真实取值。"""

    tokens = _tokenize(expression)
    _Parser(tokens, {name: Decimal(1) for name in ALLOWED_VARIABLES}).parse()
