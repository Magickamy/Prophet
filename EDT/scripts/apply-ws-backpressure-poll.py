from pathlib import Path

path = Path("_worker.js")
source = path.read_text(encoding="utf-8")
marker = "let 轮询间隔毫秒 = 1;"
if marker in source:
    print("Adaptive WebSocket polling candidate already applied.")
else:
    old = """\t\tconst 开始等待时间 = performance.now();
\t\tif (diagnostics) diagnostics.waitCount++;
\t\twhile (webSocket.readyState === WebSocket.OPEN && webSocket.bufferedAmount > WS发送积压低水位字节) {
\t\t\tif (performance.now() - 开始等待时间 > 30000) throw new Error('WebSocket send buffer stalled for 30 seconds');
\t\t\tawait new Promise(resolve => setTimeout(resolve, 1));
\t\t}
"""
    new = """\t\tconst 开始等待时间 = performance.now();
\t\tlet 轮询间隔毫秒 = 1;
\t\tlet 上次积压字节 = webSocket.bufferedAmount;
\t\tif (diagnostics) diagnostics.waitCount++;
\t\twhile (webSocket.readyState === WebSocket.OPEN && webSocket.bufferedAmount > WS发送积压低水位字节) {
\t\t\tif (performance.now() - 开始等待时间 > 30000) throw new Error('WebSocket send buffer stalled for 30 seconds');
\t\t\tawait new Promise(resolve => setTimeout(resolve, 轮询间隔毫秒));
\t\t\tconst 当前积压字节 = webSocket.bufferedAmount;
\t\t\t轮询间隔毫秒 = 当前积压字节 < 上次积压字节 ? 1 : Math.min(2, 轮询间隔毫秒 + 1);
\t\t\t上次积压字节 = 当前积压字节;
\t\t}
"""
    if source.count(old) != 1:
        raise SystemExit(f"Expected one exact WebSocket backpressure block, found {source.count(old)}")
    path.write_text(source.replace(old, new, 1), encoding="utf-8")
    print("Applied adaptive WebSocket polling candidate.")
