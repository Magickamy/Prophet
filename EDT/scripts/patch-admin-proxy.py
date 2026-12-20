#!/usr/bin/env python3
"""Make authenticated /admin static assets pass through to the matching Pages path."""
from datetime import datetime, timezone
from pathlib import Path

path = Path("_worker.js")
source = path.read_text(encoding="utf-8-sig")
old = "return fetch(Pages静态页面 + '/admin' + url.search);"
new = "return fetch(Pages静态页面 + '/admin' + url.pathname.slice(6) + url.search);"

if old in source:
    source = source.replace(old, new, 1)
    version = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    import re
    source, count = re.subn(
        r"^const Version = '[^']+';",
        f"const Version = '{version}';",
        source,
        count=1,
        flags=re.MULTILINE,
    )
    if count != 1:
        raise SystemExit("Could not update Worker Version")
    path.write_text(source, encoding="utf-8")
elif new in source:
    print("Admin asset proxy patch already applied.")
else:
    raise SystemExit("Expected admin Pages fallback was not found; refusing to patch.")
print("Admin static asset requests now preserve their /admin subpath.")
