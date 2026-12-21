#!/usr/bin/env python3
from pathlib import Path

path = Path("_worker.js")
source = path.read_text(encoding="utf-8")

def replace_once(old, new, label):
    global source
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one match, found {count}")
    source = source.replace(old, new, 1)

replace_once(
    "\t\tconst host = hosts[0];",
    "\t\tconst host = hosts[0];\n\t\tconst DNS_FORWARD_UPSTREAM = 解析DNS上游(env.DNS_FORWARD_UPSTREAM);\n\t\tconst DNS_DOH_URL = 解析DoH地址(env.DNS_DOH_URL);",
    "request-scoped DNS settings",
)

for old, new, label in [
    ("await turnConnect(checkParsed, 检测主机, 检测端口, TCP连接)", "await turnConnect(checkParsed, 检测主机, 检测端口, TCP连接, DNS_DOH_URL)", "admin TURN DNS"),
    ("await sstpConnect(checkParsed, 检测主机, 检测端口, TCP连接)", "await sstpConnect(checkParsed, 检测主机, 检测端口, TCP连接, DNS_DOH_URL)", "admin SSTP DNS"),
    ("forwardataudp(首包.rawData, 叉桥, udpRespHeader, request)", "forwardataudp(首包.rawData, 叉桥, udpRespHeader, request, null, DNS_FORWARD_UPSTREAM)", "XHTTP first DNS packet"),
    ("forwardataudp(value, 叉桥, udpRespHeader, request)", "forwardataudp(value, 叉桥, udpRespHeader, request, null, DNS_FORWARD_UPSTREAM)", "XHTTP DNS packet"),
    ("forwardataudp(payload, grpcBridge, null, request)", "forwardataudp(payload, grpcBridge, null, request, null, DNS_FORWARD_UPSTREAM)", "gRPC DNS payload"),
    ("forwardataudp(rawData, grpcBridge, null, request)", "forwardataudp(rawData, grpcBridge, null, request, null, DNS_FORWARD_UPSTREAM)", "gRPC DNS frame"),
    ("forwardataudp(chunk, serverSock, null, request)", "forwardataudp(chunk, serverSock, null, request, null, DNS_FORWARD_UPSTREAM)", "WebSocket DNS chunk"),
    ("forwardataudp(rawData, serverSock, respHeader, request)", "forwardataudp(rawData, serverSock, respHeader, request, null, DNS_FORWARD_UPSTREAM)", "WebSocket DNS first frame"),
    ("DoH查询(address, 'A')", "DoH查询(address, 'A', DNS_DOH_URL)", "preload A lookup"),
    ("DoH查询(address, 'AAAA')", "DoH查询(address, 'AAAA', DNS_DOH_URL)", "preload AAAA lookup"),
    ("turnConnect(ctx代理参数, host, portNum, TCP连接)", "turnConnect(ctx代理参数, host, portNum, TCP连接, DNS_DOH_URL)", "TURN outbound DNS"),
    ("sstpConnect(ctx代理参数, host, portNum, TCP连接)", "sstpConnect(ctx代理参数, host, portNum, TCP连接, DNS_DOH_URL)", "SSTP outbound DNS"),
    ("解析地址端口(ctx反代IP, host, yourUUID)", "解析地址端口(ctx反代IP, host, yourUUID, DNS_DOH_URL)", "proxy IP DNS"),
    ("async function forwardataudp(udpChunk, webSocket, respHeader, request, 响应封装器 = null) {", "async function forwardataudp(udpChunk, webSocket, respHeader, request, 响应封装器 = null, DNS上游 = { hostname: '8.8.4.4', port: 53 }) {", "DNS forwarder signature"),
    ("log(`[UDP转发] 收到 DNS 请求: ${请求字节数}B -> 8.8.4.4:53`);", "log(`[UDP转发] 收到 DNS 请求: ${请求字节数}B -> ${DNS上游.hostname}:${DNS上游.port}`);", "DNS forwarder log"),
    ("const tcpSocket = TCP连接({ hostname: '8.8.4.4', port: 53 });", "const tcpSocket = TCP连接({ hostname: DNS上游.hostname, port: DNS上游.port });", "DNS upstream socket"),
    ("async function turnConnect(proxy, targetHost, targetPort, TCP连接) {", "async function turnConnect(proxy, targetHost, targetPort, TCP连接, DoH解析服务 = 'https://cloudflare-dns.com/dns-query') {", "TURN signature"),
    ("DoH查询(resolvedTargetHost, 'A')", "DoH查询(resolvedTargetHost, 'A', DoH解析服务)", "TURN DoH"),
    ("async function sstpConnect(proxy, targetHost, targetPort, TCP连接) {", "async function sstpConnect(proxy, targetHost, targetPort, TCP连接, DoH解析服务 = 'https://cloudflare-dns.com/dns-query') {", "SSTP signature"),
    ("DoH查询(target, 'A')", "DoH查询(target, 'A', DoH解析服务)", "SSTP DoH"),
    ("async function 解析地址端口(proxyIP, 目标域名 = 'dash.cloudflare.com', UUID = '00000000-0000-4000-8000-000000000000') {", "async function 解析地址端口(proxyIP, 目标域名 = 'dash.cloudflare.com', UUID = '00000000-0000-4000-8000-000000000000', DoH解析服务 = 'https://cloudflare-dns.com/dns-query') {", "proxy IP resolver signature"),
    ("DoH查询(地址, 'TXT')", "DoH查询(地址, 'TXT', DoH解析服务)", "proxy TXT lookup"),
    ("DoH查询(地址, 'A')", "DoH查询(地址, 'A', DoH解析服务)", "proxy A lookup"),
    ("DoH查询(地址, 'AAAA')", "DoH查询(地址, 'AAAA', DoH解析服务)", "proxy AAAA lookup"),
]:
    replace_once(old, new, label)

