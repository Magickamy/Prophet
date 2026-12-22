from pathlib import Path

path = Path("EDT/admin/dashboard-theme.js")
source = path.read_text(encoding="utf-8")

# The unified dashboard may already contain the complete public DoH UI.
if all(marker in source for marker in (
    'ptDnsEndpoint', 'ptDnsIPv4', 'ptDnsTLS', 'ptDnsRotatePath',
    'renderDohConnection', 'rotatePublicDohPath',
    "setupDnsProviderPicker('doh', 'ptDnsPublicDohProvider', 'ptDnsPublicDoh')",
)):
    print("Public DoH admin controls already present; patch is idempotent.")
    raise SystemExit(0)

def replace_once(old, new, label):
    global source
    if new in source:
        return
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one match, found {count}")
    source = source.replace(old, new, 1)

replace_once(
    """      '<div class="form-group"><label for="ptDnsDohProvider">Worker resolver · DNS_DOH_URL</label>' +
        '<select id="ptDnsDohProvider" aria-label="Worker DoH provider"><option value="custom">Custom</option></select>' +
        '<input type="url" id="ptDnsDoh" inputmode="url" autocomplete="url" spellcheck="false" placeholder="https://cloudflare-dns.com/dns-query">' +
        '<small>Choose an RFC 8484 DoH endpoint or use Custom for a manual HTTPS URL. Endpoint must support POST application/dns-message.</small></div>' +
""",
    """      '<div class=\"form-group\"><label for=\"ptDnsDohProvider\">Worker resolver · DNS_DOH_URL</label>' +
        '<select id=\"ptDnsDohProvider\" aria-label=\"Worker DoH provider\"><option value=\"custom\">Custom</option></select>' +
        '<input type=\"url\" id=\"ptDnsDoh\" inputmode=\"url\" autocomplete=\"url\" spellcheck=\"false\" placeholder=\"https://cloudflare-dns.com/dns-query\">' +
        '<small>Internal Worker lookups. Keep this separate from the public DoH service to avoid an extra self-request.</small></div>' +
      '<div class=\"form-group\"><label for=\"ptDnsPublicDohProvider\">Public DoH upstream · DNS_DOH_UPSTREAM_URL</label>' +
        '<select id=\"ptDnsPublicDohProvider\" aria-label=\"Public DoH upstream provider\"><option value=\"custom\">Custom</option></select>' +
        '<input type=\"url\" id=\"ptDnsPublicDoh\" inputmode=\"url\" autocomplete=\"url\" spellcheck=\"false\" placeholder=\"https://cloudflare-dns.com/dns-query\">' +
        '<small>Upstream used by the public /dns-query endpoint. Must be HTTPS and must not point back to this Worker hostname.</small></div>' +
""",
    "public DoH admin field",
)

replace_once(
    """        '<small>Upstream used by the public /dns-query endpoint. Must be HTTPS and must not point back to this Worker hostname.</small></div>' +
""",
    """        '<small>Upstream used by the public /dns-query endpoint. Must be HTTPS and must not point back to this Worker hostname.</small></div>' +
      '<div class="form-group pt-dns-connection"><label for="ptDnsEndpoint">Public DoH endpoint</label>' +
        '<input type="url" id="ptDnsEndpoint" readonly spellcheck="false" placeholder="Generated after first admin load">' +
        '<small>A unique 192-bit path is stored in KV and remains stable across restarts and deployments. Rotation may take time to propagate across edge locations.</small></div>' +
      '<div class="form-group pt-dns-connection"><label for="ptDnsIPv4">Cloudflare Anycast IPv4</label>' +
        '<input type="text" id="ptDnsIPv4" readonly spellcheck="false" placeholder="Resolving A records…">' +
        '<small>Shared Cloudflare edge addresses resolved for this hostname; they are not dedicated Worker IPs.</small></div>' +
      '<div class="form-group pt-dns-connection"><label for="ptDnsTLS">TLS / SNI connection</label>' +
        '<input type="text" id="ptDnsTLS" readonly spellcheck="false" placeholder="HTTPS · port 443">' +
        '<small>Use the hostname as TLS SNI and HTTP Host. The Pages Worker accepts DoH over HTTPS, not raw DNS on port 53.</small></div>' +
      '<div class="pt-dns-actions"><button type="button" class="btn btn-secondary" id="ptDnsRotatePath">Rotate public DoH path</button></div>' +
""",
    "public DoH connection details",
)

replace_once(
    "  setupDnsProviderPicker('doh', 'ptDnsDohProvider', 'ptDnsDoh');\n",
    "  setupDnsProviderPicker('doh', 'ptDnsDohProvider', 'ptDnsDoh');\n  setupDnsProviderPicker('doh', 'ptDnsPublicDohProvider', 'ptDnsPublicDoh');\n",
    "public DoH provider presets",
)

