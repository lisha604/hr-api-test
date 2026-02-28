"""
根据解析得到的 ApiEndpoint 生成 pytest 可用的用例数据。

- 支持：每个接口多组测试数据（不同入参 / 期望），生成多条用例
- 每条用例包含：请求配置 + 响应体结构校验配置（response_schema）
"""

from __future__ import annotations

from pathlib import Path
from typing import List, Dict, Any

import yaml

from config import RUN_ONLY_APIS
from spec_parser import ApiEndpoint


# ========= 响应结构配置 =========

# 接口文档中未定义「返回数据」的接口：只校验 code 存在且为整数，避免与文档不一致导致误报
MINIMAL_RESPONSE_SCHEMA: Dict[str, Dict[str, Any]] = {
    "required": {"code": "integer"},
    "optional": {},
    "data_required": {},
    "data_optional": {},
}

# 按 path 配置响应体结构（必填/选填及类型）
RESPONSE_SCHEMA_BY_PATH: Dict[str, Dict[str, Any]] = {
    "/api/v1/home/info": {
        "required": {
            "code": "integer",
            "msg": "string",
            "reason": "string",
            "server_time": "integer",
            "data": "object",
        },
        "optional": {},
        "data_required": {"interview_days": "array", "interview_num": "integer"},
        "data_optional": {},
    },
    # 简历管理-简历详情：md 中无「返回数据」段落，用最小校验
    "/api/v1/resume/action": MINIMAL_RESPONSE_SCHEMA,
}

# 通用响应结构：仅校验顶层必填 code / msg
COMMON_RESPONSE_SCHEMA: Dict[str, Dict[str, Any]] = {
    "required": {"code": "integer", "msg": "string"},
    "optional": {"reason": "string", "server_time": "integer", "data": "object"},
    "data_required": {},
    "data_optional": {},
}


def _get_response_schema(path: str) -> Dict[str, Any]:
    """按 path 获取响应结构配置."""
    return RESPONSE_SCHEMA_BY_PATH.get(path, COMMON_RESPONSE_SCHEMA)


# ========= 测试数据配置（多组入参 & 场景） =========

# 单接口测试数据（按 path 或 method+path）
HOME_TESTDATA_FILE = Path(__file__).resolve().parent / "testdata" / "testdata_home.yaml"
# 场景测试数据：一串有依赖关系的接口步骤
FLOW_TESTDATA_FILE = Path(__file__).resolve().parent / "testdata" / "testdata_flows.yaml"
# 忽略文件：模块名 / 接口路径 / (方法+路径)，在此列表中的不执行
IGNORE_APIS_FILE = Path(__file__).resolve().parent / "ignore_apis.yaml"
# 仅跑文件：开关打开时，只跑此文件中配置的模块/接口（格式同 ignore_apis）
RUN_ONLY_APIS_FILE = Path(__file__).resolve().parent / "run_only_apis.yaml"


def _normalize_module_name(s: str) -> str:
    """统一模块名：去首尾空白、全角空格转半角，便于与 api.md 解析结果一致比对。"""
    if not s or not isinstance(s, str):
        return ""
    s = s.strip().replace("\u3000", " ").strip()
    return s


def _load_ignore_config() -> tuple:
    """
    加载 ignore_apis.yaml，返回 (ignore_modules_set, ignore_paths_set, ignore_api_keys_set)。

    - modules: 按模块名忽略（与 api.md 一级标题一致）
    - paths:   按接口路径忽略（不区分请求方法）
    - apis:    按「方法 + 路径」精确忽略，格式示例：'GET /api/v1/intern/address'
    """
    ignore_modules = set()
    ignore_paths = set()
    ignore_api_keys = set()
    if not IGNORE_APIS_FILE.exists():
        return ignore_modules, ignore_paths, ignore_api_keys
    raw = IGNORE_APIS_FILE.read_text(encoding="utf-8")
    data = yaml.safe_load(raw) or {}
    for name in data.get("modules") or []:
        if name and isinstance(name, str):
            n = _normalize_module_name(name)
            if n:
                ignore_modules.add(n)
    for path in data.get("paths") or []:
        if path and isinstance(path, str):
            ignore_paths.add(path.strip().rstrip("/"))

    # apis: 'METHOD /path' 形式的精确忽略
    for api in data.get("apis") or []:
        if not api or not isinstance(api, str):
            continue
        s = api.strip()
        if " " not in s:
            continue
        method_str, path_str = s.split(None, 1)
        method_up = (method_str or "").upper()
        path_norm = (path_str or "").strip().rstrip("/")
        if not method_up or not path_norm:
            continue
        key = f"{method_up} {path_norm}"
        ignore_api_keys.add(key)

    return ignore_modules, ignore_paths, ignore_api_keys


