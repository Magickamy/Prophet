import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
const worker = readFileSync(new URL('../../_worker.js', import.meta.url), 'utf8');
const admin = readFileSync(new URL('../admin/dashboard-theme.js', import.meta.url), 'utf8');
test('admin Connection module exposes original core dial controls', () => {
  for (const id of ['ptConnTcpDial', 'ptConnProxyDial', 'ptConnPreloadRace']) {
    assert.ok(admin.includes('id="' + id + '"'), 'missing admin control: ' + id);
  }
  assert.match(admin, /fetch\('\/admin\/connection-config'/);
  assert.match(admin, /tcpConcurrentDials:Number\(getInputValue\('ptConnTcpDial'\)\)/);
  assert.match(admin, /proxyConcurrentDials:Number\(getInputValue\('ptConnProxyDial'\)\)/);
  assert.match(admin, /preloadRaceDial:getInputValue\('ptConnPreloadRace'\) === 'true'/);
  assert.match(admin, /Restore defaults/);
  assert.match(admin, /module-label[^>]*>Connection</);
});
test('Worker exposes authenticated KV API for the original core controls', () => {
  assert.match(worker, /访问路径 === 'admin\/connection-config'/);
  assert.match(worker, /runtime:connection-config/);
  for (const key of ['tcpConcurrentDials', 'proxyConcurrentDials', 'preloadRaceDial']) {
    assert.ok(worker.includes(key), 'missing Worker setting: ' + key);
  }
  assert.match(worker, /Number\(body\[key\]\) < 1 \|\| Number\(body\[key\]\) > 8/);
  assert.match(worker, /preloadRaceDial must be boolean/);
  assert.match(worker, /拨号请求设置\.set\(request, 拨号运行时配置\)/);
});
test('TCP and proxy dial settings are request-scoped, not shared mutable globals', () => {
  assert.match(worker, /const 拨号请求设置 = new WeakMap\(\)/);
  assert.match(worker, /const 拨号参数 = request \? \(拨号请求设置\.get\(request\) \|\| 默认拨号参数\)/);
  assert.match(worker, /Array\.from\(\{ length: 拨号参数\.tcpConcurrentDials \}/);
  assert.match(worker, /const 实际并发数 = 拨号参数\.proxyConcurrentDials/);
  assert.match(worker, /if \(!拨号参数\.preloadRaceDial \|\| isIPHostname\(address\)\)/);
  assert.doesNotMatch(worker, /let TCP并发拨号数|let 反代并发拨号数|let 预加载竞速拨号/);
});
