"""
pytest 配置：

- 保证项目根目录在 sys.path 中，便于 tests 内 import config、spec_parser 等。
- 在测试会话开始时，自动调用登录接口获取最新 Cookie，并更新到 config.COMMON_HEADERS 中。
- Allure 报告：写入环境信息；每次运行前清空 report/allure-results，再写入本次结果。
"""

import shutil
import sys
import time
from pathlib import Path
from typing import Any

import pytest

# 项目根目录（api_test）
_root = Path(__file__).resolve().parent
if str(_root) not in sys.path:
    sys.path.insert(0, str(_root))


def pytest_configure(config: Any) -> None:
    """Allure 结果目录固定到项目根下 report/（与 tests 平级）；每次运行前清空该目录；报告中展示 BASE_URL。"""
    allure_dir = _root / "report" / "allure-results"
    if allure_dir.exists():
        shutil.rmtree(allure_dir)
    allure_dir.mkdir(parents=True, exist_ok=True)
    for opt_name in ("allure_report_dir", "alluredir"):
        if hasattr(config, "option") and hasattr(config.option, opt_name):
            setattr(config.option, opt_name, str(allure_dir))
            break
    try:
        import allure
        from config import BASE_URL
        allure.dynamic.environment(BASE_URL=BASE_URL)
    except Exception:
        pass


@pytest.fixture(scope="session", autouse=True)
def _init_auth_cookie() -> Any:
    """
    在整个 pytest 会话开始时运行一次：

    账号来源优先级：
    1. 显式传入（目前未使用）
    2. 环境变量 LOGIN_USERNAME / LOGIN_PASSWORD
    3. 代码中 auth_helper.LOGIN_USERNAME / LOGIN_PASSWORD 常量

    若以上都未配置，则不会强制报错，继续使用 config.COMMON_HEADERS 中已有的 Cookie。
    """
    from auth_helper import login_and_get_cookies, build_cookie_header
    from config import COMMON_HEADERS

    try:
        cookies = login_and_get_cookies(
            login_path="/api/v1/hr_users/login",
        )
    except ValueError:
        # 未配置账号密码时不强制失败，直接跳过自动登录逻辑
        print(
            "[pytest] 未配置登录账号密码（环境变量或 auth_helper.LOGIN_USERNAME / "
            "LOGIN_PASSWORD），将直接使用 config.COMMON_HEADERS 中已有的 Cookie。"
        )
        return

    cookie_header = build_cookie_header(cookies)
    COMMON_HEADERS["Cookie"] = cookie_header
    # 若 Cookie 里是 authorization=Token xxx，同步到 authorization 头（与 curl 一致，避免 503）
    if "authorization" in cookies and cookies["authorization"].startswith("Token "):
        COMMON_HEADERS["authorization"] = cookies["authorization"]
    elif "authorization" in cookies:
        COMMON_HEADERS["authorization"] = "Token " + cookies["authorization"].lstrip()

    # 登录后稍等再发业务请求，避免网关对“刚鉴权”的请求返回 503（curl 能成功多为隔了几秒）
    time.sleep(2)
    print("[pytest] 已自动登录并更新 Cookie / authorization。")

