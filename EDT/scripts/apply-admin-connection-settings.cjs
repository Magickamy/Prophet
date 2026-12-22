const fs = require("node:fs");
const workerPath = "_worker.js";
let s = fs.readFileSync(workerPath, "utf8");

const oldHelper = `function 计算上行写入超时(srtt, rttvar, fallback = 15000) {
\tconst minimum = Math.min(5000, Math.max(1, Number(fallback) || 15000));
\tif (!(Number(srtt) > 0)) return Math.max(minimum, Number(fallback) || 15000);
\tconst estimate = Math.ceil(Number(srtt) + Math.max(100, 4 * Math.max(0, Number(rttvar) || 0)));
\treturn Math.min(30000, Math.max(minimum, estimate));
}`;
const newHelper = `const 默认连接参数 = Object.freeze({
\tmaxConcurrentWrites: 4, initialTimeoutMs: 15000, minTimeoutMs: 5000,
\tmaxTimeoutMs: 30000, rttMultiplier: 4, jitterFloorMs: 100,
\trttSmoothing: 0.125, jitterSmoothing: 0.25
});
function 规范化连接参数(input = {}) {
\tconst number = (key, fallback, min, max, integer = false) => {
\t\tconst value = Number(input?.[key]);
\t\tconst safe = Number.isFinite(value) ? value : fallback;
\t\tconst bounded = Math.min(max, Math.max(min, safe));
\t\treturn integer ? Math.round(bounded) : bounded;
\t};
\tconst minTimeoutMs = number('minTimeoutMs', 默认连接参数.minTimeoutMs, 250, 30000, true);
\tconst maxTimeoutMs = number('maxTimeoutMs', 默认连接参数.maxTimeoutMs, minTimeoutMs, 60000, true);
\treturn {
\t\tmaxConcurrentWrites: number('maxConcurrentWrites', 默认连接参数.maxConcurrentWrites, 1, 8, true),
\t\tminTimeoutMs, maxTimeoutMs,
\t\tinitialTimeoutMs: number('initialTimeoutMs', 默认连接参数.initialTimeoutMs, minTimeoutMs, maxTimeoutMs, true),
\t\trttMultiplier: number('rttMultiplier', 默认连接参数.rttMultiplier, 1, 8),
\t\tjitterFloorMs: number('jitterFloorMs', 默认连接参数.jitterFloorMs, 10, 2000, true),
\t\trttSmoothing: number('rttSmoothing', 默认连接参数.rttSmoothing, 0.01, 0.5),
\t\tjitterSmoothing: number('jitterSmoothing', 默认连接参数.jitterSmoothing, 0.01, 0.5)
\t};
}
function 计算上行写入超时(srtt, rttvar, settings = 默认连接参数) {
\tconst config = 规范化连接参数(settings);
\tif (!(Number(srtt) > 0)) return config.initialTimeoutMs;
\tconst estimate = Math.ceil(Number(srtt) + Math.max(config.jitterFloorMs, config.rttMultiplier * Math.max(0, Number(rttvar) || 0)));
\treturn Math.min(config.maxTimeoutMs, Math.max(config.minTimeoutMs, estimate));
}`;
if (!s.includes(newHelper)) {
  if (!s.includes(oldHelper)) throw new Error("adaptive timeout helper anchor missing");
  s = s.replace(oldHelper, newHelper);
}
s = s.replace(
  "function 创建上行写入队列({ 获取写入器, 获取连接任务 = null, 释放写入器, 重试连接, 关闭连接, 名称 = '上行队列', 启用诊断 = false, 写入超时毫秒 = 15000 }) {",
  "function 创建上行写入队列({ 获取写入器, 获取连接任务 = null, 释放写入器, 重试连接, 关闭连接, 名称 = '上行队列', 启用诊断 = false, 连接参数 = 默认连接参数 }) {"
);
const queueInit = "function 创建上行写入队列({ 获取写入器, 获取连接任务 = null, 释放写入器, 重试连接, 关闭连接, 名称 = '上行队列', 启用诊断 = false, 连接参数 = 默认连接参数 }) {\n\tconst grain = 创建Grain收纳器(上行合包目标字节, true);";
const queueInitWithNormalization = queueInit.replace("\n\tconst grain", "\n\t连接参数 = 规范化连接参数(连接参数);\n\tconst grain");
if (!s.includes("连接参数 = 规范化连接参数(连接参数);")) {
  if (!s.includes(queueInit)) throw new Error("queue initialization insertion anchor missing");
  s = s.replace(queueInit, queueInitWithNormalization);
}
s = s.replace(
  "写入抖动估计 = 0.75 * 写入抖动估计 + 0.25 * Math.abs(写入往返估计 - elapsed);\n\t\t\t\t\t\t写入往返估计 = 0.875 * 写入往返估计 + 0.125 * elapsed;",
  "写入抖动估计 = (1 - 连接参数.jitterSmoothing) * 写入抖动估计 + 连接参数.jitterSmoothing * Math.abs(写入往返估计 - elapsed);\n\t\t\t\t\t\t写入往返估计 = (1 - 连接参数.rttSmoothing) * 写入往返估计 + 连接参数.rttSmoothing * elapsed;"
);
s = s.replace(
  "const 当前写入超时 = 计算上行写入超时(写入往返估计, 写入抖动估计, 写入超时毫秒);",
  "const 当前写入超时 = 计算上行写入超时(写入往返估计, 写入抖动估计, 连接参数);"
);
s = s.replace(
  "while (pending.length < 4 && !grain.为空 && !closed) {",
  "while (pending.length < 连接参数.maxConcurrentWrites && !grain.为空 && !closed) {"
);
if (!s.includes("pending.length < 连接参数.maxConcurrentWrites")) throw new Error("dynamic concurrency replacement failed");

