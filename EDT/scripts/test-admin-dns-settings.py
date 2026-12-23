from pathlib import Path
source = Path("_worker.js").read_text(encoding="utf-8")
checks = [
    "runtime:dns-config",
    "DNS保存配置.forwarding",
    "DNS保存配置.doh",
    "访问路径 === 'admin/dns-config'",
    "request.method === 'GET'",
    "request.method !== 'POST'",
    "env.KV.put('runtime:dns-config'",
    "DNS请求设置.set(request, { forwarding: 解析DNS上游(DNS上游配置值), doh: 解析DoH地址(DNSDoH配置值)",
    "publicDohPath",
    "dohUpstreamOverride",
]
missing = [item for item in checks if item not in source]
if missing: raise SystemExit("Missing admin DNS runtime behavior: " + ", ".join(missing))
if source.count("访问路径 === 'admin/dns-config'") != 1: raise SystemExit("Expected exactly one authenticated DNS settings route")
print("Admin DNS runtime configuration checks passed.")
