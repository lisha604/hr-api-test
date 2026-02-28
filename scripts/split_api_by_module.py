#!/usr/bin/env python3
"""
一次性脚本：将 specs/api.md 按一级标题（# 模块名）拆分为多个 md 文件。
每个模块一个文件，如 首页.md、账户管理.md。
运行后请从 specs/ 删除或备份原 api.md（可选）。
"""
from __future__ import annotations

import re
from pathlib import Path


def _safe_filename(name: str) -> str:
    """模块名转安全文件名：去掉非法字符。"""
    return re.sub(r'[<>:"/\\|?*]', "_", name).strip() or "module"


def split_api_md(md_path: Path, out_dir: Path) -> list[tuple[str, Path]]:
    """
    按一级标题拆分 api.md，返回 [(模块名, 输出文件路径), ...]。
    """
    text = md_path.read_text(encoding="utf-8")
    lines = text.splitlines(keepends=True)
    blocks: list[tuple[str, str]] = []
    current: list[str] = []
    module_name: str | None = None

    for line in lines:
        stripped = line.strip()
        # 一级标题：# xxx，且不是 ##
        if stripped.startswith("# ") and not stripped.startswith("## "):
            if module_name is not None:
                blocks.append((module_name, "".join(current)))
            module_name = stripped.lstrip("#").strip()
            current = [line]
        else:
            current.append(line)

    if module_name is not None:
        blocks.append((module_name, "".join(current)))

    out_dir.mkdir(parents=True, exist_ok=True)
    result: list[tuple[str, Path]] = []
    for name, content in blocks:
        safe = _safe_filename(name)
        out_file = out_dir / f"{safe}.md"
        out_file.write_text(content, encoding="utf-8")
        result.append((name, out_file))
    return result


if __name__ == "__main__":
    base = Path(__file__).resolve().parent.parent
    api_md = base / "specs" / "api.md"
    if not api_md.exists():
        print(f"未找到 {api_md}")
        exit(1)
    written = split_api_md(api_md, base / "specs")
    for name, path in written:
        print(f"  {name} -> {path.name}")
    print(f"共拆分 {len(written)} 个模块。可删除或备份 specs/api.md。")
