"""
从接口文档（api.md 或 specs 目录下多模块 md）解析接口定义。

说明：
- 支持单文件：specs/api.md（兼容旧用法）
- 支持多文件：specs/ 下按模块拆分的 md（如 首页.md、账户管理.md），解析时自动合并
- 不参与自动化的模块/接口：在项目根目录的 ignore_apis.yaml 中配置
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional


@dataclass
class ApiEndpoint:
    """接口描述结构."""

    name: str
    path: str
    method: str
    description: str = ""
    module_name: str = ""


def _parse_from_content(
    content: str, module_title: Optional[str] = None
) -> List[ApiEndpoint]:
    """
    从已读入的文档内容中解析接口定义（按行解析，逻辑与原 parse 一致）。
    """
    endpoints: List[ApiEndpoint] = []
    target_module = module_title.strip() if module_title else None
    in_target_section = target_module is None
    current_module = ""
    current_api_name: Optional[str] = None
    current_path: Optional[str] = None
    current_method: Optional[str] = None
    last_second_header: Optional[str] = None
    prev_line = ""

    for raw in content.splitlines():
        line = raw.strip()

        if line.startswith("# ") and not line.startswith("## "):
            header_text = line.lstrip("#").strip()
            current_module = header_text
            if target_module is None:
                in_target_section = True
            else:
                in_target_section = header_text == target_module
            prev_line = line
            continue

        if not in_target_section:
            prev_line = line
            continue

        if line.startswith("## "):
            last_second_header = line.lstrip("#").strip()

        if line.startswith("### 基本信息"):
            if prev_line.startswith("## "):
                current_api_name = prev_line.lstrip("#").strip()
            elif last_second_header:
                current_api_name = last_second_header
            else:
                current_api_name = "接口"

        if line.startswith("**Path"):
            parts = line.split("**")
            if len(parts) >= 3:
                current_path = parts[-1].strip()

        if line.startswith("**Method"):
            parts = line.split("**")
            if len(parts) >= 3:
                current_method = parts[-1].strip().upper()

        if current_api_name and current_path and current_method:
            endpoints.append(
                ApiEndpoint(
                    name=current_api_name,
                    path=current_path,
                    method=current_method,
                    description="自动从接口文档解析",
                    module_name=current_module or "未分类",
                )
            )
            current_path = None
            current_method = None

        prev_line = line

    return endpoints


def parse_home_endpoints_from_md(
    api_md_path: str, module_title: Optional[str] = None
) -> List[ApiEndpoint]:
    """
    从接口文档解析接口定义。

    - api_md_path：可为单文件路径（如 specs/api.md）或目录路径（如 specs/）。
      若为目录，则合并该目录下所有 .md 文件（按文件名排序）后解析。
    - module_title：为空则解析所有模块；有值则仅解析该模块。
    """
    path_obj = Path(api_md_path)
    if not path_obj.exists():
        raise FileNotFoundError(api_md_path)

    if path_obj.is_dir():
        # 若目录下存在 api.md，则仅读该文件（兼容未拆分时的用法）
        api_md = path_obj / "api.md"
        if api_md.exists():
            content = api_md.read_text(encoding="utf-8")
        else:
            md_files = sorted(path_obj.glob("*.md"))
            parts: List[str] = []
            for f in md_files:
                parts.append(f.read_text(encoding="utf-8"))
            content = "\n".join(parts)
    else:
        content = path_obj.read_text(encoding="utf-8")

    return _parse_from_content(content, module_title)


if __name__ == "__main__":
    # 自测：从 specs 目录解析（支持单文件 api.md 或已拆分的多文件）
    specs_dir = Path(__file__).resolve().parent / "specs"
    api_file = specs_dir / "api.md"
    path = str(api_file) if api_file.exists() else str(specs_dir)
    eps = parse_home_endpoints_from_md(path)
    for ep in eps:
        print(ep)

