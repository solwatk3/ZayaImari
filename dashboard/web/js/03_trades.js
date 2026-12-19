  // Dashboard script, part 3 of 12 (trades).
  // The server joins all parts in number order into ONE script (/app.js), so they share every name.
  // ---------- Trades tab ----------

  function fillSymbolFilter() {
    var sel = document.getElementById('fSym');
    var keep = sel.value;
    sel.innerHTML = '<option value="all">All symbols</option>' +
      Object.keys(D.results.symbols).map(function (s) { return '<option>' + esc(s) + '</option>'; }).join('');
    if (keep) sel.value = keep;
    if (!sel.value) sel.value = 'all';
  }

  function drawTrades() {
    if (!D) return;
    var sym = document.getElementById('fSym').value;
    var res = document.getElementById('fRes').value;
    var starOnly = document.getElementById('fStar').checked;
    var rows = D.results.trades.filter(function (t) {
      return (sym === 'all' || t.symbol === sym) &&
        (res === 'all' || (res === 'win' ? t.profit > 0 : t.profit < 0)) &&
        (!starOnly || t.star);
    });
    document.getElementById('tradeCount').textContent = rows.length + ' shown';
    if (!rows.length) {
      document.getElementById('tradesBody').innerHTML = '<div class="empty">No trades match.</div>';
      return;
    }
    var html = '<table><thead><tr><th></th><th>Symbol</th><th>Side</th><th>Entry (CT)</th><th>Exit</th>' +
      '<th class="num">Entry</th><th class="num">Stop</th><th class="num">Exit price</th><th>Target 1</th>' +
      '<th class="num">Profit</th><th class="num">R</th>' + (D.strategy === 'ema' ? '<th>How it ended</th>' : '') + '<th>Note</th></tr></thead><tbody>';
    rows.forEach(function (t) {
      var cls = t.profit > 0 ? 'win' : t.profit < 0 ? 'loss' : '';
      html += '<tr id="' + rowId(t.key) + '" class="clickable" title="Click to see the chart" data-key="' + esc(t.key) + '" onclick="openTradeChart(this.dataset.key)">' +
        '<td><button class="star' + (t.star ? ' on' : '') + '" title="Star for mentor review" data-key="' + esc(t.key) + '" onclick="event.stopPropagation(); starClick(this.dataset.key)">' + (t.star ? '&#9733;' : '&#9734;') + '</button></td>' +
        '<td><span class="swatch" style="background:' + symColor(t.symbol) + '"></span>' + esc(t.symbol) + '</td>' +
        '<td>' + esc(t.side) + '</td><td class="mono">' + esc(t.entry) + '</td><td class="mono">' + esc(t.exit) + '</td>' +
        '<td class="num">' + t.entryPrice.toFixed(2) + '</td><td class="num">' + t.stopPrice.toFixed(2) + '</td><td class="num">' + t.exitPrice.toFixed(2) + '</td>' +
        '<td>' + (t.hitT1 ? 'hit' : '<span class="sub">no</span>') + '</td>' +
        '<td class="num ' + cls + '">' + money(t.profit) + '</td><td class="num ' + cls + '">' + signed(t.r) + '</td>' +
        (D.strategy === 'ema' ? '<td class="sub">' + esc(t.reason) + '</td>' : '') +
        '<td class="sub">' + esc(t.note) + '</td></tr>';
    });
    document.getElementById('tradesBody').innerHTML = html + '</tbody></table>';
  }

  function findTrade(key) { return D.results.trades.filter(function (t) { return t.key === key; })[0]; }

  // A trade's row id in the table, e.g. "QQQ 2021-02-12 10:40" -> "tr-QQQ-2021-02-12-10-40".
  function rowId(key) { return 'tr-' + key.replace(/[^A-Za-z0-9]/g, '-'); }

  // Opens the Trades tab on one trade: shows its symbol, scrolls to it, and highlights it.
  function goToTrade(key) {
    var t = findTrade(key);
    if (!t) return;
    document.getElementById('fSym').value = t.symbol;
    document.getElementById('fRes').value = 'all';
    document.getElementById('fStar').checked = false;
    showTab('trades');
    drawTrades();
    var row = document.getElementById(rowId(key));
    if (!row) return;
    row.scrollIntoView({ block: 'center' });
    row.classList.add('flash');
    setTimeout(function () { row.classList.remove('flash'); }, 2500);
  }

  // Star a trade (asks for an optional note), or un-star it.
  function starClick(key) {
    var t = findTrade(key);
    if (t.star) {
      api('star', { key: key, star: false }).then(load).catch(function (e) { showMsg('err', e.message); });
      return;
    }
    openDialog('<h3>Star ' + esc(t.symbol) + ' ' + esc(t.side) + ' at ' + esc(t.entry) + '</h3>' +
      '<p>Result: ' + signed(t.r) + ' R (' + money(t.profit) + ')</p>' +
      '<label>Note for your mentor (optional)</label>' +
      '<input type="text" id="starNote" maxlength="200" placeholder="e.g. zone looked too wide, was this a real break?">' +
      '<div class="buttons"><button onclick="closeDialog()">Cancel</button><button class="primary" id="starOk">Star it</button></div>');
    document.getElementById('starOk').onclick = function () {
      var note = document.getElementById('starNote').value;
      closeDialog();
      api('star', { key: key, star: true, note: note }).then(load).catch(function (e) { showMsg('err', e.message); });
    };
  }

  function exportReview() {
    api('exportReview').then(function (d) { showMsg('ok', d.message); load(); })
      .catch(function (e) { showMsg('err', e.message); });
  }


  // ---------- Trade candle chart (pop-up) ----------

  var tradeChart = null;   // the open candle chart, removed when a new one opens

  // Opens a 5-minute candle chart of the trade's day, with the zone,
  // entry, stop, targets and exit marked.
  function openTradeChart(key) {
    var t = findTrade(key);
    openDialog('<div class="empty">Loading the ' + esc(t.symbol) + ' chart for ' + esc(t.entry.slice(0, 10)) + '... (the first one takes a few seconds)</div>', true);
    api('tradeChart', { key: key }).then(function (d) { drawTradeChart(d.trade, d.candles, d.lines); })
      .catch(function (e) { closeDialog(); showMsg('err', e.message); });
  }

  // Colors for the lines on the EMA chart.
  // Indicator lines: blue, orange, purple, black dashed VWAP (never green or red, those mean profit and loss).
  var LINE_COLORS = { ema_fast: '#1F6FEB', ema_mid: '#E08A00', ema_slow: '#7A3CC2', vwap: '#111111' };
  var LINE_WIDTHS = { ema_fast: 1.6, ema_mid: 2, ema_slow: 2.4, vwap: 1.6 };   // slower line = thicker
  var LINE_NAMES = { ema_fast: '9 EMA', ema_mid: '21 EMA', ema_slow: '50 EMA', vwap: 'VWAP' };

  // strat (optional): the trade's strategy, when it is not the one on screen (comparison packages).
  // span (optional): {entry, exit} clock times shared by every run's chart of the same trade,
  // so they all show the same stretch of the day (comparison packages).
  function drawTradeChart(t, candles, lines, strat, span) {
    var isEma = (strat || D.strategy) === 'ema';
    lines = lines || {};
    // How long each bar is: the server says (2016-2020 trades get 5-minute bars, there is no 1-minute data then).
    var bm = t.barMinutes || (isEma ? 1 : 5), cut = isEma && bm === 1;
    // EMA test on 1-minute candles: show 90 minutes before entry to 30 after exit (5-minute bars show the whole day).
    if (cut) {
      var times = candles.map(function (c) { return c[0]; });
      var from = Math.max(0, times.indexOf(span ? span.entry : t.entry.slice(11)) - 90);
      var exitAt = times.indexOf(span ? span.exit : t.exit);
      var to = exitAt < 0 ? candles.length : Math.min(candles.length, exitAt + 31);
      candles = candles.slice(from, to);
      Object.keys(lines).forEach(function (k) { lines[k] = lines[k].slice(from, to); });
    }
    var won = t.profit > 0;
    var when = new Date(t.entry.slice(0, 10) + 'T12:00:00').toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric', year: 'numeric' });
    var hasZone = t.zoneHigh != null;
    var line = function (color, dash) { return '<i' + (dash ? ' class="dash"' : '') + ' style="border-color:' + color + '"></i>'; };
    openDialog(
      '<div class="tc-head"><h3>' + esc(t.symbol) + ' ' + (t.side === 'long' ? 'buy (long)' : 'sell (short)') + ' &middot; ' + esc(when) + '</h3>' +
      '<span class="tf-badge" title="Each candle on this chart covers ' + bm + (bm === 1 ? ' minute' : ' minutes') + '">' + bm + '-min bars</span>' +
      '<span class="' + (won ? 'win' : 'loss') + '">' + (won ? 'Made ' : 'Lost ') + money(Math.abs(t.profit)) + ' (' + signed(t.r) + ' R)</span></div>' +
      (isEma ? '<div class="sub" style="margin-bottom:4px"><b>Why it got in:</b> closed ' + (t.side === 'long' ? 'above' : 'below') + ' the 9 EMA with the EMAs lined up and price ' + (t.side === 'long' ? 'above' : 'below') + ' VWAP. ' +
        '<b>How it ended:</b> ' + esc(t.reason) + '. Best move in its favor: ' + (t.mfeR != null ? signed(t.mfeR) + ' R' : '-') + '. Costs: ' + money(t.costs) + '.</div>' : '') +
      '<div class="sub">Each bar is ' + bm + (bm === 1 ? ' minute' : ' minutes') + ', Central Time' + (cut ? ' (showing 90 minutes before entry to 30 after exit)' : '') + '. Green bar = price went up, red = went down. Hover a bar for its prices.</div>' +
      (hasZone || isEma ? '' : '<div class="warnbox" style="margin:10px 0 0">This trade is from results made before zones were saved. Run the backtest once to see the zone and targets here.</div>') +
      '<div class="tc-box"><canvas id="cTrade"></canvas></div>' +
      '<div class="tc-key">' +
        (hasZone ? '<span><i class="band" style="background:rgba(74,78,140,0.22)"></i>' + (t.side === 'long' ? 'Demand' : 'Supply') + ' zone the bot used</span>' : '') +
        '<span>' + line('#111111') + 'Entry ' + t.entryPrice.toFixed(2) + ' at ' + esc(t.entry.slice(11)) + '</span>' +
        '<span>' + line(LOST, true) + (isEma ? 'Starting stop ' : 'Stop ') + t.stopPrice.toFixed(2) + '</span>' +
        (isEma ? '<span>' + line(LOST) + 'Stop as it moved</span>' : '') +
        (t.target1 != null ? '<span>' + line(WON, true) + (isEma ? '+1R and +2R ' : 'Targets ') + t.target1.toFixed(2) + ' and ' + t.target2.toFixed(2) + '</span>' : '') +
        Object.keys(lines).map(function (k) { return '<span>' + line(LINE_COLORS[k], k === 'vwap') + LINE_NAMES[k] + '</span>'; }).join('') +
        (isEma && t.swingPrice != null ? '<span>&#9650; Swing ' + t.swingPrice.toFixed(2) + ' at ' + esc(t.swingTime) + '</span>' : '') +
        '<span><b style="color:#0A2E7A">&#8593;</b> Buy &nbsp;<b style="color:#B3261E">&#8595;</b> Sell</span>' +
        '<span>Exit ' + t.exitPrice.toFixed(2) + ' at ' + esc(t.exit) + '</span>' +
        '<span><i class="band" style="background:rgba(201,162,39,0.25)"></i>In the trade</span>' +
      '</div>' +
      '<div class="buttons"><button id="tcStar">' + (t.star ? '&#9733; Starred' : '&#9734; Star for mentor') + '</button>' +
      '<button class="primary" onclick="closeDialog()">Close</button></div>', true);
    document.getElementById('tcStar').onclick = function () { closeDialog(); if (!t.star) starClick(t.key); else api('star', { key: t.key, star: false }).then(load); };

    if (tradeChart) tradeChart.destroy();
    if (!candles.length) {
      document.querySelector('.tc-box').innerHTML = '<div class="empty">No saved candles for this day.</div>';
      return;
    }

    var labels = candles.map(function (c) { return c[0]; });
    var up = candles.map(function (c) { return c[4] >= c[1]; });
    // Price range: every candle plus every marked level, with a little room.
    var levels = [t.entryPrice, t.stopPrice, t.exitPrice];
    if (t.target1 != null) levels.push(t.target1, t.target2);
    if (hasZone) levels.push(t.zoneHigh, t.zoneLow);
    // Keep the EMA and VWAP lines on screen too.
    Object.keys(lines).forEach(function (k) { lines[k].forEach(function (v) { if (v != null) levels.push(v); }); });
    var lows = candles.map(function (c) { return c[3]; }).concat(levels);
    var highs = candles.map(function (c) { return c[2]; }).concat(levels);

    // EMA test: the stop as it moved, one value per candle while the trade was open.
    // A change logged at a candle's close counts from the NEXT candle.
    var stopPath = null;
    if (isEma) {
      var changes = (t.stopChanges || '').split('; ').filter(Boolean).map(function (c) {
        var p = c.split(' '); return { time: p[0], price: Number(p[p.length - 1]) };
      });
      var inTrade = false, cur = t.stopPrice;
      stopPath = labels.map(function (time) {
        if (time === t.entry.slice(11)) inTrade = true;
        if (!inTrade) return null;
        var v = cur;
        changes.forEach(function (c) { if (c.time === time) cur = c.price; });
        if (time === t.exit) inTrade = false;
        return v;
      });
    }
    var lo = Math.min.apply(null, lows), hi = Math.max.apply(null, highs), pad = (hi - lo) * 0.06;

    // Draws the zone band, the level lines, and the entry/exit markers.
    var marks = {
      id: 'tradeMarks',
      beforeDatasetsDraw: function (chart) {
        var a = chart.chartArea, y = chart.scales.y, x = chart.scales.x, ctx = chart.ctx;
        // Light gold shading for the time the trade was open.
        var e0 = labels.indexOf(t.entry.slice(11)), e1 = labels.indexOf(t.exit);
        if (e0 >= 0) {
          // Half a candle wider on each side, so a trade that opens and closes on one candle still shows.
          var half = labels.length > 1 ? (x.getPixelForValue(1) - x.getPixelForValue(0)) / 2 : 4;
          var sx0 = x.getPixelForValue(e0) - half, sx1 = e1 >= 0 ? x.getPixelForValue(e1) + half : a.right;
          ctx.save(); ctx.fillStyle = 'rgba(201,162,39,0.10)'; ctx.fillRect(sx0, a.top, sx1 - sx0, a.bottom - a.top); ctx.restore();
        }
        if (!hasZone) return;
        // Zone band, from the left edge up to the exit.
        var xEnd = x.getPixelForValue(Math.max(0, labels.indexOf(t.exit)));
        if (labels.indexOf(t.exit) < 0) xEnd = a.right;
        ctx.save();
        ctx.fillStyle = 'rgba(74,78,140,0.16)';
        ctx.fillRect(a.left, y.getPixelForValue(t.zoneHigh), xEnd - a.left, y.getPixelForValue(t.zoneLow) - y.getPixelForValue(t.zoneHigh));
        ctx.restore();
      },
      afterDatasetsDraw: function (chart) {
        var a = chart.chartArea, y = chart.scales.y, x = chart.scales.x, ctx = chart.ctx;
        ctx.save();
        ctx.font = '600 11px -apple-system, sans-serif';
        // A level line across the chart with its name on the right edge.
        function level(price, color, dash, text) {
          var py = y.getPixelForValue(price);
          ctx.strokeStyle = color; ctx.lineWidth = 1.5; ctx.setLineDash(dash ? [6, 4] : []);
          ctx.beginPath(); ctx.moveTo(a.left, py); ctx.lineTo(a.right, py); ctx.stroke();
          ctx.setLineDash([]); ctx.textAlign = 'left'; ctx.textBaseline = 'middle';
          var label = text + ' ' + price.toFixed(2), w = ctx.measureText(label).width;
          ctx.fillStyle = 'rgba(255,255,255,0.9)'; ctx.fillRect(a.left + 2, py - 8, w + 8, 16);
          ctx.fillStyle = color; ctx.fillText(label, a.left + 6, py);
        }
        level(t.stopPrice, LOST, true, isEma ? 'Starting stop' : 'Stop');
        if (t.target1 != null) { level(t.target1, WON, true, isEma ? '+1R' : 'Target 1'); level(t.target2, WON, true, isEma ? '+2R' : 'Target 2'); }
        level(t.entryPrice, '#111111', false, 'Entry');
        // Indicator name tags at the right end of each line, pushed apart so they never overlap.
        var tags = Object.keys(lines).map(function (k) {
          var v = null; lines[k].forEach(function (n) { if (n != null) v = n; });
          return v == null ? null : { k: k, y: y.getPixelForValue(v) };
        }).filter(Boolean).sort(function (p, q) { return p.y - q.y; });
        var lastY = -1e9;
        tags.forEach(function (g) {
          var ty = Math.max(g.y, lastY + 18); lastY = ty;
          ctx.font = '700 11px -apple-system, sans-serif';
          var name = LINE_NAMES[g.k], w = ctx.measureText(name).width;
          ctx.strokeStyle = LINE_COLORS[g.k]; ctx.lineWidth = 1; ctx.setLineDash([]);
          ctx.beginPath(); ctx.moveTo(a.right, g.y); ctx.lineTo(a.right + 6, ty); ctx.stroke();
          ctx.fillStyle = LINE_COLORS[g.k]; ctx.beginPath();
          if (ctx.roundRect) ctx.roundRect(a.right + 6, ty - 8, w + 10, 16, 4); else ctx.rect(a.right + 6, ty - 8, w + 10, 16);
          ctx.fill();
          ctx.fillStyle = '#FFFFFF'; ctx.textAlign = 'left'; ctx.textBaseline = 'middle'; ctx.fillText(name, a.right + 11, ty);
        });
        ctx.font = '600 11px -apple-system, sans-serif';
        // Entry and exit marks sit just outside their candle so they never cover it (TradingView style):
        // a navy arrow under a buy pointing up, a red arrow over a sell pointing down, the word past the arrow,
        // and a short black tick beside the candle at the exact price.
        function marker(time, price, text, buy, textColor) {
          var i = labels.indexOf(time);
          if (i < 0) return;
          var c = candles[i], px = x.getPixelForValue(i), py = y.getPixelForValue(price);
          var edge = y.getPixelForValue(buy ? c[3] : c[2]), dir = buy ? 1 : -1;   // low for a buy, high for a sell
          var tip = edge + dir * 4, tail = edge + dir * 34, color = buy ? '#0A2E7A' : LOST;
          ctx.strokeStyle = '#111111'; ctx.lineWidth = 2; ctx.setLineDash([]);
          ctx.beginPath(); ctx.moveTo(px + 3, py); ctx.lineTo(px + 10, py); ctx.stroke();
          // Thick shaft and a wide head, the same weight as the report charts' arrows.
          ctx.strokeStyle = color; ctx.fillStyle = color; ctx.lineWidth = 5;
          ctx.beginPath(); ctx.moveTo(px, tail); ctx.lineTo(px, tip + dir * 12); ctx.stroke();
          ctx.beginPath(); ctx.moveTo(px, tip); ctx.lineTo(px - 9, tip + dir * 15); ctx.lineTo(px + 9, tip + dir * 15); ctx.closePath(); ctx.fill();
          ctx.font = '700 11px -apple-system, sans-serif';
          var tw = ctx.measureText(text).width, ty = tail + dir * 11;
          ctx.fillStyle = 'rgba(255,255,255,0.92)'; ctx.fillRect(px - tw / 2 - 4, ty - 8, tw + 8, 16);
          ctx.fillStyle = textColor; ctx.textAlign = 'center'; ctx.textBaseline = 'middle'; ctx.fillText(text, px, ty);
          ctx.font = '600 11px -apple-system, sans-serif';
        }
        var isLong = t.side === 'long';
        marker(t.entry.slice(11), t.entryPrice, isLong ? 'Buy' : 'Sell', isLong, '#111111');
        marker(t.exit, t.exitPrice, 'Exit ' + signed(t.r) + 'R', !isLong, t.profit > 0 ? WON : LOST);
        // The swing the starting stop came from: a small triangle under (or over) it.
        if (isEma && t.swingPrice != null) {
          var si = labels.indexOf(t.swingTime);
          if (si >= 0) {
            var sx = x.getPixelForValue(si), sy = y.getPixelForValue(t.swingPrice), dn = t.side === 'long' ? 1 : -1;
            ctx.fillStyle = '#4A4E8C';
            ctx.beginPath(); ctx.moveTo(sx, sy + dn * 4); ctx.lineTo(sx - 6, sy + dn * 14); ctx.lineTo(sx + 6, sy + dn * 14); ctx.closePath(); ctx.fill();
            ctx.textAlign = 'center'; ctx.textBaseline = dn > 0 ? 'top' : 'bottom';
            ctx.fillText('Swing', sx, sy + dn * 16);
          }
        }
        if (hasZone) {
          ctx.fillStyle = '#4A4E8C'; ctx.textAlign = 'left'; ctx.textBaseline = 'bottom';
          ctx.fillText('Zone', a.left + 4, y.getPixelForValue(t.zoneHigh) - 3);
        }
        ctx.restore();
      }
    };

    var o = baseOptions();
    o.layout = { padding: { right: (isEma ? 72 : 10), top: 10 } };
    o.scales.x.stacked = false;
    o.scales.x.ticks.maxTicksLimit = 14;
    // Time axis title with the bar size, so the timescale also shows on the chart itself.
    o.scales.x.title = { display: true, text: 'Time (Central) - ' + bm + '-minute bars', color: '#6B6B6B', font: { size: 12, weight: '600' } };
    o.scales.y.min = lo - pad;
    o.scales.y.max = hi + pad;
    o.scales.y.ticks.callback = function (v) { return v.toFixed(2); };
    o.interaction = { mode: 'index', intersect: false };
    o.plugins.tooltip.displayColors = false;
    o.plugins.tooltip.filter = function (it) { return it.datasetIndex === 1; };   // one box per candle
    o.plugins.tooltip.callbacks = {
      title: function (items) { return items[0].label; },
      label: function (it) {
        var c = candles[it.dataIndex];
        var out = ['Open ' + c[1].toFixed(2) + '   High ' + c[2].toFixed(2), 'Low ' + c[3].toFixed(2) + '   Close ' + c[4].toFixed(2)];
        // EMA chart: the line values on this candle too.
        Object.keys(lines).forEach(function (k) { if (lines[k][it.dataIndex] != null) out.push(LINE_NAMES[k] + ' ' + lines[k][it.dataIndex].toFixed(2)); });
        if (stopPath && stopPath[it.dataIndex] != null) out.push('Stop ' + stopPath[it.dataIndex].toFixed(2));
        return out;
      }
    };
    tradeChart = new Chart(document.getElementById('cTrade'), {
      type: 'bar',
      data: { labels: labels, datasets: [
        // Thin line from low to high (the wick).
        { data: candles.map(function (c) { return [c[3], c[2]]; }), backgroundColor: 'rgba(107,107,107,0.55)', barThickness: 1.5, grouped: false },
        // Thick part from open to close (the body). Green = closed higher.
        { data: candles.map(function (c) { var a = Math.min(c[1], c[4]), b = Math.max(c[1], c[4]); return [a, b === a ? a + 0.005 : b]; }),
          backgroundColor: up.map(function (u) { return u ? 'rgba(30,123,69,0.6)' : 'rgba(179,38,30,0.6)'; }), barPercentage: 0.75, categoryPercentage: 1, grouped: false }
      ].concat(Object.keys(lines).map(function (k) {
        // EMA and VWAP lines drawn over the candles.
        return { type: 'line', data: lines[k], borderColor: LINE_COLORS[k], borderWidth: LINE_WIDTHS[k], borderDash: k === 'vwap' ? [5, 3] : [],
          pointRadius: 0, pointHoverRadius: 0, spanGaps: true };
      })).concat(stopPath ? [{ type: 'line', data: stopPath, borderColor: LOST, borderWidth: 2, stepped: 'before', pointRadius: 0, pointHoverRadius: 0 }] : []) },
      options: o, plugins: [marks]
    });
  }

