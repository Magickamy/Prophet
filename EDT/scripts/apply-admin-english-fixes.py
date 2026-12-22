#!/usr/bin/env python3
"""Complete the English admin locale without editing the large generated HTML by hand."""
from pathlib import Path
import json
import re

path = Path("EDT/admin/index.html")
source = path.read_text(encoding="utf-8")
source = re.sub(r"<html\b[^>]*>", '<html lang="en">', source, count=1)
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

translations.update({
    "无": "None", "该": "This", "字段": "Field", "紧张": "Critical", "位置": "Location",
    "选择": "Select", "未返回": "Not returned", "（镜像": "(Mirror", "已脱敏": "Redacted",
    "已停止": "Stopped", "更新于": "Updated", "公开库": "Public list", "验证中": "Validating",
    "未填写": "Not set", "地区:": "Region:", "黄牌警告": "Warning", "请求失败": "Request failed",
    "等待优选": "Waiting for preferred endpoint", "优选反代": "Preferred proxy",
    "电信优选": "China Telecom preferred", "联通优选": "China Unicom preferred",
    "移动优选": "China Mobile preferred", "官方优选": "Official preferred",
    "新增功能": "New features", "问题修复": "Bug fixes", "功能改进": "Improvements",
    "功能移除": "Removed features", "未知版本": "Unknown version", "设置页面": "Settings page",
    "参数配置": "Parameter settings", "清除配置": "Clear configuration", "逼近上限": "Approaching limit",
    "自动获取": "Automatic", "，则添加": ", then add", "订阅转换": "Subscription conversion",
    "获取订阅": "Get subscription", "登录后台": "Open admin panel", "保存配置": "Save configuration",
    "重置配置": "Reset configuration", "未知地区": "Unknown region", "保存失败": "Save failed",
    "网页界面": "Web interface", "图形界面": "Graphical interface", "重新加载": "Reload",
    "重新匹配": "Rematch", "复制域名": "Copy hostname", "删除域名": "Delete hostname",
    "失败/超时": "Failed / timed out", "← 使用中": "← Active", "网络不可用": "Network unavailable",
    "TLS分片": "TLS fragmentation", "已复制 ✓": "Copied ✓", "请手动复制": "Please copy manually",
    "未命名工具": "Unnamed tool", "并行探测胜出": "Parallel probe winner",
    "无可用IP库": "No IP database available", "完整节点路径": "Full node path",
    "启用0RTT": "Enable 0-RTT", "国际 DNS": "International DNS", "阿里 DoH": "Alibaba DoH",
    "愛料理 HK": "iCook HK", "CM科技大学": "CM University of Science and Technology",
    "大英百科全书": "Encyclopaedia Britannica", "路径模板配置": "Path template settings",
    "进入小白模式": "Enter simple mode", "源码重组失败": "Source reconstruction failed",
    "源码生成失败": "Source generation failed", "加载日志失败": "Failed to load logs",
    "🔧 自定义": "🔧 Custom", "保存中...": "Saving...", "命令行CLI": "Command-line CLI",
    "加载配置失败:": "Failed to load configuration:", "暂无可复制代码": "No code available to copy",
    "未发现目标标识": "Target identifier not found", "HTTP代理:": "HTTP proxy:",
    "TURN代理:": "TURN proxy:", "SSTP代理:": "SSTP proxy:", "请输入代理地址": "Enter a proxy address",
    "清除配置失败:": "Failed to clear configuration:", "❌ 验证失败:": "❌ Validation failed:",
    "❌ 清除失败:": "❌ Clear failed:", "❌ 清除出错:": "❌ Error while clearing:",
    "CF官方列表v4": "Cloudflare official list v4", "CF官方列表v6": "Cloudflare official list v6",
    "CM优选列表v4": "CM preferred list v4", "优选域名请求失败": "Preferred hostname request failed",
    "腾讯国密 DoH": "Tencent SM DoH", "源码晶格重组完成": "Source lattice reconstruction complete",
    "等待源码重组完成": "Waiting for source reconstruction", "远端内容捕获完成": "Remote content capture complete",
    "HTTPS代理:": "HTTPS proxy:", "代理地址格式无效": "Invalid proxy address format",
    "⏳ 验证中...": "⏳ Validating...", "❌ 响应内容无效": "❌ Invalid response content",
    ">失败": "> Failed", "更新日志加载失败:": "Failed to load release notes:",
    "加载自定义IP失败": "Failed to load custom IPs", "其他 ECH 域名": "Other ECH domains",
    "Lido 流动质押": "Lido liquid staking", "📋 点击复制代码": "📋 Click to copy code",
    "字符晶格正在重映射": "Character lattice is being remapped", "SOCKS5代理:": "SOCKS5 proxy:",
    "返回结果缺少经纬度": "Response is missing coordinates", "SUBAPI 列表": "SUBAPI list",
    "加载预设模板失败:": "Failed to load preset templates:", "✅ 启用状态已保存": "✅ Enabled state saved",
    "探测无结果，退回首选": "No probe result; falling back to preferred option",
    "\${lines} 行": "\${lines} lines", "行": "lines",
    "更新日志尚未加载完成": "Release notes have not finished loading",
    "已自动清洗为纯域名：": "Automatically normalized to hostname:",
    "常用设置已经为你收好": "Common settings are ready",
    "已激活专属源码解码仓": "Dedicated source decoder activated",
    "sstp[住宅家宽]": "sstp [Residential ISP]", "请求失败 (HTTP": "Request failed (HTTP",
    ">墙外测试": "> External network test", ">清除筛选": "> Clear filters", ">阻断测试": "> Blocking test",
    "AS13335列表v4": "AS13335 list v4", "AS13335列表v6": "AS13335 list v6",
    "OPTIONS 不可用": "OPTIONS unavailable", "最新版本 / 当前使用": "Latest version / Current",
    "🔐 等待源码混淆重组": "🔐 Waiting for source obfuscation and reconstruction",
    "Snippets 字典": "Snippets dictionary", "目标标识已完成随机扰动": "Target identifier randomized",
    "源码缩进已完成随机排版": "Source indentation randomized", "UUID为空，无法复制": "UUID is empty; cannot copy",
    "🌐 HTTP代理验证": "🌐 HTTP proxy validation", "🔁 TURN代理验证": "🔁 TURN proxy validation",
    "🔐 SSTP代理验证": "🔐 SSTP proxy validation", "❌ 请输入链式代理地址": "❌ Enter the chained proxy address",
    "加载路径模板预设失败:": "Failed to load path template presets:", "Chat ID 无效:": "Invalid Chat ID:",
    ">测速已停止": "> Speed test stopped", "Read\\" 权限即可": "Read permission is sufficient",
    "AS209242列表v4": "AS209242 list v4", "AS209242列表v6": "AS209242 list v6",
    "Godot 开源游戏引擎": "Godot open-source game engine",
    "Kyocera 集团官网": "Kyocera Group official website",
    "复制失败，请手动复制代码": "Copy failed. Please copy the code manually.",
    "📋 已复制UUID的值": "📋 UUID value copied", "🌐 HTTPS代理验证": "🌐 HTTPS proxy validation",
    "❌ 链式代理地址格式无效": "❌ Invalid chained proxy address",
    "❌ 请求失败 (HTTP": "❌ Request failed (HTTP", ">请先选择地区": "> Select a region first",
    "当前版本不在更新日志条目中": "The current version is not listed in the release notes",
    "远端源码流与字典矩阵已接入": "Remote source stream and dictionary matrix connected",
    "专属 UUID 指纹已注入": "Dedicated UUID fingerprint injected",
    "🔒 SOCKS5代理验证": "🔒 SOCKS5 proxy validation",
    "❌ 优选域名/IP不能为空": "❌ Preferred hostname/IP cannot be empty",
    "🔑 如何修改 UUID？": "🔑 How to change the UUID?",
    "📍 自定义优选 填写说明": "📍 Custom preferred endpoint instructions",
    "Bot Token 无效:": "Invalid Bot Token:", ">正在加载...": "> Loading...",
    "复制失败，请手动复制UUID": "Copy failed. Please copy the UUID manually.",
    "当前后端版本暂不支持链式代理": "The current backend version does not support chained proxies",
    "Telegram 配置已清除": "Telegram configuration cleared",
    "及后续版本将陆续停止支持\\"": "and subsequent versions will be phased out.",
    "Prometheus 监控系统": "Prometheus monitoring system"
})
source = re.sub(r'(/admin/dashboard-theme\\.css\\?v=)\\d+', r'\\g<1>8', source)
source = re.sub(r'(/admin/dashboard-theme\\.js\\?v=)\\d+', r'\\g<1>8', source)

for key, value in translations.items():
    dictionary[key] = value

encoded = json.dumps(dictionary, ensure_ascii=False, separators=(",", ":"))
source = source[:start] + encoded + source[end:]
path.write_text(source, encoding="utf-8")
print(f"Applied {len(translations)} English UI translations; HTML language is en.")
