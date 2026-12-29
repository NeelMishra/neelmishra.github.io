/* DEF CON Notes: filter a topic page, or search the whole channel catalog from the hub. */
(function () {
  function words(q) {
    return q.toLowerCase().split(/\s+/).filter(Boolean);
  }
  function matches(text, ws) {
    for (var i = 0; i < ws.length; i++) if (text.indexOf(ws[i]) === -1) return false;
    return true;
  }

  /* ----- topic page filter ----- */
  var filter = document.getElementById('dc-filter-input');
  if (filter) {
    var items = Array.prototype.slice.call(document.querySelectorAll('.dc-list li'));
    var texts = items.map(function (li) { return li.textContent.toLowerCase(); });
    var groups = Array.prototype.slice.call(document.querySelectorAll('.dc-group'));
    var count = filter.parentNode.querySelector('.dc-filter-count');
    var run = function () {
      var ws = words(filter.value), shown = 0;
      items.forEach(function (li, i) {
        var ok = !ws.length || matches(texts[i], ws);
        li.classList.toggle('dc-hide', !ok);
        if (ok) shown++;
      });
      groups.forEach(function (g) {
        g.classList.toggle('dc-hide', !g.querySelector('li:not(.dc-hide)'));
      });
      count.textContent = ws.length ? shown + ' of ' + items.length + ' talks match.' : '';
    };
    filter.addEventListener('input', run);
  }

  /* ----- hub: search the full catalog ----- */
  var search = document.getElementById('dc-search-input');
  if (search) {
    var box = search.parentNode;
    var out = box.querySelector('.dc-results');
    var status = box.querySelector('.dc-filter-count');
    var data = null, loading = false, rows = null, LIMIT = 100;
    var load = function (then) {
      if (data) return then();
      if (loading) return;
      loading = true;
      status.textContent = 'Loading the catalog…';
      var s = document.createElement('script');
      s.src = 'assets/catalog-data.js';
      s.onload = function () {
        data = window.DEFCON_CATALOG;
        var labels = {};
        (data.topics || []).forEach(function (t) { labels[t[0]] = t; });
        rows = data.videos.map(function (v) {
          var t = labels[v[6]] || [v[6], v[6], v[6]];
          return { v: v, topic: t, text: (v[1] + ' ' + v[2] + ' ' + t[2]).toLowerCase() };
        });
        then();
      };
      s.onerror = function () { status.textContent = 'The catalog could not be loaded.'; loading = false; };
      document.head.appendChild(s);
    };
    var render = function () {
      var ws = words(search.value);
      while (out.firstChild) out.removeChild(out.firstChild);
      if (!ws.length) { status.textContent = ''; return; }
      var hits = rows.filter(function (r) { return matches(r.text, ws); });
      status.textContent = hits.length + ' match' + (hits.length === 1 ? '' : 'es') +
        (hits.length > LIMIT ? ', showing the newest ' + LIMIT + '. Add a word to narrow it.' : '.');
      hits.slice(0, LIMIT).forEach(function (r) {
        var li = document.createElement('li');
        var a = document.createElement('a');
        a.href = 'https://www.youtube.com/watch?v=' + encodeURIComponent(r.v[0]);
        a.rel = 'noopener';
        a.textContent = r.v[1];
        li.appendChild(a);
        li.appendChild(document.createTextNode(' '));
        var meta = document.createElement('span');
        meta.className = 'dc-meta';
        meta.appendChild(document.createTextNode(r.v[2] + ' · '));
        var t = document.createElement('a');
        t.href = 'topics/' + r.topic[1] + '.html';
        t.textContent = r.topic[2];
        meta.appendChild(t);
        li.appendChild(meta);
        out.appendChild(li);
      });
    };
    var timer = null;
    search.addEventListener('input', function () {
      clearTimeout(timer);
      timer = setTimeout(function () { load(render); }, 120);
    });
  }
})();
