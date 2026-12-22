#!/usr/bin/env python3
from pathlib import Path

path = Path("_worker.js")
source = path.read_text(encoding="utf-8")

# The current source already includes the authenticated runtime DNS endpoint.
# Skip the legacy patch rather than trying to reinsert it around the newer handler.
if "if (访问路径 === 'admin/dns-config')" in source:
    print("Authenticated admin DNS settings are already present; skipping legacy patch.")
    raise SystemExit(0)

def replace_once(old, new, label):
    global source
    if new in source and old not in source:
        return
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one match, found {count}")
    source = source.replace(old, new, 1)

# Runtime DNS settings are packaged into the Pages Worker release.
# Load dynamic DNS overrides from KV on each request. Environment variables remain
# the fallback, so an empty admin field restores the environment/default setting.
replace_once(
    "\t\tDNS请求设置.set(request, { forwarding: 解析DNS上游(env.DNS_FORWARD_UPSTREAM), doh: 解析DoH地址(env.DNS_DOH_URL) });",
    """\t\tlet DNS运行时配置 = {};
\t\tif (env.KV && typeof env.KV.get === 'function') {
\t\t\ttry {
\t\t\t\tconst rawDNS配置 = await env.KV.get('runtime:dns-config');
\t\t\t\tif (rawDNS配置) {
\t\t\t\t\tconst parsedDNS配置 = JSON.parse(rawDNS配置);
\t\t\t\t\tif (parsedDNS配置 && typeof parsedDNS配置 === 'object') DNS运行时配置 = parsedDNS配置;
\t\t\t\t}
\t\t\t} catch (error) {
\t\t\t\tconsole.warn('[DNS配置] 无法读取运行时配置，回退环境变量:', error?.message || error);
\t\t\t}
\t\t}
\t\tconst DNS上游配置值 = typeof DNS运行时配置.forwarding === 'string' && DNS运行时配置.forwarding.trim()
\t\t\t? DNS运行时配置.forwarding : env.DNS_FORWARD_UPSTREAM;
\t\tconst DNSDoH配置值 = typeof DNS运行时配置.doh === 'string' && DNS运行时配置.doh.trim()
\t\t\t? DNS运行时配置.doh : env.DNS_DOH_URL;
\t\tDNS请求设置.set(request, { forwarding: 解析DNS上游(DNS上游配置值), doh: 解析DoH地址(DNSDoH配置值) });""",
    "request-scoped runtime DNS overrides",
)

