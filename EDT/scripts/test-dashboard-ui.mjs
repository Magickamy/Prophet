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

test('dashboard interaction script is outside inert HTML templates', () => {
  const scriptAt = html.lastIndexOf('<script src="/admin/dashboard-theme.js');
  const templateEnd = html.lastIndexOf('</template>');
  const bodyEnd = html.lastIndexOf('</body>');
  assert.ok(scriptAt > templateEnd, 'dashboard script must be outside inert templates');
  assert.ok(scriptAt < bodyEnd, 'dashboard script must execute before the final body close');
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

test('unified dashboard removes legacy chrome and retains reset in the new navigation', () => {
  assert.match(css, /\.header,\s*\.social-links\s*\{\s*display:none!important;/);
  assert.match(css, /@media\s*\(max-width:\s*760px\)/);
  assert.match(js, /title = 'Reset configuration'/);
  assert.match(js, /window\.resetConfigWithConfirm\(\)/);
});

test('login uses the same English-first visual system without legacy overlays', () => {
  const login = readFileSync(new URL('../login/index.html', import.meta.url), 'utf8');
  assert.match(login, /<html lang="en">/);
  assert.match(login, /Sign in to Prophet/);
  assert.match(login, /Administrator password/);
  assert.match(login, /Continue to dashboard/);
  assert.doesNotMatch(login, /background-iframe|blur-overlay|ir-modal|cdn-cgi\/trace/);
  assert.doesNotMatch(login, /[\u3400-\u9fff]/);
});

test('English dictionary covers remaining Chinese UI strings emitted by admin scripts', () => {
  const match = html.match(/<script type="application\/json" id="edt-en-dictionary">(.*?)<\/script>/s);
  assert.ok(match, 'English dictionary must exist');
  const dictionary = JSON.parse(match[1]);
  const keys = Object.keys(dictionary).sort((a, b) => b.length - a.length);
  const scripts = [...html.matchAll(/<script\b[^>]*>([\s\S]*?)<\/script>/gi)]
    .map(item => item[1]).join('\n');
  const candidates = new Set();
  for (const item of scripts.matchAll(/(['"\x60])((?:\\.|(?!\1)[\s\S])*?)\1/g)) {
    const value = item[2].replace(/\\n/g, ' ').replace(/\\t/g, ' ').replace(/\s+/g, ' ').trim();
    if (value && value.length < 220 && /[\u3400-\u9fff]/.test(value)) candidates.add(value);
  }
  function translated(value) {
    const original = value.replace(/\s+/g, ' ').trim();
    if (Object.prototype.hasOwnProperty.call(dictionary, original)) return dictionary[original];
    let result = original;
    for (const key of keys) {
      if (key.length > 2 && result.includes(key)) result = result.split(key).join(dictionary[key]);
    }
    return result;
  }
  const unresolved = [...candidates].filter(value => /[\u3400-\u9fff]/.test(translated(value)));
  assert.deepEqual(unresolved, [], 'Untranslated admin UI strings: ' + unresolved.slice(0, 40).join(' | '));
});
