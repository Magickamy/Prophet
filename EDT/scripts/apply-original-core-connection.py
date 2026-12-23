#!/usr/bin/env python3
"""Apply request-scoped original-core dial controls to the Prophet Worker."""
from pathlib import Path
import re
path = Path("_worker.js")
source = path.read_text(encoding="utf-8-sig")
if "const 拨号请求设置 = new WeakMap();" in source and "tcpConcurrentDials" in source:
    print("Request-scoped dial settings already applied.")
    raise SystemExit(0)
def replace_once(old, new, label):
    global source
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one match, found {count}")
    source = source.replace(old, new, 1)
replace_once(
    "let TCP并发拨号数 = 2, 反代并发拨号数 = 1, 预加载竞速拨号 = false;",
    """const 拨号请求设置 = new WeakMap();
const 默认拨号参数 = Object.freeze({ tcpConcurrentDials: 2, proxyConcurrentDials: 1, preloadRaceDial: false });
function 规范化拨号参数(input = {}, fallback = 默认拨号参数) {
  const number = (key, min, max) => {
    const value = Number(input?.[key]);
    return Math.max(min, Math.min(max, Math.round(Number.isFinite(value) ? value : fallback[key])));
  };
  return {
    tcpConcurrentDials: number('tcpConcurrentDials', 1, 8),
    proxyConcurrentDials: number('proxyConcurrentDials', 1, 8),
    preloadRaceDial: typeof input?.preloadRaceDial === 'boolean' ? input.preloadRaceDial : fallback.preloadRaceDial
  };
}""",
    "request-scoped dial settings declaration",
)
replace_once(
    """\t\t预加载竞速拨号 = ['1', 'true'].includes(env.PRELOAD_RACE_DIAL) || 预加载竞速拨号;
\t\t反代并发拨号数 = Math.max(1, Number(env.PROXY_CONCURRENT_DIAL) || 反代并发拨号数);
\t\tTCP并发拨号数 = Math.max(1, Number(env.TCP_CONCURRENT_DIAL) || TCP并发拨号数);
\t\tif (!env.TCP_CONCURRENT_DIAL && TCP并发拨号数 !== 1 && 识别运营商(request) === 'cmcc') TCP并发拨号数 = 1;""",
    "",
    "remove shared mutable dial globals",
)
pattern = re.compile(
    r"\t\tlet 连接运行时配置 = \{ \.\.\.默认连接参数 \};\n"
    r"\t\tif \(request\.headers\.get\('Upgrade'\)\?\.toLowerCase\(\) === 'websocket' && env\.KV && typeof env\.KV\.get === 'function'\) \{\n"
    r"\t\t\ttry \{\n"
    r"\t\t\t\tconst raw连接配置 = await env\.KV\.get\('runtime:connection-config'\);\n"
    r"\t\t\t\tif \(raw连接配置\) 连接运行时配置 = 规范化连接参数\(JSON\.parse\(raw连接配置\)\);\n"
    r"\t\t\t\} catch \(error\) \{\n"
    r"\t\t\t\tconsole\.warn\('\[连接配置\] 无法读取运行时配置，使用默认参数:', error\?\.message \|\| error\);\n"
    r"\t\t\t\}\n"
    r"\t\t\}"
)
replacement = """\t\tlet 连接运行时配置 = { ...默认连接参数 };
\t\tconst 是隧道请求 = upgradeHeader === 'websocket' || contentType.includes('application/grpc');
\t\tconst 拨号环境默认值 = 规范化拨号参数({
\t\t\ttcpConcurrentDials: Number(env.TCP_CONCURRENT_DIAL) || 2,
\t\t\tproxyConcurrentDials: Number(env.PROXY_CONCURRENT_DIAL) || 1,
\t\t\tpreloadRaceDial: ['1', 'true'].includes(String(env.PRELOAD_RACE_DIAL || '').toLowerCase())
\t\t});
\t\tif (!env.TCP_CONCURRENT_DIAL && 拨号环境默认值.tcpConcurrentDials !== 1 && 识别运营商(request) === 'cmcc') 拨号环境默认值.tcpConcurrentDials = 1;
\t\tlet 拨号运行时配置 = { ...拨号环境默认值 };
\t\tif (是隧道请求 && env.KV && typeof env.KV.get === 'function') {
\t\t\ttry {
\t\t\t\tconst raw连接配置 = await env.KV.get('runtime:connection-config');
\t\t\t\tif (raw连接配置) {
\t\t\t\t\tconst saved = JSON.parse(raw连接配置);
\t\t\t\t\t连接运行时配置 = 规范化连接参数(saved);
\t\t\t\t\t拨号运行时配置 = 规范化拨号参数(saved, 拨号环境默认值);
\t\t\t\t}
\t\t\t} catch (error) {
\t\t\t\tconsole.warn('[连接配置] 无法读取运行时配置，使用环境默认参数:', error?.message || error);
\t\t\t}
\t\t}
\t\t拨号请求设置.set(request, 拨号运行时配置);"""
source, count = pattern.subn(replacement, source, count=1)
if count != 1:
    raise SystemExit(f"request-scoped dial config loading: expected exactly one match, found {count}")