def _load_run_only_config() -> tuple:
    """
    加载 run_only_apis.yaml，返回 (modules_set, paths_set, apis_set)。
    格式与 ignore_apis 一致，用于“只跑这些”的白名单。
    """
    run_only_modules = set()
    run_only_paths = set()
    run_only_apis = set()
    if not RUN_ONLY_APIS_FILE.exists():
        return run_only_modules, run_only_paths, run_only_apis
    raw = RUN_ONLY_APIS_FILE.read_text(encoding="utf-8")
    data = yaml.safe_load(raw) or {}
    for name in data.get("modules") or []:
        if name and isinstance(name, str):
            n = _normalize_module_name(name)
            if n:
                run_only_modules.add(n)
    for path in data.get("paths") or []:
        if path and isinstance(path, str):
            run_only_paths.add(path.strip().rstrip("/"))
    for api in data.get("apis") or []:
        if not api or not isinstance(api, str):
            continue
        s = api.strip()
        if " " not in s:
            continue
        method_str, path_str = s.split(None, 1)
        method_up = (method_str or "").upper()
        path_norm = (path_str or "").strip().rstrip("/")
        if method_up and path_norm:
            run_only_apis.add(f"{method_up} {path_norm}")
    return run_only_modules, run_only_paths, run_only_apis


def _load_home_testdata() -> Dict[str, List[Dict[str, Any]]]:
    """
    从 YAML 加载首页相关接口的测试数据。

    YAML 示例（testdata_home.yaml）：

    "/api/v1/home/info":
      - id_suffix: default
        params: {}
        json: null
        expect:
          status_code: 200
      - id_suffix: invalid_param
        params:
          foo: bar
        json: null
        expect:
          status_code: 400
    """
    if not HOME_TESTDATA_FILE.exists():
        return {}
    raw = HOME_TESTDATA_FILE.read_text(encoding="utf-8")
    data = yaml.safe_load(raw) or {}

    """
    支持两种 key 写法：
    1) 仅路径："/api/v1/home/info"              -> 对该 path 下所有方法生效
    2) 方法+路径："GET /api/v1/intern/address" -> 仅对该方法+路径生效
    内部统一规范为：
    - 方法+路径：key = "METHOD /path"
    - 仅路径：   key = "/path"（不含方法）
    """
    result: Dict[str, List[Dict[str, Any]]] = {}
    for key, items in data.items():
        if not isinstance(items, list):
            continue
        key_str = str(key).strip()
        if " " in key_str:
            # 形如 "GET /api/v1/xxx"
            method_str, path_str = key_str.split(None, 1)
            method_up = (method_str or "").upper()
            path_norm = (path_str or "").strip().rstrip("/")
            canon_key = f"{method_up} {path_norm}"
        else:
            # 仅按路径
            path_norm = key_str.strip().rstrip("/")
            canon_key = path_norm
        result[canon_key] = items
    return result


def _load_flow_api_keys() -> set:
    """
    从场景数据文件中收集所有参与场景的接口唯一键：
    key = "METHOD /path" ，例如 "GET /api/v1/intern/address"。
    用于在单接口生成时排除这些接口，避免重复（场景里已覆盖）。
    """
    api_keys: set = set()
    if not FLOW_TESTDATA_FILE.exists():
        return api_keys
    raw = FLOW_TESTDATA_FILE.read_text(encoding="utf-8")
    flows = yaml.safe_load(raw) or []
    if not isinstance(flows, list):
        return api_keys
    for flow in flows:
        if not isinstance(flow, dict):
            continue
        steps = flow.get("steps") or []
        if not isinstance(steps, list):
            continue
        for step in steps:
            if not isinstance(step, dict):
                continue
            method = (step.get("method") or "GET").upper()
            path = (step.get("path") or "").strip().rstrip("/")
            if not path:
                continue
            key = f"{method} {path}"
            api_keys.add(key)
    return api_keys


