
/* Prophet dashboard interactions. Existing EDT controls and backend handlers are untouched. */
/* Public DoH upstream controls are initialized once by the admin dashboard. */
(function () {
  'use strict';
  if (window.__prophetDashboardLoaded) return;
  window.__prophetDashboardLoaded = true;
  var wrapper = document.querySelector('.page-wrapper');
  var container = wrapper && wrapper.querySelector('.card-container');
  if (!wrapper || !container) return;

  var icons = {
    home:'<path d="m3 10 9-7 9 7v10a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z"/>',
    usage:'<path d="M4 19V5M4 19h17"/><path d="m7 15 4-4 3 2 6-7"/><path d="M16 6h4v4"/>',
    network:'<circle cx="12" cy="12" r="8.5"/><path d="M3.8 12h16.4M12 3.5a13 13 0 0 1 0 17M12 3.5a13 13 0 0 0 0 17"/>',
    subscription:'<path d="M8 5h11a2 2 0 0 1 2 2v12H8a3 3 0 0 1-3-3V8a3 3 0 0 1 3-3z"/><path d="M5 8a3 3 0 0 1 3-3M8 10h9M8 14h9M8 18h6"/>',
    optimize:'<path d="M4 19V5M4 19h17"/><path d="m7 15 4-5 3 3 6-8"/><path d="M17 5h3v3"/>',
    settings:'<circle cx="12" cy="12" r="3"/><path d="m19.4 15 .1.1 1.2 1-1.6 2.8-1.5-.6a7.5 7.5 0 0 1-1.7 1l-.2 1.6h-3.2l-.2-1.6a7.5 7.5 0 0 1-1.7-1l-1.5.6-1.6-2.8 1.2-1a7.2 7.2 0 0 1 0-2l-1.2-1 1.6-2.8 1.5.6a7.5 7.5 0 0 1 1.7-1l.2-1.6h3.2l.2 1.6a7.5 7.5 0 0 1 1.7 1l1.5-.6 1.6 2.8-1.2 1a7.2 7.2 0 0 1 0 2z"/>',
    shield:'<path d="M12 3 19 6v5c0 4.7-2.8 8-7 10-4.2-2-7-5.3-7-10V6z"/><path d="m9 12 2 2 4-4"/>',
    proxy:'<rect x="3" y="4" width="18" height="6" rx="2"/><rect x="3" y="14" width="18" height="6" rx="2"/><path d="M7 7h.01M7 17h.01M11 7h6M11 17h6"/>',
    logs:'<path d="M7 5h14M7 12h14M7 19h14"/><circle cx="3" cy="5" r=".7"/><circle cx="3" cy="12" r=".7"/><circle cx="3" cy="19" r=".7"/>'
  };
  function svg(name) { return '<svg viewBox="0 0 24 24" aria-hidden="true">' + (icons[name] || icons.home) + '</svg>'; }
  function moduleFor(selector) { var node = document.querySelector(selector); return node && node.closest('.module'); }

  // Runtime DNS controls are inserted as a native admin module so the existing
  // sidebar, collapse behavior and dashboard styling continue to work.
  var dnsModule = document.createElement('div');
  dnsModule.className = 'module collapsed';
  dnsModule.id = 'ptDnsSettingsModule';
  dnsModule.innerHTML =
    '<div class="module-title" role="button" tabindex="0" aria-expanded="false" onclick="toggleModule(this);this.setAttribute(\'aria-expanded\',this.parentElement.classList.contains(\'collapsed\')?\'false\':\'true\');">' +
      '<span class="module-icon" aria-hidden="true">' + svg('network') + '</span>' +
      '<span class="module-label">DNS resolver settings</span>' +
      '<svg class="collapse-icon" viewBox="0 0 24 24"><path d="M7 10l5 5 5-5z"/></svg>' +
    '</div>' +
    '<div class="module-content" id="ptDnsSettingsContent">' +
      '<div class="form-group"><label for="ptDnsForwardProvider">Client DNS forwarding · DNS_FORWARD_UPSTREAM</label>' +
        '<select id="ptDnsForwardProvider" aria-label="Client DNS provider"><option value="custom">Custom</option></select>' +
        '<input type="text" id="ptDnsForward" inputmode="url" autocomplete="off" spellcheck="false" placeholder="1.1.1.1:53">' +
        '<small>Choose a provider or select Custom and enter a DNS-over-TCP host:port address.</small></div>' +
      '<div class="form-group"><label for="ptDnsDohProvider">Worker resolver · DNS_DOH_URL</label>' +
        '<select id="ptDnsDohProvider" aria-label="Worker DoH provider"><option value="custom">Custom</option></select>' +
        '<input type="url" id="ptDnsDoh" inputmode="url" autocomplete="url" spellcheck="false" placeholder="https://cloudflare-dns.com/dns-query">' +
        '<small>Internal Worker lookups. Keep this separate from the public DoH service to avoid an extra self-request.</small></div>' +
      '<div class="form-group"><label for="ptDnsPublicDohProvider">Public DoH upstream · DNS_DOH_UPSTREAM_URL</label>' +
        '<select id="ptDnsPublicDohProvider" aria-label="Public DoH upstream provider"><option value="custom">Custom</option></select>' +
        '<input type="url" id="ptDnsPublicDoh" inputmode="url" autocomplete="url" spellcheck="false" placeholder="https://cloudflare-dns.com/dns-query">' +
        '<small>Upstream used by the public /dns-query endpoint. Must be HTTPS and must not point back to this Worker hostname.</small></div>' +
      '<div class="pt-doh-connection"><div class="pt-doh-heading">Public DoH connection</div>' +
        '<div class="form-group"><label for="ptDnsEndpoint">Randomized DoH URL</label><input type="url" id="ptDnsEndpoint" readonly spellcheck="false" placeholder="Generated on first admin load"></div>' +
        '<div class="form-group"><label for="ptDnsIPv4">Cloudflare Anycast IPv4</label><input type="text" id="ptDnsIPv4" readonly spellcheck="false" placeholder="Resolving…"></div>' +
        '<div class="form-group"><label for="ptDnsTLS">TLS / SNI</label><input type="text" id="ptDnsTLS" readonly spellcheck="false" value="HTTPS · TLS · Port 443"></div>' +
        '<small>Uses HTTPS on port 443. The displayed IPv4 addresses are shared Cloudflare Anycast edges, not dedicated Worker IPs.</small>' +
        '<button type=\"button\" class="btn btn-secondary" id="ptDnsRotatePath">Rotate randomized path</button></div>' +
      '<div class="pt-dns-actions"><button type=\"button\" class="btn btn-primary" id="ptDnsSave">Save DNS settings</button>' +
        '<button type=\"button\" class="btn btn-secondary" id="ptDnsReset">Use environment defaults</button></div>' +
      '<p class="pt-disclaimer" id="ptDnsStatus" role="status" aria-live="polite">Loading DNS configuration…</p>' +
    '</div>';
  container.appendChild(dnsModule);

  // Runtime WebSocket upload tuning is managed independently from DNS settings.
  var connectionModule = document.createElement('div');
  connectionModule.className = 'module collapsed';
  connectionModule.id = 'ptConnectionSettingsModule';
  connectionModule.innerHTML =
    '<div class="module-title" role="button" tabindex="0" aria-expanded="false" onclick="toggleModule(this);this.setAttribute(\\'aria-expanded\\',this.parentElement.classList.contains(\\'collapsed\\')?\\'false\\':\\'true\\');">' +
      '<span class="module-icon" aria-hidden="true">' + svg('network') + '</span>' +
      '<span class="module-label">Connection</span>' +
      '<svg class="collapse-icon" viewBox="0 0 24 24"><path d="M7 10l5 5 5-5z"/></svg>' +
    '</div>' +
    '<div class="module-content" id="ptConnectionSettingsContent">' +
      '<div class="pt-doh-heading">Upload pipeline</div>' +
      '<div class="form-group"><label for="ptConnConcurrency">Concurrent upload writes</label><input id="ptConnConcurrency" type="number" min="1" max="8" step="1" value="4"><small>Maximum in-flight writes per connection. Range: 1–8.</small></div>' +
      '<div class="pt-doh-heading">Adaptive write timeout · milliseconds</div>' +
      '<div class="form-group"><label for="ptConnInitialTimeout">Initial timeout</label><input id="ptConnInitialTimeout" type="number" min="250" max="60000" step="250" value="15000"><small>Used until enough successful write samples are collected.</small></div>' +
      '<div class="form-group"><label for="ptConnMinTimeout">Minimum timeout</label><input id="ptConnMinTimeout" type="number" min="250" max="30000" step="250" value="5000"></div>' +
      '<div class="form-group"><label for="ptConnMaxTimeout">Maximum timeout</label><input id="ptConnMaxTimeout" type="number" min="250" max="60000" step="250" value="30000"></div>' +
      '<div class="pt-doh-heading">RTT estimator</div>' +
      '<div class="form-group"><label for="ptConnRttMultiplier">RTT variation multiplier</label><input id="ptConnRttMultiplier" type="number" min="1" max="8" step="0.25" value="4"><small>Timeout estimate = RTT + multiplier × RTT variation, subject to the configured floor and bounds.</small></div>' +
      '<div class="form-group"><label for="ptConnJitterFloor">Minimum jitter allowance · ms</label><input id="ptConnJitterFloor" type="number" min="10" max="2000" step="10" value="100"></div>' +
      '<div class="form-group"><label for="ptConnRttSmoothing">RTT smoothing factor</label><input id="ptConnRttSmoothing" type="number" min="0.01" max="0.5" step="0.01" value="0.125"><small>Higher values adapt faster to changing write latency.</small></div>' +
      '<div class="form-group"><label for="ptConnJitterSmoothing">Jitter smoothing factor</label><input id="ptConnJitterSmoothing" type="number" min="0.01" max="0.5" step="0.01" value="0.25"></div>' +
      '<div class="pt-dns-actions"><button type="button" class="btn btn-primary" id="ptConnSave">Save connection settings</button>' +
        '<button type="button" class="btn btn-secondary" id="ptConnReset">Restore defaults</button></div>' +
      '<p class="pt-disclaimer" id="ptConnStatus" role="status" aria-live="polite">Loading connection configuration…</p>' +
    '</div>';
  container.appendChild(connectionModule);

  var sections = [
    {key:'usage',label:'Usage',tip:'Cloudflare usage',selector:'#cfUsageModule',icon:'usage'},
    {key:'network',label:'Network',tip:'Network details',selector:'#network-module-content',icon:'network'},
    {key:'subscription',label:'Subscriptions',tip:'Subscription links',selector:'#LinkURL',icon:'subscription'},
    {key:'optimize',label:'Optimizer',tip:'Node optimizer',selector:'#preferredSubscriptionModule',icon:'optimize'},
    {key:'settings',label:'Node settings',tip:'Node configuration',selector:'#nodeUUID',icon:'settings'},
    {key:'connection',label:'Connection',tip:'Upload and timeout tuning',selector:'#ptConnectionSettingsModule',icon:'network'},
    {key:'dns',label:'DNS settings',tip:'DNS resolvers',selector:'#ptDnsSettingsModule',icon:'network'},
    {key:'security',label:'Security',tip:'ECH security',selector:'#echModule',icon:'shield'},
    {key:'proxy',label:'Proxy',tip:'Proxy settings',selector:'#proxyMode',icon:'proxy'},
    {key:'logs',label:'Activity',tip:'Operation logs',selector:'#logsContainer',icon:'logs'}
  ];
  var targets = {};
  sections.forEach(function (item) {
    var el = moduleFor(item.selector);
    if (!el) return;
    if (!el.id) el.id = 'pt-section-' + item.key;
    el.setAttribute('data-pt-section',item.key);
    targets[item.key] = el;
  });

  var dashboard = document.createElement('section');
  dashboard.id = 'ptDashboard';
  dashboard.className = 'pt-dashboard';
  dashboard.setAttribute('aria-label','Prophet network dashboard');
  dashboard.innerHTML = "\n<section class=\"pt-dashboard\" aria-label=\"Prophet network dashboard\">\n  <div class=\"pt-dashboard-heading\">\n    <div><div class=\"pt-eyebrow\"><i class=\"pt-live-dot\"></i> PROPHET · NETWORK CONTROL CENTER</div>\n      <h2 id=\"pageTitle\">Network overview</h2><p>Your connection, traffic tests and configuration in one place.</p></div>\n    <div class=\"pt-heading-meta\">\n      <button type=\"button\" class=\"pt-quiet-btn\" id=\"modeToggleBtn\" onclick=\"toggleUserMode()\">Simple mode</button>\n      <button type=\"button\" class=\"pt-quiet-btn\" id=\"ptResetConfig\" onclick=\"resetConfigWithConfirm()\">Reset configuration</button>\n      <span class=\"pt-chip\"><strong id=\"ptDate\">—</strong></span>\n      <span class=\"pt-chip\"><strong id=\"ptClock\">--:--:--</strong></span>\n      <span class=\"pt-chip\"><i class=\"pt-live-dot\"></i><strong id=\"ptOnlineState\">Checking network</strong></span>\n    </div>\n  </div>\n  <div class=\"pt-dashboard-grid\">\n    <section class=\"pt-card pt-hero\" aria-label=\"Connection overview\">\n      <div class=\"pt-hero-top\"><div><div class=\"pt-eyebrow\">WELCOME TO YOUR NETWORK</div>\n        <h3 class=\"pt-hero-title\">Prophet Control</h3>\n        <p class=\"pt-hero-copy\">Monitor the current browser route, verify throughput and manage your node configuration without leaving this dashboard.</p></div>\n        <span class=\"pt-route-badge\"><i></i><span id=\"ptRouteState\">Panel ready</span></span></div>\n      <div class=\"pt-hero-stats\">\n        <div class=\"pt-hero-stat\"><span>Protocol</span><strong id=\"ptProtocol\">—</strong><small>Current profile</small></div>\n        <div class=\"pt-hero-stat\"><span>Transport</span><strong id=\"ptTransport\">—</strong><small>Configured route</small></div>\n        <div class=\"pt-hero-stat\"><span>Browser</span><strong id=\"ptBrowserState\">Online</strong><small>Local connectivity</small></div>\n      </div>\n      <div class=\"pt-hero-wave\" aria-hidden=\"true\"><svg viewBox=\"0 0 560 190\" preserveAspectRatio=\"none\">\n        <defs><linearGradient id=\"ptWaveGradient\" x1=\"0\" x2=\"1\"><stop offset=\"0\" stop-color=\"#327bff\"/><stop offset=\".55\" stop-color=\"#48d6f2\"/><stop offset=\"1\" stop-color=\"#9878ff\"/></linearGradient>\n          <linearGradient id=\"ptWaveFill\" x1=\"0\" y1=\"0\" x2=\"0\" y2=\"1\"><stop offset=\"0\" stop-color=\"#4f9dff\" stop-opacity=\".28\"/><stop offset=\"1\" stop-color=\"#4f9dff\" stop-opacity=\"0\"/></linearGradient></defs>\n        <path class=\"pt-wave-grid\" d=\"M0 38H560M0 92H560M0 146H560\"/>\n        <path class=\"pt-wave-area\" d=\"M0 130 C45 114 54 145 99 118 S156 61 197 91 S246 127 290 78 S348 29 389 65 S445 124 486 72 S526 55 560 34 V190H0Z\"/>\n        <path class=\"pt-wave-line\" d=\"M0 130 C45 114 54 145 99 118 S156 61 197 91 S246 127 290 78 S348 29 389 65 S445 124 486 72 S526 55 560 34\"/>\n        <circle class=\"pt-wave-point\" cx=\"389\" cy=\"65\" r=\"4\"/></svg></div>\n    </section>\n    <section class=\"pt-card pt-quota\" aria-label=\"Cloudflare usage\">\n      <div class=\"pt-card-heading\"><h3>Cloudflare requests</h3><span class=\"pt-card-kicker\">Usage quota</span></div>\n      <div class=\"pt-quota-number\"><strong id=\"ptQuotaPct\">—</strong><span>used today</span></div>\n      <div class=\"pt-quota-bar\"><span id=\"ptQuotaFill\"></span></div>\n      <div class=\"pt-quota-meta\"><span><b id=\"ptQuotaUsed\">—</b> requests used</span><span><b id=\"ptQuotaLeft\">—</b> remaining</span></div>\n      <p class=\"pt-disclaimer\" id=\"ptQuotaNote\">Values are read from the existing Cloudflare usage module.</p>\n    </section>\n    <section class=\"pt-card pt-speed\" aria-label=\"Browser speed test\">\n      <div class=\"pt-speed-head\"><div><h3 class=\"pt-speed-title\">Connection speed</h3><p class=\"pt-speed-caption\">Measured from this browser's active network route</p></div><span class=\"pt-card-kicker\" id=\"ptLastTest\">No test yet</span></div>\n      <div class=\"pt-speed-values\">\n        <div class=\"pt-speed-value\"><div class=\"pt-speed-label\"><i></i> DOWNLOAD</div><div class=\"pt-speed-number\"><strong id=\"ptDownloadValue\">—</strong><span>Mbps</span></div></div>\n        <div class=\"pt-speed-value upload\"><div class=\"pt-speed-label\"><i></i> UPLOAD</div><div class=\"pt-speed-number\"><strong id=\"ptUploadValue\">—</strong><span>Mbps</span></div></div>\n      </div>\n      <div class=\"pt-speed-actions\">\n        <button type=\"button\" class=\"pt-primary-btn\" id=\"ptRunSpeed\"><svg viewBox=\"0 0 24 24\" aria-hidden=\"true\"><path d=\"m8 5 11 7-11 7z\"/></svg>Run speed test</button>\n        <button type=\"button\" class=\"pt-quiet-btn\" id=\"ptStopSpeed\" hidden><svg viewBox=\"0 0 24 24\" aria-hidden=\"true\"><rect x=\"5\" y=\"5\" width=\"14\" height=\"14\" rx=\"2\"/></svg>Stop</button>\n        <button type=\"button\" class=\"pt-quiet-btn\" id=\"ptCopySpeed\"><svg viewBox=\"0 0 24 24\" aria-hidden=\"true\"><rect x=\"8\" y=\"8\" width=\"12\" height=\"12\" rx=\"2\"/><path d=\"M16 8V5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h3\"/></svg>Copy report</button>\n      </div>\n      <div class=\"pt-progress\" id=\"ptProgress\" aria-label=\"Speed test progress\"><span id=\"ptProgressFill\"></span></div>\n      <div class=\"pt-test-status\" id=\"ptTestStatus\" role=\"status\" aria-live=\"polite\">Ready. Start a test to measure download, upload, ping and jitter.</div>\n      <div class=\"pt-speed-foot\"><span>Ping <b id=\"ptPingValue\">—</b></span><span>Jitter <b id=\"ptJitterValue\">—</b></span><span>History <b id=\"ptHistoryCount\">0</b> tests</span></div>\n    </section>\n    <section class=\"pt-card pt-network\" aria-label=\"Network information\">\n      <div class=\"pt-card-heading\"><h3>Network status</h3><span class=\"pt-card-kicker\">Browser diagnostics</span></div>\n      <div class=\"pt-network-main\"><span class=\"pt-network-icon\"><svg viewBox=\"0 0 24 24\" aria-hidden=\"true\"><circle cx=\"12\" cy=\"12\" r=\"9\"/><path d=\"M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18\"/></svg></span>\n        <div><span>Detected public IP</span><strong id=\"ptPublicIP\">Waiting for network data</strong></div></div>\n      <div class=\"pt-network-details\">\n        <div class=\"pt-network-detail\"><span>Location</span><b id=\"ptLocation\">Not available</b></div>\n        <div class=\"pt-network-detail\"><span>Connection type</span><b id=\"ptConnectionType\">Not exposed</b></div>\n        <div class=\"pt-network-detail\"><span>Browser downlink estimate</span><b id=\"ptDownlink\">Not exposed</b></div>\n        <div class=\"pt-network-detail\"><span>Browser RTT estimate</span><b id=\"ptBrowserRTT\">Not exposed</b></div>\n      </div>\n    </section>\n    <section class=\"pt-card pt-shortcuts\" aria-label=\"Quick navigation\">\n      <div class=\"pt-card-heading\"><h3>Quick access</h3><span class=\"pt-card-kicker\">All existing controls remain below</span></div>\n      <div class=\"pt-shortcut-grid\">\n        <button class=\"pt-shortcut\" type=\"button\" data-pt-jump=\"subscription\"><span class=\"pt-shortcut-icon\"><svg viewBox=\"0 0 24 24\"><path d=\"M8 5h11a2 2 0 0 1 2 2v12H8a3 3 0 0 1-3-3V8a3 3 0 0 1 3-3z\"/><path d=\"M5 8a3 3 0 0 1 3-3M8 10h9M8 14h9M8 18h6\"/></svg></span><span class=\"pt-shortcut-copy\"><b>Subscription links</b><small>Copy · QR · Client formats</small></span></button>\n        <button class=\"pt-shortcut\" type=\"button\" data-pt-jump=\"optimize\"><span class=\"pt-shortcut-icon\"><svg viewBox=\"0 0 24 24\"><path d=\"M4 19V5M4 19h17\"/><path d=\"m7 15 4-5 3 3 6-8\"/><path d=\"M17 5h3v3\"/></svg></span><span class=\"pt-shortcut-copy\"><b>Optimize nodes</b><small>Generate and test nodes</small></span></button>\n        <button class=\"pt-shortcut\" type=\"button\" data-pt-jump=\"settings\"><span class=\"pt-shortcut-icon\"><svg viewBox=\"0 0 24 24\"><circle cx=\"12\" cy=\"12\" r=\"3\"/><path d=\"m19.4 15 1.3 1-1.6 2.8-1.5-.6a7.5 7.5 0 0 1-1.7 1l-.2 1.6h-3.2l-.2-1.6a7.5 7.5 0 0 1-1.7-1l-1.5.6-1.6-2.8 1.2-1a7.2 7.2 0 0 1 0-2l-1.2-1 1.6-2.8 1.5.6a7.5 7.5 0 0 1 1.7-1l.2-1.6h3.2l.2 1.6a7.5 7.5 0 0 1 1.7 1l1.5-.6 1.6 2.8-1.2 1a7.2 7.2 0 0 1 0 2z\"/></svg></span><span class=\"pt-shortcut-copy\"><b>Node settings</b><small>Protocol · TLS · WebSocket</small></span></button>\n        <button class=\"pt-shortcut\" type=\"button\" data-pt-jump=\"security\"><span class=\"pt-shortcut-icon\"><svg viewBox=\"0 0 24 24\"><path d=\"M12 3 19 6v5c0 4.7-2.8 8-7 10-4.2-2-7-5.3-7-10V6z\"/><path d=\"m9 12 2 2 4-4\"/></svg></span><span class=\"pt-shortcut-copy\"><b>Security</b><small>ECH and DNS settings</small></span></button>\n        <button class=\"pt-shortcut\" type=\"button\" data-pt-jump=\"proxy\"><span class=\"pt-shortcut-icon\"><svg viewBox=\"0 0 24 24\"><rect x=\"3\" y=\"4\" width=\"18\" height=\"6\" rx=\"2\"/><rect x=\"3\" y=\"14\" width=\"18\" height=\"6\" rx=\"2\"/><path d=\"M7 7h.01M7 17h.01M11 7h6M11 17h6\"/></svg></span><span class=\"pt-shortcut-copy\"><b>Proxy settings</b><small>ProxyIP and upstreams</small></span></button>\n        <button class=\"pt-shortcut\" type=\"button\" data-pt-jump=\"logs\"><span class=\"pt-shortcut-icon\"><svg viewBox=\"0 0 24 24\"><path d=\"M7 5h14M7 12h14M7 19h14\"/><circle cx=\"3\" cy=\"5\" r=\".7\"/><circle cx=\"3\" cy=\"12\" r=\".7\"/><circle cx=\"3\" cy=\"19\" r=\".7\"/></svg></span><span class=\"pt-shortcut-copy\"><b>Activity logs</b><small>Review recent operations</small></span></button>\n      </div>\n    </section>\n  </div>\n  <p class=\"pt-disclaimer\">Speed results reflect the route used by this browser. They include Prophet only when this browser's traffic is actually routed through the Prophet profile. Test history is stored locally in this browser.</p>\n</section>\n";
  // Consolidate every legacy settings module inside the new dashboard shell.
  // Keep the original controls and handlers, but discard the old visual frame/header.
  var sectionsHost = document.createElement('div');
  sectionsHost.className = 'pt-sections';
  sectionsHost.id = 'ptSettingsSections';
  sectionsHost.setAttribute('aria-label','Configuration sections');
  dashboard.appendChild(sectionsHost);

  var header = container.querySelector('.header');
  if (header) header.remove();
  container.insertBefore(dashboard, container.firstChild);
  var legacyModules = Array.from(container.querySelectorAll(':scope > .module'));
  legacyModules.forEach(function (module) {
    if (module !== dashboard && module !== sidebar) sectionsHost.appendChild(module);
  });
  Array.from(container.querySelectorAll(':scope > .success-message, :scope > .error-message')).forEach(function (message) {
    dashboard.insertBefore(message, sectionsHost);
  });

  var sidebar = document.createElement('aside');
  sidebar.className = 'pt-sidebar';
  sidebar.setAttribute('aria-label','Dashboard navigation');
  sidebar.innerHTML =
    '<div class="pt-brand" aria-label="Prophet">P</div><div class="pt-sidebar-separator"></div>' +
    '<nav class="pt-nav" aria-label="Main sections">' +
    '<button type=\"button\" class="pt-nav-btn is-active" data-pt-home data-tip="Overview" aria-label="Overview">' + svg('home') + '</button>' +
    sections.map(function (item) {
      return '<button type=\"button\" class="pt-nav-btn" data-pt-target="' + item.key + '" data-tip="' + item.tip + '" aria-label="' + item.label + '">' + svg(item.icon) + '</button>';
    }).join('') +
    '</nav><div class="pt-sidebar-separator"></div><div class="pt-sidebar-footer">' +
    '<button type=\"button\" class="pt-side-action" id="ptThemeToggle" title="Toggle theme" aria-label="Toggle theme"><svg viewBox="0 0 24 24"><path d="M20.5 15.5A8.5 8.5 0 0 1 8.5 3.5 8.5 8.5 0 1 0 20.5 15.5Z"/></svg></button>' +
    '<button type=\"button\" class="pt-side-action" id="ptTopButton" title="Back to top" aria-label="Back to top"><svg viewBox="0 0 24 24"><path d="M12 19V5M5 12l7-7 7 7"/></svg></button>' +
    '<button type=\"button\" class="pt-side-action" id="ptLogout" title="Sign out" aria-label="Sign out"><svg viewBox="0 0 24 24"><path d="M10 17l5-5-5-5M15 12H3"/><path d="M12 3h6a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-6"/></svg></button></div>';
  document.body.appendChild(sidebar);

  var $ = function (id) { return document.getElementById(id); };
  function setInputValue(id, value) {
    var element = $(id);
    if (!element) {
      console.warn('[Prophet dashboard] Missing input element:', id);
      return false;
    }
    element.value = value == null ? '' : String(value);
    return true;
  }
  function getInputValue(id) {
    var element = $(id);
    if (!element) {
      console.warn('[Prophet dashboard] Missing input element:', id);
      return '';
    }
    return String(element.value || '').trim();
  }
  var dnsProviderPresets = {
    forwarding: [
      ['Cloudflare · Standard','1.1.1.1:53'],['Cloudflare · Malware blocking','1.1.1.2:53'],['Cloudflare · Family','1.1.1.3:53'],
      ['Google Public DNS','8.8.8.8:53'],['Quad9 · Security','9.9.9.9:53'],['Quad9 · Unfiltered','9.9.9.10:53'],
      ['OpenDNS · Standard','208.67.222.222:53'],['OpenDNS · FamilyShield','208.67.222.123:53'],
      ['AdGuard · Default','94.140.14.14:53'],['AdGuard · Family','94.140.14.15:53'],
      ['CleanBrowsing · Security','185.228.168.9:53'],['CleanBrowsing · Family','185.228.168.168:53'],
      ['Control D · Unfiltered','76.76.2.0:53'],['Control D · Ads & tracking','76.76.2.2:53'],
      ['DNS.SB','185.222.222.222:53'],['Yandex · Basic','77.88.8.8:53']
    ],
    doh: [
      ['Cloudflare · Standard','https://cloudflare-dns.com/dns-query'],
      ['Cloudflare · Malware blocking','https://security.cloudflare-dns.com/dns-query'],
      ['Google Public DNS','https://dns.google/dns-query'],
      ['Quad9 · Security','https://dns.quad9.net/dns-query'],
      ['Quad9 · Unfiltered','https://dns10.quad9.net/dns-query'],
      ['OpenDNS · Standard','https://dns.opendns.com/dns-query'],
      ['OpenDNS · FamilyShield','https://doh.familyshield.opendns.com/dns-query'],
      ['AdGuard · Default','https://dns.adguard-dns.com/dns-query'],
      ['CleanBrowsing · Security','https://doh.cleanbrowsing.org/doh/security-filter/'],
      ['Control D · Unfiltered','https://freedns.controld.com/p0'],
      ['DNS.SB','https://doh.dns.sb/dns-query'],
      ['Yandex · Basic','https://common.dot.dns.yandex.net/dns-query']
    ]
  };
  function setupDnsProviderPicker(kind, selectId, inputId) {
    var select = $(selectId), input = $(inputId);
    if (!select || !input) return;
    var presets = dnsProviderPresets[kind] || [];
    presets.forEach(function (preset) {
      var option = document.createElement('option');
      option.value = preset[1];
      option.textContent = preset[0];
      select.appendChild(option);
    });
    function syncSelection() {
      var match = presets.find(function (preset) { return preset[1] === input.value.trim(); });
      select.value = match ? match[1] : 'custom';
    }
    select.addEventListener('change', function () {
      if (select.value !== 'custom') input.value = select.value;
      else input.focus();
    });
    input.addEventListener('input', syncSelection);
    syncSelection();
  }
  setupDnsProviderPicker('forwarding', 'ptDnsForwardProvider', 'ptDnsForward');
  setupDnsProviderPicker('doh', 'ptDnsDohProvider', 'ptDnsDoh');
  setupDnsProviderPicker('doh', 'ptDnsPublicDohProvider', 'ptDnsPublicDoh');

  var dnsStatus = $('ptDnsStatus');
  function setDnsStatus(message, isError) {
    if (!dnsStatus) return;
    dnsStatus.textContent = message;
    dnsStatus.style.color = isError ? '#dc2626' : '';
  }
  function renderDohConnection(data) {
    var host = location.hostname;
    var path = String(data.publicDohPath || '');
    setInputValue('ptDnsEndpoint', path ? location.origin + '/' + path : '');
    setInputValue('ptDnsTLS', 'HTTPS · TLS · SNI/Host: ' + host + ' · Port: 443');
    setInputValue('ptDnsIPv4', 'Resolving…');
    fetch('https://cloudflare-dns.com/dns-query?name=' + encodeURIComponent(host) + '&type=A', {
      method:'GET', cache:'no-store', headers:{'Accept':'application/dns-json'}
    }).then(function(response) {
      if (!response.ok) throw new Error('DNS lookup HTTP ' + response.status);
      return response.json();
    }).then(function(result) {
      var addresses = (Array.isArray(result.Answer) ? result.Answer : [])
        .filter(function(answer){return answer.type === 1 && /^[0-9]{1,3}[.][0-9]{1,3}[.][0-9]{1,3}[.][0-9]{1,3}$/.test(answer.data);})
        .map(function(answer){return answer.data;});
      setInputValue('ptDnsIPv4', addresses.length ? Array.from(new Set(addresses)).join(', ') : 'No IPv4 A record returned');
    }).catch(function(){ setInputValue('ptDnsIPv4', 'Could not resolve IPv4 records'); });
  }
  async function rotatePublicDohPath() {
    var button = $('ptDnsRotatePath');
    if (button) button.disabled = true;
    setDnsStatus('Generating a new randomized path…', false);
    try {
      var response = await fetch('/admin/dns-config', {
        method:'POST', credentials:'same-origin', cache:'no-store',
        headers:{'Content-Type':'application/json'}, body:JSON.stringify({rotatePublicPath:true})
      });
      var data = await response.json();
      if (!response.ok || !data.success) throw new Error(data.error || ('HTTP ' + response.status));
      renderDohConnection(data);
      setDnsStatus('Path rotated. Edge locations may need a short time to receive the new KV value.', false);
    } catch (error) {
      setDnsStatus('Path rotation failed: ' + (error.message || error), true);
    } finally { if (button) button.disabled = false; }
  }
  async function loadDnsSettings() {
    try {
      var response = await fetch('/admin/dns-config', { method:'GET', cache:'no-store', credentials:'same-origin' });
      var data = await response.json();
      if (!response.ok) throw new Error(data.error || ('HTTP ' + response.status));
      setInputValue('ptDnsForward', data.forwarding || '');
      setInputValue('ptDnsDoh', data.doh || '');
      setInputValue('ptDnsPublicDoh', data.dohUpstream || '');
      renderDohConnection(data);
      setDnsStatus('Loaded from ' +
        (data.forwardingOverride ? 'KV override' : 'environment/default') + ' · ' +
        (data.dohOverride ? 'KV override' : 'environment/default') + ' · Public DoH: ' +
        (data.dohUpstreamOverride ? 'KV override' : 'environment/default') +
        '. Changes are applied to new requests.', false);
    } catch (error) {
      setDnsStatus('Could not load DNS settings: ' + (error.message || error), true);
    }
  }
  async function saveDnsSettings(reset) {
    var save = $('ptDnsSave'), resetButton = $('ptDnsReset');
    if (save) save.disabled = true;
    if (resetButton) resetButton.disabled = true;
    setDnsStatus(reset ? 'Restoring environment defaults…' : 'Saving DNS settings…', false);
    try {
      var response = await fetch('/admin/dns-config', {
        method:'POST',
        credentials:'same-origin',
        cache:'no-store',
        headers:{'Content-Type':'application/json'},
        body:JSON.stringify({
          forwarding: reset ? '' : getInputValue('ptDnsForward'),
          doh: reset ? '' : getInputValue('ptDnsDoh'),
          dohUpstream: reset ? '' : getInputValue('ptDnsPublicDoh')
        })
      });
      var data = await response.json();
      if (!response.ok || !data.success) throw new Error(data.error || ('HTTP ' + response.status));
      setInputValue('ptDnsForward', data.forwarding || '');
      setInputValue('ptDnsDoh', data.doh || '');
      setInputValue('ptDnsPublicDoh', data.dohUpstream || '');
      setDnsStatus('Saved. Forwarding: ' + (data.forwardingOverride ? 'KV override' : 'environment/default') +
        ' · Worker DoH: ' + (data.dohOverride ? 'KV override' : 'environment/default') +
        ' · Public DoH upstream: ' + (data.dohUpstreamOverride ? 'KV override' : 'environment/default') +
        '. New requests use these settings.', false);
    } catch (error) {
      setDnsStatus('Save failed: ' + (error.message || error), true);
    } finally {
      if (save) save.disabled = false;
      if (resetButton) resetButton.disabled = false;
    }
  }
  if ($('ptDnsRotatePath')) $('ptDnsRotatePath').addEventListener('click', rotatePublicDohPath);
  if ($('ptDnsSave')) $('ptDnsSave').addEventListener('click', function(){ saveDnsSettings(false); });
  if ($('ptDnsReset')) $('ptDnsReset').addEventListener('click', function(){ saveDnsSettings(true); });
  loadDnsSettings();

  var connectionFields = {
    maxConcurrentWrites:'ptConnConcurrency',
    initialTimeoutMs:'ptConnInitialTimeout',
    minTimeoutMs:'ptConnMinTimeout',
    maxTimeoutMs:'ptConnMaxTimeout',
    rttMultiplier:'ptConnRttMultiplier',
    jitterFloorMs:'ptConnJitterFloor',
    rttSmoothing:'ptConnRttSmoothing',
    jitterSmoothing:'ptConnJitterSmoothing'
  };
  function setConnectionStatus(message, isError) {
    var node = $('ptConnStatus');
    if (!node) return;
    node.textContent = message;
    node.style.color = isError ? '#dc2626' : '';
  }
  function renderConnectionConfig(data) {
    Object.keys(connectionFields).forEach(function(key) {
      if (data[key] != null) setInputValue(connectionFields[key], data[key]);
    });
  }
  async function loadConnectionSettings() {
    try {
      var response = await fetch('/admin/connection-config', { method:'GET', cache:'no-store', credentials:'same-origin' });
      var data = await response.json();
      if (!response.ok) throw new Error(data.error || ('HTTP ' + response.status));
      renderConnectionConfig(data);
      setConnectionStatus('Loaded ' + (data.override ? 'saved KV settings' : 'built-in defaults') + '. Applies to new connections.', false);
    } catch (error) {
      setConnectionStatus('Could not load connection settings: ' + (error.message || error), true);
    }
  }
  async function saveConnectionSettings(reset) {
    var save = $('ptConnSave'), resetButton = $('ptConnReset');
    if (save) save.disabled = true;
    if (resetButton) resetButton.disabled = true;
    setConnectionStatus(reset ? 'Restoring defaults…' : 'Saving connection settings…', false);
    try {
      var body = reset ? { reset:true } : {};
      if (!reset) Object.keys(connectionFields).forEach(function(key) {
        body[key] = Number(getInputValue(connectionFields[key]));
      });
      var response = await fetch('/admin/connection-config', {
        method:'POST', credentials:'same-origin', cache:'no-store',
        headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)
      });
      var data = await response.json();
      if (!response.ok || !data.success) throw new Error(data.error || ('HTTP ' + response.status));
      renderConnectionConfig(data);
      setConnectionStatus(reset ? 'Built-in defaults restored.' : 'Saved. New connections will use these parameters.', false);
    } catch (error) {
      setConnectionStatus('Save failed: ' + (error.message || error), true);
    } finally {
      if (save) save.disabled = false;
      if (resetButton) resetButton.disabled = false;
    }
  }
  if ($('ptConnSave')) $('ptConnSave').addEventListener('click', function(){ saveConnectionSettings(false); });
  if ($('ptConnReset')) $('ptConnReset').addEventListener('click', function(){ saveConnectionSettings(true); });
  loadConnectionSettings();


  var historyKey = 'prophet.speed.history.v1';
  var testController = null;
  var testRunning = false;
  var history = [];
  try {
    var stored = JSON.parse(localStorage.getItem(historyKey) || '[]');
    if (Array.isArray(stored)) history = stored.filter(function (x) { return x && Number.isFinite(x.download) && Number.isFinite(x.upload); }).slice(-12);
  } catch (_) { history = []; }

  function fmt(value,digits) { return Number.isFinite(value) ? Number(value).toFixed(digits == null ? 2 : digits) : '—'; }
  function setText(id,value) { var el=$(id); if(el) el.textContent=value==null||value===''?'—':String(value); }
  function getText(id) { var el=$(id); return el?String(el.textContent||'').replace(/\s+/g,' ').trim():''; }
  function setProgress(value) { var fill=$('ptProgressFill'); if(fill) fill.style.width=Math.max(0,Math.min(100,value))+'%'; }
  function setStatus(message) { setText('ptTestStatus',message); }
  function syncClock() {
    var now=new Date();
    setText('ptDate',new Intl.DateTimeFormat(undefined,{weekday:'short',day:'numeric',month:'short',year:'numeric'}).format(now));
    setText('ptClock',new Intl.DateTimeFormat(undefined,{hour:'2-digit',minute:'2-digit',second:'2-digit'}).format(now));
  }
  syncClock();
  window.setInterval(syncClock,1000);

  function syncQuota() {
    var pct=getText('cfHeadPct'), used=getText('cfHeadUsed'), left=getText('cfHeadLeft');
    var pctNum=Number(String(pct).replace('%','').replace(',','.'));
    setText('ptQuotaPct',pct||'—'); setText('ptQuotaUsed',used||'—'); setText('ptQuotaLeft',left||'—');
    var fill=$('ptQuotaFill');
    if(fill) fill.style.width=Number.isFinite(pctNum)?Math.max(0,Math.min(100,pctNum))+'%':'0%';
    setText('ptQuotaNote',used?'Synced from the existing Cloudflare usage module.':'Cloudflare usage data is not configured or is currently unavailable.');
  }
  syncQuota();

  function syncNetwork() {
    var ip=getText('cf-ip')||getText('ipip-ip')||getText('overseas-ip');
    var country=getText('cf-country')||getText('ipip-country')||getText('overseas-country');
    setText('ptPublicIP',ip||'Not available'); setText('ptLocation',country||'Not available');
    var net=navigator.connection||navigator.mozConnection||navigator.webkitConnection;
    if(net) {
      setText('ptConnectionType',net.effectiveType||net.type||'Available');
      setText('ptDownlink',Number.isFinite(net.downlink)?net.downlink+' Mbps':'Not exposed');
      setText('ptBrowserRTT',Number.isFinite(net.rtt)?net.rtt+' ms':'Not exposed');
    } else {
      setText('ptConnectionType','Not exposed by browser'); setText('ptDownlink','Not exposed'); setText('ptBrowserRTT','Not exposed');
    }
    setText('ptOnlineState',navigator.onLine?'Browser online':'Browser offline');
    setText('ptBrowserState',navigator.onLine?'Online':'Offline');
    setText('ptRouteState',navigator.onLine?'Panel ready':'Offline');
  }
  syncNetwork();
  window.addEventListener('online',syncNetwork);
  window.addEventListener('offline',syncNetwork);
  var netInfo=navigator.connection||navigator.mozConnection||navigator.webkitConnection;
  if(netInfo&&netInfo.addEventListener) netInfo.addEventListener('change',syncNetwork);

  function syncRoute() {
    var protocol=$('protocol'), transport=$('transport');
    setText('ptProtocol',protocol&&protocol.value?(protocol.options[protocol.selectedIndex]?.text||protocol.value):'—');
    setText('ptTransport',transport&&transport.value?(transport.options[transport.selectedIndex]?.text||transport.value):'—');
  }
  syncRoute();

  function renderHistory() {
    var latest=history[history.length-1];
    setText('ptHistoryCount',String(history.length));
    if(latest) {
      setText('ptDownloadValue',fmt(latest.download)); setText('ptUploadValue',fmt(latest.upload));
      setText('ptPingValue',fmt(latest.ping,0)+' ms'); setText('ptJitterValue',fmt(latest.jitter,1)+' ms');
      setText('ptLastTest',(latest.server||'Last test')+' · '+new Date(latest.timestamp).toLocaleString());
    }
  }
  renderHistory();

  function median(values) {
    var list=values.slice().sort(function(a,b){return a-b;});
    if(!list.length) return NaN;
    var mid=Math.floor(list.length/2);
    return list.length%2?list[mid]:(list[mid-1]+list[mid])/2;
  }
  function mbps(bytes,elapsedMs) { return bytes*8/(Math.max(1,elapsedMs)/1000)/1000000; }
  function randomPayload(size) {
    var data=new Uint8Array(size);
    if(window.crypto&&window.crypto.getRandomValues) {
      for(var i=0;i<size;i+=65536) window.crypto.getRandomValues(data.subarray(i,Math.min(size,i+65536)));
    } else {
      for(var j=0;j<size;j++) data[j]=(j*31+17)&255;
    }
    return data;
  }
  function fetchTimed(url,options) { return fetch(url,Object.assign({cache:'no-store',mode:'cors',credentials:'omit'},options||{})); }
  var testServers = {
    cloudflare: {
      label:'Cloudflare',
      down:function(bytes,tag){return 'https://speed.cloudflare.com/__down?bytes='+bytes+'&pt='+tag;},
      up:function(bytes){return 'https://speed.cloudflare.com/__up?bytes='+bytes;},
      uploadType:'application/octet-stream',
      downloadBytes:8*1024*1024,
      uploadBytes:1024*1024
    },
    fallback: {
      label:'HTTPBin fallback',
      down:function(bytes,tag){return 'https://httpbin.org/bytes/'+bytes+'?pt='+tag;},
      up:function(){return 'https://httpbin.org/post';},
      uploadType:'text/plain;charset=UTF-8',
      downloadBytes:2*1024*1024,
      uploadBytes:512*1024
    }
  };
  async function measurePing(server,signal) {
    var samples=[];
    for(var i=0;i<5;i++) {
      if(signal.aborted) throw new DOMException('Aborted','AbortError');
      var start=performance.now();
      var response=await fetchTimed(server.down(65536,Date.now()+'-'+i),{signal:signal});
      if(!response.ok) throw new Error(server.label+' ping probe returned HTTP '+response.status);
      await response.arrayBuffer(); samples.push(performance.now()-start);
      setProgress(5+(i+1)*5); setStatus('Measuring latency · probe '+(i+1)+' of 5');
    }
    var diffs=[];
    for(var k=1;k<samples.length;k++) diffs.push(Math.abs(samples[k]-samples[k-1]));
    return {ping:median(samples),jitter:diffs.reduce(function(a,b){return a+b;},0)/Math.max(1,diffs.length)};
  }
  async function measureDownload(server,signal) {
    var started=performance.now();
    var response=await fetchTimed(server.down(server.downloadBytes,Date.now()),{signal:signal});
    if(!response.ok) throw new Error(server.label+' download returned HTTP '+response.status);
    var data=await response.arrayBuffer();
    return mbps(data.byteLength,performance.now()-started);
  }
  async function measureUpload(server,signal) {
    var payload=randomPayload(server.uploadBytes), started=performance.now();
    var response=await fetchTimed(server.up(payload.byteLength),{
      method:'POST',headers:{'Content-Type':server.uploadType},body:payload,signal:signal
    });
    if(!response.ok) throw new Error(server.label+' upload returned HTTP '+response.status);
    if(response.body&&response.body.cancel) await response.body.cancel().catch(function(){});
    return mbps(payload.byteLength,performance.now()-started);
  }
  async function runMeasurements(server,signal) {
    var latency=await measurePing(server,signal);
    setProgress(36); setStatus('Measuring download throughput…');
    var download=await measureDownload(server,signal);
    setProgress(70); setStatus('Measuring upload throughput…');
    var upload=await measureUpload(server,signal);
    return {latency:latency,download:download,upload:upload};
  }
  function finishTest() {
    testRunning=false; testController=null;
    if($('ptRunSpeed')) $('ptRunSpeed').disabled=false;
    if($('ptStopSpeed')) $('ptStopSpeed').hidden=true;
  }
  async function runSpeedTest() {
    if(testRunning) return;
    if(!navigator.onLine) { setStatus('Browser is offline. Reconnect and try again.'); return; }
    testRunning=true; testController=new AbortController();
    var signal=testController.signal;
    if($('ptRunSpeed')) $('ptRunSpeed').disabled=true;
    if($('ptStopSpeed')) $('ptStopSpeed').hidden=false;
    setProgress(2); setStatus('Starting speed test…');
    try {
      var server=testServers.cloudflare, measured;
      try {
        measured=await runMeasurements(server,signal);
      } catch(primaryError) {
        if(signal.aborted) throw primaryError;
        server=testServers.fallback;
        setProgress(2);
        setStatus('Cloudflare measurement is unavailable ('+(primaryError.message||'request blocked')+'). Trying independent fallback…');
        measured=await runMeasurements(server,signal);
      }
      var result={
        timestamp:Date.now(),download:measured.download,upload:measured.upload,
        ping:measured.latency.ping,jitter:measured.latency.jitter,server:server.label
      };
      history.push(result); history=history.slice(-12);
      try { localStorage.setItem(historyKey,JSON.stringify(history)); } catch (_) {}
      renderHistory(); setProgress(100); setStatus('Test complete via '+server.label+'. Results are saved in this browser.');
    } catch(error) {
      if(error&&error.name==='AbortError') setStatus('Speed test stopped.');
      else setStatus('Test failed: '+(error&&error.message?error.message:'network or CORS error'));
      setProgress(0);
    } finally { finishTest(); }
  }
  if($('ptRunSpeed')) $('ptRunSpeed').addEventListener('click',runSpeedTest);
  if($('ptStopSpeed')) $('ptStopSpeed').addEventListener('click',function(){if(testController)testController.abort();});
  if($('ptCopySpeed')) $('ptCopySpeed').addEventListener('click',async function(){
    var last=history[history.length-1];
    if(!last){setStatus('Run a speed test before copying a report.');return;}
    var report=[
      'Prophet browser speed test','Download: '+fmt(last.download)+' Mbps','Upload: '+fmt(last.upload)+' Mbps',
      'Ping: '+fmt(last.ping,0)+' ms','Jitter: '+fmt(last.jitter,1)+' ms',
      'Tested: '+new Date(last.timestamp).toISOString(),'Measurement server: '+(last.server||'unknown'),'Route: browser active network path'
    ].join('\n');
    try {
      if(navigator.clipboard&&navigator.clipboard.writeText) await navigator.clipboard.writeText(report);
      else {
        var area=document.createElement('textarea');area.value=report;area.style.position='fixed';area.style.opacity='0';
        document.body.appendChild(area);area.select();document.execCommand('copy');area.remove();
      }
      setStatus('Speed report copied.');
    } catch(_){setStatus('Clipboard access is unavailable in this browser.');}
  });

  function scrollToTarget(key) {
    if(key==='home'||key==='overview'){wrapper.scrollTo({top:0,behavior:'smooth'});return;}
    var target=targets[key]; if(!target)return;
    if(target.classList.contains('collapsed')||target.classList.contains('network-detail-collapsed')) {
      var title=target.querySelector('.module-title'); if(title) title.click();
    }
    var top=wrapper.scrollTop+target.getBoundingClientRect().top-wrapper.getBoundingClientRect().top-18;
    wrapper.scrollTo({top:top,behavior:document.documentElement.classList.contains('low-performance-mode')?'auto':'smooth'});
  }
  function setActive(key) {
    sidebar.querySelectorAll('[data-pt-target]').forEach(function(button){
      button.classList.toggle('is-active',button.getAttribute('data-pt-target')===key);
    });
    var home=sidebar.querySelector('[data-pt-home]');
    if(home) home.classList.toggle('is-active',!key);
  }
  sidebar.querySelector('[data-pt-home]').addEventListener('click',function(){scrollToTarget('home');setActive('');});
  sidebar.querySelectorAll('[data-pt-target]').forEach(function(button){
    button.addEventListener('click',function(){var key=button.getAttribute('data-pt-target');scrollToTarget(key);setActive(key);});
  });
  dashboard.querySelectorAll('[data-pt-jump]').forEach(function(button){
    button.addEventListener('click',function(){var key=button.getAttribute('data-pt-jump');scrollToTarget(key);setActive(key);});
  });
  $('ptThemeToggle').addEventListener('click',function(){
    var dark = !document.documentElement.classList.contains('dark-mode');
    document.documentElement.classList.toggle('dark-mode', dark);
    try { localStorage.setItem('theme', dark ? 'dark' : 'light'); } catch (_) {}
  });
  $('ptTopButton').addEventListener('click',function(){scrollToTarget('home');setActive('');});
  $('ptLogout').addEventListener('click',function(){
    if (typeof window.logout === 'function') window.logout();
    else if (typeof window.signOut === 'function') window.signOut();
  });

  if('IntersectionObserver' in window) {
    var observer=new IntersectionObserver(function(entries){
      entries.forEach(function(entry){if(entry.isIntersecting)setActive(entry.target.getAttribute('data-pt-section'));});
    },{root:wrapper,rootMargin:'-8% 0px -72% 0px',threshold:0});
    Object.keys(targets).forEach(function(key){observer.observe(targets[key]);});
  }
  var quotaNode=$('cfHeadPct');
  if(quotaNode&&'MutationObserver' in window) new MutationObserver(syncQuota).observe(quotaNode.parentNode||quotaNode,{subtree:true,childList:true,characterData:true,attributes:true});
  var networkPanel=$('network-module-content');
  if(networkPanel&&'MutationObserver' in window) new MutationObserver(syncNetwork).observe(networkPanel,{subtree:true,childList:true,characterData:true,attributes:true});
  ['protocol','transport'].forEach(function(id){
    var el=$(id);if(el){el.addEventListener('change',syncRoute);el.addEventListener('input',syncRoute);}
  });
  if(targets.usage) {
    var updateUsageNav=function(){
      var btn=sidebar.querySelector('[data-pt-target="usage"]');
      if(btn)btn.hidden=targets.usage.hidden||getComputedStyle(targets.usage).display==='none';
    };
    updateUsageNav();
    new MutationObserver(updateUsageNav).observe(targets.usage,{attributes:true,attributeFilter:['style','class','hidden']});
  }
})();