call = "await forwardataudp(tcpDNS查询, webSocket, null, request, (dnsRespChunk) => {"
start = source.index(call)
end = source.index("\n\t\t});", start)
source = source[:end] + source[end:].replace("\n\t\t});", "\n\t\t}, DNS_FORWARD_UPSTREAM);", 1)

replace_once(
    "if (!hostname || !Number.isInteger(port) || port < 1 || port > 65535 || url.pathname !== '/' || url.username || url.password) throw new Error('invalid DNS upstream');",
    "if (!hostname || !Number.isInteger(port) || port < 1 || port > 65535 || (url.pathname && url.pathname !== '/') || url.search || url.hash || url.username || url.password) throw new Error('invalid DNS upstream');",
    "DNS upstream URL validation",
)
replace_once(
    "const 缓存键 = `${规范化域名}:${规范化记录类型}`;",
    "const 缓存键 = DoH解析服务 + '|' + 规范化域名 + ':' + 规范化记录类型;",
    "resolver-specific DoH cache key",
)

helpers = """function 解析DNS上游(value) {
\tconst fallback = { hostname: '8.8.4.4', port: 53 };
\tif (typeof value !== 'string' || !value.trim()) return fallback;
\ttry {
\t\tconst url = new URL(`tcp://${value.trim()}`);
\t\tconst hostname = url.hostname.replace(/^\\[|\\]$/g, '');
\t\tconst port = url.port ? Number(url.port) : 53;
\t\tif (!hostname || !Number.isInteger(port) || port < 1 || port > 65535 || url.pathname !== '/' || url.username || url.password) throw new Error('invalid DNS upstream');
\t\treturn { hostname, port };
\t} catch (error) {
\t\tconsole.warn(`[DNS配置] DNS_FORWARD_UPSTREAM نامعتبر است؛ استفاده از 8.8.4.4:53: ${error.message}`);
\t\treturn fallback;
\t}
}
function 解析DoH地址(value) {
\tconst fallback = 'https://cloudflare-dns.com/dns-query';
\tif (typeof value !== 'string' || !value.trim()) return fallback;
\ttry {
\t\tconst url = new URL(value.trim());
\t\tif (url.protocol !== 'https:' || !url.hostname || url.username || url.password) throw new Error('DoH endpoint must use HTTPS without embedded credentials');
\t\treturn url.toString();
\t} catch (error) {
\t\tconsole.warn(`[DNS配置] DNS_DOH_URL نامعتبر است؛ استفاده از Cloudflare DoH: ${error.message}`);
\t\treturn fallback;
\t}
}
"""
replace_once("const DoH缓存 = {};", helpers + "const DoH缓存 = {};", "DNS configuration helpers")

# The UDP DNS-over-TCP adapter has a response wrapper; pass the request-scoped upstream after it.
path.write_text(source, encoding="utf-8")
print("Applied request-scoped DNS_FORWARD_UPSTREAM and DNS_DOH_URL settings.")
