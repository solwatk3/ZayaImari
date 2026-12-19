  // Dashboard script, part 2 of 12 (results).
  // The server joins all parts in number order into ONE script (/app.js), so they share every name.
  // ---------- Results tab ----------

  // Plain-English overfitting warning, shown when you tweak a lot.
  function tweakWarningHtml() {
    var h = D.history;
    if (h.tweaksThisWeek < h.warnAt) return '';
    return '<div class="warnbox"><b>Heads up: ' + h.tweaksThisWeek + ' setting changes in the last 7 days.</b> ' +
      'The more you tune settings to make past results look good, the less those results tell you about the future ' +
      '(this is called overfitting). Check setups with your mentor before changing more.</div>';
  }

  function drawResults() {
    charts.forEach(function (c) { c.destroy(); });
    charts = [];
    document.getElementById('tweakWarn').innerHTML = tweakWarningHtml();
    var syms = Object.keys(D.results.symbols);
    var box = document.getElementById('resultsBody');
    if (!syms.length) {
      box.innerHTML = '<div class="card"><div class="empty">No results yet. Press Run backtest to make some.</div></div>';
      return;
    }

    // Stat tiles, one row per symbol.
    // The written analysis comes first: the story, then the numbers.
    var html = analysisHtml(D.analysis, true);
    html += boxOpen('headline', 'Headline numbers <span class="count">past results do not guarantee future results</span>');
    syms.forEach(function (sym) {
      var s = D.results.symbols[sym];
      html += '<div class="sym-head"><span class="swatch" style="background:' + symColor(sym) + '"></span>' + esc(sym) +
        ' <span class="sub">' + esc(s.first) + ' to ' + esc(s.last) + '</span></div><div class="tiles">' +
        tile('Trades', s.trades, s.wins + ' won / ' + s.losses + ' lost') +
        tile('Win rate', s.winRate + '%', 'how often a trade made money') +
        tile('Avg per trade', signed(s.avgR) + ' R', 'R = what you risked') +
        tile('Profit factor', s.profitFactor == null ? 'n/a' : s.profitFactor.toFixed(2), 'above 1.00 = made money', s.profitFactor != null && s.profitFactor >= 1) +
        tile('Return', signed(s.returnPct, 1) + '%', money(s.profit), s.returnPct >= 0) +
        tile('Worst drop', s.drawdown + '%', 'longest losing run: ' + s.longestLosing) +
        (s.costs != null ?
          tile('Average win', money(s.avgWin), 'after costs', true) +
          tile('Average loss', money(-s.avgLoss), 'after costs', false) +
          tile('Costs paid', money(s.costs), 'commission + slippage') : '') +
        '</div>';
    });
    html += '</div></details>';

    // Chart cards. Each one starts with a one-line "how to read it".
    html += boxOpen('money', 'Did the money grow?') +
      '<p class="how">The line shows money made or lost since the start. Green area above the dashed line = making money. Red area below = losing money.</p>' +
      '<div class="grid2">' + syms.map(function (sym, i) {
        var s = D.results.symbols[sym];
        var end = s.curve[s.curve.length - 1][1];
        var start = end - s.profit;
        return '<div><div class="big-line"><span class="swatch" style="background:' + symColor(sym) + '"></span>' + esc(sym) +
          ': started with ' + money0(start) + ', now ' + money0(end) + '. <span class="' + (s.profit >= 0 ? 'win' : 'loss') + '">' +
          (s.profit >= 0 ? 'Made ' : 'Lost ') + money0(Math.abs(s.profit)) + '</span></div>' +
          '<div class="chart-box short"><canvas id="cEq' + i + '"></canvas></div></div>';
      }).join('') + '</div></div></details>' +
      '<div class="grid2">' +
      boxOpen('hours', 'Wins and losses by time of day') +
      '<p class="how">Each hour has two bars: how many trades that started in that hour won, and how many lost. Times are Central.</p>' +
      '<div class="legend"><span><span class="swatch" style="background:' + WON + '"></span>Won</span><span><span class="swatch" style="background:' + LOST + '"></span>Lost</span></div>' +
      '<div class="chart-box short"><canvas id="cHour"></canvas></div></div></details>' +
      boxOpen('endings', 'How trades ended') +
      '<p class="how">Every trade, grouped by how it finished. Longer bar = it happened more often.</p>' +
      '<div class="chart-box short"><canvas id="cDist"></canvas></div></div></details>' +
      '</div>';
    box.innerHTML = html;
    // Remember each box's open/closed state when you click its title.
    box.querySelectorAll('details[data-box]').forEach(function (d) {
      d.addEventListener('toggle', function () {
        var st = resultBoxes(); st[d.dataset.box] = d.open; saveResultBoxes(st);
      });
    });

    drawEquityCharts(syms);
    drawHourChart();
    drawDistChart();
  }

  // ---------- Collapsible Results boxes ----------
  // Which boxes are open, remembered in this browser. Every box starts open.
  // While a mentor package is being made, every box is open (exportMode),
  // because a chart inside a closed box has no size and would save blank.
  var exportMode = false;
  function resultBoxes() {
    try { return JSON.parse(localStorage.getItem('zayaResultBoxes') || '{}'); } catch (e) { return {}; }
  }
  function saveResultBoxes(st) {
    try { localStorage.setItem('zayaResultBoxes', JSON.stringify(st)); } catch (e) { /* not remembered, that is fine */ }
  }
  function boxIsOpen(id) { return exportMode || resultBoxes()[id] !== false; }
  // The start of one collapsible box: its title row, then its body.
  function boxOpen(id, titleHtml) {
    return '<details class="card rcard" data-box="' + id + '"' + (boxIsOpen(id) ? ' open' : '') + '><summary>' + titleHtml + '</summary><div class="body">';
  }
  // Open all / Close all buttons.
  function setAllResultBoxes(open) {
    var st = {};
    document.querySelectorAll('#resultsBody details[data-box]').forEach(function (d) { d.open = open; st[d.dataset.box] = open; });
    saveResultBoxes(st);
  }

  // Which findings matter most, after problems-first ordering.
  var TONE_ORDER = { bad: 0, watch: 1, good: 2, info: 3 };
  var KIND_ORDER = ['costs', 'winrate', 'stops', 'exits', 'drawdown', 'sides', 'years', 'hours'];
  var TONE_LABEL = { bad: 'Problem', watch: 'Worth a look', good: 'Going well', info: 'Good to know' };

  // Older runs saved a plain list (no verdict); newer ones save {verdict, findings}.
  function asAnalysis(a) {
    if (!a) return null;
    if (Array.isArray(a)) return { verdict: null, findings: a };
    return a;
  }

  // The written analysis: a verdict banner, the 3 most important findings as
  // cards, then "Show all findings" for the rest.
  // collapsible = false for the History pop-up (always fully shown there).
  function analysisHtml(raw, collapsible) {
    var a = asAnalysis(raw);
    if (!a || !a.findings || !a.findings.length) return '';
    var list = a.findings;
    var note = list.filter(function (f) { return f.kind === 'note'; })[0];
    var main = list.filter(function (f) { return ['note', 'compare', 'money', 'loss'].indexOf(f.kind) < 0; });
    var top = main.slice().sort(function (x, y) {
      var rank = function (f) { return f.tone in TONE_ORDER ? TONE_ORDER[f.tone] : 3; };
      var t = rank(x) - rank(y);
      return t || (KIND_ORDER.indexOf(x.kind) - KIND_ORDER.indexOf(y.kind));
    }).slice(0, 3);
    var v = a.verdict;
    var head = '<h2>What the results say</h2><span class="sub">written from the numbers after each run</span>';
    var html = collapsible
      ? '<details class="an" data-box="analysis"' + (boxIsOpen('analysis') ? ' open' : '') + '><summary class="an-head">' + head + '</summary>'
      : '<section class="an" aria-label="What the results say"><div class="an-head">' + head + '</div>';
    if (v) {
      html += '<div class="verdict tone-' + esc(v.tone) + '"><span class="dot" aria-hidden="true"></span><div>' +
        '<h3>' + esc(v.headline) + '</h3><p>' + esc(v.sub) + '</p>' +
        (v.change ? '<span class="v-chg">' + arrows(esc(v.change)) + '</span>' : '') + '</div></div>';
    }
    var firstBad = true;
    html += '<div class="takeaways">' + top.map(function (f) {
      var label = f.tone === 'bad' && firstBad ? 'Biggest issue' : (TONE_LABEL[f.tone] || 'Good to know');
      if (f.tone === 'bad') firstBad = false;
      return '<div class="take tone-' + esc(f.tone || 'info') + '"><small>' + label + '</small><b>' + esc(f.headline || f.title) + '</b><span>' + arrows(esc(f.text)) + '</span></div>';
    }).join('') + '</div>';
    var rest = list.filter(function (f) { return f.kind !== 'note'; });
    html += '<details class="an-more"><summary>Show all ' + rest.length + ' findings &#9662;</summary><ul class="an-list">' +
      rest.map(function (f) {
        return '<li class="tone-' + esc(f.tone || 'info') + '"><span class="dot" aria-hidden="true"></span><span><b>' + esc(f.headline || f.title) + '</b>' + arrows(esc(f.text)) + '</span></li>';
      }).join('') + '</ul></details>';
    if (note) html += '<p class="an-note">&#9888;&#65039; ' + esc(note.text) + '</p>';
    return html + (collapsible ? '</details>' : '</section>');
  }

  // The server writes "a -> b" (plain text); show it as a real arrow.
  function arrows(html) { return html.replace(/ -&gt; /g, ' &rarr; '); }

  // History tab: opens one run's full write-up in a pop-up.
  function openRunAnalysis(i) {
    var r = D.history.runs[i];
    openDialog('<h3>Run on ' + esc(r.when) + (r.note ? ': ' + esc(r.note) : '') + '</h3>' + analysisHtml(r.analysis, false) +
      '<div class="buttons"><button class="primary" onclick="closeDialog()">Close</button></div>', true);
    var more = document.querySelector('#dlgBody .an-more');
    if (more) more.open = true;   // in the pop-up, show everything
  }

  function tile(k, v, h, good) {
    var cls = good === true ? ' win' : good === false ? ' loss' : '';
    return '<div class="tile"><div class="k">' + esc(k) + '</div><div class="v' + cls + '">' + esc(v) + '</div><div class="h">' + esc(h) + '</div></div>';
  }

  // Every chart gets a white background, so saved chart pictures look right anywhere.
  Chart.register({
    id: 'whiteBg',
    beforeDraw: function (c) {
      c.ctx.save(); c.ctx.fillStyle = '#FFFFFF'; c.ctx.fillRect(0, 0, c.width, c.height); c.ctx.restore();
    }
  });

  // Shared chart look: quiet grid, readable labels, hover tooltips.
  function baseOptions() {
    return {
      responsive: true, maintainAspectRatio: false, animation: false,
      plugins: { legend: { display: false },
        tooltip: { backgroundColor: '#111111', titleColor: '#C9A227', bodyColor: '#FFFFFF', padding: 10, cornerRadius: 8 } },
      scales: {
        x: { grid: { display: false }, ticks: { color: '#6B6B6B' }, border: { color: '#E6E1DA' } },
        y: { grid: { color: '#F0ECE6' }, ticks: { color: '#6B6B6B' }, border: { display: false } }
      }
    };
  }

  // Colors for won / lost (checked to be color-blind safe as a pair).
  // Same green and red as the rest of the page: green = profit, red = loss.
  var WON = '#1E7B45', LOST = '#B3261E', EVEN = '#9A958C';

  // Draws a dashed "Break even" line at $0 on the money charts.
  var zeroLine = {
    id: 'zeroLine',
    afterDatasetsDraw: function (chart) {
      var y = chart.scales.y.getPixelForValue(0), a = chart.chartArea, ctx = chart.ctx;
      ctx.save();
      ctx.strokeStyle = '#6B6B6B'; ctx.lineWidth = 1.5; ctx.setLineDash([6, 4]);
      ctx.beginPath(); ctx.moveTo(a.left, y); ctx.lineTo(a.right, y); ctx.stroke();
      ctx.setLineDash([]); ctx.fillStyle = '#6B6B6B'; ctx.font = '600 12px -apple-system, sans-serif';
      ctx.textAlign = 'right'; ctx.textBaseline = 'bottom';
      ctx.fillText('Break even', a.right, y - 4);
      ctx.restore();
    }
  };

  // Writes each bar's number next to it, so nobody has to read the axis.
  // A dataset can give its own words in ds.valueText (one per bar).
  var valueLabels = {
    id: 'valueLabels',
    afterDatasetsDraw: function (chart) {
      var ctx = chart.ctx, flat = chart.options.indexAxis === 'y';
      ctx.save();
      ctx.font = '600 12px -apple-system, sans-serif'; ctx.fillStyle = '#111111';
      chart.data.datasets.forEach(function (ds, i) {
        chart.getDatasetMeta(i).data.forEach(function (bar, j) {
          var text = ds.valueText ? ds.valueText[j] : String(ds.data[j]);
          if (!text || ds.data[j] === 0) return;
          if (flat) { ctx.textAlign = 'left'; ctx.textBaseline = 'middle'; ctx.fillText(text, bar.x + 6, bar.y); }
          else { ctx.textAlign = 'center'; ctx.textBaseline = 'bottom'; ctx.fillText(text, bar.x, bar.y - 4); }
        });
      });
      ctx.restore();
    }
  };

  // One "money made or lost so far" chart per symbol, all on the same scale.
  function drawEquityCharts(syms) {
    var series = syms.map(function (sym) {
      var s = D.results.symbols[sym];
      var start = s.curve[s.curve.length - 1][1] - s.profit;
      return s.curve.map(function (p) { return { x: Date.parse(p[0]), y: p[1] - start }; });
    });
    // Same top and bottom on every chart, so they can be compared fairly.
    var all = [0].concat.apply([0], series.map(function (pts) { return pts.map(function (p) { return p.y; }); }));
    var top = Math.max.apply(null, all), bottom = Math.min.apply(null, all);
    var pad = Math.max(500, (top - bottom) * 0.1);

    syms.forEach(function (sym, i) {
      // This symbol's trades, in the same order as the points on its line.
      var symTrades = D.results.trades.filter(function (t) { return t.symbol === sym; });
      var o = baseOptions();
      o.interaction = { mode: 'nearest', axis: 'x', intersect: false };
      o.scales.x.type = 'linear';
      o.scales.x.ticks.callback = function (v) { return new Date(v).getUTCFullYear(); };
      // One tick on January 1 of each year in range.
      o.scales.x.afterBuildTicks = function (axis) {
        var ticks = [];
        for (var y = new Date(axis.min).getUTCFullYear() + 1; Date.UTC(y, 0, 1) <= axis.max; y++) ticks.push({ value: Date.UTC(y, 0, 1) });
        axis.ticks = ticks;
      };
      o.scales.y.min = Math.floor((bottom - pad) / 1000) * 1000;
      o.scales.y.max = Math.ceil((top + pad) / 1000) * 1000;
      o.scales.y.ticks.callback = function (v) { return (v > 0 ? '+' : v < 0 ? '-' : '') + '$' + Math.abs(v / 1000) + 'k'; };
      o.plugins.tooltip.callbacks = {
        title: function (items) { return new Date(items[0].parsed.x).toISOString().slice(0, 10); },
        label: function (it) { var v = it.parsed.y; return ' ' + (v >= 0 ? 'Up ' : 'Down ') + money0(Math.abs(v)) + ' so far'; },
        // Which trade this point is, and a reminder that it can be clicked.
        footer: function (items) {
          var t = symTrades[items[0].dataIndex];
          return ['Trade ' + (items[0].dataIndex + 1) + ': ' + t.side + ', ' + signed(t.r) + ' R (' + money(t.profit) + ')', 'Click to see this trade'];
        }
      };
      o.plugins.tooltip.footerColor = '#C9A227';
      o.plugins.tooltip.displayColors = false;   // no color square (only one line per chart)
      // Clicking anywhere on the chart opens the trade nearest to that spot.
      o.onClick = function (evt, els, chart) {
        var pts = chart.getElementsAtEventForMode(evt, 'nearest', { axis: 'x', intersect: false }, false);
        if (pts.length) goToTrade(symTrades[pts[0].index].key);
      };
      // Pointing-hand cursor so it is clear the chart can be clicked.
      o.onHover = function (evt, els, chart) { chart.canvas.style.cursor = els.length ? 'pointer' : 'default'; };
      charts.push(new Chart(document.getElementById('cEq' + i), {
        type: 'line',
        data: { datasets: [{ label: sym, data: series[i], borderColor: '#111111', borderWidth: 2,
          pointRadius: 0, pointHoverRadius: 5, pointHoverBackgroundColor: symColor(sym), pointHoverBorderColor: '#FFFFFF', pointHoverBorderWidth: 2,
          fill: { target: { value: 0 }, above: 'rgba(31,138,112,0.18)', below: 'rgba(192,80,58,0.18)' } }] },
        options: o, plugins: [zeroLine]
      }));
    });
  }

  // Two bars per hour: trades won and trades lost.
  function drawHourChart() {
    var hours = Object.keys(D.results.byHour);
    var won = hours.map(function (h) { return D.results.byHour[h].won; });
    var lost = hours.map(function (h) { return D.results.byHour[h].lost; });
    var o = baseOptions();
    o.layout = { padding: { top: 18 } };
    o.scales.y.ticks.precision = 0;
    o.scales.y.title = { display: true, text: 'number of trades', color: '#6B6B6B' };
    o.scales.x.ticks.font = { size: 13, weight: '600' };
    // Hours with no trades say so under the hour.
    o.scales.x.ticks.callback = function (v, i) {
      return D.results.byHour[hours[i]].trades ? hours[i] : [hours[i], '(no trades)'];
    };
    o.plugins.tooltip.callbacks = {
      title: function (items) { return 'Trades that started at ' + items[0].label.split(',')[0]; },
      label: function (it) { return ' ' + it.parsed.y + ' ' + it.dataset.label.toLowerCase(); }
    };
    charts.push(new Chart(document.getElementById('cHour'), {
      type: 'bar',
      data: { labels: hours, datasets: [
        { label: 'Won', data: won, backgroundColor: WON, borderRadius: 4, borderSkipped: 'start', maxBarThickness: 40 },
        { label: 'Lost', data: lost, backgroundColor: LOST, borderRadius: 4, borderSkipped: 'start', maxBarThickness: 40 }
      ] },
      options: o, plugins: [valueLabels]
    }));
  }

  // Every trade sorted into a plain-English group by how it ended.
  // Plain words for the EMA test's exit reasons.
  var EMA_ENDINGS = [
    { key: 'trailing hit', name: 'Trailing stop', color: WON },
    { key: 'profit target', name: 'Win: profit target', color: WON, startsWith: true },
    { key: 'locked +1R hit', name: 'Win: locked +1R', color: WON },
    { key: 'breakeven hit', name: 'Even: stop at entry', color: EVEN },
    { key: 'end of day (2:55 PM close)', name: 'Closed at 2:55 PM', color: '#6B6B6B' },
    { key: 'end of day (market closed early)', name: 'Closed early (short day)', color: '#6B6B6B' },
    { key: 'initial stop hit', name: 'Lost: starting stop hit', color: LOST }
  ];

  function drawDistChart() {
    var groups = D.strategy === 'ema' ? EMA_ENDINGS.map(function (e) {
      return { name: e.name, color: e.color, test: function (t) { return e.startsWith ? t.reason.indexOf(e.key) === 0 : t.reason === e.key; } };
    }) : [
      { name: 'Big win: hit both targets', color: WON, test: function (t) { return t.r >= 1.2; } },
      { name: 'Small win: hit first target', color: WON, test: function (t) { return t.r > 0.05 && t.hitT1; } },
      { name: 'Small win: closed early', color: WON, test: function (t) { return t.r > 0.05; } },
      { name: 'Broke even', color: EVEN, test: function (t) { return t.r >= -0.05; } },
      { name: 'Small loss: closed early', color: LOST, test: function (t) { return t.r > -0.9; } },
      { name: 'Lost: price hit the stop', color: LOST, test: function () { return true; } }
    ];
    // Anything not matched above (only possible in the EMA list).
    groups.push({ name: 'Other', color: EVEN, test: function () { return true; } });
    groups.forEach(function (g) { g.count = 0; });
    // Each trade goes in the first group it fits (the list runs best to worst).
    D.results.trades.forEach(function (t) {
      for (var i = 0; i < groups.length; i++) { if (groups[i].test(t)) { groups[i].count++; return; } }
    });
    var total = D.results.trades.length;
    groups = groups.filter(function (g) { return g.count > 0; });

    var o = baseOptions();
    o.indexAxis = 'y';
    o.layout = { padding: { right: 110 } };
    o.scales.x.grid = { color: '#F0ECE6' };
    o.scales.x.ticks.precision = 0;
    o.scales.y.grid = { display: false };
    o.scales.y.ticks.font = { size: 13 };
    o.scales.y.ticks.color = '#111111';
    o.plugins.tooltip.callbacks = { label: function (it) { return ' ' + it.parsed.x + ' trades'; } };
    charts.push(new Chart(document.getElementById('cDist'), {
      type: 'bar',
      data: { labels: groups.map(function (g) { return g.name; }), datasets: [{
        data: groups.map(function (g) { return g.count; }),
        valueText: groups.map(function (g) { return g.count + ' trades (' + Math.round(g.count / total * 100) + '%)'; }),
        backgroundColor: groups.map(function (g) { return g.color; }),
        borderRadius: 4, borderSkipped: 'start', maxBarThickness: 30 }] },
      options: o, plugins: [valueLabels]
    }));
  }

