#!/usr/bin/env python3
from pathlib import Path
path = Path("_worker.js")
source = path.read_text(encoding="utf-8-sig")
if "const 原始核心功能栈已恢复 = true;" in source:
    print("Original-core feature stack already applied.")
    raise SystemExit(0)
def replace_once(old, new, label):
    global source
    old = old.replace("\\t", "\t").replace("\\n", "\n")
    new = new.replace("\\t", "\t").replace("\\n", "\n")
    count = source.count(old)
    if count != 1: raise SystemExit(f"{label}: expected exactly one match, found {count}")
    source = source.replace(old, new, 1)

replace_once(
    "let TCP并发拨号数 = 2, 反代并发拨号数 = 1, 预加载竞速拨号 = false;",
    """const 原始核心功能栈已恢复 = true;
const DNS请求设置 = new WeakMap();
const 拨号请求设置 = new WeakMap();
const 默认拨号参数 = Object.freeze({ tcpConcurrentDials: 2, proxyConcurrentDials: 1, preloadRaceDial: false });
function 规范化拨号参数(input = {}, fallback = 默认拨号参数) {
  const count = key => { const n = Number(input?.[key]); return Math.max(1, Math.min(8, Math.round(Number.isFinite(n) ? n : fallback[key]))); };
  return { tcpConcurrentDials: count('tcpConcurrentDials'), proxyConcurrentDials: count('proxyConcurrentDials'), preloadRaceDial: typeof input?.preloadRaceDial === 'boolean' ? input.preloadRaceDial : fallback.preloadRaceDial };
}
function 解析DNS上游(value) {
  const raw = String(value || '8.8.4.4:53').trim();
  try {
    const parsed = new URL('tcp://' + raw), port = parsed.port ? Number(parsed.port) : 53;
    if (!parsed.hostname || !Number.isInteger(port) || port < 1 || port > 65535) throw new Error('invalid DNS upstream');
    return { hostname: parsed.hostname.replace(/^\\[|\\]$/g, ''), port };
  } catch (_) { return { hostname: '8.8.4.4', port: 53 }; }
}
function 解析DoH地址(value) {
  try { const parsed = new URL(String(value || 'https://cloudflare-dns.com/dns-query').trim()); if (parsed.protocol === 'https:' && parsed.hostname && !parsed.username && !parsed.password) return parsed.toString(); } catch (_) {}
  return 'https://cloudflare-dns.com/dns-query';
}""",
    "replace mutable original-core dial globals",
)

