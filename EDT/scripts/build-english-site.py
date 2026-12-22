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


def main():
    pages = [(path, path.read_text(encoding="utf-8-sig")) for path in PAGES]
    phrases = sorted({phrase for _, source in pages for phrase in builder.extract(source)})
    dictionary = json.loads(DICT.read_text(encoding="utf-8")) if DICT.exists() else {}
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
