  // Dashboard script, part 12 of 12 (helpers start).
  // The server joins all parts in number order into ONE script (/app.js), so they share every name.
  // ---------- Pop-up helpers ----------

  // wide = true for the big candle chart box.
  function openDialog(html, wide) {
    document.getElementById('dlg').classList.toggle('wide', !!wide);
    document.getElementById('dlgBody').innerHTML = html;
    // Show the Cmd + Enter shortcut on the pop-up's main button.
    var main = mainDialogButton();
    if (main) main.insertAdjacentHTML('beforeend', '<span class="kbd">&#8984;&#8629;</span>');
    document.getElementById('dlg').showModal();
    var first = document.querySelector('#dlgBody input[type=text]');
    if (first) first.focus();
  }
  function closeDialog() { document.getElementById('dlg').close(); }

  // The pop-up's main (dark/gold) button, the one Cmd + Enter presses.
  function mainDialogButton() {
    // Red (danger) buttons like Delete are left out on purpose: they need a real click.
    var all = document.querySelectorAll('#dlgBody .buttons button.primary:not(.danger)');
    return all.length ? all[all.length - 1] : null;
  }

  // Cmd + Enter (Ctrl + Enter on Windows) = press the main button:
  //   in a pop-up -> its main button (Save, Push, Run it, Star it...)
  //   on the Settings tab with changes -> Save settings
  // Pushing to GitHub still shows its "Push to GitHub?" box, so a push
  // takes two Cmd + Enters and can never happen from one stray keypress.
  document.addEventListener('keydown', function (ev) {
    if (ev.key !== 'Enter' || !(ev.metaKey || ev.ctrlKey)) return;
    if (document.getElementById('dlg').open) {
      var main = mainDialogButton();
      if (main && !main.disabled) { ev.preventDefault(); main.click(); }
      return;
    }
    if (document.getElementById('tab-settings').classList.contains('on')) {
      // A box only counts its new value once you leave it, so count it now.
      var box = document.activeElement;
      if (box && box.dataset && box.dataset.name) settingChanged(box);
      if (Object.keys(edits).length) { ev.preventDefault(); saveSettings(); }
    }
  });

  // Are-you-sure box. Cancel is focused, so Enter never confirms by accident.
  function confirmBox(title, html, okText, onOk) {
    openDialog('<h3>' + esc(title) + '</h3>' + html +
      '<div class="buttons"><button id="cancelBtn" onclick="closeDialog()">Cancel</button>' +
      '<button class="primary" id="okBtn">' + esc(okText) + '</button></div>');
    document.getElementById('cancelBtn').focus();
    document.getElementById('okBtn').onclick = function () { closeDialog(); onOk(); };
  }

  // ---------- Small helpers ----------

  // Message strip. Green ones hide after 6 seconds; others stay until closed.
  var msgTimer = null;
  function showMsg(kind, text) {
    var m = document.getElementById('msg');
    m.className = kind;
    m.innerHTML = '<span></span><button class="msg-x" title="Close" onclick="hideMsg()">&times;</button>';
    m.firstChild.textContent = text;
    clearTimeout(msgTimer);
    if (kind === 'ok') msgTimer = setTimeout(hideMsg, 6000);
  }
  function hideMsg() { clearTimeout(msgTimer); document.getElementById('msg').className = ''; }

  // +0.25 / -1.00 style numbers.
  // digits = how many decimals (2 unless given).
  function signed(n, digits) { n = Number(n); return (n > 0 ? '+' : '') + n.toFixed(digits == null ? 2 : digits); }
  // -$2,397.16 style money.
  function money(n) { return (n < 0 ? '-' : '') + '$' + Math.abs(n).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 }); }
  // $97,603 style money (no cents), for headlines.
  function money0(n) { return (n < 0 ? '-' : '') + '$' + Math.round(Math.abs(n)).toLocaleString('en-US'); }
  // A setting value as short text for the history list.
  function fmt(v) { return v == null ? 'empty' : Array.isArray(v) ? v.join(', ') : String(v); }
  // Makes any text safe to put inside the page.
  function esc(v) {
    return String(v == null ? '' : v).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }

  // Start.
  load().then(function () {
    // After a refresh, go back to the tab that was open (if it still exists).
    var tab = null;
    try { tab = sessionStorage.getItem('zayaTab'); } catch (e) { /* storage blocked: stay on Results */ }
    if (tab && document.getElementById('tab-' + tab)) showTab(tab);
    // A job may still be running from before a reload: pick it up.
    api('jobStatus').then(function (d) { if (d.job && d.job.status === 'running') startPolling(); });
  });
