"""
响应体结构校验：校验 JSON 是否包含必填字段及类型是否符合预期。

支持：
- 顶层必填/选填字段及类型
- data 内必填/选填字段及类型（一层嵌套）
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

# 类型名到 Python 类型的映射（用于校验）
TYPE_MAP = {
    "integer": int,
    "int": int,
    "number": (int, float),
    "string": str,
    "str": str,
    "boolean": bool,
    "bool": bool,
    "object": dict,
    "dict": dict,
    "array": list,
    "list": list,
}


def _check_type(value: Any, type_name: str) -> bool:
    if type_name in TYPE_MAP:
        expected = TYPE_MAP[type_name]
        if isinstance(expected, tuple):
            return isinstance(value, expected)
        return isinstance(value, expected)
    return True  # 未知类型不校验


def validate_response_structure(
    body: Dict[str, Any],
    required: Optional[Dict[str, str]] = None,
    optional: Optional[Dict[str, str]] = None,
    data_required: Optional[Dict[str, str]] = None,
    data_optional: Optional[Dict[str, str]] = None,
) -> Tuple[bool, str]:
    """
    校验响应体结构。

    :param body: 响应 JSON（dict）
    :param required: 顶层必填字段及类型，如 {"code": "integer", "msg": "string"}
    :param optional: 顶层选填字段及类型
    :param data_required: data 内必填字段及类型（仅当 data 为 dict 时校验）
    :param data_optional: data 内选填字段及类型
    :return: (是否通过, 错误信息)
    """
    required = required or {}
    optional = optional or {}
    data_required = data_required or {}
    data_optional = data_optional or {}

    # 顶层必填
    for key, type_name in required.items():
        if key not in body:
            return False, f"响应缺少必填字段: {key}"
        if not _check_type(body[key], type_name):
            return False, f"字段 {key} 类型应为 {type_name}, 实际为 {type(body[key]).__name__}"

    # 顶层选填（若存在则校验类型）
    for key, type_name in optional.items():
        if key in body and not _check_type(body[key], type_name):
            return False, f"字段 {key} 类型应为 {type_name}"

    # data 内必填/选填
    if data_required or data_optional:
        if "data" not in body:
            if data_required:
                return False, "响应缺少必填字段: data"
            return True, ""
        data = body["data"]
        if not isinstance(data, dict):
            return True, ""  # data 非对象时不校验内部
        for key, type_name in data_required.items():
            if key not in data:
                return False, f"data 缺少必填字段: {key}"
            if not _check_type(data[key], type_name):
                return False, f"data.{key} 类型应为 {type_name}"
        for key, type_name in data_optional.items():
            if key in data and not _check_type(data[key], type_name):
                return False, f"data.{key} 类型应为 {type_name}"

    return True, ""
