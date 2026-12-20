/* EDT admin English UI layer. Backend data and configuration keys are untouched. */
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
})();