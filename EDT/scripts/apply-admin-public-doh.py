from pathlib import Path

path = Path("EDT/admin/dashboard-theme.js")
source = path.read_text(encoding="utf-8")

def replace_once(old, new, label):
    global source
    if new in source and old not in source:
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
    """      '<div class="form-group"><label for="ptDnsDohProvider">Worker resolver · DNS_DOH_URL</label>' +
        '<select id="ptDnsDohProvider" aria-label="Worker DoH provider"><option value="custom">Custom</option></select>' +
        '<input type="url" id="ptDnsDoh" inputmode="url" autocomplete="url" spellcheck="false" placeholder="https://cloudflare-dns.com/dns-query">' +
        '<small>Internal Worker lookups. Keep this separate from the public DoH service to avoid an extra self-request.</small></div>' +
      '<div class="form-group"><label for="ptDnsPublicDohProvider">Public DoH upstream · DNS_DOH_UPSTREAM_URL</label>' +
        '<select id="ptDnsPublicDohProvider" aria-label="Public DoH upstream provider"><option value="custom">Custom</option></select>' +
        '<input type="url" id="ptDnsPublicDoh" inputmode="url" autocomplete="url" spellcheck="false" placeholder="https://cloudflare-dns.com/dns-query">' +
        '<small>Upstream used by the public /dns-query endpoint. Must be HTTPS and must not point back to this Worker hostname.</small></div>' +
""",
    "public DoH admin field",
)

replace_once(
    "  setupDnsProviderPicker('doh', 'ptDnsDohProvider', 'ptDnsDoh');\n",
    "  setupDnsProviderPicker('doh', 'ptDnsDohProvider', 'ptDnsDoh');\n  setupDnsProviderPicker('doh', 'ptDnsPublicDohProvider', 'ptDnsPublicDoh');\n",
    "public DoH provider presets",
)

replace_once(
    "      $('ptDnsDoh').value = data.doh || '';\n      setDnsStatus('Loaded from ' +",
    "      $('ptDnsDoh').value = data.doh || '';\n      $('ptDnsPublicDoh').value = data.dohUpstream || '';\n      setDnsStatus('Loaded from ' +",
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
    "      $('ptDnsDoh').value = data.doh || '';\n      setDnsStatus('Saved. Forwarding: '",
    "      $('ptDnsDoh').value = data.doh || '';\n      $('ptDnsPublicDoh').value = data.dohUpstream || '';\n      setDnsStatus('Saved. Forwarding: '",
    "save public DoH response",
)
replace_once(
    "        ' · Worker DoH: ' + (data.dohOverride ? 'KV override' : 'environment/default') +\n        '. New requests use these settings.', false);",
    "        ' · Worker DoH: ' + (data.dohOverride ? 'KV override' : 'environment/default') +\n        ' · Public DoH upstream: ' + (data.dohUpstreamOverride ? 'KV override' : 'environment/default') +\n        '. New requests use these settings.', false);",
    "public DoH save status",
)

path.write_text(source, encoding="utf-8")
print("Added public DoH upstream controls to the admin dashboard.")
