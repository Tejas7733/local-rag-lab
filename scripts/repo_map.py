#!/usr/bin/env python3
"""Generate REPO_MAP.md: signatures only, no bodies. Stdlib only.

Usage (repo root):  python scripts/repo_map.py [root] [out]
Default root='.', out='REPO_MAP.md'. Caps output at ~200 lines.
Agent reads this instead of exploring the repo.
"""
import ast
import sys
from pathlib import Path

SKIP_DIRS = {".git", ".venv", "venv", "__pycache__", "node_modules",
             ".next", "dist", "build", ".mypy_cache", ".ruff_cache"}
MAX_LINES = 200


def sig(node: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    args = []
    a = node.args
    for arg in a.posonlyargs + a.args:
        args.append(arg.arg + (f": {ast.unparse(arg.annotation)}" if arg.annotation else ""))
    if a.vararg:
        args.append("*" + a.vararg.arg)
    for arg in a.kwonlyargs:
        args.append(arg.arg)
    if a.kwarg:
        args.append("**" + a.kwarg.arg)
    ret = f" -> {ast.unparse(node.returns)}" if node.returns else ""
    prefix = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
    return f"{prefix} {node.name}({', '.join(args)}){ret}  # L{node.lineno}"


def map_file(path: Path, root: Path) -> list[str]:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8", errors="ignore"))
    except SyntaxError:
        return [f"## {path.relative_to(root)} (syntax error, skipped)"]
    lines = [f"## {path.relative_to(root)}"]
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            bases = ", ".join(ast.unparse(b) for b in node.bases)
            lines.append(f"class {node.name}({bases})  # L{node.lineno}")
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    lines.append("  " + sig(item))
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            lines.append(sig(node))
    return lines if len(lines) > 1 else []


def main() -> int:
    root = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
    out = Path(sys.argv[2] if len(sys.argv) > 2 else "REPO_MAP.md")
    if not out.is_absolute():
        out = root / out
    files = sorted(
        p for p in root.rglob("*.py")
        if not any(part in SKIP_DIRS for part in p.relative_to(root).parts)
    )
    lines = ["# REPO_MAP (auto-generated, signatures only)",
             "Regenerate: python scripts/repo_map.py",
             "Read this + named files only. Do not explore.", ""]
    for f in files:
        lines += map_file(f, root)
    if len(lines) > MAX_LINES:
        lines = lines[:MAX_LINES] + [f"... truncated at {MAX_LINES} lines; "
                                     "narrow by folder: python scripts/repo_map.py apps/api"]
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{out}: {len(files)} py files, {len(lines)} lines")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
