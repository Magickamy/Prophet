#!/usr/bin/env python3
"""Build a compact English dictionary for visible EDT admin UI text."""
import html
import json
import re
import time
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
INDEX = ROOT / "admin" / "index.html"
DICT = ROOT / "admin" / "language-en.json"
RUNTIME = ROOT / "admin" / "language-en.js"

HAN = re.compile(r"[\u3400-\u9fff]")
SPACE = re.compile(r"\s+")
DELIM = "EDTZXQSEGMENT20261220ZXQ"
UI_CONTEXT = re.compile(
    r"(?:showToast|alert\s*\(|confirm\s*\(|prompt\s*\(|textContent|innerHTML|innerText|"
    r"setAttribute\s*\(|document\.title|\.value\s*=|\.placeholder\s*=|\.title\s*=|"
    r"aria-label|new Error|throw new Error|statusText|loadingText|emptyText)",
    re.I,
)
PROTECTED = re.compile(
    r"(?i)\b(PROXYIP|Cloudflare|Workers|Pages|ECH|SNI|ALPN|XHTTP|gRPC|UUID|TOKEN|"
    r"API|IPv4|IPv6|DNS|TLS|HTTP|HTTPS|SOCKS5|TCP|UDP|XUDP|WebSocket|Shadowsocks|"
    r"VLESS|Trojan|Happ|Telegram|Clash|Mihomo|Sing-?box|v2rayN|v2rayNG|Xray|"
    r"Snippet\.js|Worker\.js|Pages\.zip|GitHub|JSON|CDN|IP)\b"
)


def clean(value):
    value = html.unescape(value).replace(r"\n", " ").replace(r"\t", " ")
    return SPACE.sub(" ", value).strip()


class VisibleText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.skip = 0
        self.values = set()

    def handle_starttag(self, tag, attrs):
        if tag.lower() in ("script", "style"):
            self.skip += 1
        if not self.skip:
            for name, value in attrs:
                if value and name.lower() in ("title", "placeholder", "aria-label", "alt", "value"):
                    self.add(value)

    def handle_endtag(self, tag):
        if tag.lower() in ("script", "style") and self.skip:
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip:
            self.add(data)

    def add(self, value):
        value = clean(value)
        if HAN.search(value) and 1 < len(value) <= 260:
            self.values.add(value)


def extract(source):
    parser = VisibleText()
    parser.feed(source)
    values = set(parser.values)

    # Keep JavaScript phrases only when nearby code uses them as UI text.
    scripts = re.findall(r"<script\b[^>]*>([\s\S]*?)</script\s*>", source, re.I)
    patterns = [
        r'"((?:\\.|[^"\\]){2,260})"',
        r"'((?:\\.|[^'\\]){2,260})'",
        r"\`((?:\\.|[^\`\\]){2,320})\`",
    ]
    for code in scripts:
        for pattern in patterns:
            for match in re.finditer(pattern, code):
                start, end = match.span()
                context = code[max(0, start - 180):min(len(code), end + 180)]
                if not UI_CONTEXT.search(context):
                    continue

                raw = match.group(1).replace(r"\n", " ").replace(r"\t", " ")
                if "<" in raw and ">" in raw:
                    fragment_parser = VisibleText()
                    fragment_parser.feed(raw)
                    values.update(fragment_parser.values)

                raw = raw.replace(r"\u003c", "<").replace(r"\u003e", ">").replace(r"\u0026", "&").replace(r"\\"",""")
                if "<" in raw or ">" in raw:
                    # Extract visible fragments and user-facing attributes from generated HTML.
                    fragment_parser = VisibleText()
                    fragment_parser.feed(raw + (">" if raw.count("<") > raw.count(">") else ""))
                    values.update(fragment_parser.values)
                    for attr in re.finditer(r"""(?:title|placeholder|aria-label|alt|value)\s*=\s*(["'])([^"']{2,260})\1""", raw):
                        value = clean(attr.group(2))
                        if HAN.search(value):
                            values.add(value)
                    continue

                for part in re.split(r"\$\{[\s\S]*?\}", raw):
                    part = clean(part)
                    if not HAN.search(part) or not (1 < len(part) <= 220):
                        continue
                    if any(token in part for token in ("=>", "function ", "const ", "let ", "var ", ";", "{", "}", r"\u003c", r"\u003e", '\").', '.value =', ' = ')):
                        continue
                    if re.search(r"^\s*(?:if|else|return|throw|catch|finally)\b", part):
                        continue
                    if part in ("功能，这是",):
                        continue
                    values.add(part)

    return sorted(values)


