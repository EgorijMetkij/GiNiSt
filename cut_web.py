import ast
from pathlib import Path

p = Path("core/agent.py")
src = p.read_text(encoding="utf-8")
tree = ast.parse(src)

web_funcs = {
    "_ginist_fast_web_lookup_v5", "_ginist_clean_net_lookup_v4",
    "_ginist_smart_download_v1", "_ginist_transparent_md_v1",
    "_ginist_read_url_v1", "_ginist_inject_web_tools_v1",
    "_ginist_fast_web_lookup_v3",
}

lines_to_extract = []
for node in tree.body:
    if isinstance(node, ast.FunctionDef) and node.name in web_funcs:
        lines_to_extract.extend(range(node.lineno - 1, node.end_lineno))

lines_to_extract = sorted(set(lines_to_extract))
agent_lines = src.splitlines(True)

web_content = '"""GiNiSt: веб-утилиты."""\nimport os, re, json, html, urllib.request, urllib.parse, ssl\nfrom pathlib import Path\n\n'
web_content += "".join([agent_lines[i] for i in lines_to_extract])

new_agent_lines = [line for i, line in enumerate(agent_lines) if i not in lines_to_extract]

for i, line in enumerate(new_agent_lines):
    if line.startswith("import ") or line.startswith("from "):
        new_agent_lines.insert(i + 1, "from core.web_tools import *\n")
        break

Path("core/web_tools.py").write_text(web_content, encoding="utf-8")
p.write_text("".join(new_agent_lines), encoding="utf-8")

try:
    compile(web_content, "web_tools.py", "exec")
    compile("".join(new_agent_lines), "agent.py", "exec")
    print("OK: оба файла компилируются")
except SyntaxError as e:
    print(f"ERR: {e}. Откат...")
    p.write_text(src, encoding="utf-8")
    Path("core/web_tools.py").unlink(missing_ok=True)
