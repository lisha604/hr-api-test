"""
首页相关接口 Demo 测试。

- 每个接口对应一个独立的测试用例（一个 test_* 函数）。
- 校验 HTTP 状态码与响应体结构（必填字段及类型）。
- 集成 Allure：用例标题、步骤、请求/响应附件，便于报告查看。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, Any

import allure
import pytest

from config import BASE_URL, COMMON_HEADERS, http_request
from logger import get_logger
from spec_parser import parse_home_endpoints_from_md
from template_utils import build_time_context, render_template
from test_generator import build_smoke_cases
from validators import validate_response_structure


# 接口文档：可为单文件 specs/api.md 或目录 specs/（按模块拆分的多个 .md）
SPECS_PATH = Path(__file__).resolve().parent.parent / "specs"
logger = get_logger("home_apis")


def _load_home_demo_cases():
    """从接口文档（specs 目录或 api.md）解析全部模块，并构造基础用例。"""
    if not SPECS_PATH.exists():
        return []
    endpoints = parse_home_endpoints_from_md(str(SPECS_PATH), module_title=None)
    if not endpoints:
        return []
    return build_smoke_cases(endpoints)


def _run_one_case(case: Dict[str, Any]) -> None:
    """执行单条用例：发请求，校验状态码 / 响应体结构 / 关键字包含；请求与响应写入 Allure 附件。"""
    url = BASE_URL.rstrip("/") + case["path"]
    method = case["method"].upper()
    headers = {**COMMON_HEADERS, **(case.get("headers") or {})}

    # 渲染 testdata 中的动态变量（如 {{ now_ts }} / {{ now_minus_30d_ts }}）
    time_ctx = build_time_context()
    params = render_template(case.get("params") or {}, time_ctx)
    json_body = render_template(case.get("json", None), time_ctx)

    logger.info(
        "START case_id=%s name=%s %s %s params=%s json=%s",
        case["id"],
        case["name"],
        method,
        url,
        params,
        json_body,
    )

    with allure.step(f"请求 {method} {case['path']}"):
        request_info = {
            "method": method,
            "url": url,
            "headers": headers,
            "params": params,
            "json": json_body,
        }
        allure.attach(
            json.dumps(request_info, ensure_ascii=False, indent=2),
            name="请求",
            attachment_type=allure.attachment_type.JSON,
        )
        resp = http_request(method, url, headers=headers, params=params, json=json_body, timeout=10)

    logger.info(
        "RESP  case_id=%s name=%s status=%s body=%s",
        case["id"],
        case["name"],
        resp.status_code,
        resp.text[:500],
    )

    with allure.step("校验状态码与响应体"):
        try:
            body = resp.json()
            resp_attach = json.dumps(body, ensure_ascii=False, indent=2)
        except Exception:
            body = None
            resp_attach = resp.text
        allure.attach(
            resp_attach,
            name=f"响应 ({resp.status_code})",
            attachment_type=allure.attachment_type.JSON if body is not None else allure.attachment_type.TEXT,
        )

    expect_conf = case.get("expect") or {}
    expected_status = expect_conf.get("status_code", 200)
    assert resp.status_code == expected_status, (
        f"{case['name']} 响应码异常: {resp.status_code}, body={resp.text[:500]}"
    )

    if body is None:
        pytest.fail(f"{case['name']} 响应非 JSON, body={resp.text[:300]}")

    # 通用业务校验：大部分接口 code=100，可通过 case['expect'].code 覆盖
    expected_code = expect_conf.get("code", 100)
    actual_code = body.get("code")
    assert actual_code == expected_code, (
        f"{case['name']} code 异常: 实际 {actual_code}, 期望 {expected_code}, body={str(body)[:300]}"
    )

    schema = case.get("response_schema") or {}
    ok, err = validate_response_structure(
        body,
        required=schema.get("required"),
        optional=schema.get("optional"),
        data_required=schema.get("data_required"),
        data_optional=schema.get("data_optional"),
    )
    assert ok, f"{case['name']} 响应体结构校验失败: {err}"

    # 额外：响应体包含某些字符串的校验（支持单个字符串或字符串列表）
    body_contains = expect_conf.get("body_contains")
    if body_contains:
        if isinstance(body_contains, str):
            body_contains = [body_contains]
        for sub in body_contains:
            assert sub in resp.text, f"{case['name']} 响应未包含期望内容: {sub}"


# 为每个接口生成一个独立的测试函数，便于报告里“每个接口一个用例”
_HOME_CASES = _load_home_demo_cases()


@allure.epic("接口自动化")
@pytest.mark.home_demo
@pytest.mark.parametrize("case", _HOME_CASES, ids=lambda c: c["id"])
def test_home_api_single(case: Dict[str, Any]) -> None:
    """
    按 api.md 解析的接口：每个接口一条用例，报告中模块名与用例名动态来自文档（# 模块、## 用例名）。
    """
    # ignore_apis.yaml 中配置的模块/接口直接跳过
    if case.get("skip"):
        pytest.skip("已在 ignore_apis.yaml 中配置为不执行")

    # 按接口文档：每个模块一个 Suite，Feature 同模块，用例名 -> Title
    module_name = case.get("module_name") or "未分类"
    allure.dynamic.suite(module_name)
    allure.dynamic.feature(module_name)
    allure.dynamic.title(case.get("name") or case["id"])
    if case.get("path"):
        allure.dynamic.description(f"接口路径: {case['path']}\n方法: {case.get('method', 'GET')}")
    if not _HOME_CASES:
        pytest.skip("未解析到接口，请检查 api.md 路径与内容")
    _run_one_case(case)
