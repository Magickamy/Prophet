import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const html = readFileSync(new URL('../admin/index.html', import.meta.url), 'utf8');
const css = readFileSync(new URL('../admin/dashboard-theme.css', import.meta.url), 'utf8');
const js = readFileSync(new URL('../admin/dashboard-theme.js', import.meta.url), 'utf8');

test('dashboard assets are linked and critical admin controls remain present', () => {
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

test('dashboard includes browser speed testing, a fallback host and reduced-motion support', () => {
  assert.match(js, /aria-label/);
  assert.match(js, /speed\.cloudflare\.com\/__down/);
  assert.match(js, /speed\.cloudflare\.com\/__up\?bytes=/);
  assert.match(js, /application\/octet-stream/);
  assert.match(js, /httpbin\.org/);
  assert.match(js, /localStorage\.setItem\(historyKey/);
  assert.match(css, /prefers-reduced-motion:\s*reduce/);
  assert.match(css, /@keyframes\s+ptCardIn/);
  assert.match(css, /@keyframes\s+ptDraw/);
});

test('admin JavaScript loader writes a valid script closing tag', () => {
  const loaderAt = html.lastIndexOf("document.write('<script src=");
  const loaderEnd = html.indexOf('})();', loaderAt);
  const loader = html.slice(loaderAt, loaderEnd);
  const escapedClosingTag = '<' + String.fromCharCode(92) + '/script>';
  const doubleEscapedClosingTag = '<' + String.fromCharCode(92, 92) + '/script>';
  assert.ok(loader.includes(escapedClosingTag), 'loader must emit a real script closing tag');
  assert.ok(!loader.includes(doubleEscapedClosingTag), 'loader must not emit a literal backslash before the closing tag');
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

test('version checker reads the latest Worker source from this repository', () => {
  assert.match(html, /WORKER_VERSION_SOURCE_URL\s*=\s*['"]https:\/\/raw\.githubusercontent\.com\/Magickamy\/Prophet\/main\/_worker\.js['"]/);
  assert.doesNotMatch(html, /WORKER_VERSION_SOURCE_URL\s*=\s*['"]https:\/\/raw\.githubusercontent\.com\/cmliu\/edgetunnel\/main\/_worker\.js['"]/);
});

test('dashboard assets resolve correctly on GitHub Pages and the Cloudflare Worker domain', () => {
  assert.match(html, /__prophetAdminAssetBase/);
  assert.match(html, /path\.indexOf\('\/Prophet\/'\) === 0/);
  assert.match(html, /dashboard-theme\.css\?v=11/);
  assert.match(html, /dashboard-theme\.js\?v=11/);
  assert.doesNotMatch(html, /(?:\.\.\/admin|\.\/dashboard-theme)\.?(?:css|js)/);
  const scriptAt = html.lastIndexOf('__prophetAdminAssetBase ||');
  const templateEnd = html.lastIndexOf('</template>');
  const bodyEnd = html.lastIndexOf('</body>');
  assert.ok(scriptAt > templateEnd, 'dashboard loader must be outside inert templates');
  assert.ok(scriptAt < bodyEnd, 'dashboard loader must execute before the final body close');
});


test('admin dashboard exposes authenticated runtime DNS resolver controls', () => {
  assert.match(js, /dnsModule\.id = 'ptDnsSettingsModule'/);
  for (const id of ['ptDnsForward','ptDnsDoh','ptDnsSave','ptDnsReset','ptDnsStatus']) {
    assert.ok(js.includes('id="' + id + '"') || js.includes("id='" + id + "'"), 'missing DNS control: ' + id);
  }
  assert.match(js, /\/admin\/dns-config/);
  assert.match(js, /DNS_FORWARD_UPSTREAM/);
  assert.match(js, /DNS_DOH_URL/);
  assert.match(js, /data-pt-target/);
  assert.match(js, /key:'dns'/);
});


test('DNS settings offer known providers and custom resolver entries', () => {
  for (const id of ['ptDnsForwardProvider','ptDnsDohProvider']) assert.match(js, new RegExp('id="' + id + '"'));
  for (const provider of ['Cloudflare','Google Public DNS','Quad9','OpenDNS','AdGuard','CleanBrowsing','Control D','DNS.SB','Yandex']) {
    assert.ok(js.includes(provider), 'missing DNS provider preset: ' + provider);
  }
  assert.match(js, /value="custom">Custom/);
  assert.match(js, /function setupDnsProviderPicker/);
  assert.ok(js.includes("input.addEventListener('input', syncSelection)"), 'custom input must switch the provider picker back to Custom');
  assert.ok(js.includes('https://dns.google/dns-query'));
  assert.ok(js.includes('https://dns.quad9.net/dns-query'));
});


test('new dashboard owns the page title and migrates every legacy header action', () => {
  assert.ok(js.includes(String.raw`<h2 id=\"pageTitle\">Network overview</h2>`));
  assert.ok(js.includes(String.raw`id=\"modeToggleBtn\" onclick=\"toggleUserMode()\"`));
  assert.ok(js.includes(String.raw`id=\"ptResetConfig\" onclick=\"resetConfigWithConfirm()\"`));
  assert.match(js, /id="ptLogout"/);
  assert.match(js, /header\.remove\(\)/);
  assert.match(html, /document\.getElementById\('pageTitle'\)\.textContent/);
});

test('all legacy settings modules are consolidated under the unified dashboard shell', () => {
  assert.match(js, /ptSettingsSections/);
  assert.match(js, /legacyModules\.forEach/);
  assert.match(js, /header\.remove\(\)/);
  assert.ok(js.includes('container.insertBefore(dashboard, container.firstChild)'), 'dashboard shell must be mounted before legacy modules move');
  assert.match(js, /id="ptLogout"/);
  assert.match(js, /window\.logout/);
  assert.match(css, /Unified Prophet shell/);
  assert.match(css, /\.pt-sections > \.module/);
});


test('DNS configuration rendering tolerates missing optional inputs without aborting load', () => {
  assert.match(js, /function setInputValue\(id, value\)/);
  assert.match(js, /function getInputValue\(id\)/);
  for (const id of ['ptDnsEndpoint','ptDnsTLS','ptDnsIPv4','ptDnsForward','ptDnsDoh','ptDnsPublicDoh']) {
    assert.ok(js.includes("setInputValue('" + id + "'"), 'missing guarded value assignment for ' + id);
  }
  assert.doesNotMatch(js, /\$\('ptDns(?:Endpoint|TLS|IPv4|Forward|Doh|PublicDoh)'\)\.value\s*=/);
  assert.doesNotMatch(js, /\$\('ptDns(?:Forward|Doh|PublicDoh)'\)\.value\.trim\(\)/);
});