# The endpoint is inside the existing authenticated admin branch. Never expose
# it outside the current HttpOnly-cookie check.
replace_once(
    "\t\t\t\t\tif (!authCookie || authCookie !== await MD5MD5(UA + 加密秘钥 + 管理员密码)) return new Response('重定向中...', { status: 302, headers: { 'Location': '/login' } });\n\t\t\t\t\tif (访问路径 === 'admin/log.json')",
    """\t\t\t\t\tif (!authCookie || authCookie !== await MD5MD5(UA + 加密秘钥 + 管理员密码)) return new Response('重定向中...', { status: 302, headers: { 'Location': '/login' } });
\t\t\t\t\tif (访问路径 === 'admin/dns-config') {
\t\t\t\t\t\tconst headers = { 'Content-Type': 'application/json;charset=utf-8', 'Cache-Control': 'no-store' };
\t\t\t\t\t\tconst defaults = {
\t\t\t\t\t\t\tforwarding: env.DNS_FORWARD_UPSTREAM || '8.8.4.4:53',
\t\t\t\t\t\tdoh: env.DNS_DOH_URL || 'https://cloudflare-dns.com/dns-query'
\t\t\t\t\t\t};
\t\t\t\t\t\tconst readConfig = async () => {
\t\t\t\t\t\t\tlet saved = {};
\t\t\t\t\t\t\ttry {
\t\t\t\t\t\t\t\tconst raw = await env.KV.get('runtime:dns-config');
\t\t\t\t\t\t\t\tif (raw) saved = JSON.parse(raw) || {};
\t\t\t\t\t\t\t} catch (_) {}
\t\t\t\t\t\t\tconst forwardingOverride = typeof saved.forwarding === 'string' && saved.forwarding.trim() ? saved.forwarding : null;
\t\t\t\t\t\t\tconst dohOverride = typeof saved.doh === 'string' && saved.doh.trim() ? saved.doh : null;
\t\t\t\t\t\t\treturn {
\t\t\t\t\t\t\t\tforwarding: forwardingOverride || defaults.forwarding,
\t\t\t\t\t\t\tdoh: dohOverride || defaults.doh,
\t\t\t\t\t\t\t\tforwardingOverride: !!forwardingOverride,
\t\t\t\t\t\t\tdohOverride: !!dohOverride
\t\t\t\t\t\t\t};
\t\t\t\t\t\t};
\t\t\t\t\t\tif (request.method === 'GET') {
\t\t\t\t\t\t\ttry { return new Response(JSON.stringify(await readConfig()), { status: 200, headers }); }
\t\t\t\t\t\t\tcatch (error) { return new Response(JSON.stringify({ error: error?.message || String(error) }), { status: 500, headers }); }
\t\t\t\t\t\t}
\t\t\t\t\t\tif (request.method !== 'POST') return new Response(JSON.stringify({ error: 'Method Not Allowed' }), { status: 405, headers: { ...headers, 'Allow': 'GET, POST' } });
\t\t\t\t\ttry {
\t\t\t\t\t\tconst body = await request.json();
\t\t\t\t\t\tif (!body || typeof body !== 'object' || Array.isArray(body)) throw new Error('Invalid JSON body');
\t\t\t\t\t\tconst forwarding = body.forwarding == null ? '' : String(body.forwarding).trim();
\t\t\t\t\t\tconst doh = body.doh == null ? '' : String(body.doh).trim();
\t\t\t\t\t\tif (forwarding) {
\t\t\t\t\t\t\tconst parsed = new URL('tcp://' + forwarding);
\t\t\t\t\t\t\tconst port = parsed.port ? Number(parsed.port) : 53;
\t\t\t\t\t\t\tif (!parsed.hostname || !Number.isInteger(port) || port < 1 || port > 65535 || (parsed.pathname && parsed.pathname !== '/') || parsed.search || parsed.hash || parsed.username || parsed.password) throw new Error('DNS upstream must be host:port (TCP), e.g. 1.1.1.1:53');
\t\t\t\t\t\t}
\t\t\t\t\t\tif (doh) {
\t\t\t\t\t\t\tconst parsed = new URL(doh);
\t\t\t\t\t\t\tif (parsed.protocol !== 'https:' || !parsed.hostname || parsed.username || parsed.password) throw new Error('DoH URL must use HTTPS and cannot contain credentials');
\t\t\t\t\t\t}
\t\t\t\t\t\tawait env.KV.put('runtime:dns-config', JSON.stringify({
\t\t\t\t\t\t\tforwarding: forwarding || null,
\t\t\t\t\t\t\tdoh: doh || null,
\t\t\t\t\t\t\tupdatedAt: Date.now()
\t\t\t\t\t\t}));
\t\t\t\t\t\treturn new Response(JSON.stringify({ success: true, ...(await readConfig()) }), { status: 200, headers });
\t\t\t\t\t} catch (error) {
\t\t\t\t\t\treturn new Response(JSON.stringify({ error: error?.message || String(error) }), { status: 400, headers });
\t\t\t\t\t}
\t\t\t\t\t} else if (访问路径 === 'admin/log.json')""",
    "authenticated admin DNS configuration endpoint",
)

path.write_text(source, encoding="utf-8")
print("Applied authenticated runtime DNS settings and KV overrides.")