replace_once(
    "  async function loadDnsSettings() {",
    "  function renderDohConnection(data) {\n    var host = location.hostname;\n    var path = String(data.publicDohPath || '');\n    $('ptDnsEndpoint').value = path ? location.origin + '/' + path : '';\n    $('ptDnsTLS').value = 'HTTPS · TLS via Cloudflare · SNI/Host: ' + host + ' · Port: 443';\n    $('ptDnsIPv4').value = 'Resolving…';\n    fetch('https://cloudflare-dns.com/dns-query?name=' + encodeURIComponent(host) + '&type=A', {\n      method:'GET', cache:'no-store', headers:{'Accept':'application/dns-json'}\n    }).then(function(response) {\n      if (!response.ok) throw new Error('DNS lookup HTTP ' + response.status);\n      return response.json();\n    }).then(function(result) {\n      var addresses = (Array.isArray(result.Answer) ? result.Answer : [])\n        .filter(function(answer){return answer.type === 1 && /^(?:\\d{1,3}\\.){3}\\d{1,3}$/.test(answer.data);})\n        .map(function(answer){return answer.data;});\n      $('ptDnsIPv4').value = addresses.length ? Array.from(new Set(addresses)).join(', ') : 'No IPv4 A record returned';\n    }).catch(function(){ $('ptDnsIPv4').value = 'Could not resolve IPv4 records'; });\n  }\n  async function rotatePublicDohPath() {\n    var button = $('ptDnsRotatePath');\n    if (button) button.disabled = true;\n    setDnsStatus('Generating a new public DoH path…', false);\n    try {\n      var response = await fetch('/admin/dns-config', {\n        method:'POST', credentials:'same-origin', cache:'no-store',\n        headers:{'Content-Type':'application/json'}, body:JSON.stringify({rotatePublicPath:true})\n      });\n      var data = await response.json();\n      if (!response.ok || !data.success) throw new Error(data.error || ('HTTP ' + response.status));\n      renderDohConnection(data);\n      setDnsStatus('New path generated. The previous path expires as KV updates propagate across Cloudflare edge locations.', false);\n    } catch (error) {\n      setDnsStatus('Path rotation failed: ' + (error.message || error), true);\n    } finally { if (button) button.disabled = false; }\n  }\n" + "  async function loadDnsSettings() {",
    "public DoH connection detail functions",
)

replace_once(
    "      $('ptDnsDoh').value = data.doh || '';\n      $('ptDnsPublicDoh').value = data.dohUpstream || '';\n      setDnsStatus('Loaded from ' +",
    "      $('ptDnsDoh').value = data.doh || '';\n      $('ptDnsPublicDoh').value = data.dohUpstream || '';\n      renderDohConnection(data);\n      setDnsStatus('Loaded from ' +",
    "load public DoH upstream",
)
replace_once(
    "        (data.dohOverride ? 'KV override' : 'environment/default') +\n        '. Changes are applied to new requests.', false);",
    "        (data.dohOverride ? 'KV override' : 'environment/default') + ' · Public DoH: ' +\n        (data.dohUpstreamOverride ? 'KV override' : 'environment/default') +\n        '. Changes are applied to new requests.', false);",
    "public DoH load status",
)
replace_once(
    "          doh: reset ? '' : $('ptDnsDoh').value.trim()\n",
    "          doh: reset ? '' : $('ptDnsDoh').value.trim(),\n          dohUpstream: reset ? '' : $('ptDnsPublicDoh').value.trim()\n",
    "save public DoH upstream",
)
replace_once(
    "      $('ptDnsDoh').value = data.doh || '';\n      $('ptDnsPublicDoh').value = data.dohUpstream || '';\n      setDnsStatus('Saved. Forwarding: '",
    "      $('ptDnsDoh').value = data.doh || '';\n      $('ptDnsPublicDoh').value = data.dohUpstream || '';\n      renderDohConnection(data);\n      setDnsStatus('Saved. Forwarding: '",
    "save public DoH response",
)
replace_once(
    "        ' · Worker DoH: ' + (data.dohOverride ? 'KV override' : 'environment/default') +\n        '. New requests use these settings.', false);",
    "        ' · Worker DoH: ' + (data.dohOverride ? 'KV override' : 'environment/default') +\n        ' · Public DoH upstream: ' + (data.dohUpstreamOverride ? 'KV override' : 'environment/default') +\n        '. New requests use these settings.', false);",
    "public DoH save status",
)

replace_once(
    "  if ($('ptDnsSave')) $('ptDnsSave').addEventListener('click', function(){ saveDnsSettings(false); });",
    "  if ($('ptDnsRotatePath')) $('ptDnsRotatePath').addEventListener('click', rotatePublicDohPath);\n  if ($('ptDnsSave')) $('ptDnsSave').addEventListener('click', function(){ saveDnsSettings(false); });",
    "public DoH path rotation action",
)

path.write_text(source, encoding="utf-8")
print("Added public DoH upstream controls to the admin dashboard.")
