#!/usr/bin/env python3
from pathlib import Path
import re

path = Path("_worker.js")
source = path.read_text(encoding="utf-8")
old = '"xPaddingKey": 本机标识键\n\t};'
new = '"xPaddingKey": 本机标识键,\n\t\t"noGRPCHeader": true\n\t};'

if '"noGRPCHeader": true' in source:
    if source.count('"noGRPCHeader": true') != 1:
        raise SystemExit("Unexpected duplicate noGRPCHeader setting")
    print("XHTTP noGRPCHeader already enabled.")
else:
    if source.count(old) != 1:
        raise SystemExit("Could not uniquely locate XHTTP extra config; refusing to patch")
    source = source.replace(old, new, 1)
    path.write_text(source, encoding="utf-8")
    print("Enabled noGRPCHeader for generated XHTTP stream-one configs.")

source = path.read_text(encoding="utf-8")
updated, count = re.subn(
    r"const Version = '[^']+';",
    "const Version = '2026-12-21 16:45:00';",
    source,
    count=1,
)
if count != 1:
    raise SystemExit("Could not uniquely update Worker version")
path.write_text(updated, encoding="utf-8")
