"""
接口场景（Flow）测试：

- 一个场景 = 一条 pytest 用例（Allure 中一个用例）
- 场景包含多步接口调用，每步可从上一步的响应中提取变量作为入参
- 场景数据来源：testdata/testdata_flows.yaml
- 忽略配置：ignore_flows.yaml（按 flow.id 控制是否执行）
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

import allure
import pytest
import yaml

from config import BASE_URL, COMMON_HEADERS, http_request
from logger import get_logger
from template_utils import build_time_context, render_template
from test_generator import _get_response_schema  # 复用响应体结构配置
from validators import validate_response_structure


# 接口文档目录或单文件（与 test_apis_demo 一致）
SPECS_PATH = Path(__file__).resolve().parent.parent / "specs"
FLOW_DATA_PATH = Path(__file__).resolve().parent.parent / "testdata" / "testdata_flows.yaml"
IGNORE_FLOW_PATH = Path(__file__).resolve().parent.parent / "ignore_flows.yaml"
logger = get_logger("flow_apis")


def _load_flows() -> List[Dict[str, Any]]:
    """加载场景定义列表。"""
    if not FLOW_DATA_PATH.exists():
        return []
    raw = FLOW_DATA_PATH.read_text(encoding="utf-8")
    data = yaml.safe_load(raw) or []
    if not isinstance(data, list):
        return []
    flows: List[Dict[str, Any]] = []
    for flow in data:
        if isinstance(flow, dict) and flow.get("steps"):
            flows.append(flow)
    return flows


def _load_ignored_flows() -> set:
    """加载 ignore_flows.yaml 中配置的不执行场景 id。"""
    if not IGNORE_FLOW_PATH.exists():
        return set()
    raw = IGNORE_FLOW_PATH.read_text(encoding="utf-8")
    data = yaml.safe_load(raw) or {}
    flows = data.get("flows") or []
    return {str(f).strip() for f in flows if isinstance(f, str) and f.strip()}


def _get_by_path(data: Any, path: str) -> Any:
    """
    根据简单 JSON 路径从 data 中取值。
    路径形式如：data.id / data.items.0.uuid
    """
    if not path:
        return None
    parts = str(path).split(".")
    cur = data
    for p in parts:
        if cur is None:
            return None
        if isinstance(cur, dict):
            cur = cur.get(p)
        elif isinstance(cur, list):
            if not p.isdigit():
                return None
            idx = int(p)
            if idx < 0 or idx >= len(cur):
                return None
            cur = cur[idx]
        else:
            return None
    return cur


def _extract_vars(body: Dict[str, Any], extract_conf: Dict[str, str], context: Dict[str, Any]) -> None:
    """按 extract 配置从响应体中提取变量写入 context。"""
    if not extract_conf:
        return
    for var_name, json_path in extract_conf.items():
        if not var_name or not json_path:
            continue
        value = _get_by_path(body, json_path)
        context[var_name] = value


def _run_one_flow(flow: Dict[str, Any]) -> None:
    """执行单个场景：按 steps 顺序发请求，做校验与变量提取。"""
    # 内置变量：秒级时间戳，供 testdata 中使用（如 {{ now_ts }} / {{ now_minus_30d_ts }}）
    context: Dict[str, Any] = build_time_context()
    steps: List[Dict[str, Any]] = flow.get("steps") or []

    for idx, step in enumerate(steps, start=1):
        name = step.get("name") or f"step_{idx}"
        method = (step.get("method") or "GET").upper()
        path = step.get("path") or ""
        url = BASE_URL.rstrip("/") + path
        headers = {**COMMON_HEADERS, **(step.get("headers") or {})}
        params = render_template(step.get("params") or {}, context)
        json_body = render_template(step.get("json", None), context)

        logger.info(
            "FLOW %s - STEP %s: %s %s params=%s json=%s",
            flow.get("id"),
            name,
            method,
            url,
            params,
            json_body,
        )

        with allure.step(f"{name} | {method} {path}"):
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

            resp = http_request(
                method,
                url,
                headers=headers,
                params=params,
                json=json_body,
                timeout=10,
            )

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

        expect_conf = step.get("expect") or {}
        expected_status = expect_conf.get("status_code", 200)
        assert resp.status_code == expected_status, (
            f"{flow.get('name')} - {name} 响应码异常: {resp.status_code}, body={resp.text[:500]}"
        )

        if body is None:
            pytest.fail(f"{flow.get('name')} - {name} 响应非 JSON, body={resp.text[:300]}")

        # 通用业务 code 校验（默认 100，可通过 expect.code 覆盖）
        expected_code = expect_conf.get("code", 100)
        actual_code = body.get("code")
        assert actual_code == expected_code, (
            f"{flow.get('name')} - {name} code 异常: 实际 {actual_code}, 期望 {expected_code}, body={str(body)[:300]}"
        )

        # 响应结构校验：复用单接口的配置逻辑
        schema = _get_response_schema(path)
        ok, err = validate_response_structure(
            body,
            required=schema.get("required"),
            optional=schema.get("optional"),
            data_required=schema.get("data_required"),
            data_optional=schema.get("data_optional"),
        )
        assert ok, f"{flow.get('name')} - {name} 响应体结构校验失败: {err}"

        # 额外：响应体包含某些字符串的校验（支持单个字符串或字符串列表）
        body_contains = expect_conf.get("body_contains")
        if body_contains:
            if isinstance(body_contains, str):
                body_contains = [body_contains]
            for sub in body_contains:
                assert sub in resp.text, f"{flow.get('name')} - {name} 响应未包含期望内容: {sub}"

        # 变量提取：写入 context，供后续步骤使用
        extract_conf = step.get("extract") or {}
        _extract_vars(body, extract_conf, context)


_ALL_FLOWS = _load_flows()
_IGNORED_FLOW_IDS = _load_ignored_flows()


@allure.epic("接口自动化")
@allure.feature("接口场景流转")
@pytest.mark.flows
@pytest.mark.parametrize("flow", _ALL_FLOWS, ids=lambda f: f.get("id", "flow"))
def test_api_flow(flow: Dict[str, Any]) -> None:
    """
    场景用例：按 testdata_flows.yaml 描述的 steps 顺序执行，支持前后步骤之间的数据依赖。
    """
    flow_id = flow.get("id") or "flow"
    flow_name = flow.get("name") or flow_id
    module_name = flow.get("module") or "未分类"

    if flow_id in _IGNORED_FLOW_IDS:
        pytest.skip("已在 ignore_flows.yaml 中配置为不执行该场景")

    # Allure 维度：Suite = 模块名，Feature 已固定为“接口场景流转”，Title = 场景名称
    allure.dynamic.suite(module_name)
    allure.dynamic.title(flow_name)
    allure.dynamic.description(f"场景 ID: {flow_id}\\n模块: {module_name}")

    if not _ALL_FLOWS:
        pytest.skip("未加载到任何场景，请检查 testdata_flows.yaml")

    _run_one_flow(flow)

