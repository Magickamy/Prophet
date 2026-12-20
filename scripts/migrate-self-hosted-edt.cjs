const fs = require('node:fs');

function read(path) {
  return fs.readFileSync(path, 'utf8');
}

function write(path, content) {
  fs.writeFileSync(path, content, 'utf8');
}

function replaceExactlyOnce(source, before, after, label) {
  const count = source.split(before).length - 1;
  if (count !== 1) {
    throw new Error(label + ': expected exactly one match, found ' + count);
  }
  return source.replace(before, after);
}

let worker = read('_worker.js');
worker = replaceExactlyOnce(
  worker,
  "const Version = '2026-12-15 15:09:14';",
  "const Version = '2026-12-20 00:00:00';",
  'worker version'
);
worker = replaceExactlyOnce(
  worker,
  "const Pages静态页面 = 'https://edt-pages.github.io'",
  "const Pages静态页面 = 'https://magickamy.github.io/Prophet'",
  'Pages origin'
);

const wsMarker = "\t\t} else if (管理员密码 && upgradeHeader === 'websocket') {// WebSocket代理";
const assetRoute = [
  "\t\t} else if (访问路径.startsWith('assets/')) {",
  "\t\t\tconst assetPath = {",
  "\t\t\t\t'assets/snippets/edt.min.js': 'Snippets/EDT.min.js',",
  "\t\t\t\t'assets/snippets/dictionary.json': 'Snippets/字典.json',",
  "\t\t\t\t'assets/proxy-list/data/socks5.json': 'Proxy-List/data/socks5.json',",
  "\t\t\t\t'assets/proxy-list/data/http.json': 'Proxy-List/data/http.json',",
  "\t\t\t\t'assets/proxy-list/data/https.json': 'Proxy-List/data/https.json'",
  "\t\t\t}[访问路径];",
  "\t\t\tif (!assetPath) return new Response('Not Found', { status: 404 });",
  "\t\t\tif (request.method !== 'GET' && request.method !== 'HEAD') {",
  "\t\t\t\treturn new Response('Method Not Allowed', { status: 405, headers: { 'Allow': 'GET, HEAD' } });",
  "\t\t\t}",
  "\t\t\tconst assetResponse = await fetch(Pages静态页面 + '/' + assetPath, {",
  "\t\t\t\tmethod: request.method,",
  "\t\t\t\tcf: { cacheTtl: 300, cacheEverything: true }",
  "\t\t\t});",
  "\t\t\tconst assetHeaders = new Headers(assetResponse.headers);",
  "\t\t\tassetHeaders.set('Cache-Control', 'public, max-age=300');",
  "\t\t\tassetHeaders.set('Access-Control-Allow-Origin', '*');",
  "\t\t\tassetHeaders.set('X-Content-Type-Options', 'nosniff');",
  "\t\t\treturn new Response(request.method === 'HEAD' ? null : assetResponse.body, {",
  "\t\t\t\tstatus: assetResponse.status,",
  "\t\t\t\tstatusText: assetResponse.statusText,",
  "\t\t\t\theaders: assetHeaders",
  "\t\t\t});",
  wsMarker
].join('\n');
worker = replaceExactlyOnce(worker, wsMarker, assetRoute, 'same-origin asset route');
write('_worker.js', worker);

