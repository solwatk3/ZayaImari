  // Dashboard script, part 6 of 12 (variations).
  // The server joins all parts in number order into ONE script (/app.js), so they share every name.
  // ---------- Variations (named sets of settings) ----------

  // Fills the Variation menu and warns if the settings file drifted from it.
  function drawVariations() {
    var v = D.variations;
    // An older server (started before groups existed) sends no groups: show one plain list and ask for a restart.
    if (!v.groupOrder) {
      v.groupOrder = ['All variations']; v.groups = {}; v.archived = []; v.notes = v.notes || {};
      v.names.forEach(function (n) { v.groups[n] = 'All variations'; });
      showMsg('info', 'The dashboard was updated. Click Quit, then open Zaya from Spotlight again to see groups.');
    }
    // One heading per group (in group order). Archived variations are hidden unless active.
    document.getElementById('varPick').innerHTML = v.groupOrder.map(function (g) {
      var names = v.names.filter(function (n) { return v.groups[n] === g && (v.archived.indexOf(n) < 0 || n === v.active); });
      if (!names.length) return '';
      return '<optgroup label="' + esc(g) + '">' + names.map(function (n) {
        return '<option value="' + esc(n) + '"' + (n === v.active ? ' selected' : '') + '>' + esc(n) + '</option>';
      }).join('') + '</optgroup>';
    }).join('');
    document.getElementById('varNote').innerHTML = v.differs.length
      ? '<b style="color:var(--red)">The settings file no longer matches this variation (' + esc(v.differs.join(', ')) + ').</b>' : '';
  }

  // Switches to another variation (asks first if there are unsaved edits).
  function chooseVariation(name) {
    if (Object.keys(edits).length && !confirm('You have unsaved settings changes. Switch anyway and drop them?')) {
      document.getElementById('varPick').value = D.variations.active;   // put the menu back
      return;
    }
    api('chooseVariation', { name: name }).then(function (d) {
      edits = {};
      showMsg('ok', d.message);
      return load();
    }).catch(function (e) { showMsg('err', e.message); load(); });
  }

  // Saves the current settings (plus any unsaved edits) as a new named variation.
  function saveVariationAs() {
    var n = Object.keys(edits).length;
    openDialog('<h3>Save as a new variation</h3>' +
      '<p>Saves every current setting' + (n ? ', including your <b>' + n + ' unsaved change' + (n === 1 ? '' : 's') + '</b>,' : '') +
      ' under a new name and makes it the active variation. "' + esc(D.variations.active) + '" stays as it was.</p>' +
      '<label>Name</label><input type="text" id="varName" maxlength="40" placeholder="e.g. Trail from 1R, no target">' +
      groupPickerHtml(D.variations.groups[D.variations.active]) +
      '<div class="buttons"><button onclick="closeDialog()">Cancel</button><button class="primary" id="varOk">Save variation</button></div>');
    document.getElementById('varOk').onclick = function () {
      var name = document.getElementById('varName').value, group = readGroupPicker();
      if (!group) { showMsg('info', 'Type a name for the new group.'); return; }
      closeDialog();
      api('saveVariationAs', { name: name, changes: edits, group: group }).then(function (d) {
        edits = {};
        showMsg('ok', d.message);
        return load();
      }).catch(function (e) { showMsg('err', e.message); });
    };
  }

  // Renames the variation picked in the menu. Past runs in History follow the new name.
  function renameVariation(which, thenBrowse) {
    var old = which || D.variations.active;
    openDialog('<h3>Rename this variation</h3>' +
      '<label>New name for "' + esc(old) + '"</label><input type="text" id="varNewName" maxlength="40" value="' + esc(old) + '">' +
      '<p class="sub">Past runs in History, Compare and the run list switch to the new name. Packages you already made keep the old one.</p>' +
      '<div class="buttons"><button onclick="closeDialog()">Cancel</button><button class="primary" id="varRenOk">Rename</button></div>');
    document.getElementById('varNewName').select();
    document.getElementById('varRenOk').onclick = function () {
      var name = document.getElementById('varNewName').value;
      closeDialog();
      api('renameVariation', { old: old, name: name }).then(function (d) {
        showMsg('ok', d.message);
        return load().then(function () { if (thenBrowse) openVariationBrowser(); });
      }).catch(function (e) { showMsg('err', e.message); });
    };
  }

  // ---------- Organizing variations (groups, Browse panel, archive) ----------

  // Group drop-down for dialogs: existing groups plus "New group...".
  function groupPickerHtml(current) {
    var groups = D.variations.groupOrder.filter(function (g) { return g !== 'Ungrouped'; });
    return '<label>Group</label><select id="grpPick" onchange="document.getElementById(\'grpNewBox\').style.display = this.value === \'__new\' ? \'\' : \'none\'">' +
      groups.map(function (g) { return '<option' + (g === current ? ' selected' : '') + '>' + esc(g) + '</option>'; }).join('') +
      '<option value="Ungrouped"' + (current === 'Ungrouped' || !groups.length ? ' selected' : '') + '>Ungrouped</option>' +
      '<option value="__new">New group...</option></select>' +
      '<div id="grpNewBox" style="display:none;margin-top:6px"><input type="text" id="grpNew" maxlength="40" placeholder="e.g. Time-of-day tests (Dec 15)"></div>';
  }
  function readGroupPicker() {
    var v = document.getElementById('grpPick').value;
    return v === '__new' ? document.getElementById('grpNew').value.trim() : v;
  }

  var vbSearch = '', vbShowArchived = false;
  var vbSort = 'group', vbKeepGroups = true;   // remembered while the page is open
  var vbStats = null;                          // each variation's latest run (from the server)

  // The Browse panel: every variation by group, with what makes it different,
  // when it was made and how its latest run did. Sortable.
  function openVariationBrowser() {
    var sorts = [['group', 'Group order'], ['newest', 'Newest first'], ['oldest', 'Oldest first'], ['profit', 'Most profitable (latest run)'],
                 ['pf', 'Best profit factor'], ['dd', 'Smallest drawdown'], ['name', 'Name A-Z']];
    openDialog('<h3>Variations: ' + esc(D.strategies.filter(function (x) { return x.key === D.strategy; })[0].name) + '</h3>' +
      '<div style="display:flex;gap:10px;align-items:center;margin-bottom:8px;flex-wrap:wrap">' +
      '<input type="text" id="vbSearchBox" placeholder="Search names, groups or settings" value="' + esc(vbSearch) + '" style="flex:1;min-width:220px">' +
      '<select id="vbSortBox">' + sorts.map(function (s) { return '<option value="' + s[0] + '"' + (s[0] === vbSort ? ' selected' : '') + '>Sort: ' + s[1] + '</option>'; }).join('') + '</select>' +
      '<button onclick="createGroup()">+ New group</button></div>' +
      '<div style="display:flex;gap:16px;margin-bottom:10px">' +
      '<label class="sub"><input type="checkbox" id="vbKeep"' + (vbKeepGroups ? ' checked' : '') + '> Keep groups</label>' +
      '<label class="sub"><input type="checkbox" id="vbArch"' + (vbShowArchived ? ' checked' : '') + '> Show archived</label></div>' +
      '<div id="vbWarn"></div><div id="vbList" style="max-height:58vh;overflow:auto"></div>' +
      '<div class="buttons"><button onclick="closeDialog()">Close</button></div>', true);
    var box = document.getElementById('vbSearchBox');
    box.addEventListener('input', function () { vbSearch = box.value; drawVariationList(); });
    document.getElementById('vbSortBox').addEventListener('change', function (e) { vbSort = e.target.value; drawVariationList(); });
    document.getElementById('vbKeep').addEventListener('change', function (e) { vbKeepGroups = e.target.checked; drawVariationList(); });
    document.getElementById('vbArch').addEventListener('change', function (e) { vbShowArchived = e.target.checked; drawVariationList(); });
    drawVariationList();
    box.focus();
    // Latest-run results load in the background (a second or two the first time).
    api('variationStats').then(function (d) { vbStats = d; if (document.getElementById('vbList')) drawVariationList(); })
      .catch(function (e) { showMsg('err', e.message); });
  }

  // "2026-12-11 11:27" -> "Dec 11, 2026 11:27" (date only when no time was saved).
  function niceDate(s) {
    if (!s) return 'unknown';
    var d = new Date(s.slice(0, 10) + 'T12:00:00');
    var day = d.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
    return s.length > 10 ? day + ' ' + s.slice(11, 16) : day;
  }

  // Sorting: returns a compare function for the chosen sort. Missing values go last.
  function variationSorter() {
    var v = D.variations, st = (vbStats && vbStats.stats) || {};
    var num = function (n, f) { var x = st[n]; return x ? f(x) : null; };
    var by = function (get, desc) {
      return function (a, b) {
        var x = get(a), y = get(b);
        if (x === null && y === null) return v.names.indexOf(a) - v.names.indexOf(b);
        if (x === null) return 1;
        if (y === null) return -1;
        if (x === y) return v.names.indexOf(a) - v.names.indexOf(b);
        return (x < y ? -1 : 1) * (desc ? -1 : 1);
      };
    };
    var created = function (n) { return v.created[n] || null; };
    return {
      group: function (a, b) { return v.names.indexOf(a) - v.names.indexOf(b); },
      newest: by(created, true), oldest: by(created, false),
      profit: by(function (n) { return num(n, function (x) { return x.net; }); }, true),
      pf: by(function (n) { return num(n, function (x) { return x.profitFactor; }); }, true),
      dd: by(function (n) { return num(n, function (x) { return x.drawdown; }); }, false),
      name: function (a, b) { return a.localeCompare(b); }
    }[vbSort];
  }

  // One variation's row.
  function variationRowHtml(n, showGroup) {
    var v = D.variations, arch = v.archived.indexOf(n) >= 0, active = n === v.active, j = esc(JSON.stringify(n));
    var s = vbStats ? vbStats.stats[n] : undefined;
    var run = s === undefined ? 'Loading latest run...' : s === null ? 'Not run yet (or its trades were not saved)'
      : 'Last run ' + niceDate(s.when) + ' (dates: ' + s.window + '): <b style="color:' + (s.net > 0 ? 'var(--green)' : 'var(--red)') + '">' +
        money(s.net) + (s.returnPct == null ? '' : ' (' + (s.returnPct > 0 ? '+' : '') + s.returnPct.toFixed(1) + '%)') + '</b> &middot; PF ' + (s.profitFactor == null ? '-' : s.profitFactor.toFixed(2)) + ' &middot; drawdown ' +
        money(s.drawdown) + ' (' + s.drawdownPct.toFixed(0) + '%) &middot; ' + s.trades.toLocaleString('en-US') + ' trades' + (s.edited ? ' (settings were edited)' : '');
    return '<div class="vb-row' + (arch ? ' archived' : '') + '"><div class="vb-name"><b>' + esc(n) + '</b>' +
      (active ? '<span class="vb-active">active</span>' : '') + (arch ? ' <span class="sub">(archived)</span>' : '') +
      (showGroup ? ' <span class="var-tag">' + esc(v.groups[n]) + '</span>' : '') +
      '<div class="vb-note">' + esc(v.notes[n] || '') + '</div>' +
      '<div class="vb-note">Created ' + esc(niceDate(v.created[n])) + ' &middot; ' + run + '</div></div>' +
      (active ? '' : '<button class="small primary" onclick="closeDialog(); chooseVariation(' + j + ')">Use</button>') +
      '<button class="small" onclick="renameVariation(' + j + ', true)">Rename</button>' +
      '<button class="small" onclick="moveVariation(' + j + ')">Move</button>' +
      (active ? '' : '<button class="small" onclick="archiveVariation(' + j + ', ' + (!arch) + ')">' + (arch ? 'Bring back' : 'Archive') + '</button>') +
      (active ? '' : '<button class="small danger" onclick="deleteVariationNamed(' + j + ')">Delete</button>') +
      '</div>';
  }

  // Deletes one variation from Browse, after a clear "are you sure".
  function deleteVariationNamed(name) {
    openDialog('<h3>Delete "' + esc(name) + '"?</h3>' +
      '<p>Its saved settings are removed. Past runs in History and your current settings are not changed. ' +
      'If you only want it out of the way, Archive it instead (nothing is lost).</p>' +
      '<div class="buttons"><button id="cancelBtn" onclick="openVariationBrowser()">Cancel</button>' +
      '<button class="primary danger" id="delVarOk">Delete variation</button></div>');
    document.getElementById('cancelBtn').focus();
    document.getElementById('delVarOk').onclick = function () {
      api('deleteVariation', { name: name }).then(function (d) {
        showMsg('ok', d.message); return load().then(openVariationBrowser);
      }).catch(function (e) { showMsg('err', e.message); });
    };
  }

  function drawVariationList() {
    var v = D.variations, q = vbSearch.trim().toLowerCase();
    var shown = v.names.filter(function (n) {
      var arch = v.archived.indexOf(n) >= 0;
      return (vbShowArchived || !arch || n === v.active) &&
        (!q || n.toLowerCase().indexOf(q) >= 0 || (v.notes[n] || '').toLowerCase().indexOf(q) >= 0 || v.groups[n].toLowerCase().indexOf(q) >= 0);
    }).sort(variationSorter());
    // Warn when a results-based sort compares runs made on different dates.
    var perf = ['profit', 'pf', 'dd'].indexOf(vbSort) >= 0;
    document.getElementById('vbWarn').innerHTML = perf && vbStats && !vbStats.sameWindow
      ? '<div class="warnbox" style="margin:0 0 10px">These latest runs used <b>different test dates</b>, so this ranking is not apples to apples. ' +
        'Run them together with Run several for a fair ranking.</div>' : '';
    var html;
    if (vbKeepGroups) {
      html = v.groupOrder.map(function (g) {
        var names = shown.filter(function (n) { return v.groups[n] === g; });
        var total = v.names.filter(function (n) { return v.groups[n] === g; }).length;
        var jg = esc(JSON.stringify(g));
        if (!names.length && (q || total)) return '';     // hide groups with no matches (empty groups still show)
        return '<details class="vb-group" open><summary>' + esc(g) + ' <span class="count sub">' + names.length + '</span>' + overfitTag(v, g) + '<span class="spacer"></span>' +
          (g !== 'Ungrouped' ? '<button class="small" onclick="event.preventDefault(); renameGroup(' + jg + ')">Rename group</button>' : '') +
          (!total && g !== 'Ungrouped' ? '<button class="small danger" onclick="event.preventDefault(); deleteGroup(' + jg + ')">Delete group</button>' : '') +
          '</summary>' + (names.length ? names.map(function (n) { return variationRowHtml(n, false); }).join('')
            : '<div class="vb-row"><span class="sub">No variations yet. Use Move on a variation, or pick this group when you Save as new variation.</span></div>') +
          '</details>';
      }).join('');
    } else {
      html = shown.length ? '<div class="vb-group">' + shown.map(function (n) { return variationRowHtml(n, true); }).join('') + '</div>' : '';
    }
    document.getElementById('vbList').innerHTML = html || '<div class="empty">No variations match.</div>';
  }

  // Overfitting counter for a group: how many of its variations were run on
  // the same test dates. Over 5 gets a warning, because the more you try on
  // the same data, the more likely the best result is luck.
  function overfitTag(v, g) {
    var t = (v.groupTests || {})[g];
    if (!t || t.count < 2) return '';
    var tip = t.count + ' variations of this group were tested on ' + t.dates + '. The more you try on the same dates, ' +
      'the more likely the best one only looks good by luck. Confirm a winner on dates it was not picked on (pick-then-check).';
    return t.warn ? ' <span class="overfit warn" title="' + esc(tip) + '">&#9888; ' + t.count + ' tried on the same dates</span>'
      : ' <span class="overfit sub" title="' + esc(tip) + '">' + t.count + ' tried on the same dates</span>';
  }

  // Makes a new, empty group, then reopens Browse.
  function createGroup() {
    openDialog('<h3>New group</h3><label>Group name</label>' +
      '<input type="text" id="grpMake" maxlength="40" placeholder="e.g. Time-of-day tests (Dec 15)">' +
      '<p class="sub">It starts empty. Use Move on a variation, or pick it when you Save as new variation.</p>' +
      '<div class="buttons"><button onclick="openVariationBrowser()">Cancel</button><button class="primary" id="grpMakeOk">Make group</button></div>');
    document.getElementById('grpMakeOk').onclick = function () {
      api('createGroup', { name: document.getElementById('grpMake').value }).then(function (d) {
        showMsg('ok', d.message); return load().then(openVariationBrowser);
      }).catch(function (e) { showMsg('err', e.message); });
    };
  }

  // Deletes an empty group (the server refuses if it has variations), then reopens Browse.
  function deleteGroup(name) {
    api('deleteGroup', { name: name }).then(function (d) {
      showMsg('ok', d.message); return load().then(openVariationBrowser);
    }).catch(function (e) { showMsg('err', e.message); });
  }

  // Moves a variation to another group (or a new one), then reopens Browse.
  function moveVariation(name) {
    openDialog('<h3>Move "' + esc(name) + '"</h3>' + groupPickerHtml(D.variations.groups[name]) +
      '<p class="sub">Only its group changes. Its settings and past runs stay the same.</p>' +
      '<div class="buttons"><button onclick="openVariationBrowser()">Cancel</button><button class="primary" id="mvOk">Move</button></div>');
    document.getElementById('mvOk').onclick = function () {
      var group = readGroupPicker();
      if (!group) { showMsg('info', 'Type a name for the new group.'); return; }
      api('moveVariation', { name: name, group: group }).then(function (d) {
        showMsg('ok', d.message); return load().then(openVariationBrowser);
      }).catch(function (e) { showMsg('err', e.message); });
    };
  }

  // Renames a group, then reopens Browse.
  function renameGroup(old) {
    openDialog('<h3>Rename the group "' + esc(old) + '"</h3>' +
      '<label>New name</label><input type="text" id="grpRen" maxlength="40" value="' + esc(old) + '">' +
      '<div class="buttons"><button onclick="openVariationBrowser()">Cancel</button><button class="primary" id="grpRenOk">Rename</button></div>');
    document.getElementById('grpRen').select();
    document.getElementById('grpRenOk').onclick = function () {
      api('renameGroup', { old: old, name: document.getElementById('grpRen').value }).then(function (d) {
        showMsg('ok', d.message); return load().then(openVariationBrowser);
      }).catch(function (e) { showMsg('err', e.message); });
    };
  }

  // Archives a variation (hides it from the menu, nothing deleted) or brings it back.
  function archiveVariation(name, archive) {
    api('archiveVariation', { name: name, archive: archive }).then(function (d) {
      showMsg('ok', d.message); return load().then(openVariationBrowser);
    }).catch(function (e) { showMsg('err', e.message); });
  }

  // Renames the strategy on screen. Only the name shown changes.
  function renameStrategy() {
    var me = D.strategies.filter(function (x) { return x.key === D.strategy; })[0];
    openDialog('<h3>Rename this strategy</h3>' +
      '<label>New name for "' + esc(me.name) + '"</label><input type="text" id="stratNewName" maxlength="40" value="' + esc(me.name) + '">' +
      '<p class="sub">Only the name shown in the dashboard and in new packages changes. Its code, settings file and ' +
      'package folder (mentor-packages/' + esc(me.folder) + '/) stay the same.</p>' +
      '<div class="buttons"><button onclick="closeDialog()">Cancel</button><button class="primary" id="stratRenOk">Rename</button></div>');
    document.getElementById('stratNewName').select();
    document.getElementById('stratRenOk').onclick = function () {
      var name = document.getElementById('stratNewName').value;
      closeDialog();
      api('renameStrategy', { name: name }).then(function (d) { showMsg('ok', d.message); load(); })
        .catch(function (e) { showMsg('err', e.message); });
    };
  }

  // Deletes one variation (not the active one), after an "are you sure".
  function deleteVariation() {
    var others = D.variations.names.filter(function (n) { return n !== D.variations.active; });
    if (!others.length) { showMsg('info', 'This is the only variation, so there is nothing to delete.'); return; }
    openDialog('<h3>Delete a variation?</h3>' +
      '<label>Which one</label><select id="varDel">' + others.map(function (n) { return '<option>' + esc(n) + '</option>'; }).join('') + '</select>' +
      '<p>Only the saved settings are removed. Past runs in History, and your current settings, are not changed. ' +
      'The active variation ("' + esc(D.variations.active) + '") cannot be deleted.</p>' +
      '<div class="buttons"><button id="cancelBtn" onclick="closeDialog()">Cancel</button>' +
      '<button class="primary danger" id="varDelOk">Delete variation</button></div>');
    document.getElementById('cancelBtn').focus();
    document.getElementById('varDelOk').onclick = function () {
      var name = document.getElementById('varDel').value;
      closeDialog();
      api('deleteVariation', { name: name }).then(function (d) { showMsg('ok', d.message); load(); })
        .catch(function (e) { showMsg('err', e.message); });
    };
  }

