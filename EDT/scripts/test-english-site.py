#!/usr/bin/env python3
import importlib.util
import json
import re
from pathlib import Path

root = Path(__file__).resolve().parents[2]
builder_path = root / "EDT/scripts/build-english-admin.py"
spec = importlib.util.spec_from_file_location("english_admin_builder", builder_path)
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)
pages = [root / "EDT/admin/index.html", root / "EDT/login/index.html", root / "EDT/noADMIN/index.html", root / "EDT/noKV/index.html"]
dictionary = json.loads((root / "EDT/admin/language-en.json").read_text(encoding="utf-8"))
phrases = sorted({phrase for path in pages for phrase in builder.extract(path.read_text(encoding="utf-8"))})
missing = [phrase for phrase in phrases if not dictionary.get(phrase)]
assert not missing, "Missing English translations: " + repr(missing[:20])
for path in pages:
    source = path.read_text(encoding="utf-8")
    assert re.search(r'<html\b[^>]*lang="en"', source, re.I), f"English document language missing: {path}"
    assert "language-en.js" in source, f"English runtime missing: {path}"
    if path.parent.name in ("login", "noADMIN", "noKV"):
        assert "auth-theme.css" in source, f"Unified auth theme missing: {path}"
runtime = (root / "EDT/admin/language-en.js").read_text(encoding="utf-8")
assert "document.currentScript.src" in runtime
print(f"English localization coverage passed: {len(phrases)} visible phrases across {len(pages)} pages.")
