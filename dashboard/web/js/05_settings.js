  // Dashboard script, part 5 of 12 (settings).
  // The server joins all parts in number order into ONE script (/app.js), so they share every name.
  // ---------- Settings tab ----------

  // "TRADE_WINDOW_END" becomes "Trade window end".
  function niceName(n) {
    var s = n.toLowerCase().replace(/_/g, ' ');
    s = s.charAt(0).toUpperCase() + s.slice(1);
    // Keep short trading terms in capitals: BOS (break of structure), R, A+.
    return s.replace(/\bbos\b/i, 'BOS').replace(/ r$/, ' R').replace(/^A plus/, 'A+')
      .replace(/\b(qqq|mnq|ema|vwap)\b/gi, function (w) { return w.toUpperCase(); });
  }

  var setSearch = '';     // text in "Find a setting"
  var DOT = ' ' + String.fromCharCode(183) + ' ';   // middle dot between summary items

  // "Entry (How The Bot Gets In After A 9 Ema Crossover)" -> title "Entry",
  // note "How the bot gets in after a 9 EMA crossover".
  function sectionTitle(sec) {
    var fix = function (s) { return s.replace(/\b(ema|vwap|mnq|qqq|bos|ct)\b/gi, function (w) { return w.toUpperCase(); }); };
    var i = sec.indexOf(' (');
    if (i < 0) return { main: fix(sec), sub: '' };
    var sub = sec.slice(i + 2).replace(/\)$/, '').toLowerCase();
    sub = sub.replace(/^r\b/, 'R');
    return { main: fix(sec.slice(0, i)), sub: fix(sub.charAt(0).toUpperCase() + sub.slice(1)) };
  }

  // Strategy levers first, rarely-touched sections last. Unknown sections keep their file order.
  function sectionRank(main) {
    var m = main.toLowerCase(), order = ['entry', 'profit', 'exit', 'stop', 'target', 'safety', 'risk', 'limit', 'setup', 'indicator', 'trading hours', 'market', 'contract'];
    for (var i = 0; i < order.length; i++) if (m.indexOf(order[i]) >= 0) return i;
    return 9.5;
  }

  // A value as short text for the section summaries.
  function shortValue(s) {
    var v = s.name in edits ? edits[s.name] : s.value;
    if (s.type === 'bool') return v ? 'On' : 'Off';
    if (v == null || v === '') return 'empty';
    return Array.isArray(v) ? v.join(', ') : String(v);
  }

  // One setting: star (pin), name, help and its box. Gold edge = edited, not saved yet.
  function settingRow(s, showSection) {
    var pinned = D.pins.indexOf(s.name) >= 0;
    return '<div class="set-row' + (s.name in edits ? ' edited' : '') + '"><div><div class="name">' +
      '<button class="pin" onclick="togglePin(\'' + s.name + '\')" title="' + (pinned ? 'Unpin from Key settings' : 'Pin to Key settings') + '" aria-label="' +
      (pinned ? 'Unpin ' : 'Pin ') + esc(niceName(s.name)) + '">' + (pinned ? '&#9733;' : '&#9734;') + '</button>' + esc(niceName(s.name)) + '</div>' +
      '<div class="code">' + esc(s.name) + '</div>' +
      (showSection ? '<div class="code">in ' + esc(sectionTitle(s.section).main) + '</div>' : '') +
      '</div>' + helpBlock(s, showSection) + '<div>' + settingInput(s) + '</div></div>';
  }

  // Descriptions you opened, so they stay open when the list redraws (it redraws on every edit).
  var openHelp = {};

  // A setting's description behind a "Description" toggle. Closed by default; open in search
  // results so you can see why a setting matched. Empty div if the setting has no description.
  function helpBlock(s, showSection) {
    if (!s.help) return '<div></div>';
    var open = showSection || openHelp[s.name];
    return '<details class="help"' + (open ? ' open' : '') + ' ontoggle="openHelp[\'' + s.name + '\'] = this.open">' +
      '<summary>Description &#9662;</summary>' + esc(s.help) + '</details>';
  }

  function drawSettings() {
    D.pins = D.pins || [];       // an older server sends no pins
    var html = '';
    var q = setSearch.trim().toLowerCase();
    if (q) {
      // Find a setting: every match in one list, wherever it lives.
      var hits = D.settings.filter(function (s) {
        return (niceName(s.name) + ' ' + s.name + ' ' + s.help + ' ' + s.section).toLowerCase().indexOf(q) >= 0;
      });
      html = '<div class="card"><h2>Settings matching "' + esc(setSearch.trim()) + '" <span class="count">' + hits.length + '</span></h2>' +
        (hits.length ? hits.map(function (s) { return settingRow(s, true); }).join('') : '<div class="empty">No setting matches. Try another word.</div>') + '</div>';
      document.getElementById('settingsBody').innerHTML = html;
      drawSaveBar();
      return;
    }
    // 1. Key settings: the pinned ones, always open, in pin order.
    var pinned = D.pins.map(function (n) { return D.settings.filter(function (s) { return s.name === n; })[0]; }).filter(Boolean);
    // Collapsible like the sections; stays open if a pinned setting has unsaved changes.
    var keyChanged = pinned.filter(function (s) { return s.name in edits; }).length;
    var keyOpen = keyChanged > 0 || openSections()['__key'] !== false;     // open unless you closed it
    var keySummary = pinned.map(function (s) { return niceName(s.name) + ': ' + shortValue(s); }).join(DOT);
    html += '<details class="card set-sec key-card" data-sec="__key"' + (keyOpen ? ' open' : '') + '>' +
      '<summary><span>&#9733; Key settings <span class="sec-sub">pinned for testing &middot; click &#9733; to unpin, &#9734; on any setting below to pin it</span></span>' +
      '<span class="sec-sum">' + esc(keySummary) + '</span>' +
      (keyChanged ? '<span class="changed-badge">' + keyChanged + ' changed</span>' : '') + '</summary>' +
      (pinned.length ? pinned.map(function (s) { return settingRow(s, true); }).join('')
        : '<div class="empty">Nothing pinned yet. Click &#9734; next to any setting below to keep it here.</div>') + '</details>';
    // 2. All settings, by section (most-used first). Closed sections show their values.
    html += '<div class="all-head"><h2>All settings</h2><span class="count sub">' + D.settings.length + ' settings</span><span style="flex:1"></span>' +
      '<button class="small" onclick="setAllSections(true)">Open all</button><button class="small" onclick="setAllSections(false)">Close all</button>' +
      '<button class="small" onclick="doAction(\'openSettings\')">Open in VS Code</button></div>';
    var bySection = {}, order = [];
    D.settings.forEach(function (s) {
      if (!bySection[s.section]) { bySection[s.section] = []; order.push(s.section); }
      bySection[s.section].push(s);
    });
    var fileOrder = order.slice();
    order.sort(function (a, b) { return (sectionRank(sectionTitle(a).main) - sectionRank(sectionTitle(b).main)) || (fileOrder.indexOf(a) - fileOrder.indexOf(b)); });
    order.forEach(function (sec) {
      var list = bySection[sec], title = sectionTitle(sec);
      var changed = list.filter(function (s) { return s.name in edits; }).length;
      // A section with unsaved changes always stays open, so nothing is hidden by accident.
      var open = changed > 0 || openSections()[sec] === true;
      var summary = list.slice(0, 4).map(function (s) { return niceName(s.name) + ': ' + shortValue(s); }).join(DOT) +
        (list.length > 4 ? DOT + '+' + (list.length - 4) + ' more' : '');
      html += '<details class="card set-sec" data-sec="' + esc(sec) + '"' + (open ? ' open' : '') + '>' +
        '<summary><span>' + esc(title.main) + (title.sub ? ' <span class="sec-sub">' + esc(title.sub) + '</span>' : '') + '</span>' +
        '<span class="sec-sum">' + esc(summary) + '</span>' +
        (changed ? '<span class="changed-badge">' + changed + ' changed</span>' : '') + '</summary>' +
        list.map(function (s) { return settingRow(s, false); }).join('') + '</details>';
    });
    document.getElementById('settingsBody').innerHTML = html;
    // Remember each section's open/closed state when you click its title.
    document.querySelectorAll('#settingsBody details.set-sec').forEach(function (d) {
      d.addEventListener('toggle', function () {
        var st = openSections(); st[d.dataset.sec] = d.open; saveOpenSections(st);
      });
    });
    drawSaveBar();
  }

  // Find a setting box.
  function setSearchChanged(v) { setSearch = v; drawSettings(); }

  // Pins or unpins a setting (saved for this strategy), then redraws.
  function togglePin(name) {
    var pins = D.pins.slice(), i = pins.indexOf(name);
    if (i >= 0) pins.splice(i, 1); else pins.push(name);
    D.pins = pins;
    drawSettings();
    api('savePins', { pins: pins }).catch(function (e) { showMsg('err', e.message); load(); });
  }

  // The right kind of box for each setting.
  function settingInput(s) {
    var v = s.name in edits ? edits[s.name] : s.value;
    var ch = s.name in edits ? ' changed' : '';
    var on = 'data-name="' + s.name + '" onchange="settingChanged(this)"';
    if (s.type === 'bool') {
      return '<label class="toggle"><input type="checkbox" ' + on + (v ? ' checked' : '') + '> ' + (v ? 'On' : 'Off') + (ch ? ' <span class="sub">(changed)</span>' : '') + '</label>';
    }
    if (s.choices) {
      return '<select class="' + ch + '" ' + on + '>' + s.choices.map(function (c) { return '<option' + (c === v ? ' selected' : '') + '>' + esc(c) + '</option>'; }).join('') + '</select>';
    }
    if (s.type === 'int' || s.type === 'float') {
      return '<input type="number" class="' + ch + '" step="any" min="0" value="' + esc(v) + '" ' + on + '>';
    }
    if (s.type === 'list') {
      return '<input type="text" class="' + ch + '" value="' + esc(v.join(', ')) + '" ' + on + '><div class="sub">comma between symbols</div>';
    }
    return '<input type="text" class="' + ch + '" value="' + esc(v == null ? '' : v) + '" placeholder="' + (s.canBeEmpty ? 'empty = up to yesterday' : '') + '" ' + on + '>';
  }

  // Remembers an edit (not saved yet) and redraws.
  function settingChanged(el) {
    var s = D.settings.filter(function (x) { return x.name === el.dataset.name; })[0];
    var v;
    if (s.type === 'bool') v = el.checked;
    else if (s.type === 'int' || s.type === 'float') v = el.value === '' ? '' : Number(el.value);
    else if (s.type === 'list') v = el.value.split(',').map(function (x) { return x.trim().toUpperCase(); }).filter(Boolean);
    else v = el.value.trim() === '' && s.canBeEmpty ? null : el.value.trim();
    if (JSON.stringify(v) === JSON.stringify(s.value)) delete edits[s.name];
    else edits[s.name] = v;
    drawSettings();
  }

  // Which settings sections are open, remembered per strategy in this browser.
  // Every section starts closed until you open it.
  function openSections() {
    try { return JSON.parse(localStorage.getItem('zayaOpen-' + STRAT) || '{}'); } catch (e) { return {}; }
  }
  function saveOpenSections(st) {
    try { localStorage.setItem('zayaOpen-' + STRAT, JSON.stringify(st)); } catch (e) { /* not remembered, that is fine */ }
  }
  // Open all / Close all buttons.
  function setAllSections(open) {
    var st = {};
    document.querySelectorAll('#settingsBody details.set-sec').forEach(function (d) {
      if (d.dataset.sec === '__key') { st.__key = d.open; return; }     // Key settings keeps its own state
      d.open = open; st[d.dataset.sec] = open;
    });
    saveOpenSections(st);
  }

  function drawSaveBar() {
    var n = Object.keys(edits).length;
    var top = document.getElementById('saveSettingsTop');
    top.disabled = n === 0;
    top.textContent = n ? 'Save ' + n + ' setting' + (n === 1 ? '' : 's') : 'Save settings';
    document.getElementById('saveBar').classList.toggle('on', n > 0);
    document.getElementById('saveBarText').textContent = n + ' setting' + (n === 1 ? '' : 's') + ' changed, not saved yet';
  }

  function undoSettings() { edits = {}; drawSettings(); }

  function saveSettings() {
    api('saveSettings', { changes: edits }).then(function (d) {
      edits = {};
      showMsg('ok', d.message);
      return load();
    }).catch(function (e) { showMsg('err', e.message); });
  }