def build_smoke_cases(endpoints: List[ApiEndpoint]) -> List[Dict[str, Any]]:
    """
    为每个接口生成用例列表（支持多组测试数据）。

    - 若 RUN_ONLY_APIS 开关打开，只保留 run_only_apis.yaml 中配置的模块/接口，再生成用例
    - 若 YAML 中为该 path 配置了多组测试数据，则每组生成一条用例
    - 若未配置，则为该接口生成一条默认用例（空参数，期望 200）
    - ignore_apis.yaml 中配置的模块名/接口路径对应的用例会标记 skip，运行时跳过
    """
    cases: List[Dict[str, Any]] = []
    home_testdata = _load_home_testdata()
    flow_api_keys = _load_flow_api_keys()
    ignore_modules, ignore_paths, ignore_api_keys = _load_ignore_config()

    # 开关打开时，只跑 run_only_apis.yaml 内的模块/接口（白名单）
    if RUN_ONLY_APIS:
        run_only_modules, run_only_paths, run_only_apis = _load_run_only_config()
        filtered: List[ApiEndpoint] = []
        for ep in endpoints:
            ep_path_norm = (ep.path or "").strip().rstrip("/")
            ep_key = f"{(ep.method or '').upper()} {ep_path_norm}"
            ep_module_norm = _normalize_module_name(ep.module_name or "")
            if ep_module_norm in run_only_modules or ep_path_norm in run_only_paths or ep_key in run_only_apis:
                filtered.append(ep)
        endpoints = filtered

    for ep in endpoints:
        schema = _get_response_schema(ep.path)
        ep_path_norm = (ep.path or "").strip().rstrip("/")
        ep_key = f"{(ep.method or '').upper()} {ep_path_norm}"

        # 若该接口已在场景用例中使用（flow_api_keys），则不再生成“单接口”用例，避免重复
        if ep_key in flow_api_keys:
            continue

        # 先按方法+路径精确匹配，再按路径匹配测试数据
        datasets = home_testdata.get(ep_key) or home_testdata.get(ep_path_norm)

        # 忽略文件：模块名、接口路径或方法+路径命中则跳过（模块名做统一规范化再比对）
        ep_module_norm = _normalize_module_name(ep.module_name or "")
        skip = (
            (ep_module_norm in ignore_modules)
            or (ep_path_norm in ignore_paths)
            or (ep_key in ignore_api_keys)
        )
        if not datasets:
            # 无测试数据时，生成一条默认用例
            case_id = f"{ep.path.replace('/', '_').strip('_')}_{ep.method}_default"
            cases.append(
                {
                    "id": case_id,
                    "name": ep.name,
                    "module_name": getattr(ep, "module_name", None) or "未分类",
                    "method": ep.method,
                    "path": ep.path,
                    "params": {},
                    "json": None,
                    "headers": {},
                    "expect": {"status_code": 200},
                    "response_schema": schema,
                    "skip": skip,
                }
            )
            continue

        # 为该接口的每一组测试数据生成一条用例
        for idx, ds in enumerate(datasets):
            suffix = ds.get("id_suffix") or f"case{idx+1}"
            case_id = f"{ep.path.replace('/', '_').strip('_')}_{ep.method}_{suffix}"
            cases.append(
                {
                    "id": case_id,
                    "name": f"{ep.name}-{suffix}",
                    "module_name": getattr(ep, "module_name", None) or "未分类",
                    "method": ep.method,
                    "path": ep.path,
                    "params": ds.get("params") or {},
                    "json": ds.get("json", None),
                    "headers": ds.get("headers") or {},
                    "expect": ds.get("expect") or {"status_code": 200},
                    "response_schema": schema,
                    "skip": skip,
                }
            )

    return cases


if __name__ == "__main__":
    # 简单自测：从 specs 目录或 api.md 解析并打印生成的用例
    from spec_parser import parse_home_endpoints_from_md

    specs_path = Path(__file__).resolve().parent / "specs"
    eps = parse_home_endpoints_from_md(str(specs_path))  # 解析全部模块
    for c in build_smoke_cases(eps):
        print(c)