const dnsLoadEnd = "\t\t\t} catch (error) {\n\t\t\t\tconsole.warn('[DNS配置] 无法读取运行时配置，回退环境变量:', error?.message || error);\n\t\t\t}\n\t\t}\n";
const connLoad = "\t\tlet 连接运行时配置 = { ...默认连接参数 };\n\t\tif (request.headers.get('Upgrade')?.toLowerCase() === 'websocket' && env.KV && typeof env.KV.get === 'function') {\n\t\t\ttry {\n\t\t\t\tconst raw连接配置 = await env.KV.get('runtime:connection-config');\n\t\t\t\tif (raw连接配置) 连接运行时配置 = 规范化连接参数(JSON.parse(raw连接配置));\n\t\t\t} catch (error) {\n\t\t\t\tconsole.warn('[连接配置] 无法读取运行时配置，使用默认参数:', error?.message || error);\n\t\t\t}\n\t\t}\n";
const oldConnLoad = connLoad.replace(
  "request.headers.get('Upgrade')?.toLowerCase() === 'websocket' && env.KV",
  "env.KV"
);
if (s.includes(oldConnLoad)) s = s.replace(oldConnLoad, connLoad);
else if (!s.includes(connLoad)) {
  if (!s.includes(dnsLoadEnd)) throw new Error("request config insertion anchor missing");
  s = s.replace(dnsLoadEnd, dnsLoadEnd + connLoad);
}
const routeMarker = "\t\t\t\t\tif (访问路径 === 'admin/dns-config') {";
const route = `\t\t\t\t\tif (访问路径 === 'admin/connection-config') {
\t\t\t\t\t\tconst headers = { 'Content-Type': 'application/json;charset=utf-8', 'Cache-Control': 'no-store' };
\t\t\t\t\t\tif (!env.KV || typeof env.KV.get !== 'function' || typeof env.KV.put !== 'function') return new Response(JSON.stringify({ error: 'KV binding unavailable' }), { status: 503, headers });
\t\t\t\t\t\tconst readConfig = async () => {
\t\t\t\t\t\t\tconst raw = await env.KV.get('runtime:connection-config');
\t\t\t\t\t\t\treturn { ...规范化连接参数(raw ? JSON.parse(raw) : {}), override: !!raw };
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
\t\t\t\t\t\t\tconst config = 规范化连接参数(body);
\t\t\t\t\t\t\tawait env.KV.put('runtime:connection-config', JSON.stringify({ ...config, updatedAt: Date.now() }));
\t\t\t\t\t\t\treturn new Response(JSON.stringify({ success: true, ...config, override: true }), { status: 200, headers });
\t\t\t\t\t\t} catch (error) {
\t\t\t\t\t\t\treturn new Response(JSON.stringify({ error: error?.message || String(error) }), { status: 400, headers });
\t\t\t\t\t\t}
\t\t\t\t\t} else if (访问路径 === 'admin/dns-config') {`;
if (!s.includes("admin/connection-config")) {
  if (!s.includes(routeMarker)) throw new Error("admin route anchor missing");
  s = s.replace(routeMarker, route);
}
const grpc = "\t\t\t\t名称: 'gRPC上行'\n\t\t\t});";
const grpcNew = "\t\t\t\t名称: 'gRPC上行',\n\t\t\t\t连接参数: 连接运行时配置\n\t\t\t});";
if (!s.includes("连接参数: 连接运行时配置")) {
  if (!s.includes(grpc)) throw new Error("gRPC queue call anchor missing");
  s = s.replace(grpc, grpcNew);
}
const ws = "\t\t名称: 'WS上行',\n\t\t启用诊断: WS诊断日志打印\n\t});";
const wsNew = "\t\t名称: 'WS上行',\n\t\t启用诊断: WS诊断日志打印,\n\t\t连接参数: 连接运行时配置\n\t});";
if (!s.includes("连接参数: 连接运行时配置") || !s.includes("名称: 'WS上行',\n\t\t启用诊断: WS诊断日志打印,\n\t\t连接参数: 连接运行时配置")) {
  if (!s.includes(ws)) throw new Error("WS queue call anchor missing");
  s = s.replace(ws, wsNew);
}
fs.writeFileSync(workerPath, s);
console.log("Applied admin-managed connection parameters to the Worker.");
