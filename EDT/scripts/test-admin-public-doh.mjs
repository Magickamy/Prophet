import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const js = readFileSync(new URL('../admin/dashboard-theme.js', import.meta.url), 'utf8');

test('admin exposes independent public DoH upstream provider and custom input', () => {
  for (const id of ['ptDnsPublicDohProvider','ptDnsPublicDoh']) {
    assert.ok(js.includes('id="' + id + '"'), 'missing public DoH control: ' + id);
  }
  assert.match(js, /DNS_DOH_UPSTREAM_URL/);
  assert.equal((js.match(/setupDnsProviderPicker\('doh', 'ptDnsPublicDohProvider'/g) || []).length, 1, 'public DoH provider picker must be registered exactly once');
  assert.match(js, /setupDnsProviderPicker\('doh', 'ptDnsPublicDohProvider', 'ptDnsPublicDoh'\)/);
  assert.match(js, /dohUpstream:\s*reset \? '' : \$\('ptDnsPublicDoh'\)\.value\.trim\(\)/);
  assert.match(js, /data\.dohUpstream/);
  assert.match(js, /must not point back to this Worker hostname/);
  for (const id of ['ptDnsEndpoint','ptDnsIPv4','ptDnsTLS','ptDnsRotatePath']) {
    assert.ok(js.includes('id="' + id + '"'), 'missing DoH connection control: ' + id);
  }
  assert.match(js, /renderDohConnection\(data\)/);
  assert.match(js, /cloudflare-dns\.com\/dns-query/);
  assert.match(js, /rotatePublicPath:true/);
  assert.match(js, /Edge locations may need a short time to receive the new KV value/);
  assert.match(js, /SNI\/Host/);
});


test('randomized public DoH connection details and path rotation are visible', () => {
  for (const id of ['ptDnsEndpoint','ptDnsIPv4','ptDnsTLS','ptDnsRotatePath']) {
    assert.ok(js.includes('id="' + id + '"'), 'missing randomized DoH control: ' + id);
  }
  assert.match(js, /publicDohPath/);
  assert.match(js, /rotatePublicPath:true/);
  assert.match(js, /SNI\/Host/);
  assert.match(js, /cloudflare-dns\.com\/dns-query\?name=/);
});
