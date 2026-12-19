  // Dashboard script, part 9 of 12 (history).
  // The server joins all parts in number order into ONE script (/app.js), so they share every name.
  // ---------- History tab ----------

  function drawHistory() {
    var h = D.history;
    histGroup = null;
    var html = tweakWarningHtml() + '<div class="card"><h2>Every backtest run <span class="count">' + h.runs.length + ' total &middot; ' +
      h.runsThisWeek + ' in the last 7 days (' + h.tweaksThisWeek + ' with setting changes)</span></h2>';
    if (!h.runs.length) {
      html += '<div class="empty">Runs started from this dashboard show up here, with the settings used and what changed.</div></div>';
      document.getElementById('historyBody').innerHTML = html;
      return;
    }
    html += '<div class="bar" style="padding:12px 18px;margin:0;border-bottom:1px solid var(--line)">' +
      '<span class="sub">Tick 2 to ' + cmpMax + ' runs to compare them quickly.</span><span class="spacer"></span>' +
      '<button id="histCmpBtn" onclick="compareFromHistory()" disabled>Compare selected</button></div>';
    // Filters: type to search, or narrow to one variation, one set of dates, or runs that made money.
    var uniq = function (list) { return list.filter(function (x, k, a) { return x && a.indexOf(x) === k; }).sort(); };
    var vars = uniq(h.runs.map(function (r) { return r.variation; }));
    var wins = uniq(h.runs.map(function (r) { return windowText(r.window); }));
    var opt = function (v, cur) { return '<option value="' + esc(v) + '"' + (v === cur ? ' selected' : '') + '>' + esc(v) + '</option>'; };
    html += '<div class="bar hist-filters" style="padding:10px 18px;margin:0;border-bottom:1px solid var(--line);gap:10px;flex-wrap:wrap">' +
      '<input type="search" id="hfText" placeholder="Search names and notes" value="' + esc(histFilter.text) + '" oninput="setHistFilter()" style="width:220px">' +
      '<select id="hfVar" onchange="setHistFilter()"><option value="">Every variation</option>' + vars.map(function (v) { return opt(v, histFilter.variation); }).join('') + '</select>' +
      '<select id="hfWin" onchange="setHistFilter()"><option value="">Any test dates</option>' + wins.map(function (v) { return opt(v, histFilter.window); }).join('') + '</select>' +
      '<label style="display:flex;gap:6px;align-items:center;margin:0"><input type="checkbox" id="hfWon" onchange="setHistFilter()"' + (histFilter.won ? ' checked' : '') + '> Made money only</label>' +
      '<span class="sub" id="hfCount"></span></div>';
    html += '<div class="scroll"><table class="htable"><colgroup><col style="width:44px"><col style="width:160px"><col><col style="width:250px">' +
      '<col style="width:220px"><col style="width:128px"></colgroup>' +
      '<thead><tr><th></th><th>When</th><th>Run</th><th>Results</th><th>Verdict</th><th></th></tr></thead><tbody>';
    h.runs.forEach(function (r, i) {
      // Short test dates for the row ("2016-2020"); the full dates are in the details.
      var full = windowText(r.window), yrs = full.match(/\d{4}(?=-\d\d-\d\d)/g);
      var short = yrs ? yrs[0] + (yrs[1] && yrs[1] !== yrs[0] ? '-' + yrs[1] : '') : full;
      // Results: one compact line per symbol, return colored by profit or loss.
      var res = Object.keys(r.results || {}).map(function (sym) {
        var s = r.results[sym];
        return '<div><span class="swatch" style="background:' + symColor(sym) + '"></span><b>' + esc(sym) + '</b> ' +
          s.trades + ' trades &middot; ' + s.winRate + '% won<br>' +
          '<span style="margin-left:16px">' + signed(s.avgR) + ' R avg &middot; </span>' +
          '<span class="' + (s.returnPct > 0 ? 'win' : s.returnPct < 0 ? 'loss' : '') + '">' + signed(s.returnPct, 1) + '%</span></div>';
      }).join('') || '<span class="sub">-</span>';
      // Verdict: colored dot + headline on one line (full text on hover); click for the write-up.
      var an = asAnalysis(r.analysis), v = an && an.verdict;
      var dot = v ? { bad: 'var(--red)', watch: '#D99A00', good: 'var(--green)' }[v.tone] || '#9A958C' : '#9A958C';
      var verdict = an ? '<button class="verdict-link" title="' + esc(v ? v.headline : '') + ' (click for the full write-up)" onclick="openRunAnalysis(' + i + ')">' +
        '<span class="dot" style="background:' + dot + '"></span><span class="clamp2">' + esc(v ? v.headline : 'Read the analysis') + '</span></button>' : '<span class="sub">-</span>';
      var pkgCount = (r.packages || []).length;
      var actions = '<td class="run-actions">' +
        (r.canPackage
          ? '<button class="small" title="Make a mentor package from this run" onclick="makePackage(\'' + esc(r.id) + '\')">&#128230;' + (pkgCount ? ' ' + pkgCount : '') + '</button>'
          : '<button class="small" disabled title="This run is from before runs were saved, so its trades are gone.">&#128230;</button>') +
        '<button class="small danger" title="Delete this run" onclick="deleteRun(' + i + ')">Delete</button></td>';
      var tick = '<td><input type="checkbox" class="hcmp" data-id="' + esc(r.id) + '" onchange="historyPickChanged(this)"' +
        (r.canPackage ? '' : ' disabled title="This run is from before runs were saved, so its trades are gone."') +
        ' aria-label="Pick this run to compare"></td>';
      // What the filters look at, kept on the row.
      var made = Object.keys(r.results || {}).some(function (sym) { return (r.results[sym].returnPct || 0) > 0; });
      var open = histOpen[r.id];
      html += '<tr class="hrow' + (open ? ' open' : '') + '" data-i="' + i + '" onclick="toggleRunDetails(this, event)" data-text="' +
        esc(((r.variation || '') + ' ' + (r.note || '') + ' ' + r.when).toLowerCase()) +
        '" data-var="' + esc(r.variation || '') + '" data-win="' + esc(full) + '" data-won="' + (made ? 1 : 0) + '">' +
        tick + '<td class="h-when" title="' + esc(r.when) + '"><span class="chev">&#9656;</span> ' + esc(shortWhen(r.when)) +
        '<div class="sub">' + esc(short) + (r.backfill ? ' &middot; <span title="Re-run of an earlier test, not counted as a tweak">back-filled</span>' : '') + '</div></td>' +
        '<td class="h-name">' + (r.variation ? '<div class="rname clamp2" title="' + esc(r.variation) + '">' + esc(r.variation) + '</div>' : '<span class="sub">No variation</span>') +
        '</td>' +
        '<td class="h-res">' + res + '</td><td class="h-verdict">' + verdict + '</td>' + actions + '</tr>';
      // Details row (hidden until the run is clicked): note, test dates, what changed, packages.
      var changed = Object.keys(r.changed || {}).map(function (k) {
        return '<span class="chg">' + esc(k) + ': ' + esc(fmt(r.changed[k][0])) + ' &rarr; ' + esc(fmt(r.changed[k][1])) + '</span>';
      }).join('') || '<span class="sub">' + (r.first ? 'First logged run' : 'No setting changes') + '</span>';
      var pkgs = (r.packages || []).map(function (p, j) {
        return '<div class="pkg-row" style="margin-top:0"><span>&#128230; ' + esc(p.name) + '</span>' +
          '<button class="small" onclick="openSavedPackage(' + i + ',' + j + ',\'pdf\')">Open PDF</button>' +
          '<button class="small" onclick="openSavedPackage(' + i + ',' + j + ',\'folder\')">Show in Finder</button></div>';
      }).join('') || '<span class="sub">None yet</span>';
      html += '<tr class="hdetail" data-for="' + i + '"' + (open ? '' : ' style="display:none"') + '><td colspan="6"><div class="hd-grid">' +
        '<b>Why</b><div>' + (esc(r.note) || '<span class="sub">No note</span>') + '</div>' +
        '<b>Test dates</b><div>' + esc(full) + '</div>' +
        '<b>What changed</b><div>' + changed + '</div>' +
        '<b>Packages</b><div>' + pkgs + '</div>' +
        (an ? '<b>Write-up</b><div><button class="small" onclick="openRunAnalysis(' + i + ')">Read the full write-up</button></div>' : '') +
        '</div></td></tr>';
    });
    document.getElementById('historyBody').innerHTML = html + '</tbody></table></div></div>';
    applyHistFilter();
  }

  // History: "2026-12-18 15:08" -> "Dec 18 15:08" (the year shows on hover).
  function shortWhen(w) {
    var d = new Date(String(w).slice(0, 10) + 'T12:00:00');
    if (isNaN(d)) return w;
    return d.toLocaleDateString('en-US', { month: 'short', day: 'numeric' }) + ' ' + String(w).slice(11, 16);
  }

  // History: runs whose details are open (kept while you switch tabs).
  var histOpen = {};

  // Opens or closes one run's details row. Clicks on buttons and tick boxes do their own job instead.
  function toggleRunDetails(row, e) {
    if (e && e.target.closest('button, input, a, select, label')) return;
    var i = row.dataset.i, det = histDetail(i);
    var open = !row.classList.contains('open');
    // Quick compare: if another run is already open, this one joins it (found before this row opens).
    var anchor = open && !histGroup ? histAnchor(i) : null;
    row.classList.toggle('open', open);
    if (det) det.style.display = open ? '' : 'none';
    histOpen[D.history.runs[i].id] = open;
    if (open && (histGroup || anchor != null)) {
      if (!histGroup) histGroup = { list: [anchor], moved: {} };
      dockRun(i);
    }
    if (!open && histGroup && histGroup.list.indexOf(i) >= 0) leaveGroup(i);
  }

  // Quick compare group: the open runs shown together, top to bottom, and which ones were moved up.
  // A moved run goes back to its own spot when you close it, or when it is the last one left open in the group.
  var histGroup = null;

  function histRow(i) { return document.querySelector('#historyBody tr.hrow[data-i="' + i + '"]'); }
  function histDetail(i) { return document.querySelector('#historyBody tr.hdetail[data-for="' + i + '"]'); }

  // The open, shown run a new one should join (the lowest one on screen).
  function histAnchor(i) {
    var found = null;
    document.querySelectorAll('#historyBody tr.hrow.open').forEach(function (r) {
      if (r.dataset.i !== i && r.style.display !== 'none') found = r.dataset.i;
    });
    return found;
  }

  // Moves a run (and its details) to just under the last run in the group.
  function dockRun(i) {
    var g = histGroup, last = g.list[g.list.length - 1];
    histDetail(last).after(histRow(i), histDetail(i));
    g.list.push(i);
    g.moved[i] = true;
    histRow(i).classList.add('docked');
    followRun(i);
  }

  // Scrolls so this run sits near the top of the screen, with a little of the run above still showing.
  // If the run is already on screen (like one right under the open run), the screen does not move.
  function followRun(i) {
    var y = histRow(i).getBoundingClientRect().top;
    if (y >= 0 && y <= window.innerHeight - 120) return;
    var top = y + window.scrollY - 90;
    window.scrollTo({ top: Math.max(0, top), behavior: 'smooth' });
  }

  // A run closed: it leaves the group (going home if it was moved). The others stay together,
  // unless only one is left, which then goes home too (and stays open).
  function leaveGroup(i) {
    var g = histGroup;
    g.list.splice(g.list.indexOf(i), 1);
    if (g.moved[i]) sendRunHome(i);
    if (g.list.length <= 1) {
      // The last one left goes home still open, and the screen follows it there.
      if (g.list.length && g.moved[g.list[0]]) { sendRunHome(g.list[0]); followRun(g.list[0]); }
      histGroup = null;
    }
  }

  // Puts a moved run back in its own spot in the list (it stays open or closed as it is).
  function sendRunHome(i) {
    var row = histRow(i), det = histDetail(i), n = Number(i), next = null;
    var moved = histGroup ? histGroup.moved : {};
    delete moved[i];
    row.classList.remove('docked');
    // Runs that were not moved are still in list order: go in front of the first one after this run.
    document.querySelectorAll('#historyBody tr.hrow').forEach(function (r) {
      if (!next && Number(r.dataset.i) > n && !moved[r.dataset.i]) next = r;
    });
    if (next) next.before(row, det); else row.parentNode.append(row, det);
  }

  // Sends every moved run home and ends the group (used before filtering).
  function endGroup() {
    if (!histGroup) return;
    Object.keys(histGroup.moved).forEach(sendRunHome);
    histGroup = null;
  }

  // History filters, kept while you switch tabs (not saved between visits).
  var histFilter = { text: '', variation: '', window: '', won: false };

  function setHistFilter() {
    histFilter = { text: document.getElementById('hfText').value, variation: document.getElementById('hfVar').value,
                   window: document.getElementById('hfWin').value, won: document.getElementById('hfWon').checked };
    applyHistFilter();
  }

  // Hides the rows that do not match and says how many are shown.
  function applyHistFilter() {
    endGroup();
    var rows = document.querySelectorAll('#historyBody tr.hrow'), shown = 0, f = histFilter;
    var words = f.text.toLowerCase().split(/\s+/).filter(Boolean);
    rows.forEach(function (tr) {
      var ok = words.every(function (w) { return tr.dataset.text.indexOf(w) >= 0; }) &&
        (!f.variation || tr.dataset.var === f.variation) && (!f.window || tr.dataset.win === f.window) &&
        (!f.won || tr.dataset.won === '1');
      tr.style.display = ok ? '' : 'none';
      // Its details row follows the run: hidden when filtered out, shown again only if it was open.
      var det = document.querySelector('#historyBody tr.hdetail[data-for="' + tr.dataset.i + '"]');
      if (det) det.style.display = ok && tr.classList.contains('open') ? '' : 'none';
      if (ok) shown++;
    });
    var c = document.getElementById('hfCount');
    if (c) c.textContent = shown === rows.length ? '' : 'Showing ' + shown + ' of ' + rows.length;
  }

  // History: enables "Compare selected" for 2 to 4 ticked runs.
  function historyPickChanged(box) {
    var ticked = document.querySelectorAll('#historyBody input.hcmp:checked');
    if (ticked.length > cmpMax) {
      box.checked = false;
      showMsg('info', 'You can compare up to ' + cmpMax + ' runs at once.');
      ticked = document.querySelectorAll('#historyBody input.hcmp:checked');
    }
    var b = document.getElementById('histCmpBtn');
    b.disabled = ticked.length < 2;
    b.textContent = ticked.length >= 2 ? 'Compare ' + ticked.length + ' runs' : 'Compare selected';
  }

  // History: jumps to the Compare tab with the ticked runs and compares them.
  function compareFromHistory() {
    cmpPick = {};
    document.querySelectorAll('#historyBody input.hcmp:checked').forEach(function (box) {
      cmpPick[D.strategy + '|' + box.dataset.id] = { strategy: D.strategy, id: box.dataset.id };
    });
    showTab('compare');      // lists every run with these ones ticked
    runCompare();
  }

  // History: open a package made from a past run.
  function openSavedPackage(i, j, which) {
    var p = D.history.runs[i].packages[j];
    api('openPackage', { which: which, pdf: p.pdf }).catch(function (e) { showMsg('err', e.message); });
  }

  // History: delete one run, after a clear "are you sure".
  function deleteRun(i) {
    var r = D.history.runs[i];
    openDialog('<h3>Delete this backtest run?</h3>' +
      '<p>The run on <b>' + esc(r.when) + '</b>' + (r.note ? ' (' + esc(r.note) + ')' : '') + ' will be removed from History, ' +
      'along with its saved trades. Packages you already made from it are kept.</p>' +
      '<p><b>This cannot be undone.</b> Your current results and settings are not changed.</p>' +
      '<div class="buttons"><button id="cancelBtn" onclick="closeDialog()">Cancel</button>' +
      '<button class="primary danger" id="delBtn">Delete run</button></div>');
    document.getElementById('cancelBtn').focus();
    document.getElementById('delBtn').onclick = function () {
      closeDialog();
      api('deleteRun', { run: r.id }).then(function (d) { showMsg('ok', d.message); load(); })
        .catch(function (e) { showMsg('err', e.message); });
    };
  }