def make_batches(items, limit=760):
    batch, size = [], 0
    for item in items:
        extra = len(item) + len(DELIM) + 4
        if batch and size + extra > limit:
            yield batch
            batch, size = [], 0
        batch.append(item)
        size += extra
    if batch:
        yield batch


def translate_batch(items):
    maps, protected = [], []
    for item in items:
        mapping = {}

        def replace(match):
            key = "EDTTERMZXQ" + str(len(mapping)).zfill(3) + "QXZ"
            mapping[key] = match.group(0)
            return key

        protected.append(PROTECTED.sub(replace, item))
        maps.append(mapping)

    query = ("\n" + DELIM + "\n").join(protected)
    url = (
        "https://translate.googleapis.com/translate_a/single"
        "?client=gtx&sl=zh-CN&tl=en&dt=t&q=" + quote(query, safe="")
    )
    last_error = None

    for attempt in range(3):
        try:
            request = Request(
                url,
                headers={"User-Agent": "Mozilla/5.0 EDT-English-Localization/1.2"},
            )
            with urlopen(request, timeout=12) as response:
                data = json.loads(response.read().decode("utf-8"))

            translated = "".join(part[0] for part in data[0] if part and part[0])
            pieces = translated.split(DELIM)
            if len(pieces) != len(items):
                raise ValueError("Translation service changed batch boundaries")

            output = []
            for piece, mapping in zip(pieces, maps):
                piece = clean(piece)
                for key, value in mapping.items():
                    piece = piece.replace(key, value)
                output.append(piece)
            return output

        except HTTPError as exc:
            last_error = exc
            if exc.code not in (429, 500, 502, 503, 504):
                break
            retry = exc.headers.get("Retry-After")
            delay = min(float(retry), 8) if retry else (2 * (attempt + 1))
            print(
                "HTTP " + str(exc.code) + " - retry " + str(attempt + 1) + "/2 in "
                + str(int(delay)) + "s",
                flush=True,
            )
            time.sleep(delay)
        except (URLError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
            last_error = exc
            if attempt < 2:
                time.sleep(2 * (attempt + 1))

    raise RuntimeError("Translation batch failed: " + str(last_error))


RUNTIME_JS = r"""/* EDT admin English UI layer. Backend data and configuration keys are untouched. */
(function () {
  'use strict';
  var URL = './language-en.json';
  var ATTRS = ['title', 'placeholder', 'aria-label', 'alt'];
  var dict = Object.create(null);
  var keys = [];
  var active = false;
  function norm(v) { return String(v == null ? '' : v).replace(/\s+/g, ' ').trim(); }
  function tr(v) {
    var original = norm(v);
    if (!original || !/[\u3400-\u9fff]/.test(original)) return null;
    if (Object.prototype.hasOwnProperty.call(dict, original)) return dict[original];
    var result = original;
    for (var i = 0; i < keys.length; i++) {
      var key = keys[i];
      if (key.length > 2 && result.indexOf(key) !== -1) result = result.split(key).join(dict[key]);
    }
    return result !== original ? result : null;
  }
  function textNode(node) {
    if (!node || !node.nodeValue || !/[\u3400-\u9fff]/.test(node.nodeValue)) return;
    var value = node.nodeValue;
    var lead = (value.match(/^\s*/) || [''])[0];
    var tail = (value.match(/\s*$/) || [''])[0];
    var end = tail.length ? value.length - tail.length : value.length;
    var original = value.slice(lead.length, end);
    var result = tr(original);
    if (result && result !== norm(original)) node.nodeValue = lead + result + tail;
  }
  function element(el) {
    if (!el || el.nodeType !== 1) return;
    ATTRS.forEach(function (name) {
      if (!el.hasAttribute(name)) return;
      var old = el.getAttribute(name), next = tr(old);
      if (next && next !== norm(old)) el.setAttribute(name, next);
    });
    if (el.tagName === 'INPUT' && /^(button|submit|reset)$/i.test(el.type || '')) {
      var oldValue = el.getAttribute('value'), nextValue = tr(oldValue);
      if (nextValue && nextValue !== norm(oldValue)) el.setAttribute('value', nextValue);
    }
  }
  function scan(root) {
    if (!root) return;
    if (root.nodeType === 3) {
      var parent = root.parentElement;
      if (parent && parent.closest('script,style,textarea,code,pre')) return;
      textNode(root);
      return;
    }
    if (root.nodeType === 1) {
      if (root.closest && root.closest('script,style,textarea,code,pre')) return;
      element(root);
    }
    var doc = root.ownerDocument || document;
    var walker = doc.createTreeWalker(root, NodeFilter.SHOW_TEXT), nodes = [];
    while (walker.nextNode()) nodes.push(walker.currentNode);
    nodes.forEach(textNode);
    if (root.querySelectorAll) root.querySelectorAll('*').forEach(element);
  }
  function start() {
    if (active || !document.documentElement) return;
    active = true;
    document.documentElement.lang = 'en';
    scan(document.documentElement);
    var observer = new MutationObserver(function (records) {
      records.forEach(function (r) {
        if (r.type === 'characterData') textNode(r.target);
        else if (r.type === 'attributes') element(r.target);
        else if (r.type === 'childList') r.addedNodes.forEach(scan);
      });
    });
    observer.observe(document.documentElement, {
      subtree: true, childList: true, characterData: true, attributes: true,
      attributeFilter: ATTRS.concat(['value'])
    });
  }
  fetch(URL, { cache: 'force-cache' })
    .then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
    .then(function (data) {
      dict = data || Object.create(null);
      keys = Object.keys(dict).sort(function (a, b) { return b.length - a.length; });
      start();
    })
    .catch(function (err) {
      if (window.console && console.warn) console.warn('[EDT English] Dictionary unavailable:', err);
    });
})();"""


def main():
    if not INDEX.exists():
        raise SystemExit("Missing admin/index.html")

    source = INDEX.read_text(encoding="utf-8-sig")
    phrases = extract(source)
    dictionary = {}
    if DICT.exists():
        try:
            dictionary = json.loads(DICT.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            pass

    pending = [phrase for phrase in phrases if phrase not in dictionary]
    queue = list(make_batches(pending))
    print(
        "Visible phrases: " + str(len(phrases))
        + "; cached: " + str(len(phrases) - len(pending))
        + "; pending: " + str(len(pending))
        + "; batches: " + str(len(queue)),
        flush=True,
    )

    for index, batch in enumerate(queue, 1):
        translations = translate_batch(batch)
        for original, translated in zip(batch, translations):
            if translated and translated != original:
                dictionary[original] = translated
        print(
            "Batch " + str(index) + "/" + str(len(queue))
            + "; dictionary entries: " + str(len(dictionary)),
            flush=True,
        )
        time.sleep(0.2)

    unresolved = [phrase for phrase in phrases if phrase not in dictionary]
    coverage = (len(phrases) - len(unresolved)) / max(1, len(phrases))
    print(
        "Coverage: " + str(len(phrases) - len(unresolved)) + "/" + str(len(phrases))
        + " (" + format(coverage, ".1%") + ")",
        flush=True,
    )
    if coverage < 0.95:
        raise SystemExit("Translation coverage below 95%; refusing to publish partial localization.")

    DICT.write_text(
        json.dumps(dictionary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    updated = re.sub(
        r'(<html\b[^>]*\blang=)["\'][^"\']*["\']',
        r'\1"en"',
        source,
        count=1,
        flags=re.I,
    )
    if not re.search(r'<script\b[^>]*src=["\']\.\/language-en\.js["\']', updated, re.I):
        tag = '\n<script src="./language-en.js"></script>\n'
        updated, count = re.subn(r"</body\s*>", tag + "</body>", updated, count=1, flags=re.I)
        if count != 1:
            raise SystemExit("Could not inject language-en.js before </body>")
    INDEX.write_text(updated, encoding="utf-8")
    RUNTIME.write_text(RUNTIME_JS, encoding="utf-8")
    print("English localization files generated.", flush=True)


if __name__ == "__main__":
    main()