const_public_doh = r'''
function 创建公共DoH路径() {
  const bytes = new Uint8Array(24);
  crypto.getRandomValues(bytes);
  return Array.from(bytes, byte => byte.toString(16).padStart(2, '0')).join('');
}
async function 处理公共DoH请求(request, env, runtimeConfig) {
  const cors = { 'Access-Control-Allow-Origin': '*', 'Access-Control-Allow-Methods': 'GET, POST, OPTIONS', 'Access-Control-Allow-Headers': 'Content-Type, Accept', 'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff' };
  const error = (status, message, extra = {}) => new Response(message, { status, headers: { ...cors, 'Content-Type': 'text/plain; charset=utf-8', ...extra } });
  if (request.method === 'OPTIONS') return new Response(null, { status: 204, headers: cors });
  if (request.method !== 'GET' && request.method !== 'POST') return error(405, 'Method Not Allowed', { Allow: 'GET, POST, OPTIONS' });
  let upstream;
  try {
    upstream = new URL(runtimeConfig?.dohUpstream || env.DNS_DOH_UPSTREAM_URL || 'https://cloudflare-dns.com/dns-query');
    if (upstream.protocol !== 'https:' || !upstream.hostname || upstream.username || upstream.password) throw new Error('invalid');
    if (upstream.hostname.toLowerCase() === new URL(request.url).hostname.toLowerCase()) return error(503, 'DoH upstream must not point to this Worker hostname');
  } catch (_) { return error(503, 'DoH upstream is not configured correctly'); }
  let payload;
  if (request.method === 'GET') {
    const encoded = new URL(request.url).searchParams.get('dns');
    if (!encoded || !/^[A-Za-z0-9_-]+$/.test(encoded)) return error(400, 'Missing or invalid dns parameter');
    try { const binary = atob(encoded.replace(/-/g, '+').replace(/_/g, '/') + '='.repeat((4 - encoded.length % 4) % 4)); payload = Uint8Array.from(binary, ch => ch.charCodeAt(0)); }
    catch (_) { return error(400, 'Invalid base64url DNS message'); }
  } else {
    const type = (request.headers.get('Content-Type') || '').split(';')[0].trim().toLowerCase();
    if (type !== 'application/dns-message') return error(415, 'Content-Type must be application/dns-message');
    if (Number(request.headers.get('Content-Length') || 0) > 4096) return error(413, 'DNS message exceeds 4096 bytes');
    if (!request.body) return error(400, 'DNS message body is required');
    const reader = request.body.getReader(), chunks = []; let total = 0;
    try {
      while (true) { const { value, done } = await reader.read(); if (done) break; total += value.byteLength; if (total > 4096) { await reader.cancel(); return error(413, 'DNS message exceeds 4096 bytes'); } chunks.push(value); }
    } catch (_) { return error(400, 'Could not read DNS message'); }
    payload = new Uint8Array(total); let offset = 0;
    for (const chunk of chunks) { payload.set(chunk, offset); offset += chunk.byteLength; }
  }
  if (!payload || payload.byteLength < 12 || payload.byteLength > 4096) return error(400, 'DNS message length must be 12–4096 bytes');
  try {
    const response = await fetch(upstream.toString(), { method: 'POST', headers: { 'Content-Type': 'application/dns-message', Accept: 'application/dns-message' }, body: payload, redirect: 'manual' });
    if (!response.ok) return error(502, 'DoH upstream returned HTTP ' + response.status);
    if ((response.headers.get('Content-Type') || '').split(';')[0].trim().toLowerCase() !== 'application/dns-message') return error(502, 'DoH upstream returned an invalid content type');
    const headers = new Headers(cors); headers.set('Content-Type', 'application/dns-message');
    return new Response(response.body, { status: 200, headers });
  } catch (_) { return error(502, 'DoH upstream request failed'); }
}
'''
replace_once("///////////////////////////////////////////////////////主程序入口///////////////////////////////////////////////", const_public_doh + "\n///////////////////////////////////////////////////////主程序入口///////////////////////////////////////////////", "insert public DoH handler")

replace_once(
    "\t\tconst 访问路径 = url.pathname.slice(1).toLowerCase();\n\t\t调试日志打印 = ['1', 'true'].includes(env.DEBUG) || 调试日志打印;\n\t\t预加载竞速拨号 = ['1', 'true'].includes(env.PRELOAD_RACE_DIAL) || 预加载竞速拨号;\n\t\t反代并发拨号数 = Math.max(1, Number(env.PROXY_CONCURRENT_DIAL) || 反代并发拨号数);\n\t\tTCP并发拨号数 = Math.max(1, Number(env.TCP_CONCURRENT_DIAL) || TCP并发拨号数);\n\t\tif (!env.TCP_CONCURRENT_DIAL && TCP并发拨号数 !== 1 && 识别运营商(request) === 'cmcc') TCP并发拨号数 = 1;",
    """\t\tconst 访问路径 = url.pathname.slice(1).toLowerCase();
\t\t调试日志打印 = ['1', 'true'].includes(env.DEBUG) || 调试日志打印;
\t\tlet DNS保存配置 = {};
\t\tif (env.KV && typeof env.KV.get === 'function') {
\t\t\ttry { const raw = await env.KV.get('runtime:dns-config'); if (raw) { const parsed = JSON.parse(raw); if (parsed && typeof parsed === 'object' && !Array.isArray(parsed)) DNS保存配置 = parsed; } }
\t\t\tcatch (error) { console.warn('[DNS配置] KV读取失败，使用环境默认值:', error?.message || error); }
\t\t}
\t\tconst DNS上游配置值 = typeof DNS保存配置.forwarding === 'string' && DNS保存配置.forwarding.trim() ? DNS保存配置.forwarding : env.DNS_FORWARD_UPSTREAM;
\t\tconst DNSDoH配置值 = typeof DNS保存配置.doh === 'string' && DNS保存配置.doh.trim() ? DNS保存配置.doh : env.DNS_DOH_URL;
\t\tconst DNSDoH公共上游 = typeof DNS保存配置.dohUpstream === 'string' && DNS保存配置.dohUpstream.trim() ? DNS保存配置.dohUpstream : (env.DNS_DOH_UPSTREAM_URL || 'https://cloudflare-dns.com/dns-query');
\t\tDNS请求设置.set(request, { forwarding: 解析DNS上游(DNS上游配置值), doh: 解析DoH地址(DNSDoH配置值), dohUpstream: DNSDoH公共上游, publicDohPath: typeof DNS保存配置.publicDohPath === 'string' ? DNS保存配置.publicDohPath : null });
\t\tconst 拨号环境默认值 = 规范化拨号参数({ tcpConcurrentDials: Number(env.TCP_CONCURRENT_DIAL) || 2, proxyConcurrentDials: Number(env.PROXY_CONCURRENT_DIAL) || 1, preloadRaceDial: ['1', 'true'].includes(String(env.PRELOAD_RACE_DIAL || '').toLowerCase()) });
\t\tif (!env.TCP_CONCURRENT_DIAL && 拨号环境默认值.tcpConcurrentDials !== 1 && 识别运营商(request) === 'cmcc') 拨号环境默认值.tcpConcurrentDials = 1;
\t\tlet 拨号运行时配置 = { ...拨号环境默认值 };
\t\tconst 是隧道请求 = upgradeHeader === 'websocket' || contentType.startsWith('application/grpc') || (request.method === 'POST' && 管理员密码 && !访问路径.startsWith('admin/') && 访问路径 !== 'login');
\t\tif (是隧道请求 && env.KV && typeof env.KV.get === 'function') {
\t\t\ttry { const raw = await env.KV.get('runtime:connection-config'); if (raw) 拨号运行时配置 = 规范化拨号参数(JSON.parse(raw), 拨号环境默认值); }
\t\t\tcatch (error) { console.warn('[连接配置] KV读取失败，使用环境默认值:', error?.message || error); }
\t\t}
\t\t拨号请求设置.set(request, 拨号运行时配置);
\t\tif (DNS请求设置.get(request)?.publicDohPath && 访问路径 === DNS请求设置.get(request).publicDohPath) return await 处理公共DoH请求(request, env, DNS请求设置.get(request));""",
    "request-scoped DNS and dial configuration",
)

