#!/usr/bin/env python3
from pathlib import Path

source = Path("_worker.js").read_text(encoding="utf-8")
assert "const DNS_FORWARD_UPSTREAM = 解析DNS上游(env.DNS_FORWARD_UPSTREAM);" in source
assert "const DNS_DOH_URL = 解析DoH地址(env.DNS_DOH_URL);" in source
assert "url.pathname && url.pathname !== '/'" in source
assert "DoH解析服务 + '|' + 规范化域名 + ':' + 规范化记录类型" in source
assert "TCP连接({ hostname: DNS上游.hostname, port: DNS上游.port })" in source
assert "DNS_FORWARD_UPSTREAM);" in source
assert "DNS_DOH_URL)" in source
assert "async function turnConnect(proxy, targetHost, targetPort, TCP连接, DoH解析服务" in source
assert "async function sstpConnect(proxy, targetHost, targetPort, TCP连接, DoH解析服务" in source
assert "async function 解析地址端口(proxyIP, 目标域名 = 'dash.cloudflare.com', UUID = '00000000-0000-4000-8000-000000000000', DoH解析服务" in source
assert "const tcpSocket = TCP连接({ hostname: '8.8.4.4', port: 53 });" not in source
assert "DoH查询(resolvedTargetHost, 'A', DoH解析服务)" in source
assert "DoH查询(target, 'A', DoH解析服务)" in source
assert "DoH查询(地址, 'TXT', DoH解析服务)" in source
assert "DoH查询(地址, 'AAAA', DoH解析服务)" in source
print("Configurable DNS upstream invariants: PASS")
