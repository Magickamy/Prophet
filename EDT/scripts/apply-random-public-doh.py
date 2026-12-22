#!/usr/bin/env python3
from pathlib import Path
import re

path = Path("_worker.js")
source = path.read_text(encoding="utf-8")

if "DNS运行时配置.publicDohPath && 访问路径 === DNS运行时配置.publicDohPath" in source:
    print("Randomized public DoH path already applied; patch is idempotent.")
    raise SystemExit(0)
if "async function 处理公共DoH请求(request, env, runtimeConfig)" not in source:
    raise SystemExit("Public DoH handler is missing; apply the public DoH endpoint patch first.")

def replace_once(old, new, label):
    global source
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one match, found {count}")
    source = source.replace(old, new, 1)

replace_once(
    "async function 处理公共DoH请求(request, env, runtimeConfig) {",
    """function 创建公共DoH路径() {
	const bytes = new Uint8Array(24);
	crypto.getRandomValues(bytes);
	return 'dns-query/' + Array.from(bytes, byte => byte.toString(16).padStart(2, '0')).join('');
}

async function 处理公共DoH请求(request, env, runtimeConfig) {""",
    "secure random path generator",
)

replace_once(
    "if (访问路径 === 'dns-query') return await 处理公共DoH请求(request, env, DNS运行时配置);",
    "if (DNS运行时配置.publicDohPath && 访问路径 === DNS运行时配置.publicDohPath) return await 处理公共DoH请求(request, env, DNS运行时配置);",
    "randomized DoH route",
)

replace_once(
    "const dohUpstreamOverride = typeof saved.dohUpstream === 'string' && saved.dohUpstream.trim() ? saved.dohUpstream : null;",
    """const dohUpstreamOverride = typeof saved.dohUpstream === 'string' && saved.dohUpstream.trim() ? saved.dohUpstream : null;
							let publicDohPath = typeof saved.publicDohPath === 'string' && /^dns-query\/[a-f0-9]{48}$/.test(saved.publicDohPath) ? saved.publicDohPath : null;
							if (!publicDohPath) {
								publicDohPath = 创建公共DoH路径();
								await env.KV.put('runtime:dns-config', JSON.stringify({ ...saved, publicDohPath, updatedAt: Date.now() }));
							}""",
    "persist path on first authenticated admin load",
)

replace_once(
    "dohUpstream: dohUpstreamOverride || defaults.dohUpstream,",
    "dohUpstream: dohUpstreamOverride || defaults.dohUpstream,\n\t\t\t\t\t\t\t\tpublicDohPath,",
    "return public DoH path to admin",
)

replace_once(
    "const dohUpstream = body.dohUpstream == null ? '' : String(body.dohUpstream).trim();",
    """const dohUpstream = body.dohUpstream == null ? '' : String(body.dohUpstream).trim();
						if (body.rotatePublicPath === true) {
							let current = {};
							try { const raw = await env.KV.get('runtime:dns-config'); if (raw) current = JSON.parse(raw) || {}; } catch (_) {}
							const publicDohPath = 创建公共DoH路径();
							await env.KV.put('runtime:dns-config', JSON.stringify({ ...current, publicDohPath, updatedAt: Date.now() }));
							return new Response(JSON.stringify({ success: true, ...(await readConfig()) }), { status: 200, headers });
						}
						const publicDohPath = (await readConfig()).publicDohPath;""",
    "rotate path and retain it on settings saves",
)

replace_once(
    "dohUpstream: dohUpstream || null,",
    "dohUpstream: dohUpstream || null,\n\t\t\t\t\t\t\tpublicDohPath,",
    "persist public DoH path",
)

path.write_text(source, encoding="utf-8")
print("Applied stable randomized public DoH path and rotation endpoint.")