replace_once("async function forwardataudp(udpChunk, webSocket, respHeader, request, 响应封装器 = null) {\n\tconst 请求数据", "async function forwardataudp(udpChunk, webSocket, respHeader, request, 响应封装器 = null) {\n\tconst DNS上游 = DNS请求设置.get(request)?.forwarding || { hostname: '8.8.4.4', port: 53 };\n\tconst 请求数据", "request-scoped DNS forwarding function")
bt, dollar = chr(96), chr(36)
oldlog = "log(" + bt + "[UDP转发] 收到 DNS 请求: " + dollar + "{请求字节数}B -> 8.8.4.4:53" + bt + ");"
newlog = "log(" + bt + "[UDP转发] 收到 DNS 请求: " + dollar + "{请求字节数}B -> " + dollar + "{DNS上游.hostname}:" + dollar + "{DNS上游.port}" + bt + ");"
replace_once(oldlog, newlog, "DNS forwarding log")
replace_once("const tcpSocket = TCP连接({ hostname: '8.8.4.4', port: 53 });", "const tcpSocket = TCP连接({ hostname: DNS上游.hostname, port: DNS上游.port });", "DNS forwarding upstream socket")

oldcache = "const 缓存键 = " + bt + dollar + "{规范化域名}:" + dollar + "{规范化记录类型}" + bt + ";"
newcache = "const 缓存键 = " + bt + dollar + "{DoH解析服务}|" + dollar + "{规范化域名}:" + dollar + "{规范化记录类型}" + bt + ";"
replace_once(oldcache, newcache, "DoH cache key isolation")
replace_once("DoH查询(address, 'A')", "DoH查询(address, 'A', DNS请求设置.get(request)?.doh)", "preload A resolver")
replace_once("DoH查询(address, 'AAAA')", "DoH查询(address, 'AAAA', DNS请求设置.get(request)?.doh)", "preload AAAA resolver")
replace_once("async function turnConnect(proxy, targetHost, targetPort, TCP连接) {", "async function turnConnect(proxy, targetHost, targetPort, TCP连接, DoH解析服务 = 'https://cloudflare-dns.com/dns-query') {", "TURN resolver argument")
replace_once("DoH查询(resolvedTargetHost, 'A')", "DoH查询(resolvedTargetHost, 'A', DoH解析服务)", "TURN resolver")
replace_once("async function sstpConnect(proxy, targetHost, targetPort, TCP连接) {", "async function sstpConnect(proxy, targetHost, targetPort, TCP连接, DoH解析服务 = 'https://cloudflare-dns.com/dns-query') {", "SSTP resolver argument")
replace_once("DoH查询(target, 'A')", "DoH查询(target, 'A', DoH解析服务)", "SSTP resolver")
replace_once("async function 解析地址端口(proxyIP, 目标域名 = 'dash.cloudflare.com', UUID = '00000000-0000-4000-8000-000000000000') {", "async function 解析地址端口(proxyIP, 目标域名 = 'dash.cloudflare.com', UUID = '00000000-0000-4000-8000-000000000000', DoH解析服务 = 'https://cloudflare-dns.com/dns-query') {", "proxy DNS resolver argument")
replace_once("DoH查询(地址, 'TXT')", "DoH查询(地址, 'TXT', DoH解析服务)", "proxy TXT resolver")
replace_once("DoH查询(地址, 'A')", "DoH查询(地址, 'A', DoH解析服务)", "proxy A resolver")
replace_once("DoH查询(地址, 'AAAA')", "DoH查询(地址, 'AAAA', DoH解析服务)", "proxy AAAA resolver")
replace_once("await turnConnect(ctx代理参数, host, portNum, TCP连接)", "await turnConnect(ctx代理参数, host, portNum, TCP连接, DNS请求设置.get(request)?.doh)", "request TURN resolver")
replace_once("await sstpConnect(ctx代理参数, host, portNum, TCP连接)", "await sstpConnect(ctx代理参数, host, portNum, TCP连接, DNS请求设置.get(request)?.doh)", "request SSTP resolver")
replace_once("await 解析地址端口(ctx反代IP, host, yourUUID)", "await 解析地址端口(ctx反代IP, host, yourUUID, DNS请求设置.get(request)?.doh)", "request proxy resolver")
replace_once("await turnConnect(checkParsed, 检测主机, 检测端口, TCP连接)", "await turnConnect(checkParsed, 检测主机, 检测端口, TCP连接, DNS请求设置.get(request)?.doh)", "admin check TURN resolver")
replace_once("await sstpConnect(checkParsed, 检测主机, 检测端口, TCP连接)", "await sstpConnect(checkParsed, 检测主机, 检测端口, TCP连接, DNS请求设置.get(request)?.doh)", "admin check SSTP resolver")

