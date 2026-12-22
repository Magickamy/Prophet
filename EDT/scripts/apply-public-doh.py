#!/usr/bin/env python3
from pathlib import Path
import re

path = Path("_worker.js")
source = path.read_text(encoding="utf-8")

# A completed patch is a strict no-op on subsequent validation/release passes.
if "async function 处理公共DoH请求(request, env, runtimeConfig)" in source:
    print("Public DoH endpoint already present; patch is idempotent.")
    raise SystemExit(0)

def sub_once(pattern, replacement, label):
    global source
    updated, count = re.subn(pattern, replacement, source, count=1, flags=re.MULTILINE)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one match, found {count}")
    source = updated

helper = """
function 创建公共DoH路径() {
	const bytes = new Uint8Array(24);
	crypto.getRandomValues(bytes);
	return 'dns-query/' + Array.from(bytes, byte => byte.toString(16).padStart(2, '0')).join('');
}

async function 处理公共DoH请求(request, env, runtimeConfig) {
	const corsHeaders = {
		'Access-Control-Allow-Origin': '*',
		'Access-Control-Allow-Methods': 'GET, POST, OPTIONS',
		'Access-Control-Allow-Headers': 'Content-Type, Accept',
		'Cache-Control': 'no-store',
		'X-Content-Type-Options': 'nosniff'
	};
	const respondError = (status, message, extra = {}) => new Response(message, {
		status, headers: { ...corsHeaders, 'Content-Type': 'text/plain; charset=utf-8', ...extra }
	});
	if (request.method === 'OPTIONS') return new Response(null, { status: 204, headers: corsHeaders });
	if (request.method !== 'GET' && request.method !== 'POST') {
		return respondError(405, 'Method Not Allowed', { 'Allow': 'GET, POST, OPTIONS' });
	}
	const upstream = typeof runtimeConfig?.dohUpstream === 'string' && runtimeConfig.dohUpstream.trim()
		? runtimeConfig.dohUpstream.trim()
		: (env.DNS_DOH_UPSTREAM_URL || 'https://cloudflare-dns.com/dns-query');
	let upstreamURL;
	try {
		upstreamURL = new URL(upstream);
		if (upstreamURL.protocol !== 'https:' || !upstreamURL.hostname || upstreamURL.username || upstreamURL.password) {
			throw new Error('Invalid upstream URL');
		}
		if (upstreamURL.hostname.toLowerCase() === new URL(request.url).hostname.toLowerCase()) {
			return respondError(503, 'DoH upstream must not point to this Worker hostname');
		}
	} catch (_) {
		return respondError(503, 'DoH upstream is not configured correctly');
	}
	let payload;
	if (request.method === 'GET') {
		const encoded = new URL(request.url).searchParams.get('dns');
		if (!encoded || !/^[A-Za-z0-9_-]+$/.test(encoded)) return respondError(400, 'Missing or invalid dns parameter');
		try {
			const base64 = encoded.replace(/-/g, '+').replace(/_/g, '/');
			const binary = atob(base64 + '='.repeat((4 - base64.length % 4) % 4));
			payload = Uint8Array.from(binary, ch => ch.charCodeAt(0));
		} catch (_) { return respondError(400, 'Invalid base64url DNS message'); }
	} else {
		const contentType = (request.headers.get('Content-Type') || '').split(';')[0].trim().toLowerCase();
		if (contentType !== 'application/dns-message') return respondError(415, 'Content-Type must be application/dns-message');
		const declaredLength = Number(request.headers.get('Content-Length') || 0);
		if (declaredLength > 4096) return respondError(413, 'DNS message exceeds 4096 bytes');
		if (!request.body) return respondError(400, 'DNS message body is required');
		const reader = request.body.getReader();
		const chunks = [];
		let total = 0;
		try {
			while (true) {
				const { value, done } = await reader.read();
				if (done) break;
				total += value.byteLength;
				if (total > 4096) {
					await reader.cancel();
					return respondError(413, 'DNS message exceeds 4096 bytes');
				}
				chunks.push(value);
			}
		} catch (_) { return respondError(400, 'Could not read DNS message'); }
		payload = new Uint8Array(total);
		let offset = 0;
		for (const chunk of chunks) { payload.set(chunk, offset); offset += chunk.byteLength; }
	}
	if (!payload || payload.byteLength < 12 || payload.byteLength > 4096) return respondError(400, 'DNS message length must be 12–4096 bytes');
	try {
		const query = await fetch(upstreamURL.toString(), {
			method: 'POST',
			headers: { 'Content-Type': 'application/dns-message', 'Accept': 'application/dns-message' },
			body: payload,
			redirect: 'manual'
		});
		if (!query.ok) return respondError(502, 'DoH upstream returned HTTP ' + query.status);
		const responseType = (query.headers.get('Content-Type') || '').split(';')[0].trim().toLowerCase();
		if (responseType !== 'application/dns-message') return respondError(502, 'DoH upstream returned an invalid content type');
		const headers = new Headers(corsHeaders);
		headers.set('Content-Type', 'application/dns-message');
		return new Response(query.body, { status: 200, headers });
	} catch (_) {
		return respondError(502, 'DoH upstream request failed');
	}
}
"""
sub_once(
    r"///////////////////////////////////////////////////////主程序入口///////////////////////////////////////////////",
    lambda m: helper + "\n" + m.group(0),
    "public DoH handler",
)
sub_once(
    r"^([ \t]*)const 访问路径 = url\.pathname\.slice\(1\)\.toLowerCase\(\);$",
    lambda m: m.group(0) + "\n" + m.group(1) + "if (DNS运行时配置.publicDohPath && 访问路径 === DNS运行时配置.publicDohPath) return await 处理公共DoH请求(request, env, DNS运行时配置);",
    "public DoH route",
)
sub_once(
    r"^([ \t]*)doh: env\.DNS_DOH_URL \|\| 'https://cloudflare-dns\.com/dns-query'$",
    lambda m: m.group(1) + "doh: env.DNS_DOH_URL || 'https://cloudflare-dns.com/dns-query',\n" + m.group(1) + "dohUpstream: env.DNS_DOH_UPSTREAM_URL || 'https://cloudflare-dns.com/dns-query'",
    "DoH upstream default",
)
sub_once(
    r"^([ \t]*)const dohOverride = typeof saved\.doh === 'string' && saved\.doh\.trim\(\) \? saved\.doh : null;$",
    lambda m: m.group(0) + "\n" + m.group(1) + "const dohUpstreamOverride = typeof saved.dohUpstream === 'string' && saved.dohUpstream.trim() ? saved.dohUpstream : null;\n" + m.group(1) + "let publicDohPath = typeof saved.publicDohPath === 'string' && /^dns-query\\/[a-f0-9]{48}$/.test(saved.publicDohPath) ? saved.publicDohPath : null;\n" + m.group(1) + "if (!publicDohPath) {\n" + m.group(1) + "\tpublicDohPath = 创建公共DoH路径();\n" + m.group(1) + "\tawait env.KV.put('runtime:dns-config', JSON.stringify({ ...saved, publicDohPath, updatedAt: Date.now() }));\n" + m.group(1) + "}",
    "DoH upstream KV override",
)
sub_once(
    r"^([ \t]*)doh: dohOverride \|\| defaults\.doh,$\n([ \t]*)forwardingOverride: !!forwardingOverride,$\n([ \t]*)dohOverride: !!dohOverride$",
    lambda m: m.group(1) + "doh: dohOverride || defaults.doh,\n" + m.group(1) + "dohUpstream: dohUpstreamOverride || defaults.dohUpstream,\n" + m.group(1) + "publicDohPath,\n" + m.group(2) + "forwardingOverride: !!forwardingOverride,\n" + m.group(3) + "dohOverride: !!dohOverride,\n" + m.group(3) + "dohUpstreamOverride: !!dohUpstreamOverride",
    "DoH upstream admin response",
)
sub_once(
    r"^([ \t]*)const doh = body\.doh == null \? '' : String\(body\.doh\)\.trim\(\);$",
    lambda m: m.group(0) + "\n" + m.group(1) + "const dohUpstream = body.dohUpstream == null ? '' : String(body.dohUpstream).trim();\n" + m.group(1) + "if (body.rotatePublicPath === true) {\n" + m.group(1) + "\tlet current = {};\n" + m.group(1) + "\ttry { const raw = await env.KV.get('runtime:dns-config'); if (raw) current = JSON.parse(raw) || {}; } catch (_) {}\n" + m.group(1) + "\tconst publicDohPath = 创建公共DoH路径();\n" + m.group(1) + "\tawait env.KV.put('runtime:dns-config', JSON.stringify({ ...current, publicDohPath, updatedAt: Date.now() }));\n" + m.group(1) + "\treturn new Response(JSON.stringify({ success: true, ...(await readConfig()) }), { status: 200, headers });\n" + m.group(1) + "}\n" + m.group(1) + "const publicDohPath = (await readConfig()).publicDohPath;",
    "DoH upstream request input",
)
sub_once(
    r"^([ \t]*)if \(doh\) \{\n([ \t]*)const parsed = new URL\(doh\);\n([ \t]*)if \(parsed\.protocol !== 'https:' \|\| !parsed\.hostname \|\| parsed\.username \|\| parsed\.password\) throw new Error\('DoH URL must use HTTPS and cannot contain credentials'\);\n([ \t]*)\}$",
    lambda m: m.group(0) + "\n" + m.group(1) + "if (dohUpstream) {\n" + m.group(2) + "const parsed = new URL(dohUpstream);\n" + m.group(3) + "if (parsed.protocol !== 'https:' || !parsed.hostname || parsed.username || parsed.password) throw new Error('Public DoH upstream must use HTTPS and cannot contain credentials');\n" + m.group(3) + "if (parsed.hostname.toLowerCase() === url.hostname.toLowerCase()) throw new Error('Public DoH upstream cannot point to this Worker hostname');\n" + m.group(4) + "}",
    "DoH upstream validation",
)
sub_once(
    r"^([ \t]*)doh: doh \|\| null,$\n([ \t]*)updatedAt: Date\.now\(\)$",
    lambda m: m.group(1) + "doh: doh || null,\n" + m.group(1) + "dohUpstream: dohUpstream || null,\n" + m.group(1) + "publicDohPath,\n" + m.group(2) + "updatedAt: Date.now()",
    "Persist public DoH upstream",
)

path.write_text(source, encoding="utf-8")
print("Applied public RFC 8484 DoH endpoint and separate runtime upstream setting.")