let admin = read('EDT/admin/index.html');
const adminReplacements = [
  ["const UUID_SNIPPETS_JS_URL = 'https://raw.githubusercontent.com/EDT-Pages/EDT.min.js/Snippets/EDT.min.js';",
   "const UUID_SNIPPETS_JS_URL = '/assets/snippets/edt.min.js';", 'UUID snippet URL'],
  ["const UUID_SNIPPETS_DICT_URL = 'https://raw.githubusercontent.com/EDT-Pages/EDT.min.js/Snippets/字典.json';",
   "const UUID_SNIPPETS_DICT_URL = '/assets/snippets/dictionary.json';", 'UUID dictionary URL'],
  ["url: 'https://raw.githubusercontent.com/EDT-Pages/Proxy-List/main/data/socks5.json',",
   "url: '/assets/proxy-list/data/socks5.json',", 'SOCKS5 list URL'],
  ["url: 'https://raw.githubusercontent.com/EDT-Pages/Proxy-List/main/data/http.json',",
   "url: '/assets/proxy-list/data/http.json',", 'HTTP list URL'],
  ["url: 'https://raw.githubusercontent.com/EDT-Pages/Proxy-List/main/data/https.json',",
   "url: '/assets/proxy-list/data/https.json',", 'HTTPS list URL']
];
for (const [before, after, label] of adminReplacements) {
  admin = replaceExactlyOnce(admin, before, after, label);
}

const oldDomainCount = admin.split('edt-pages.github.io').length - 1;
if (oldDomainCount < 1) throw new Error('Expected legacy sample domain was not found');
admin = admin.replaceAll('edt-pages.github.io', 'your-domain.example');
write('EDT/admin/index.html', admin);

// Remove legacy sample credentials, identifiers, and request logs from the public Pages artifact.
write('EDT/admin/config.json', '{}\n');
write('EDT/admin/log.json', '[]\n');

let changelog = read('CHANGELOG');
changelog = replaceExactlyOnce(
  changelog,
  '[前端源码](https://github.com/EDT-Pages/EDT-Pages.github.io)',
  '[前端源码](https://github.com/Magickamy/Prophet/tree/main/EDT)',
  'changelog frontend link'
);
changelog = [
  '## [2.1.20261220000000] - 2026-12-20 00:00:00',
  '',
  '### Change',
  '',
  '- 将 EDT 前端页面、UUID Snippet、字典和公开代理列表迁移到当前仓库。',
  '- Worker 改为从本仓库 GitHub Pages 读取前端页面，并通过同源白名单路由提供静态资源。',
  '- 移除运行时对 EDT-Pages 原始页面仓库、Snippet 仓库和 Proxy-List 仓库的依赖。',
  '',
  changelog.trimStart()
].join('\n');
write('CHANGELOG', changelog);

write('EDT/README.md', [
  '# EDT Frontend',
  '',
  'This directory contains the self-hosted EDT web interface and its static assets.',
  '',
  '- admin/, login/, noADMIN/, and noKV/: UI pages.',
  '- Snippets/: UUID helper script and dictionary.',
  '- Proxy-List/data/: locally hosted public proxy-list snapshots.',
  '',
  'The Deploy EDT Pages GitHub Actions workflow publishes this directory to GitHub Pages.',
  'The Worker reads the published pages from https://magickamy.github.io/Prophet.',
  ''
].join('\n'));

write('README.md', [
  '# Prophet',
  '',
  'Self-hosted Cloudflare Worker and EDT web interface.',
  '',
  '## Repository layout',
  '',
  '- _worker.js: Cloudflare Worker entry point.',
  '- wrangler.toml: Worker deployment configuration.',
  '- EDT/: self-hosted web UI, UUID snippets, dictionary, and proxy-list snapshots.',
  '- CHANGELOG: Worker and project change history.',
  '',
  '## GitHub Pages',
  '',
  'The Deploy EDT Pages workflow publishes the contents of EDT/ to:',
  '',
  'https://magickamy.github.io/Prophet',
  '',
  'In repository Settings -> Pages, set the publishing source to GitHub Actions.',
  '',
  'The Worker uses that Pages site for its login/admin/error pages. Static data files are exposed through a restricted same-origin /assets/ route.',
  ''
].join('\n'));

console.log(JSON.stringify({
  workerVersionUpdated: true,
  oldStaticDomainOccurrences: oldDomainCount,
  selfHostedAssetRoutes: 5,
  selfHostedFrontendReferences: true
}));
