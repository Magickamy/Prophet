#!/usr/bin/env python3
from pathlib import Path

path = Path("_worker.js")
source = path.read_text(encoding="utf-8")

def replace_once(old, new, label):
    global source
    if new in source and old not in source:
        return
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one match, found {count}")
    source = source.replace(old, new, 1)

# RFC 8484 endpoint: public POST and GET wire-format requests, fixed upstream only.
helper = r"""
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
	let upstream = typeof runtimeConfig?.dohUpstream === 'string' && runtimeConfig.dohUpstream.trim()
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
		const length = query.headers.get('Content-Length');
		if (length) headers.set('Content-Length', length);
		return new Response(query.body, { status: 200, headers });
	} catch (_) {
		return respondError(502, 'DoH upstream request failed');
	}
}
"""

anchor = "///////////////////////////////////////////////////////主程序入口///////////////////////////////////////////////"
replace_once(anchor, helper + "\n" + anchor, "public DoH handler")

# Route before all proxy/admin routing. This keeps /dns-query out of POST tunnel handling.
route_anchor = "\t\tconst 访问路径 = url.pathname.slice(1).toLowerCase();"
replace_once(
    route_anchor,
    route_anchor + "\n\t\tif (访问路径 === 'dns-query') return await 处理公共DoH请求(request, env, DNS运行时配置);",
    "public DoH route",
)

# Add a distinct upstream field to the existing authenticated DNS admin API.
replace_once(
    "\t\t\t\t\t\t\tdoh: env.DNS_DOH_URL || 'https://cloudflare-dns.com/dns-query'\n",
    "\t\t\t\t\t\t\tdoh: env.DNS_DOH_URL || 'https://cloudflare-dns.com/dns-query',\n\t\t\t\t\t\t\tdohUpstream: env.DNS_DOH_UPSTREAM_URL || 'https://cloudflare-dns.com/dns-query'\n",
    "DoH upstream default",
)
replace_once(
    "\t\t\t\t\t\t\tconst dohOverride = typeof saved.doh === 'string' && saved.doh.trim() ? saved.doh : null;\n",
    "\t\t\t\t\t\t\tconst dohOverride = typeof saved.doh === 'string' && saved.doh.trim() ? saved.doh : null;\n\t\t\t\t\t\t\tconst dohUpstreamOverride = typeof saved.dohUpstream === 'string' && saved.dohUpstream.trim() ? saved.dohUpstream : null;\n",
    "DoH upstream KV override",
)
replace_once(
    "\t\t\t\t\t\t\t\tdoh: dohOverride || defaults.doh,\n\t\t\t\t\t\t\t\tforwardingOverride: !!forwardingOverride,\n\t\t\t\t\t\t\t\tdohOverride: !!dohOverride\n",
    "\t\t\t\t\t\t\t\tdoh: dohOverride || defaults.doh,\n\t\t\t\t\t\t\t\tdohUpstream: dohUpstreamOverride || defaults.dohUpstream,\n\t\t\t\t\t\t\t\tforwardingOverride: !!forwardingOverride,\n\t\t\t\t\t\t\t\tdohOverride: !!dohOverride,\n\t\t\t\t\t\t\t\tdohUpstreamOverride: !!dohUpstreamOverride\n",
    "DoH upstream admin response",
)
replace_once(
    "\t\t\t\t\t\tconst doh = body.doh == null ? '' : String(body.doh).trim();\n",
    "\t\t\t\t\t\tconst doh = body.doh == null ? '' : String(body.doh).trim();\n\t\t\t\t\t\tconst dohUpstream = body.dohUpstream == null ? '' : String(body.dohUpstream).trim();\n",
    "DoH upstream request input",
)
replace_once(
    "\t\t\t\t\t\tif (doh) {\n\t\t\t\t\t\t\tconst parsed = new URL(doh);\n\t\t\t\t\t\t\tif (parsed.protocol !== 'https:' || !parsed.hostname || parsed.username || parsed.password) throw new Error('DoH URL must use HTTPS and cannot contain credentials');\n\t\t\t\t\t\t}\n",
    "\t\t\t\t\t\tif (doh) {\n\t\t\t\t\t\t\tconst parsed = new URL(doh);\n\t\t\t\t\t\t\tif (parsed.protocol !== 'https:' || !parsed.hostname || parsed.username || parsed.password) throw new Error('DoH URL must use HTTPS and cannot contain credentials');\n\t\t\t\t\t\t}\n\t\t\t\t\t\tif (dohUpstream) {\n\t\t\t\t\t\t\tconst parsed = new URL(dohUpstream);\n\t\t\t\t\t\t\tif (parsed.protocol !== 'https:' || !parsed.hostname || parsed.username || parsed.password) throw new Error('Public DoH upstream must use HTTPS and cannot contain credentials');\n\t\t\t\t\t\t\tif (parsed.hostname.toLowerCase() === url.hostname.toLowerCase()) throw new Error('Public DoH upstream cannot point to this Worker hostname');\n\t\t\t\t\t\t}\n",
    "DoH upstream validation",
)
replace_once(
    "\t\t\t\t\t\t\tdoh: doh || null,\n\t\t\t\t\t\t\tupdatedAt: Date.now()\n",
    "\t\t\t\t\t\t\tdoh: doh || null,\n\t\t\t\t\t\t\tdohUpstream: dohUpstream || null,\n\t\t\t\t\t\t\tupdatedAt: Date.now()\n",
    "Persist public DoH upstream",
)

path.write_text(source, encoding="utf-8")
print("Applied public RFC 8484 DoH endpoint and separate runtime upstream setting.")