replace_once(
    "async function 构建预加载竞速候选列表(address, port) {\n\t\tif (!预加载竞速拨号 || isIPHostname(address)) return null;",
    "async function 构建预加载竞速候选列表(address, port) {\n\t\tif (!拨号参数.preloadRaceDial || isIPHostname(address)) return null;",
    "preload race setting",
)
replace_once("const 拨号上限 = Math.max(1, TCP并发拨号数 | 0);", "const 拨号上限 = 拨号参数.tcpConcurrentDials;", "preload TCP concurrency")
replace_once(
    "const 候选列表 = 预加载候选列表 || Array.from({ length: TCP并发拨号数 }, (_, attempt) => ({ hostname: address, port, attempt }));",
    "const 候选列表 = 预加载候选列表 || Array.from({ length: 拨号参数.tcpConcurrentDials }, (_, attempt) => ({ hostname: address, port, attempt }));",
    "direct TCP concurrency",
)
replace_once("const 实际并发数 = Math.max(1, Math.floor(Number(反代并发拨号数) || 1));", "const 实际并发数 = 拨号参数.proxyConcurrentDials;", "proxy TCP concurrency")
replace_once(
    "async function forwardataTCP(host, portNum, rawData, ws, respHeader, remoteConnWrapper, yourUUID, request = null, 反代上下文 = {}, 允许木马反代 = false, 木马反代首包数据 = null, 仅建立连接 = false) {\n\tconst ctx反代IP",
    "async function forwardataTCP(host, portNum, rawData, ws, respHeader, remoteConnWrapper, yourUUID, request = null, 反代上下文 = {}, 允许木马反代 = false, 木马反代首包数据 = null, 仅建立连接 = false) {\n\tconst 拨号参数 = request ? (拨号请求设置.get(request) || 默认拨号参数) : 默认拨号参数;\n\tconst ctx反代IP",
    "bind dial settings to TCP request",
)
api_pattern = re.compile(r"\t\t\t\t\tif \(访问路径 === 'admin/connection-config'\) \{[\s\S]*?\n\t\t\t\t\t\} else if \(访问路径 === 'admin/dns-config'\) \{")
api_replacement = """\t\t\t\t\tif (访问路径 === 'admin/connection-config') {
\t\t\t\t\t\tconst headers = { 'Content-Type': 'application/json;charset=utf-8', 'Cache-Control': 'no-store' };
\t\t\t\t\t\tif (!env.KV || typeof env.KV.get !== 'function' || typeof env.KV.put !== 'function') return new Response(JSON.stringify({ error: 'KV binding unavailable' }), { status: 503, headers });
\t\t\t\t\t\tconst defaults = 规范化拨号参数({
\t\t\t\t\t\t\ttcpConcurrentDials: Number(env.TCP_CONCURRENT_DIAL) || 2,
\t\t\t\t\t\t\tproxyConcurrentDials: Number(env.PROXY_CONCURRENT_DIAL) || 1,
\t\t\t\t\t\t\tpreloadRaceDial: ['1', 'true'].includes(String(env.PRELOAD_RACE_DIAL || '').toLowerCase())
\t\t\t\t\t\t});
\t\t\t\t\t\tif (!env.TCP_CONCURRENT_DIAL && defaults.tcpConcurrentDials !== 1 && 识别运营商(request) === 'cmcc') defaults.tcpConcurrentDials = 1;
\t\t\t\t\t\tconst readConfig = async () => {
\t\t\t\t\t\t\tconst raw = await env.KV.get('runtime:connection-config');
\t\t\t\t\t\t\treturn { ...规范化拨号参数(raw ? JSON.parse(raw) : {}, defaults), override: !!raw };
\t\t\t\t\t\t};
\t\t\t\t\t\tif (request.method === 'GET') {
\t\t\t\t\t\t\ttry { return new Response(JSON.stringify(await readConfig()), { status: 200, headers }); }
\t\t\t\t\t\t\tcatch (error) { return new Response(JSON.stringify({ error: error?.message || String(error) }), { status: 500, headers }); }
\t\t\t\t\t\t}
\t\t\t\t\t\tif (request.method !== 'POST') return new Response(JSON.stringify({ error: 'Method Not Allowed' }), { status: 405, headers: { ...headers, 'Allow': 'GET, POST' } });
\t\t\t\t\t\ttry {
\t\t\t\t\t\t\tconst body = await request.json();
\t\t\t\t\t\t\tif (!body || typeof body !== 'object' || Array.isArray(body)) throw new Error('Invalid JSON body');
\t\t\t\t\t\t\tif (body.reset === true) {
\t\t\t\t\t\t\t\tif (typeof env.KV.delete === 'function') await env.KV.delete('runtime:connection-config');
\t\t\t\t\t\t\t\telse await env.KV.put('runtime:connection-config', JSON.stringify({}));
\t\t\t\t\t\t\t\treturn new Response(JSON.stringify({ success: true, ...(await readConfig()) }), { status: 200, headers });
\t\t\t\t\t\t\t}
\t\t\t\t\t\t\tfor (const key of ['tcpConcurrentDials', 'proxyConcurrentDials']) {
\t\t\t\t\t\t\t\tif (body[key] == null || !Number.isInteger(Number(body[key])) || Number(body[key]) < 1 || Number(body[key]) > 8) throw new Error(key + ' must be an integer from 1 to 8');
\t\t\t\t\t\t\t}
\t\t\t\t\t\t\tif (typeof body.preloadRaceDial !== 'boolean') throw new Error('preloadRaceDial must be boolean');
\t\t\t\t\t\t\tconst config = 规范化拨号参数(body, defaults);
\t\t\t\t\t\t\tawait env.KV.put('runtime:connection-config', JSON.stringify({ ...config, updatedAt: Date.now() }));
\t\t\t\t\t\t\treturn new Response(JSON.stringify({ success: true, ...config, override: true }), { status: 200, headers });
\t\t\t\t\t\t} catch (error) {
\t\t\t\t\t\t\treturn new Response(JSON.stringify({ error: error?.message || String(error) }), { status: 400, headers });
\t\t\t\t\t\t}
\t\t\t\t\t} else if (访问路径 === 'admin/dns-config') {"""
source, count = api_pattern.subn(api_replacement, source, count=1)
if count != 1:
    raise SystemExit(f"admin Connection API replacement: expected exactly one match, found {count}")
path.write_text(source, encoding="utf-8")
print("Applied request-scoped TCP/proxy dial settings and authenticated KV API.")
