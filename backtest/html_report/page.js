// Everything below only adds extras. The tabs and menu work with plain HTML/CSS,
// so if scripts are blocked (for example an iPad quick preview) nothing breaks.
(function () {
  document.body.classList.add('js');

  // ---- Tabs extras: jump back to the top when a tab changes, and remember the tab in the address (#id).
  var radios = Array.prototype.slice.call(document.querySelectorAll('.tabr'));
  var start = location.hash.slice(1);
  radios.forEach(function (r) {
    if (start && r.id === 't-' + start) r.checked = true;
    r.addEventListener('change', function () {
      window.scrollTo(0, 0);
      if (history.replaceState) history.replaceState(null, '', '#' + r.id.slice(2));
    });
  });

  // ---- Tables: tap a heading to sort; filter box and Download CSV.
  var numRe = /^[+\-\u2212]?\s*\$?\s*[+\-\u2212]?[\d,]*\.?\d+\s*(%|R|x|pts)?$/i;
  function value(td) {
    var t = (td ? td.textContent : '').trim();
    if (numRe.test(t)) return {n: parseFloat(t.replace(/\u2212/g, '-').replace(/[^0-9.\-]/g, ''))};
    return {s: t.toLowerCase()};
  }
  function compare(a, b) {
    if ('n' in a && 'n' in b) return a.n - b.n;
    if ('n' in a) return -1;
    if ('n' in b) return 1;
    return a.s < b.s ? -1 : a.s > b.s ? 1 : 0;
  }
  Array.prototype.forEach.call(document.querySelectorAll('.tbl'), function (box) {
    var table = box.querySelector('table');
    var tbody = table.tBodies[0];
    var heads = Array.prototype.slice.call(table.tHead.rows[0].cells);
    // The pop-up copies (class pin) stay out of sorting, filtering and the CSV.
    var rows = Array.prototype.slice.call(tbody.rows).filter(function (r) { return !r.classList.contains('pin'); });

    heads.forEach(function (th, col) {
      th.addEventListener('click', function () {
        var dir = th.classList.contains('asc') ? -1 : 1;
        heads.forEach(function (h) { h.classList.remove('asc', 'desc'); });
        th.classList.add(dir === 1 ? 'asc' : 'desc');
        rows.sort(function (r1, r2) { return dir * compare(value(r1.cells[col]), value(r2.cells[col])); });
        rows.forEach(function (r) { tbody.appendChild(r); });
      });
    });

    var tools = document.createElement('div');
    tools.className = 'tools';
    var count = document.createElement('span');
    count.className = 'count';
    if (box.classList.contains('big')) {
      var input = document.createElement('input');
      input.type = 'search';
      input.placeholder = 'Filter rows...';
      input.setAttribute('aria-label', 'Filter rows');
      input.addEventListener('input', function () {
        var q = input.value.trim().toLowerCase();
        var shown = 0;
        rows.forEach(function (r) {
          var hit = !q || r.textContent.toLowerCase().indexOf(q) !== -1;
          r.style.display = hit ? '' : 'none';
          if (hit) shown++;
        });
        count.textContent = shown + ' of ' + rows.length + ' rows';
      });
      tools.appendChild(input);
      count.textContent = rows.length + ' rows';
    }
    var dl = document.createElement('button');
    dl.type = 'button';
    dl.textContent = 'Download CSV';
    dl.addEventListener('click', function () {
      var all = [table.tHead.rows[0]].concat(rows);
      var csv = all.map(function (r) {
        return Array.prototype.map.call(r.cells, function (c) {
          return '"' + c.textContent.replace(/"/g, '""') + '"';
        }).join(',');
      }).join('\n');
      var a = document.createElement('a');
      a.href = URL.createObjectURL(new Blob([csv], {type: 'text/csv'}));
      a.download = (box.getAttribute('data-name') || 'table').replace(/[^\w\- ]+/g, '').trim() + '.csv';
      document.body.appendChild(a); a.click(); a.remove();
    });
    tools.appendChild(dl);
    tools.appendChild(count);
    box.insertBefore(tools, box.firstChild);
  });

  // ---- Drawn charts: tap or drag for exact numbers. Bar charts and tables that
  // share a link name are tied together both ways.
  function all(sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); }
  function esc(t) { return String(t).replace(/[&<>"]/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]; }); }
  function fmtNum(v, d) {
    var s = Math.abs(v).toFixed(d.dec).replace(/\B(?=(\d{3})+(?!\d))/g, ',');
    return (v < 0 ? '-' : '') + d.pre + s + d.suf;
  }
  function showTip(chart, html, clientX, clientY) {
    var plot = chart.querySelector('.plot'), tip = chart.querySelector('.tip');
    var box = plot.getBoundingClientRect();
    tip.innerHTML = html;
    tip.style.display = 'block';
    var w = tip.offsetWidth, h = tip.offsetHeight;
    var x = clientX - box.left - w / 2, y = clientY - box.top - h - 12;
    tip.style.left = Math.max(4, Math.min(x, box.width - w - 4)) + 'px';
    tip.style.top = (y < 4 ? clientY - box.top + 16 : y) + 'px';
  }
  function hideTips() { all('.tip').forEach(function (t) { t.style.display = 'none'; }); }

  // Line charts: a crosshair with every line's value at that date.
  all('.chart.line').forEach(function (chart) {
    var d = JSON.parse(chart.querySelector('.cdata').textContent);
    var svg = chart.querySelector('.plot svg'), xh = svg.querySelector('.xh'), dots = all('.dot', svg);
    function nearest(xs, x) {
      var lo = 0, hi = xs.length - 1;
      while (hi - lo > 1) { var mid = (lo + hi) >> 1; if (xs[mid] < x) lo = mid; else hi = mid; }
      return Math.abs(xs[lo] - x) <= Math.abs(xs[hi] - x) ? lo : hi;
    }
    function off() {
      xh.style.visibility = 'hidden';
      dots.forEach(function (c) { c.style.visibility = 'hidden'; });
      chart.querySelector('.tip').style.display = 'none';
    }
    function at(e) {
      var r = svg.getBoundingClientRect();
      var px = (e.clientX - r.left) / r.width * d.W;
      if (px < d.L || px > d.W - d.R) { off(); return; }
      var x = d.x0 + (px - d.L) / (d.W - d.L - d.R) * (d.x1 - d.x0);
      var rows = [];
      d.s.forEach(function (s, i) {
        var k = nearest(s.x, x), yv = s.y[k];
        dots[i].setAttribute('cx', d.L + (s.x[k] - d.x0) / (d.x1 - d.x0) * (d.W - d.L - d.R));
        dots[i].setAttribute('cy', d.T + (d.y1 - yv) / (d.y1 - d.y0) * (d.H - d.T - d.B));
        dots[i].style.visibility = 'visible';
        rows.push('<div><i style="background:' + s.c + '"></i>' + esc(s.n) + ': <b>' + fmtNum(yv, d) + '</b></div>');
      });
      xh.setAttribute('x1', px); xh.setAttribute('x2', px); xh.style.visibility = 'visible';
      var head = d.dates ? new Date(x * 86400000).toISOString().slice(0, 10) : x.toFixed(1);
      showTip(chart, '<div class="th">' + head + '</div>' + rows.join(''), e.clientX, r.top + r.height * 0.25);
    }
    svg.addEventListener('click', function (e) { e.preventDefault(); });
    svg.addEventListener('pointermove', at);
    svg.addEventListener('pointerdown', at);
    svg.addEventListener('pointerleave', function (e) { if (e.pointerType === 'mouse') off(); });
  });

  // Bar charts + linked tables.
  function clearSel() {
    all('.chart.focus').forEach(function (c) { c.classList.remove('focus'); });
    all('.bar.hl').forEach(function (b) { b.classList.remove('hl'); });
    all('tr.sel').forEach(function (r) { r.classList.remove('sel'); });
    all('tr.pin.on').forEach(function (r) { r.classList.remove('on'); });
    hideTips();
  }
  function rowsFor(link, key) {
    return all('.tbl').filter(function (t) { return t.getAttribute('data-link') === link; })
      .reduce(function (acc, t) { return acc.concat(all('tr[data-key]', t)); }, [])
      .filter(function (tr) { return tr.getAttribute('data-key') === key; });
  }
  function barsFor(link, key) {
    return all('.chart.bars').filter(function (c) { return c.getAttribute('data-link') === link; })
      .reduce(function (acc, c) { return acc.concat(all('.bar', c)); }, [])
      .filter(function (b) { return b.getAttribute('data-key') === key; });
  }
  function light(bar) {
    var chart = bar.closest('.chart');
    chart.classList.add('focus');
    bar.classList.add('hl');
    var r = bar.getBoundingClientRect();
    showTip(chart, '<b>' + esc(bar.getAttribute('data-label')) + '</b>', r.left + r.width / 2, r.top);
  }
  all('.chart.bars .bar').forEach(function (bar) {
    bar.addEventListener('click', function (e) {
      e.preventDefault();
      e.stopPropagation();
      var was = bar.classList.contains('hl');
      clearSel();
      if (was) return;
      light(bar);
      var link = bar.closest('.chart').getAttribute('data-link');
      if (link) {
        var key = bar.getAttribute('data-key');
        var rows = rowsFor(link, key);
        rows.forEach(function (tr) { tr.classList.add('sel'); });
        // Row off screen (or hidden by the filter)? Pop a copy up at the top of the table instead of jumping away.
        var r0 = rows[0], box = r0 && r0.getBoundingClientRect();
        if (!r0 || r0.style.display === 'none' || box.top < 0 || box.bottom > window.innerHeight) {
          all('.tbl').filter(function (t) { return t.getAttribute('data-link') === link; }).forEach(function (t) {
            all('tr.pin', t).forEach(function (pr) { if (pr.getAttribute('data-pin') === key) pr.classList.add('on'); });
          });
        }
      }
    });
  });
  all('.tbl[data-link] tr[data-key]').forEach(function (tr) {
    tr.addEventListener('click', function (e) {
      e.preventDefault();
      e.stopPropagation();
      var was = tr.classList.contains('sel');
      clearSel();
      if (was) return;
      tr.classList.add('sel');
      var link = tr.closest('.tbl').getAttribute('data-link');
      var bars = barsFor(link, tr.getAttribute('data-key'));
      if (!bars.length) return;
      var chart = bars[0].closest('.chart');
      var r = chart.getBoundingClientRect();
      // Bring the chart into view first if it is off screen, then light the bar.
      if (r.top < 0 || r.bottom > window.innerHeight) {
        chart.scrollIntoView({block: 'nearest', behavior: 'smooth'});
        setTimeout(function () { bars.forEach(light); }, 450);
      } else {
        bars.forEach(light);
      }
    });
  });
  document.addEventListener('click', function (e) {
    if (!e.target.closest('.chart') && !e.target.closest('tr[data-key]')) clearSel();
  });

  // ---- Pictures: tap to see full screen (pinch to zoom on iPad).
  var zoom = document.getElementById('zoom');
  var zimg = zoom.querySelector('img');
  Array.prototype.forEach.call(document.querySelectorAll('figure img'), function (img) {
    img.addEventListener('click', function () { zimg.src = img.src; zoom.classList.add('on'); });
  });
  zoom.querySelector('button').onclick = function () { zoom.classList.remove('on'); zimg.src = ''; };
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape') zoom.querySelector('button').onclick(); });
})();
