#!/usr/bin/env python3
from pathlib import Path
import json
import re
import subprocess
import sys

subprocess.run([sys.executable, "EDT/scripts/apply-admin-english-fixes.py"], check=True)
path = Path("EDT/admin/index.html")
source = path.read_text(encoding="utf-8")
match = re.search(r'<script type="application/json" id="edt-en-dictionary">(.*?)</script>', source, re.S)
assert match, "English dictionary missing"
dictionary = json.loads(match.group(1))
assert re.search(r'<html\\b[^>]*lang="en"', source), "Admin document must declare English"
required = {
    "🐣 我是小白！我想简单点！": "🐣 Simple mode",
    "边缘函数 / 代理": "Edge function / Proxy",
    "静态站点 / 资源": "Static site / Assets",
    "缺少占位符 {{IP:PORT}}": "Missing placeholder {{IP:PORT}}",
    "网络 (Network) > gRPC > 开启 ✅": "Network > gRPC > Enabled ✅",
    "XHTTP 传输配置": "XHTTP transport settings",
    "否": "No",
    "是": "Yes",
}
for key, value in required.items():
    assert dictionary.get(key) == value, f"Missing or incorrect translation: {key}"
login = Path("EDT/login/index.html").read_text(encoding="utf-8")
assert re.search(r'<html lang="en">', login), "Login page must declare English"
assert not re.search(r'[\\u3400-\\u9fff]', login), "Login page still contains Chinese characters"
for required_text in ["PROPHET", "Sign in to Prophet", "Administrator password", "Continue to dashboard"]:
    assert required_text in login, f"Login UI missing: {required_text}"
print("English admin/login localization checks passed.")
