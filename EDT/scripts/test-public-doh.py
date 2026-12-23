from pathlib import Path
source = Path("_worker.js").read_text(encoding="utf-8")
checks = [
    "async function 处理公共DoH请求(request, env, runtimeConfig)",
    "DNS请求设置.get(request)?.publicDohPath && 访问路径 === DNS请求设置.get(request).publicDohPath",
    "env.DNS_DOH_UPSTREAM_URL || 'https://cloudflare-dns.com/dns-query'",
    "runtimeConfig?.dohUpstream",
    "application/dns-message",
    "request.method === 'GET'",
    "request.method === 'POST'",
    "payload.byteLength > 4096",
    "DoH upstream must not point to this Worker hostname",
    "访问路径 === 'admin/dns-config'",
    "saved.dohUpstream",
    "body.dohUpstream",
    "dohUpstreamOverride",
    "function 创建公共DoH路径()",
    "crypto.getRandomValues(bytes)",
    "publicDohPath",
    "body.rotatePublicPath === true",
]
missing = [item for item in checks if item not in source]
if missing: raise SystemExit("Missing public DoH behavior: " + ", ".join(missing))
if source.count("DNS请求设置.get(request)?.publicDohPath && 访问路径 === DNS请求设置.get(request).publicDohPath") != 1:
    raise SystemExit("Expected exactly one randomized public DoH route")
if source.count("async function 处理公共DoH请求") != 1: raise SystemExit("Expected exactly one public DoH handler")
handler = source[source.index("async function 处理公共DoH请求"):source.index("///////////////////////////////////////////////////////主程序入口")]
if "DNS_DOH_URL" in handler: raise SystemExit("Public DoH handler must not use internal DNS_DOH_URL (recursion risk)")
if "DNS_DOH_UPSTREAM_URL" not in handler: raise SystemExit("Public DoH handler must use its dedicated upstream")
print("Public DoH endpoint checks passed.")
