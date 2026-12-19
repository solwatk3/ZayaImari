  // Dashboard script, part 10 of 12 (run).
  // The server joins all parts in number order into ONE script (/app.js), so they share every name.
  // ---------- Run backtest ----------

  function openRun() {
    if (Object.keys(edits).length) {
      showTab('settings');
      showMsg('info', 'You have settings changes that are not saved. Save or undo them first, then run.');
      return;
    }
    var warn = D.history.tweaksThisWeek >= D.history.warnAt ? '<div class="warnbox" style="margin:0 0 12px">' +
      '<b>' + D.history.tweaksThisWeek + ' setting changes this week.</b> Make sure this run is testing an idea, not chasing a better number.</div>' : '';
    openDialog('<h3>Run the backtest</h3>' + warn +
      '<p>Runs ' + esc((settingValue('SYMBOLS') || []).join(' and ')) + '. It can take a few minutes, and it downloads new candles from Alpaca if needed.</p>' +
      windowFieldsHtml() +
      '<label>Why are you running this? (optional, saved in History)</label>' +
      '<input type="text" id="runNote" maxlength="200" value="' + esc(suggestRunName()) + '" placeholder="e.g. testing first hour only, per mentor">' +
      '<div class="sub" style="margin-top:4px">Suggested name. Keep it or type over it.</div>' +
      checksLine() + dataHealthHtml() +
      '<div class="buttons"><button onclick="closeDialog()">Cancel</button><button class="primary" id="runOk">Run it</button></div>');
    fillDataHealth();
    document.getElementById('runNote').select();   // typing replaces the suggestion
    document.getElementById('runOk').onclick = function () {
      var note = document.getElementById('runNote').value;
      var w = readWindow();
      closeDialog();
      api('runBacktest', { note: note, start: w.start, end: w.end }).then(startPolling).catch(function (e) { showMsg('err', e.message); });
    };
  }

  // ---------- Automatic checks ----------

  // One line for the Run dialogs: when the checks last ran and how they did,
  // plus a button to run them again. The checks re-run backtests with known
  // answers (for example the baseline -$1,524.50) to catch accidental breaks.
  function checksLine() {
    var c = D.checks;
    var text, cls = 'sub';
    if (!c) text = 'Automatic checks have not run yet.';
    else if (c.passed === c.total) text = '&#10003; Automatic checks: all ' + c.total + ' passed (' + esc(c.when) + ').';
    else { text = '&#9888; Automatic checks: ' + (c.total - c.passed) + ' of ' + c.total + ' FAILED (' + esc(c.when) + '). Results may not be trustworthy until this is fixed.'; cls = 'warnbox'; }
    return '<div class="' + cls + '" style="margin:12px 0 0;display:flex;gap:10px;align-items:center">' +
      '<span style="flex:1">' + text + '</span>' +
      '<button type="button" onclick="runChecks()" title="Re-runs backtests whose results are already known (about 30 seconds). Changes no settings.">Run checks</button></div>';
  }

  // Data health: filled in after the Run dialogs open (reading the files can
  // take a few seconds the first time). One line per saved data file.
  function dataHealthHtml() { return '<div id="dataHealth" class="sub" style="margin:10px 0 0">Checking saved data...</div>'; }

  function fillDataHealth() {
    api('dataHealth').then(function (d) {
      var box = document.getElementById('dataHealth');
      if (!box) return;
      box.innerHTML = '<b>Saved data:</b> ' + (d.data.length ? d.data.map(function (f) {
        if (f.error) return esc(f.symbol + ' ' + f.minutes + '-min') + ': <span class="job-bad">could not read (' + esc(f.error) + ')</span>';
        var warn = [];
        if (f.short.length) warn.push('<span class="job-bad" title="' + esc(f.short.join(', ')) + '">' + f.short.length + ' day(s) with missing candles</span>');
        if (f.earlyClose.length) warn.push('<span title="' + esc(f.earlyClose.join(', ')) + '. The market closed at 12:00 PM CT. The backtests trade them until the real close (entries stop 11:30, trades close 11:55) and ignore the after-hours candles ' +
          '(list in backtest/market_days.py, update it each year).">' + f.earlyClose.length + ' early-close days &#9432;</span>');
        return esc(f.symbol + ' ' + f.minutes + '-min') + ' up to <b>' + esc(f.last) + '</b> (' + f.days.toLocaleString('en-US') + ' days' +
          (warn.length ? ', ' + warn.join(', ') : ', no gaps') + ')';
      }).join(' &middot; ') : 'none yet (the first run downloads it).');
    }).catch(function () { var box = document.getElementById('dataHealth'); if (box) box.textContent = ''; });
  }

  function runChecks() {
    closeDialog();
    api('runChecks').then(startPolling).catch(function (e) { showMsg('err', e.message); });
  }

  // ---------- Run several (batch run) ----------

  // Lists every variation of every strategy with a checkbox, plus one set of dates.
  function openBatch() {
    if (Object.keys(edits).length) {
      showTab('settings');
      showMsg('info', 'You have settings changes that are not saved. Save or undo them first, then run.');
      return;
    }
    api('allVariations').then(function (d) {
      var html = '<h3>Run several on the same dates</h3>' +
        '<p>Each ticked variation runs one after another with its own settings, all on the same test dates. ' +
        'Every run is saved to History. Your active variations are put back at the end.</p>' +
        '<div class="batch-pick">' + d.strategies.map(function (s) {
          var one = function (v) {
            return '<label><input type="checkbox" class="bpick" data-strategy="' + esc(s.key) + '" data-variation="' + esc(v) + '" data-group="' + esc(s.groups[v]) + '"> ' + esc(v) +
              (v === s.active ? ' <span class="sub">(active now)</span>' : '') + '</label>';
          };
          var live = s.variations.filter(function (v) { return s.archived.indexOf(v) < 0; });
          var arch = s.variations.filter(function (v) { return s.archived.indexOf(v) >= 0; });
          return '<div style="margin-bottom:10px"><b>' + esc(s.name) + '</b>' + s.groupOrder.map(function (g) {
            var vs = live.filter(function (v) { return s.groups[v] === g; });
            if (!vs.length) return '';
            return '<div class="batch-group"><label style="font-weight:600"><input type="checkbox" class="bgroup" data-strategy="' + esc(s.key) + '" data-group="' + esc(g) + '"> ' +
              esc(g) + ' <span class="sub">(tick all ' + vs.length + ')</span>' + overfitTag(s, g) + '</label><div style="padding-left:22px">' + vs.map(one).join('') + '</div></div>';
          }).join('') + (arch.length ? '<details class="batch-group"><summary class="sub">Archived (' + arch.length + ')</summary><div style="padding-left:22px">' + arch.map(one).join('') + '</div></details>' : '') +
          '</div>';
        }).join('') + '</div>' +
        windowFieldsHtml() + splitFieldsHtml() +
        '<label>Name for this batch (optional, added to each run in History)</label>' +
        '<input type="text" id="batchNote" maxlength="120" placeholder="Tick variations above for a suggested name">' +
        '<div class="sub" style="margin-top:4px">Suggested from what you tick and the dates. Type your own to replace it.</div>' +
        checksLine() + dataHealthHtml() +
        '<div class="buttons"><button onclick="closeDialog()">Cancel</button><button class="primary" id="batchOk">Run them</button></div>';
      openDialog(html, true);
      fillDataHealth();
      // Keep the suggested name up to date until you type your own.
      var noteBox = document.getElementById('batchNote'), typed = false;
      var refresh = function () { if (!typed) noteBox.value = suggestBatchName(d.strategies); };
      noteBox.addEventListener('input', function () { typed = noteBox.value.trim() !== ''; if (!typed) refresh(); });
      document.querySelectorAll('#dlgBody input.bpick, #winStart, #winEnd').forEach(function (el) {
        el.addEventListener('change', refresh);
      });
      // A group box ticks or unticks every (non-archived) variation in that group.
      document.querySelectorAll('#dlgBody input.bgroup').forEach(function (gb) {
        gb.addEventListener('change', function () {
          document.querySelectorAll('#dlgBody .batch-group:not(details) input.bpick').forEach(function (b) {
            if (b.dataset.strategy === gb.dataset.strategy && b.dataset.group === gb.dataset.group) b.checked = gb.checked;
          });
          refresh();
        });
      });
      refresh();
      document.getElementById('batchOk').onclick = function () {
        var runs = [];
        document.querySelectorAll('#dlgBody input.bpick:checked').forEach(function (b) {
          runs.push({ strategy: b.dataset.strategy, variation: b.dataset.variation });
        });
        if (!runs.length) { showMsg('info', 'Tick at least one variation.'); return; }
        var w = readWindow(), note = document.getElementById('batchNote').value, split = readSplit();
        closeDialog();
        api('runBatch', { runs: runs, start: w.start, end: w.end, note: note, split: split }).then(startPolling)
          .catch(function (e) { showMsg('err', e.message); });
      };
    }).catch(function (e) { showMsg('err', e.message); });
  }

  // ---------- Pick-then-check (for Run several) ----------

  // Splits each run's results at a date: the PICK period (start to that date)
  // is where you choose a winner, the CHECK period (after it) shows whether
  // the winner still works on data it was not picked on. Remembered here.
  function splitFieldsHtml() {
    var sp = { on: true, date: '2024-12-31' };
    try { sp = JSON.parse(localStorage.getItem('zayaSplit') || 'null') || sp; } catch (e) { /* use the defaults */ }
    return '<div class="split-box"><label style="display:flex;gap:8px;align-items:center;margin:0">' +
      '<input type="checkbox" id="splitOn"' + (sp.on ? ' checked' : '') + '> <b>Pick-then-check:</b> split each run after ' +
      '<input type="date" id="splitDate" value="' + esc(sp.date) + '" style="width:auto"></label>' +
      '<div class="sub" style="margin-top:4px">Pick the winner on trades up to that date, then see if it still made money after it. ' +
      'A variation &quot;held up&quot; if it made money in both periods. No extra runs: each run is just split by date.</div></div>';
  }

  // The last pick-then-check date used (2024-12-31 if none yet).
  function lastSplitDate() {
    try { return (JSON.parse(localStorage.getItem('zayaSplit') || 'null') || {}).date || '2024-12-31'; } catch (e) { return '2024-12-31'; }
  }

  // The split date to send ("" = off), remembered for next time.
  function readSplit() {
    var on = document.getElementById('splitOn').checked, date = document.getElementById('splitDate').value;
    try { localStorage.setItem('zayaSplit', JSON.stringify({ on: on, date: date || '2024-12-31' })); } catch (e) { /* fine */ }
    return on ? date : '';
  }

  // The pick-then-check summary under the batch checklist: which run was best
  // in the pick period, and whether it held up in the check period.
  function splitSummaryHtml(j, done) {
    if (!j.split || done.length < 2) return '';    // needs at least two runs to pick between
    var best = done.slice().sort(function (a, b) { return b.split.pick.net - a.split.pick.net; })[0];
    var held = done.filter(function (r) { return r.split.heldUp; });
    var checkBest = done.slice().sort(function (a, b) { return b.split.check.net - a.split.check.net; })[0];
    var ok = best.split.heldUp;
    return '<div class="' + (ok ? 'okbox' : 'warnbox') + '" style="margin:8px 0">' +
      '<b>Pick-then-check.</b> Best in the pick period (' + esc(j.split.pick) + '): <b>' + esc(best.variation) + '</b> (' + money(best.split.pick.net) + '). ' +
      'In the check period (' + esc(j.split.check) + ') it made ' + money(best.split.check.net) + ', so it ' +
      (ok ? '<b>held up</b>.' : '<b>did not hold up</b>. Treat its pick-period result as luck until proven otherwise.') +
      (checkBest !== best ? ' Best in the check period was ' + esc(checkBest.variation) + ' (' + money(checkBest.split.check.net) + ').' : '') +
      ' ' + held.length + ' of ' + done.length + ' made money in both periods.</div>';
  }

  // Suggested batch name from the ticked variations and the dates, for example
  // "EMA Cross: Mentor V1 (5-min) vs Exit test (2024-01-01 to 2024-12-31)".
  function suggestBatchName(strategies) {
    var ticked = [];
    document.querySelectorAll('#dlgBody input.bpick:checked').forEach(function (b) {
      ticked.push({ strategy: b.dataset.strategy, variation: b.dataset.variation });
    });
    if (!ticked.length) return '';
    var keys = ticked.map(function (x) { return x.strategy; }).filter(function (k, i, a) { return a.indexOf(k) === i; });
    var who = keys.length === 1 ? strategies.filter(function (s) { return s.key === keys[0]; })[0].name + ': ' : '';
    var what = ticked.length === 1 ? ticked[0].variation
      : ticked.length === 2 ? ticked[0].variation + ' vs ' + ticked[1].variation
      : ticked.length + ' variations';
    var dates = ' (' + windowText({ start: document.getElementById('winStart').value, end: document.getElementById('winEnd').value }) + ')';
    var name = who + what + dates;
    // Too long (two long names): fall back to a count.
    if (name.length > 120) name = who + ticked.length + ' variations' + dates;
    return name;
  }

  // The batch checklist in the progress box: one line per run, then a
  // summary that confirms every run worked and used the same dates.
  function batchChecklistHtml(j) {
    if (!j.runs) return '';
    var icon = { waiting: '&#9675;', running: '&#9654;', done: '<span class="job-ok">&#10003;</span>', failed: '<span class="job-bad">&#10007;</span>',
                 stopped: '<span class="job-bad">&#9632;</span>' };
    var sp = !!j.split;
    var spCells = function (r) {    // pick / check / held up columns (only with pick-then-check on)
      if (!sp) return '';
      if (!r.split) return '<td></td><td></td><td></td>';
      return '<td>' + money(r.split.pick.net) + ' <span class="sub">(' + r.split.pick.trades + ')</span></td>' +
        '<td>' + money(r.split.check.net) + ' <span class="sub">(' + r.split.check.trades + ')</span></td>' +
        '<td>' + (r.split.heldUp ? '<span class="job-ok">Held up</span>' : '<span class="job-bad">No</span>') + '</td>';
    };
    var html = '<table class="batch-list" style="margin:8px 0"><thead><tr><th></th><th>Run</th><th>Trades</th><th>First to last trade</th><th>Inside the dates?</th><th>Net after costs</th>' +
      (sp ? '<th>Pick period</th><th>Check period</th><th>Held up?</th>' : '') + '</tr></thead><tbody>' +
      j.runs.map(function (r) {
        return '<tr><td>' + icon[r.status] + '</td><td><b>' + esc(r.strategyName) + '</b> &middot; ' + esc(r.variation) + '</td>' +
          '<td>' + (r.status === 'done' ? r.trades.toLocaleString('en-US') : '<span class="sub">' + esc(r.status) + '</span>') + '</td>' +
          '<td class="mono">' + (r.first ? esc(r.first) + ' to ' + esc(r.last) : '') + '</td>' +
          '<td>' + (r.status === 'done' ? (r.insideWindow ? '<span class="job-ok">Yes</span>' : '<span class="job-bad">No</span>') : '') + '</td>' +
          '<td>' + (r.status === 'done' ? money(r.net) : '') + '</td>' + spCells(r) + '</tr>';
      }).join('') + '</tbody></table>';
    if (j.status === 'running') return html + '<div class="sub">Test dates for every run: ' + esc(j.window) + '</div>';
    var done = j.runs.filter(function (r) { return r.status === 'done'; });
    var allOk = done.length === j.runs.length && done.every(function (r) { return r.insideWindow; });
    if (j.status === 'stopped') {
      html += '<div class="job-bad" style="margin:6px 0">Stopped by you: ' + done.length + ' of ' + j.runs.length + ' runs finished and are saved in History.</div>';
    } else html += allOk
      ? '<div class="job-ok" style="margin:6px 0">All ' + done.length + ' runs finished and used the same test dates (' + esc(j.window) + '). Safe to compare.</div>'
      : '<div class="job-bad" style="margin:6px 0">' + (j.runs.length - done.length) + ' run(s) did not finish' +
        (done.some(function (r) { return !r.insideWindow; }) ? ', and some trades fell outside the dates' : '') + '. See the log below.</div>';
    html += splitSummaryHtml(j, done.filter(function (r) { return r.split; }));
    if (done.length >= 2) {
      html += '<button class="primary" onclick="compareBatch()">Compare these' + (done.length > cmpMax ? ' (first ' + cmpMax + ')' : '') + '</button>';
    }
    return html;
  }

  // Opens Compare with the finished batch runs ticked and compared.
  var lastBatchRuns = [];
  function compareBatch() {
    cmpPick = {};
    lastBatchRuns.filter(function (r) { return r.status === 'done'; }).slice(0, cmpMax).forEach(function (r) {
      cmpPick[r.strategy + '|' + r.id] = { strategy: r.strategy, id: r.id };
    });
    closeJob();                 // the progress box sits above every tab, so it hid the comparison
    showTab('compare');
    runCompare();
  }

  // ---------- Test dates (shared by Run backtest and Run several) ----------

  // The last dates you used, remembered in this browser so you do not retype them.
  function lastWindow() {
    try {
      var w = JSON.parse(localStorage.getItem('zayaWindow') || 'null');
      if (w) return w;
    } catch (e) { /* nothing saved, use the defaults */ }
    return { start: settingValue('START_DATE') || '', end: '' };
  }

  // Start and end date boxes, filled with the last dates used.
  function windowFieldsHtml() {
    var w = lastWindow();
    return '<div style="display:flex;gap:12px;margin:8px 0 12px">' +
      '<div style="flex:1"><label>Take trades from</label><input type="date" id="winStart" value="' + esc(w.start) + '"></div>' +
      '<div style="flex:1"><label>Up to and including</label><input type="date" id="winEnd" value="' + esc(w.end) + '"></div></div>' +
      '<div class="sub" style="margin:-6px 0 12px">Leave the end empty for the latest data. All price data is still loaded, ' +
      'so the EMAs and VWAP are the same whichever dates you pick; only the trades are limited to these dates.</div>';
  }

  // Reads the date boxes and remembers them for next time.
  function readWindow() {
    var w = { start: document.getElementById('winStart').value, end: document.getElementById('winEnd').value };
    try { localStorage.setItem('zayaWindow', JSON.stringify(w)); } catch (e) { /* not remembered, that is fine */ }
    return w;
  }

  // A run's test dates in words (runs from before dates could be picked used all data).
  function windowText(w) {
    if (!w || (!w.start && !w.end)) return 'all data';
    return (w.start || 'start of data') + ' to ' + (w.end || 'latest data');
  }

  // Suggests a run name: the active variation, plus the settings that
  // changed since that variation's last run ("first run" if it has none,
  // "rerun" if nothing changed).
  // Example: "Exit test: trail 1R, close 2R (5-min) - TRAIL_BY_R 1.5"
  function suggestRunName() {
    var name = D.variations ? D.variations.active : 'Run';
    // Newest run first. "(edited)" is dropped so edited runs still count.
    var last = D.history.runs.filter(function (r) {
      return r.settings && (r.variation || '').replace(' (edited)', '') === name;
    })[0];
    if (!last) return name + ' - first run';
    var changed = D.settings.filter(function (s) {
      return s.name in last.settings && JSON.stringify(last.settings[s.name]) !== JSON.stringify(s.value);
    });
    if (!changed.length) return name + ' - rerun';
    if (changed.length > 2) return name + ' - ' + changed.length + ' settings changed';
    return name + ' - ' + changed.map(function (s) { return s.name + ' ' + fmt(s.value); }).join(', ');
  }

  function settingValue(name) {
    var s = D.settings.filter(function (x) { return x.name === name; })[0];
    return s ? s.value : null;
  }

