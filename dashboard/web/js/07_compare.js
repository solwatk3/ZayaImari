  // Dashboard script, part 7 of 12 (compare).
  // The server joins all parts in number order into ONE script (/app.js), so they share every name.
  // ---------- Compare tab ----------

  var cmpRuns = [];      // every logged run from every strategy
  var cmpPick = {};      // picked runs, keyed "strategy|id"
  var cmpMax = 6;
  var cmpLast = null;    // the last comparison shown (for packaging)
  var cmpLastPicks = []; // the runs in it
  var cmpChart = null;   // its profit-over-time chart

  // Lists every run with a checkbox. Runs without saved trades are greyed out.
  function drawCompareList() {
    api('compareList').then(function (d) {
      cmpRuns = d.runs;
      cmpMax = d.max;
      var html = '<div class="card"><h2>Pick 2 to ' + cmpMax + ' runs to compare <span class="count">any strategy, any variation</span>' +
        '<span class="spacer"></span><button class="primary" id="cmpGo" onclick="runCompare()" disabled>Compare</button></h2>';
      if (!cmpRuns.length) html += '<div class="empty">Run a backtest from the dashboard first. Runs show up here.</div>';
      html += '<div class="cmp-pick scroll" style="max-height:320px">' + cmpRuns.map(function (r, i) {
        var key = r.strategy + '|' + r.id;
        return '<label class="' + (r.canCompare ? '' : 'off') + '"' + (r.canCompare ? '' : ' title="This run is from before runs were saved, so its trades are gone."') + '>' +
          '<input type="checkbox" data-i="' + i + '" onchange="comparePick(this)"' + (r.canCompare ? '' : ' disabled') + (cmpPick[key] ? ' checked' : '') + '>' +
          '<span class="mono">' + esc(r.when) + '</span> <b>' + esc(r.strategyName) + '</b>' +
          (r.variation ? ' <span class="var-tag">' + esc(r.variation) + '</span>' : '') +
          ' <span class="sub">' + esc(r.note || '') + ' &middot; dates: ' + esc(r.window) + '</span></label>';
      }).join('') + '</div></div>';
      document.getElementById('compareBody').innerHTML = html;
      updateCompareButton();
    }).catch(function (e) { showMsg('err', e.message); });
  }

  // A checkbox was ticked or unticked. Stops at the maximum.
  function comparePick(box) {
    var r = cmpRuns[box.dataset.i], key = r.strategy + '|' + r.id;
    if (box.checked && Object.keys(cmpPick).length >= cmpMax) {
      box.checked = false;
      showMsg('info', 'You can compare up to ' + cmpMax + ' runs at once.');
      return;
    }
    if (box.checked) cmpPick[key] = { strategy: r.strategy, id: r.id }; else delete cmpPick[key];
    updateCompareButton();
  }

  function updateCompareButton() {
    var n = Object.keys(cmpPick).length, b = document.getElementById('cmpGo');
    if (!b) return;
    b.disabled = n < 2;
    b.textContent = n < 2 ? 'Compare (pick ' + (2 - n) + ' more)' : 'Compare ' + n + ' runs';
  }

  // The rows of the compare table: label, number name, how to show it,
  // whether higher or lower is better, and whether it is in dollars.
  var CMP_ROWS = [
    ['Net profit after costs', 'net', 'money', 'high', true],
    ['Total return (% of start)', 'returnPct', 'pct', 'high', true],
    ['Profit before costs', 'gross', 'money', 'high', true],
    ['Commissions + slippage', 'costs', 'money', 'low', true],
    ['Win rate', 'winRate', 'pct', 'high', false],
    ['Profit factor', 'profitFactor', 'num', 'high', false],
    ['Max drawdown', 'drawdown', 'money', 'low', true],
    ['Max drawdown (% of start)', 'drawdownPct', 'pct', 'low', true],
    ['Average win', 'avgWin', 'money', 'high', true],
    ['Average loss', 'avgLoss', 'money', 'low', true],
    ['Avg win / avg loss', 'winLossRatio', 'num', 'high', false],
    ['Average R per trade', 'avgR', 'num', 'high', false],
    ['Trades', 'trades', 'int', null, false],
    // One-item rows are section headings.
    ['Longs vs shorts'],
    ['Longs: net profit', 'longNet', 'money', 'high', true],
    ['Longs: trades', 'longTrades', 'int', null, false],
    ['Longs: profit factor', 'longPF', 'num', 'high', false],
    ['Shorts: net profit', 'shortNet', 'money', 'high', true],
    ['Shorts: trades', 'shortTrades', 'int', null, false],
    ['Shorts: profit factor', 'shortPF', 'num', 'high', false],
    ['Risk'],
    ['Largest single loss', 'largestLoss', 'money', 'high', true],
    ['Longest losing streak (trades)', 'losingStreak', 'int', 'low', false],
    ['Typical stop distance (points)', 'typicalStop', 'num', null, false],
    ['Typical risk per trade', 'typicalRisk', 'money', null, true],
    ['Largest risk on one trade', 'maxRisk', 'money', 'low', true],
    ['Accounts and costs (same trades, same size, wiped out = under $100)'],
    ['Starting with $1,000', 'acct1000', 'text', null, false],
    ['Starting with $2,500', 'acct2500', 'text', null, false],
    ['Starting with $5,000', 'acct5000', 'text', null, false],
    ['Net at $0.95 commission per side', 'costCheckNet', 'money', 'high', true]
  ];

  // The full list of rows for these columns: CMP_ROWS, then signals skipped
  // (only runs that recorded them), then one net-profit row per year.
  function cmpRowsFor(cols) {
    var rows = CMP_ROWS.slice();
    if (cols.some(function (c) { return c.stats.skipped; })) {
      rows.splice(rows.indexOf(rows.filter(function (r) { return r[1] === 'trades'; })[0]) + 1, 0,
        ['Signals skipped', 'skippedTotal', 'int', null, false]);
      cols.forEach(function (c) { c.stats.skippedTotal = c.stats.skipped ? c.stats.skipped.total : null; });
    }
    var years = {};
    cols.forEach(function (c) { Object.keys(c.stats.byYear || {}).forEach(function (y) { years[y] = 1; }); });
    var ys = Object.keys(years).sort();
    if (ys.length) {
      rows.push(['Year by year (net profit after costs)']);
      ys.forEach(function (y) {
        cols.forEach(function (c) { c.stats['year' + y] = (c.stats.byYear || {})[y] != null ? c.stats.byYear[y] : null; });
        rows.push([y, 'year' + y, 'money', 'high', true]);
      });
    }
    // Same years as return %: profit / balance at the start of that year.
    var pyears = {};
    cols.forEach(function (c) { Object.keys(c.stats.byYearPct || {}).forEach(function (y) { pyears[y] = 1; }); });
    var pys = Object.keys(pyears).sort();
    if (pys.length) {
      rows.push(['Year by year (return % of balance at start of year)']);
      pys.forEach(function (y) {
        cols.forEach(function (c) { c.stats['yearPct' + y] = (c.stats.byYearPct || {})[y] != null ? c.stats.byYearPct[y] : null; });
        rows.push([y + ' %', 'yearPct' + y, 'pct', 'high', true]);
      });
    }
    return rows;
  }

  // Asks the server for the side-by-side numbers and draws them.
  function runCompare() {
    var picks = Object.keys(cmpPick).map(function (k) { return cmpPick[k]; });
    cmpLastPicks = picks;
    document.getElementById('compareResult').innerHTML = '<div class="card"><div class="body">Comparing...</div></div>';
    api('compare', { runs: picks }).then(drawCompareResult)
      .catch(function (e) { document.getElementById('compareResult').innerHTML = ''; showMsg('err', e.message); });
  }

  function drawCompareResult(d) {
    var cols = d.columns;
    var show = function (v, how) {
      if (v == null) return '<span class="sub">-</span>';
      // Text rows: a wiped-out small account shows in red.
      if (how === 'text') return /^WIPED/.test(v) ? '<span class="job-bad">' + esc(v) + '</span>' : esc(v);
      if (how === 'money') return money(v);
      if (how === 'pct') return v.toFixed(1) + '%';
      if (how === 'int') return Number(v).toLocaleString('en-US');
      return v.toFixed(2);
    };
    var html = '<div class="card"><h2>Side by side <span class="count">best value in each row in green</span>' +
      '<span class="spacer"></span><button class="primary" onclick="packageComparison()">&#128230; Package this comparison</button></h2>';
    if (!d.sameWindow) {
      html += '<div class="warnbox" style="margin:12px 18px"><b>These runs used different test dates</b>, so this is not an exact comparison. ' +
        'Use Run several to run them again on the same dates.</div>';
    }
    if (d.mixedStrategies) {
      html += '<div class="warnbox" style="margin:12px 18px">These runs are from <b>different strategies</b> that trade different position sizes ' +
        '(QQQ/SPY shares vs MNQ contracts), so dollar rows are not apples to apples and are not highlighted. ' +
        'Compare them on win rate, profit factor, avg win / avg loss and average R instead.</div>';
    }
    html += '<div class="scroll"><table class="cmp-table"><thead><tr><th></th>' + cols.map(function (c) {
      return '<th><b>' + esc(c.strategyName) + '</b> &middot; ' + esc(c.symbol) + '<br>' +
        (c.variation ? '<span class="var-tag">' + esc(c.variation) + '</span><br>' : '') +
        // The run's note is left out here (it is in the run list above and can be long).
        '<span class="sub">Dates: ' + esc(c.window) + '<br>Run ' + esc(c.when) + '</span></th>';
    }).join('') + '</tr></thead><tbody>';
    cmpRowsFor(cols).forEach(function (row) {
      if (row.length === 1) {   // a section heading across the table
        html += '<tr class="cmp-sec"><td colspan="' + (cols.length + 1) + '">' + esc(row[0]) + '</td></tr>';
        return;
      }
      var vals = cols.map(function (c) { return c.stats[row[1]]; });
      var real = vals.filter(function (v) { return v != null; });
      // Highlight the best only when there is something to compare, and not
      // dollar rows across different strategies.
      var best = null;
      if (row[3] && real.length >= 2 && !(d.mixedStrategies && row[4])) {
        best = row[3] === 'high' ? Math.max.apply(null, real) : Math.min.apply(null, real);
        if (real.every(function (v) { return v === best; })) best = null;   // all tied
      }
      html += '<tr><td>' + esc(row[0]) + '</td>' + vals.map(function (v, ci) {
        // Signals skipped: hover to see why they were skipped.
        var sk = row[1] === 'skippedTotal' && cols[ci].stats.skipped;
        var tip = sk ? ' title="' + esc(Object.keys(sk.why).map(function (k) { return k + ': ' + sk.why[k]; }).join('\n')) + '"' : '';
        return '<td' + tip + (best != null && v === best ? ' class="best"' : '') + '>' + show(v, row[2]) + '</td>';
      }).join('') + '</tr>';
    });
    html += '<tr><td>Period</td>' + cols.map(function (c) { return '<td class="mono">' + esc(c.stats.first) + '<br>to ' + esc(c.stats.last) + '</td>'; }).join('') + '</tr>';
    html += '<tr><td style="vertical-align:top">How trades ended</td>' + cols.map(function (c) {
      var e = c.stats.endings, keys = Object.keys(e);
      return '<td style="font-size:12px;vertical-align:top">' + (keys.length ? keys.map(function (k) { return esc(k) + ': ' + e[k]; }).join('<br>') : '<span class="sub">-</span>') + '</td>';
    }).join('') + '</tr>';
    html += '</tbody></table></div></div>';

    // Profit over time, one line per column (also goes into the package).
    html += '<div class="card"><h2>Profit over time <span class="count">total profit or loss after costs, trade by trade</span></h2>' +
      '<div class="body"><div style="position:relative;height:340px"><canvas id="cmpChart"></canvas></div></div></div>';

    // Only the settings that are not the same in every picked run.
    html += '<div class="card"><h2>What\'s different <span class="count">settings that differ between these runs</span></h2>';
    if (!d.settingsDiffer.length) {
      html += '<div class="empty">Every setting was the same. Any difference in results comes from the data or the code, not the settings.</div>';
    } else {
      html += '<div class="scroll"><table class="cmp-table"><thead><tr><th>Setting</th>' +
        d.runLabels.map(function (l) { return '<th>' + esc(l) + '</th>'; }).join('') + '</tr></thead><tbody>' +
        d.settingsDiffer.map(function (s) {
          return '<tr><td class="mono">' + esc(s.name) + '</td>' + s.values.map(function (v) { return '<td class="mono">' + esc(fmt(v)) + '</td>'; }).join('') + '</tr>';
        }).join('') + '</tbody></table></div>';
    }
    document.getElementById('compareResult').innerHTML = html + '</div>';
    cmpLast = d;
    drawCompareChart(d);
    // Jump to the side-by-side table (the run list above it can be long).
    document.getElementById('compareResult').scrollIntoView({ behavior: 'smooth', block: 'start' });
  }

  // One line per compared column. Colors repeat dashed after the 4th line.
  function drawCompareChart(d) {
    if (cmpChart) cmpChart.destroy();
    var css = getComputedStyle(document.documentElement);
    var o = baseOptions();
    o.plugins.legend = { display: true, position: 'bottom', labels: { boxWidth: 14, color: '#111111' } };
    o.interaction = { mode: 'nearest', axis: 'x', intersect: false };
    o.scales.x.type = 'linear';
    o.scales.x.ticks.callback = function (v) { return new Date(v).getUTCFullYear(); };
    // One tick on January 1 of each year in range.
    o.scales.x.afterBuildTicks = function (axis) {
      var ticks = [];
      for (var y = new Date(axis.min).getUTCFullYear() + 1; Date.UTC(y, 0, 1) <= axis.max; y++) ticks.push({ value: Date.UTC(y, 0, 1) });
      axis.ticks = ticks;
    };
    o.scales.y.ticks.callback = function (v) { return (v > 0 ? '+' : v < 0 ? '-' : '') + '$' + Math.abs(v / 1000) + 'k'; };
    o.plugins.tooltip.callbacks = {
      title: function (items) { return new Date(items[0].parsed.x).toISOString().slice(0, 10); },
      label: function (it) { return ' ' + it.dataset.label + ': ' + money0(it.parsed.y); }
    };
    cmpChart = new Chart(document.getElementById('cmpChart'), {
      type: 'line',
      data: { datasets: d.columns.map(function (c, i) {
        return { label: (i + 1) + '. ' + c.label, borderColor: css.getPropertyValue(SERIES[i % SERIES.length]).trim(),
          borderDash: i >= SERIES.length ? [6, 4] : [], borderWidth: 2, pointRadius: 0, pointHoverRadius: 4,
          data: c.stats.curve.map(function (p) { return { x: Date.parse(p[0]), y: p[1] }; }) };
      }) },
      options: o, plugins: [zeroLine]
    });
  }

  // Builds a mentor package from the comparison on screen.
  function packageComparison() {
    if (!cmpLast) return;
    var suggest = cmpLast.columns.map(function (c) { return c.label; }).join(' vs ').slice(0, 60);
    openDialog('<h3>Package this comparison</h3>' +
      '<p>Makes a PDF (summary, side-by-side table, profit-over-time chart, up to 6 trade charts on the same dates in every run, settings that differ), the data as CSV files, ' +
      'and an HTML copy, in <b>mentor-packages/Comparisons/</b>. Send the PDF and the .html file.</p>' +
      '<label>Package name</label><input type="text" id="cmpPkgName" maxlength="60" value="' + esc(suggest) + '">' +
      '<div class="sub" style="margin-top:4px">Suggested name. Keep it or type over it. Today\'s date is added to the front.</div>' +
      '<div class="split-box" style="margin-top:12px"><label style="display:flex;gap:8px;align-items:center;margin:0">' +
      '<input type="checkbox" id="cmpReport" checked> <b>Mentor report:</b> add a summary page with a verdict and checks</label>' +
      '<div class="sub" style="margin:4px 0 6px">Checks each run: made money, held up before and after ' +
      '<input type="date" id="cmpSplit" value="' + esc(lastSplitDate()) + '" style="width:auto">, survives a $5,000 start, ' +
      'still profitable at $0.95 per side, and not relying on one good year.</div></div>' +
      '<div class="buttons"><button onclick="closeDialog()">Cancel</button><button class="primary" id="cmpPkgGo">Make package</button></div>');
    document.getElementById('cmpPkgName').select();
    document.getElementById('cmpPkgGo').onclick = function () {
      var name = document.getElementById('cmpPkgName').value;
      var report = document.getElementById('cmpReport').checked, split = document.getElementById('cmpSplit').value;
      var chart = cmpChart ? cmpChart.toBase64Image('image/png', 1) : null;
      var fail = function (e) { closeDialog(); showMsg('err', e.message); };
      openDialog('<h3>Making the package...</h3><p>Picking trades on the same dates in every run...</p>');
      // 1. The server picks the same-date trades; draw each run's chart of each one.
      api('compareTrades', { runs: cmpLastPicks }).then(function (picked) {
        var jobs = [];
        picked.groups.forEach(function (g, gi) {
          // Same span for every chart in this group: earliest entry to latest exit.
          var span = { entry: g.trades.map(function (x) { return x.entry; }).sort()[0],
                       exit: g.trades.map(function (x) { return x.exit; }).sort().pop() };
          g.trades.forEach(function (tr, ri) { jobs.push({ group: gi, run: ri, tr: tr, span: span }); });
        });
        var images = [], i = 0;
        function next() {
          if (i >= jobs.length) { send(images); return; }
          var j = jobs[i];
          api('tradeChart', { strategy: j.tr.strategy, run: j.tr.run, key: j.tr.key }).then(function (d) {
            drawTradeChart(d.trade, d.candles, d.lines, j.tr.strategy, j.span);
            var note = document.createElement('p');
            note.className = 'warnbox'; note.style.margin = '0 0 10px';
            note.textContent = 'Making the package: same-date chart ' + (i + 1) + ' of ' + jobs.length + ' (' + picked.kind + ')...';
            document.getElementById('dlgBody').prepend(note);
            images.push({ group: j.group, run: j.run, image: tradeChart.toBase64Image('image/png', 1) });
            i++;
            next();
          }).catch(fail);
        }
        next();
      }).catch(fail);
      // 2. Send everything; the server writes the PDF and the HTML.
      function send(images) {
      openDialog('<h3>Making the package...</h3><p>Writing the PDF and the HTML...</p>');
      api('makeComparePackage', { runs: cmpLastPicks, name: name, chart: chart, tradeCharts: images, report: report, split: split }).then(function (d) {
        openDialog('<h3>Comparison package ready</h3><p>' + esc(d.message) + '</p>' +
          '<div class="buttons"><button onclick="closeDialog()">Close</button>' +
          '<button onclick="openPackage(\'folder\')">Show in Finder</button>' +
          '<button class="primary" onclick="openPackage(\'pdf\')">Open PDF</button></div>');
      }).catch(fail);
      }
    };
  }