replace_once(
    "async function forwardataTCP(host, portNum, rawData, ws, respHeader, remoteConnWrapper, yourUUID, request = null, 反代上下文 = {}, 允许木马反代 = false, 木马反代首包数据 = null, 仅建立连接 = false) {\n\tconst ctx反代IP",
    "async function forwardataTCP(host, portNum, rawData, ws, respHeader, remoteConnWrapper, yourUUID, request = null, 反代上下文 = {}, 允许木马反代 = false, 木马反代首包数据 = null, 仅建立连接 = false) {\n\tconst 拨号参数 = request ? (拨号请求设置.get(request) || 默认拨号参数) : 默认拨号参数;\n\tconst ctx反代IP",
    "bind original-core dial settings to TCP request",
)
replace_once("if (!预加载竞速拨号 || isIPHostname(address)) return null;", "if (!拨号参数.preloadRaceDial || isIPHostname(address)) return null;", "preload race request setting")
replace_once("const 拨号上限 = Math.max(1, TCP并发拨号数 | 0);", "const 拨号上限 = 拨号参数.tcpConcurrentDials;", "preload TCP concurrency")
replace_once("Array.from({ length: TCP并发拨号数 }, (_, attempt)", "Array.from({ length: 拨号参数.tcpConcurrentDials }, (_, attempt)", "direct TCP concurrency")
replace_once("const 实际并发数 = Math.max(1, Math.floor(Number(反代并发拨号数) || 1));", "const 实际并发数 = 拨号参数.proxyConcurrentDials;", "proxy TCP concurrency")

