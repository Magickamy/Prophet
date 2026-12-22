#!/usr/bin/env python3
"""Build one English dictionary for every user-facing Prophet admin/auth page."""
import importlib.util
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "EDT" / "scripts" / "build-english-admin.py"
spec = importlib.util.spec_from_file_location("english_admin_builder", SCRIPT)
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)

PAGES = [
    ROOT / "EDT/admin/index.html",
    ROOT / "EDT/login/index.html",
    ROOT / "EDT/noADMIN/index.html",
    ROOT / "EDT/noKV/index.html",
]
DICT = ROOT / "EDT/admin/language-en.json"
RUNTIME = ROOT / "EDT/admin/language-en.js"


MANUAL_TRANSLATIONS = {
    "切换日间/夜间模式": "Toggle light/dark mode",
    "密码错误，请重试": "Incorrect password. Try again.",
    "已复制": "Copied",
    "强力驱动": "Powered by",
    "当前版本:": "Current version:",
    "显示/隐藏密码": "Show/hide password",
    "未知地区": "Unknown region",
    "未绑定 KV命名空间": "KV namespace is not bound",
    "未设置 管理员密码": "Administrator password is not configured",
    "登录失败，请重试 (": "Login failed. Please try again (",
    "登录设置页面": "Administrator sign-in",
    "立即登录": "Sign in",
    "网页界面": "Web interface",
    "背景内容": "Background content",
    "请绑定 KV 命名空间，变量名称为": "Bind a KV namespace. Variable name:",
    "请设置环境变量，变量名称为": "Set the environment variable. Variable name:",
    "请输入您的管理员密码": "Enter your administrator password",
    "配置错误": "Configuration error",
    "，值为你的管理员密码。": " and set its value to your administrator password.",
    "，用于存储订阅与配置数据。": " to store subscription and configuration data.",
    "流量权重，1 到 10": "Traffic weight, 1 to 10",
    "等待测速中": "Waiting for speed test",
    "删除需点击两次确认：第一次变红「确认删除」，3 秒内再点一次才真正删除": "Deletion requires two clicks: the first highlights Confirm delete; click again within 3 seconds to delete.",
    "在新标签页打开 itdog 阻断测试": "Open the itdog blocking test in a new tab",
    "点击复制域名：": "Click to copy domain:",
    "点击开始测速": "Click to start speed test",
    "点击重试测速": "Click to retry speed test",
    "权重减 1": "Decrease weight by 1",
    "权重加 1": "Increase weight by 1",
    "工具目录拉取失败，请检查网络后重试": "Failed to load the tools catalog. Check your connection and try again.",
    "重试": "Retry",
    "正在拉取节点列表…": "Fetching node list…",
    "墙外测试": "External connectivity test",
    "正在加载...": "Loading…",
    "正在加载公开代理...": "Loading public proxies…",
    "测速已停止": "Speed test stopped",
    "请先选择地区": "Select a region first",
    "阻断测试": "Blocking test",
    "删除域名": "Delete domain",
    "复制域名": "Copy domain",
    "已追加": "Added",
    "❌ 接口不可用，请检查URL和端口是否正确": "Endpoint unavailable. Check the URL and port.",
    "❌ 验证出错:": "❌ Validation error:",
    "已导出": "Exported",
    "正在加载公开代理…": "Loading public proxies…",
    "测速失败，点击重试": "Speed test failed. Click to retry",
    "点击复制域名": "Click to copy domain",
    "测速中": "Testing speed",
    "正在测速": "Speed test in progress",
    "请求失败，请重试": "Request failed. Please try again.",
    "保存成功": "Saved successfully",
    "保存失败": "Save failed",
    "加载失败，请重试": "Failed to load. Please try again."
}

def main():
    pages = [(path, path.read_text(encoding="utf-8-sig")) for path in PAGES]
    phrases = sorted({phrase for _, source in pages for phrase in builder.extract(source)})
    dictionary = json.loads(DICT.read_text(encoding="utf-8")) if DICT.exists() else {}
    dictionary.update(MANUAL_TRANSLATIONS)
    pending = [phrase for phrase in phrases if phrase not in dictionary]
    batches = list(builder.make_batches(pending))
    print("PENDING_TRANSLATIONS_BEGIN", flush=True)
    for phrase in pending:
        print("PENDING: " + phrase, flush=True)
    print("PENDING_TRANSLATIONS_END", flush=True)
    print(f"Pages: {len(pages)}; visible phrases: {len(phrases)}; cached: {len(phrases)-len(pending)}; pending: {len(pending)}; batches: {len(batches)}", flush=True)

    for index, batch in enumerate(batches, 1):
        translations = builder.translate_batch(batch)
        for original, translated in zip(batch, translations):
            if translated and translated != original:
                dictionary[original] = translated
        print(f"Translated batch {index}/{len(batches)}", flush=True)
        time.sleep(0.2)

    missing = [phrase for phrase in phrases if phrase not in dictionary or not dictionary[phrase]]
    coverage = (len(phrases) - len(missing)) / max(1, len(phrases))
    print(f"English coverage: {len(phrases)-len(missing)}/{len(phrases)} ({coverage:.1%})", flush=True)
    if coverage < 0.99:
        print("Untranslated UI phrases:\n" + "\n".join(missing[:40]), file=sys.stderr)
        raise SystemExit("Refusing to publish incomplete English localization.")

    DICT.write_text(json.dumps(dictionary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    runtime = builder.RUNTIME_JS.replace(
        "var URL = './language-en.json';",
        "var DICT_URL = new window.URL('./language-en.json', document.currentScript.src).toString();"
    ).replace("fetch(URL, { cache: 'force-cache' })", "fetch(DICT_URL, { cache: 'no-store' })")
    RUNTIME.write_text(runtime, encoding="utf-8")

    for path, source in pages:
        source = re.sub(r'(<html\b[^>]*\blang=)["\'][^"\']*["\']', r'\1"en"', source, count=1, flags=re.I)
        if path.name == "index.html" and path.parent.name in ("login", "noADMIN", "noKV"):
            css_tag = '<link rel="stylesheet" href="../admin/auth-theme.css">'
            if css_tag not in source:
                source = re.sub(r"</head\s*>", css_tag + "\n</head>", source, count=1, flags=re.I)
            script_src = "../admin/language-en.js"
        else:
            script_src = "./language-en.js"
        if f'src="{script_src}"' not in source:
            source = re.sub(r"</body\s*>", f'<script src="{script_src}" defer></script>\n</body>', source, count=1, flags=re.I)
        path.write_text(source, encoding="utf-8")
    print("All admin, login and configuration-error pages now share the English UI layer.")


if __name__ == "__main__":
    main()
