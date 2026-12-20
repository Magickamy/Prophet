from pathlib import Path

path = Path("_worker.js")
source = path.read_text(encoding="utf-8")

old_constants = "const 下行Grain包字节 = 32 * 1024, 下行Grain尾部阈值 = 512, 下行Grain低水位字节 = Math.max(4096, 下行Grain尾部阈值 * 12), 下行Grain最大等待轮次 = 4;"
new_constants = (
    "const 下行Grain包字节 = 32 * 1024, 下行Grain尾部阈值 = 512, 下行Grain最大等待轮次 = 2;\n"
    "const WS发送积压高水位字节 = 8 * 1024 * 1024, WS发送积压低水位字节 = 4 * 1024 * 1024;"
)
if old_constants in source:
    source = source.replace(old_constants, new_constants, 1)
elif new_constants not in source:
    raise SystemExit("Cannot find expected downlink constants")

old_send = """async function WebSocket发送并等待(webSocket, payload) {
\tconst sendResult = webSocket.send(payload);
\tif (sendResult && typeof sendResult.then === 'function') await sendResult;
}"""
new_send = """async function WebSocket发送并等待(webSocket, payload) {
\tif (typeof webSocket.bufferedAmount === 'number' && webSocket.bufferedAmount > WS发送积压高水位字节) {
\t\tconst 开始等待时间 = Date.now();
\t\twhile (webSocket.readyState === WebSocket.OPEN && webSocket.bufferedAmount > WS发送积压低水位字节) {
\t\t\tif (Date.now() - 开始等待时间 > 30000) throw new Error('WebSocket send buffer stalled for 30 seconds');
\t\t\tawait new Promise(resolve => setTimeout(resolve, 1));
\t\t}
\t\tif (webSocket.readyState !== WebSocket.OPEN) throw new Error('WebSocket closed while waiting for send buffer');
\t}
\tconst sendResult = webSocket.send(payload);
\tif (sendResult && typeof sendResult.then === 'function') await sendResult;
}"""
if old_send in source:
    source = source.replace(old_send, new_send, 1)
elif new_send not in source:
    raise SystemExit("Cannot find expected WebSocket send helper")

old_condition = "if (waitRounds < 下行Grain最大等待轮次 && (generation !== scheduledGeneration || grain.字节数 < 下行Grain低水位字节)) {"
new_condition = "if (waitRounds < 下行Grain最大等待轮次 && generation !== scheduledGeneration) {"
if old_condition in source:
    source = source.replace(old_condition, new_condition, 1)
elif new_condition not in source:
    raise SystemExit("Cannot find expected adaptive flush condition")

schedule_start = source.find("const scheduleFlush = () => {", source.find("function 创建下行Grain发送器"))
if schedule_start < 0:
    raise SystemExit("Cannot locate downlink scheduleFlush")
timer_marker = "\t\tflushTimer = setTimeout(() => {"
timer_index = source.find(timer_marker, schedule_start)
if timer_index < 0:
    raise SystemExit("Cannot locate downlink flush timer")
if not source[:timer_index].endswith("\t\tscheduledGeneration = generation;\n"):
    source = source[:timer_index] + "\t\tscheduledGeneration = generation;\n" + source[timer_index:]

path.write_text(source, encoding="utf-8")
print("WebSocket transport patch applied; worker updated.")