const_admin_apis = r'''
\t\t\t\t\tif (访问路径 === 'admin/connection-config') {
\t\t\t\t\t\tconst headers = { 'Content-Type': 'application/json;charset=utf-8', 'Cache-Control': 'no-store' };
\t\t\t\t\t\tif (!env.KV || typeof env.KV.get !== 'function' || typeof env.KV.put !== 'function') return new Response(JSON.stringify({ error: 'KV binding unavailable' }), { status: 503, headers });
\t\t\t\t\t\tconst defaults = 规范化拨号参数({ tcpConcurrentDials: Number(env.TCP_CONCURRENT_DIAL) || 2, proxyConcurrentDials: Number(env.PROXY_CONCURRENT_DIAL) || 1, preloadRaceDial: ['1', 'true'].includes(String(env.PRELOAD_RACE_DIAL || '').toLowerCase()) });
\t\t\t\t\t\tif (!env.TCP_CONCURRENT_DIAL && defaults.tcpConcurrentDials !== 1 && 识别运营商(request) === 'cmcc') defaults.tcpConcurrentDials = 1;
\t\t\t\t\t\tconst readConfig = async () => { const raw = await env.KV.get('runtime:connection-config'); return { ...规范化拨号参数(raw ? JSON.parse(raw) : {}, defaults), override: !!raw }; };
\t\t\t\t\t\tif (request.method === 'GET') { try { return new Response(JSON.stringify(await readConfig()), { status: 200, headers }); } catch (error) { return new Response(JSON.stringify({ error: error?.message || String(error) }), { status: 500, headers }); } }
\t\t\t\t\t\tif (request.method !== 'POST') return new Response(JSON.stringify({ error: 'Method Not Allowed' }), { status: 405, headers: { ...headers, Allow: 'GET, POST' } });
\t\t\t\t\t\ttry {
\t\t\t\t\t\t\tconst body = await request.json(); if (!body || typeof body !== 'object' || Array.isArray(body)) throw new Error('Invalid JSON body');
\t\t\t\t\t\t\tif (body.reset === true) { if (typeof env.KV.delete === 'function') await env.KV.delete('runtime:connection-config'); else await env.KV.put('runtime:connection-config', '{}'); return new Response(JSON.stringify({ success: true, ...(await readConfig()) }), { status: 200, headers }); }
\t\t\t\t\t\t\tfor (const key of ['tcpConcurrentDials', 'proxyConcurrentDials']) if (body[key] == null || !Number.isInteger(Number(body[key])) || Number(body[key]) < 1 || Number(body[key]) > 8) throw new Error(key + ' must be an integer from 1 to 8');
\t\t\t\t\t\t\tif (typeof body.preloadRaceDial !== 'boolean') throw new Error('preloadRaceDial must be boolean');
\t\t\t\t\t\t\tconst config = 规范化拨号参数(body, defaults);
\t\t\t\t\t\t\tawait env.KV.put('runtime:connection-config', JSON.stringify({ ...config, updatedAt: Date.now() }));
\t\t\t\t\t\t\treturn new Response(JSON.stringify({ success: true, ...config, override: true }), { status: 200, headers });
\t\t\t\t\t\t} catch (error) { return new Response(JSON.stringify({ error: error?.message || String(error) }), { status: 400, headers }); }
\t\t\t\t\t} else if (访问路径 === 'admin/dns-config') {
\t\t\t\t\t\tconst headers = { 'Content-Type': 'application/json;charset=utf-8', 'Cache-Control': 'no-store' };
\t\t\t\t\t\tif (!env.KV || typeof env.KV.get !== 'function' || typeof env.KV.put !== 'function') return new Response(JSON.stringify({ error: 'KV binding unavailable' }), { status: 503, headers });
\t\t\t\t\t\tconst defaults = { forwarding: env.DNS_FORWARD_UPSTREAM || '8.8.4.4:53', doh: env.DNS_DOH_URL || 'https://cloudflare-dns.com/dns-query', dohUpstream: env.DNS_DOH_UPSTREAM_URL || 'https://cloudflare-dns.com/dns-query' };
\t\t\t\t\t\tconst readConfig = async () => {
\t\t\t\t\t\t\tlet saved = {}; const raw = await env.KV.get('runtime:dns-config'); if (raw) saved = JSON.parse(raw) || {};
\t\t\t\t\t\t\tlet publicDohPath = typeof saved.publicDohPath === 'string' && /^[a-f0-9]{48}$/.test(saved.publicDohPath) ? saved.publicDohPath : null;
\t\t\t\t\t\t\tif (!publicDohPath) { publicDohPath = 创建公共DoH路径(); await env.KV.put('runtime:dns-config', JSON.stringify({ ...saved, publicDohPath, updatedAt: Date.now() })); }
\t\t\t\t\t\t\tconst forwardingOverride = typeof saved.forwarding === 'string' && saved.forwarding.trim() ? saved.forwarding : null;
\t\t\t\t\t\t\tconst dohOverride = typeof saved.doh === 'string' && saved.doh.trim() ? saved.doh : null;
\t\t\t\t\t\t\tconst dohUpstreamOverride = typeof saved.dohUpstream === 'string' && saved.dohUpstream.trim() ? saved.dohUpstream : null;
\t\t\t\t\t\t\treturn { forwarding: forwardingOverride || defaults.forwarding, doh: dohOverride || defaults.doh, dohUpstream: dohUpstreamOverride || defaults.dohUpstream, publicDohPath, forwardingOverride: !!forwardingOverride, dohOverride: !!dohOverride, dohUpstreamOverride: !!dohUpstreamOverride };
\t\t\t\t\t\t};
\t\t\t\t\t\tif (request.method === 'GET') { try { return new Response(JSON.stringify(await readConfig()), { status: 200, headers }); } catch (error) { return new Response(JSON.stringify({ error: error?.message || String(error) }), { status: 500, headers }); } }
\t\t\t\t\t\tif (request.method !== 'POST') return new Response(JSON.stringify({ error: 'Method Not Allowed' }), { status: 405, headers: { ...headers, Allow: 'GET, POST' } });
\t\t\t\t\t\ttry {
\t\t\t\t\t\t\tconst body = await request.json(); if (!body || typeof body !== 'object' || Array.isArray(body)) throw new Error('Invalid JSON body');
\t\t\t\t\t\t\tconst forwarding = body.forwarding == null ? '' : String(body.forwarding).trim(), doh = body.doh == null ? '' : String(body.doh).trim(), dohUpstream = body.dohUpstream == null ? '' : String(body.dohUpstream).trim();
\t\t\t\t\t\t\tif (body.rotatePublicPath === true) { let current = {}; try { const raw = await env.KV.get('runtime:dns-config'); if (raw) current = JSON.parse(raw) || {}; } catch (_) {} const publicDohPath = 创建公共DoH路径(); await env.KV.put('runtime:dns-config', JSON.stringify({ ...current, publicDohPath, updatedAt: Date.now() })); return new Response(JSON.stringify({ success: true, ...(await readConfig()) }), { status: 200, headers }); }
\t\t\t\t\t\t\tif (forwarding) { const parsed = new URL('tcp://' + forwarding), port = parsed.port ? Number(parsed.port) : 53; if (!parsed.hostname || !Number.isInteger(port) || port < 1 || port > 65535 || parsed.search || parsed.hash || parsed.username || parsed.password) throw new Error('DNS upstream must be host:port (TCP), e.g. 1.1.1.1:53'); }
\t\t\t\t\t\t\tfor (const [value, label] of [[doh, 'Worker DoH'], [dohUpstream, 'Public DoH upstream']]) { if (!value) continue; const parsed = new URL(value); if (parsed.protocol !== 'https:' || !parsed.hostname || parsed.username || parsed.password) throw new Error(label + ' must use HTTPS and cannot contain credentials'); if (label === 'Public DoH upstream' && parsed.hostname.toLowerCase() === url.hostname.toLowerCase()) throw new Error('Public DoH upstream cannot point to this Worker hostname'); }
\t\t\t\t\t\t\tlet current = {}; try { const raw = await env.KV.get('runtime:dns-config'); if (raw) current = JSON.parse(raw) || {}; } catch (_) {}
\t\t\t\t\t\t\tawait env.KV.put('runtime:dns-config', JSON.stringify({ ...current, forwarding: forwarding || null, doh: doh || null, dohUpstream: dohUpstream || null, updatedAt: Date.now() }));
\t\t\t\t\t\t\treturn new Response(JSON.stringify({ success: true, ...(await readConfig()) }), { status: 200, headers });
\t\t\t\t\t\t} catch (error) { return new Response(JSON.stringify({ error: error?.message || String(error) }), { status: 400, headers }); }
\t\t\t\t\t} else if (访问路径 === 'admin/log.json') {''';
const_admin_apis = const_admin_apis.replace("\\t", "");
replace_once(
    "\t\t\t\t\tif (访问路径 === 'admin/log.json') {// 读取日志内容",
    const_admin_apis + "\n\t\t\t\t\t\tconst 读取日志内容 = await env.KV.get('log.json') || '[]';\n\t\t\t\t\t\treturn new Response(读取日志内容, { status: 200, headers: { 'Content-Type': 'application/json;charset=utf-8' } });\n\t\t\t\t\t} else if (区分大小写访问路径 === 'admin/getCloudflareUsage')",
    "authenticated admin DNS and Connection APIs",
)

path.write_text(source, encoding="utf-8")
print("Applied original-core DNS, public DoH, request-scoped dial controls, and admin APIs.")
