  // Dashboard script, part 1 of 12 (setup header).
  // The server joins all parts in number order into ONE script (/app.js), so they share every name.
  // ---------- Setup ----------

  // The secret code from the address bar. Every button sends it.
  var TOKEN = new URLSearchParams(location.search).get('t') || '';
  // Which strategy the tabs show: "sd" (Supply & Demand) or "ema" (EMA Cross).
  var STRAT = 'sd';
  try { STRAT = localStorage.getItem('zayaStrategy') || 'sd'; } catch (e) { /* storage blocked: use default */ }
  var D = null;            // everything from the server (results, settings, history, git)
  var edits = {};          // settings changed on the page but not saved yet
  var charts = [];         // drawn charts, removed before redrawing
  var jobTimer = null;

  // One fixed color per symbol, so a symbol never changes color.
  var SERIES = ['--series-1', '--series-2', '--series-3', '--series-4'];
  var FIXED = { QQQ: 0, SPY: 1 };
  function symColor(sym) {
    var css = getComputedStyle(document.documentElement);
    var i = FIXED[sym];
    if (i === undefined) {
      // Other symbols get the next free colors in name order.
      var others = Object.keys(D.results.symbols).filter(function (s) { return FIXED[s] === undefined; }).sort();
      i = Math.min(2 + others.indexOf(sym), SERIES.length - 1);
    }
    return css.getPropertyValue(SERIES[i]).trim();
  }

  // Calls the server. Returns the reply, or throws its error message.
  function api(action, body) {
    return fetch('/api/' + action, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Token': TOKEN },
      body: JSON.stringify(Object.assign({ strategy: STRAT }, body || {}))
    }).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (data) {
        // 404 = the page has a button the running server does not know yet.
        if (r.status === 404) throw new Error('The dashboard was updated. Click Quit, then open Zaya from Spotlight again.');
        if (!r.ok) throw new Error(data.error || 'Something went wrong.');
        return data;
      });
    });
  }

  // Loads everything and redraws every tab.
  function load() {
    return api('load').then(function (data) {
      D = data;
      drawStrategySwitch();
      drawHeader();
      drawResults();
      fillSymbolFilter();
      drawTrades();
      drawSettings();
      drawVariations();
      drawHistory();
    }).catch(function (e) { showMsg('err', e.message); });
  }

  function refreshClick() { load().then(function () { showMsg('ok', 'Up to date.'); }); }

  // Switches tabs.
  function showTab(name) {
    document.querySelectorAll('nav button[data-tab]').forEach(function (b) {
      b.classList.toggle('on', b.dataset.tab === name);
      b.setAttribute('aria-selected', b.dataset.tab === name ? 'true' : 'false');
    });
    document.querySelectorAll('.tab').forEach(function (t) { t.classList.toggle('on', t.id === 'tab-' + name); });
    if (name === 'compare') drawCompareList();
    if (name === 'reports') drawReports();
    // Remembered for this browser tab only, so a refresh lands back here.
    try { sessionStorage.setItem('zayaTab', name); } catch (e) { /* not remembered, that is fine */ }
  }

  // ---------- Header ----------

  // The strategy buttons in the tab bar.
  function drawStrategySwitch() {
    var me = D.strategies.filter(function (x) { return x.key === D.strategy; })[0];
    document.getElementById('stratSwitch').innerHTML =
      '<button class="strat-btn" id="stratBtn" aria-haspopup="true" aria-expanded="false" onclick="toggleStrategyMenu(event)">' +
      'Strategy: <b>' + esc(me.name) + '</b> &#9662;</button>' +
      '<div class="strat-menu" id="stratMenu" role="menu" aria-label="Pick a strategy">' + D.strategies.map(function (x) {
        var on = x.key === D.strategy;
        return '<button role="menuitemradio" aria-checked="' + on + '" class="' + (on ? 'on' : '') + '" onclick="pickStrategy(\'' + x.key + '\')">' +
          esc(x.name) + '<span class="d">' + esc(x.detail) + '</span></button>';
      }).join('') +
      '<button role="menuitem" onclick="closeStrategyMenu(); renameStrategy()">&#9998; Rename this strategy</button></div>';
    document.getElementById('settingsFile').textContent = D.strategy === 'ema' ? 'backtest/ema_settings.py' : 'backtest/settings.py';
  }

  // Opens or closes the strategy menu.
  function toggleStrategyMenu(ev) {
    ev.stopPropagation();
    var menu = document.getElementById('stratMenu');
    var open = !menu.classList.contains('open');
    menu.classList.toggle('open', open);
    document.getElementById('stratBtn').setAttribute('aria-expanded', open ? 'true' : 'false');
    if (open) menu.querySelector('button').focus();   // keyboard users land in the menu
  }
  function closeStrategyMenu() {
    var menu = document.getElementById('stratMenu');
    if (!menu || !menu.classList.contains('open')) return;
    menu.classList.remove('open');
    document.getElementById('stratBtn').setAttribute('aria-expanded', 'false');
  }
  // Picking from the menu: close it, then switch.
  function pickStrategy(key) { closeStrategyMenu(); switchStrategy(key); }
  // Clicking anywhere else, or pressing Escape, closes the menu.
  document.addEventListener('click', function (ev) {
    if (!document.getElementById('stratSwitch').contains(ev.target)) closeStrategyMenu();
  });
  document.addEventListener('keydown', function (ev) {
    if (ev.key === 'Escape') { closeStrategyMenu(); }
  });

  // Shows a different strategy in every tab.
  function switchStrategy(key) {
    if (key === STRAT) return;
    if (Object.keys(edits).length && !confirm('You have unsaved settings changes. Switch anyway and drop them?')) return;
    edits = {};
    STRAT = key;
    try { localStorage.setItem('zayaStrategy', key); } catch (e) { /* not remembered, that is fine */ }
    document.getElementById('fSym').value = 'all';
    load();
  }

  function drawHeader() {
    var r = D.results, g = D.git;
    var parts = [];
    var me = D.strategies.filter(function (x) { return x.key === D.strategy; })[0];
    parts.push('<b title="' + esc(me.detail) + '">' + esc(me.name) + '</b>');
    parts.push(r.lastRun ? 'Last backtest: <b>' + esc(r.lastRun) + '</b>' : 'No backtest results yet');
    if (g.changes.length) parts.push('<b>' + g.changes.length + '</b> unsaved file change' + (g.changes.length === 1 ? '' : 's'));
    if (g.waiting > 0) parts.push('<b>' + g.waiting + '</b> save' + (g.waiting === 1 ? '' : 's') + ' not on GitHub yet');
    document.getElementById('subHead').innerHTML = parts.join(' &middot; ');

    var stars = r.trades.filter(function (t) { return t.star; }).length;
    var starPill = document.getElementById('starPill');
    starPill.textContent = stars ? '\u2605 ' + stars : '';
    starPill.title = stars + ' starred for mentor review';
    starPill.setAttribute('aria-label', starPill.title);
    starPill.style.display = stars ? '' : 'none';

    var h = D.history;
    var pill = document.getElementById('histPill');
    pill.textContent = h.runsThisWeek;
    pill.title = h.runsThisWeek + ' backtest run' + (h.runsThisWeek === 1 ? '' : 's') + ' in the last 7 days';
    pill.setAttribute('aria-label', pill.title);
    pill.className = 'pill' + (h.tweaksThisWeek >= h.warnAt ? ' hot' : '');
  }

