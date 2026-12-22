#!/usr/bin/env python3
"""Complete the English admin locale without editing the large generated HTML by hand."""
from pathlib import Path
import json
import re

path = Path("EDT/admin/index.html")
source = path.read_text(encoding="utf-8")
source, lang_count = re.subn(r"<html\\b([^>]*)>", lambda m: "<html" + re.sub(r'\\blang=(["\\\']).*?\\1', 'lang="en"', m.group(1)) + ('' if re.search(r'\\blang=', m.group(1)) else ' lang="en"') + ">", source, count=1)
marker = '<script type="application/json" id="edt-en-dictionary">'
start = source.find(marker)
if start < 0:
    raise SystemExit("English translation dictionary marker not found")
start += len(marker)
end = source.find("</script>", start)
if end < 0:
    raise SystemExit("English translation dictionary is not closed")
dictionary = json.loads(source[start:end])

translations = {
    "🐣 我是小白！我想简单点！": "🐣 Simple mode",
    "边缘函数 / 代理": "Edge function / Proxy",
    "静态站点 / 资源": "Static site / Assets",
    "」。ALPN 用于显式指定节点所使用的应用层协议优先级，属于": "ALPN explicitly sets the application-layer protocol preference used by the node. It is part of",
    "🌐 网页界面": "🌐 Web interface",
    "🖥️ 图形界面": "🖥️ Graphical interface",
    "⌨️ 命令行CLI": "⌨️ Command-line CLI",
    "TCP Sockets 官方文档": "TCP Sockets documentation",
    "；真正让它跑起来，还得靠一次订阅更新，加一个够新的客户端。": "To make it work, refresh the subscription and use a sufficiently recent client.",
    "让节点去跟服务器打一次招呼，然后在旁边偷偷瞄一眼它报的域名——这个动作就叫「抓包」。嫌抓包麻烦没关系，": "Have the node contact the server while inspecting the hostname it reports—this is packet capture. If packet capture is inconvenient,",
    "或": "or",
    "从": "from",
    "缺少占位符 {{IP:PORT}}": "Missing placeholder {{IP:PORT}}",
    "网络 (Network) > gRPC > 开启 ✅": "Network > gRPC > Enabled ✅",
    "我已开启 gRPC": "I have enabled gRPC",
    "SSL/TLS > 边缘证书 > 始终使用 HTTPS >": "SSL/TLS > Edge Certificates > Always Use HTTPS >",
    "时，Xray 会套用内置默认值（并发 16-32、请求 600-900、可复用 1800-3000 秒，均随机）；一旦填写其中": "When these fields are left blank, Xray uses randomized built-in defaults (concurrency 16–32, requests 600–900, reuse 1,800–3,000 seconds). Once any field is set,",
    "XHTTP 传输配置": "XHTTP transport settings",
    "否": "No",
    "是": "Yes"
}
for key, value in translations.items():
    dictionary[key] = value

encoded = json.dumps(dictionary, ensure_ascii=False, separators=(",", ":"))
source = source[:start] + encoded + source[end:]
path.write_text(source, encoding="utf-8")
print(f"Applied {len(translations)} English UI translations; HTML language is en.")
