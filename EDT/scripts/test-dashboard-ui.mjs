
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const html = readFileSync(new URL('../admin/index.html', import.meta.url), 'utf8');
const css = readFileSync(new URL('../admin/dashboard-theme.css', import.meta.url), 'utf8');
const js = readFileSync(new URL('../admin/dashboard-theme.js', import.meta.url), 'utf8');

test('dashboard assets are linked without replacing the existing admin page', () => {
  assert.match(html, /dashboard-theme\.css/);
  assert.match(html, /dashboard-theme\.js/);
  for (const id of [
    'modeToggleBtn','successMsg','errorMsg','cfUsageModule','network-module-content',
    'LinkURL','preferredSubscriptionModule','onlineOptimizeBtn','apiOptimizeBtn','chainProxyBtn',
    'saveSubBtn','nodeUUID','saveConfigBtn','echModule','enableECH','proxyMode',
    'saveProxyBtn','saveConvertBtn','telegramEnabled','logsContainer','themeToggle',
    'versionBadge','qrcodeModal','resetModal','cloudflareConfigModal'
  ]) assert.ok(html.includes('id="' + id + '"'), 'missing existing control: ' + id);
  assert.match(html, /function toggleTheme\s*\(/);
  assert.match(html, /function saveConfig\s*\(/);
  assert.match(html, /function saveProxy\s*\(/);
  assert.match(html, /function logout\s*\(/);
});

test('dashboard has accessible navigation, browser speed testing and reduced-motion support', () => {
  assert.match(js, /aria-label/);
  assert.match(js, /speed\.cloudflare\.com\/__down/);
  assert.match(js, /speed\.cloudflare\.com\/__up\?bytes=/);\n  assert.match(js, /application\\/octet-stream/);\n  assert.match(js, /httpbin\\.org/);
  assert.match(js, /localStorage\.setItem\(historyKey/);
  assert.match(css, /prefers-reduced-motion:\s*reduce/);
  assert.match(css, /@keyframes\s+ptCardIn/);
  assert.match(css, /@keyframes\s+ptDraw/);
});

test('dashboard stylesheet has balanced braces', () => {
  const clean = css.replace(/\/\*[\s\S]*?\*\//g, '').replace(/"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'/g, '""');
  let depth = 0;
  for (const char of clean) {
    if (char === '{') depth++;
    if (char === '}') depth--;
    assert.ok(depth >= 0, 'unexpected closing brace');
  }
  assert.equal(depth, 0, 'unclosed CSS block');
});
