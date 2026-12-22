import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const worker = readFileSync(new URL('../../_worker.js', import.meta.url), 'utf8');
const admin = readFileSync(new URL('../admin/dashboard-theme.js', import.meta.url), 'utf8');

test('admin Connection module exposes every runtime upload parameter', () => {
  for (const id of [
    'ptConnConcurrency','ptConnInitialTimeout','ptConnMinTimeout','ptConnMaxTimeout',
    'ptConnRttMultiplier','ptConnJitterFloor','ptConnRttSmoothing','ptConnJitterSmoothing'
  ]) assert.ok(admin.includes('id="' + id + '"'), 'missing admin control: ' + id);
  assert.match(admin, /fetch\('\/admin\/connection-config'/);
  assert.match(admin, /maxConcurrentWrites:'ptConnConcurrency'/);
  assert.match(admin, /Restore defaults/);
  assert.match(admin, /module-label[^>]*>Connection</);
});

test('Worker reads and persists authenticated runtime connection settings', () => {
  assert.match(worker, /访问路径 === 'admin\/connection-config'/);
  assert.match(worker, /runtime:connection-config/);
  assert.match(worker, /Upgrade'\)\?\.toLowerCase\(\) === 'websocket'/, 'load runtime tuning only for WebSocket sessions');
  for (const key of [
    'maxConcurrentWrites','initialTimeoutMs','minTimeoutMs','maxTimeoutMs',
    'rttMultiplier','jitterFloorMs','rttSmoothing','jitterSmoothing'
  ]) assert.ok(worker.includes(key), 'missing Worker parameter: ' + key);
  assert.match(worker, /pending\.length < 连接参数\.maxConcurrentWrites/);
  assert.equal((worker.match(/连接参数: 连接运行时配置/g) || []).length, 2,
    'both gRPC and WebSocket upload queues must use the runtime settings');
});
