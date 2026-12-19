  // Dashboard script, part 11 of 12 (git jobs quit).
  // The server joins all parts in number order into ONE script (/app.js), so they share every name.
  // ---------- Save to GitHub ----------

  function openSave() {
    var g = D.git;
    if (!g.changes.length) {
      openDialog('<h3>Save to GitHub</h3><p>Nothing new to save.</p><p class="sub">Last save: ' + esc(g.lastMessage) + ' (' + esc(g.lastWhen) + ')</p>' +
        '<div class="buttons"><button class="primary" onclick="closeDialog()">OK</button></div>');
      return;
    }
    openDialog('<h3>Save to GitHub</h3>' +
      '<p class="sub">Last save: ' + esc(g.lastMessage) + ' (' + esc(g.lastWhen) + ')</p>' +
      '<label>Files that changed</label><pre>' + esc(g.changes.join('\n')) + '</pre>' +
      '<label>Short message</label><input type="text" id="gMsg" maxlength="100" placeholder="e.g. Try first hour only">' +
      '<label>Description (optional)</label><textarea id="gDesc" placeholder="What changed and why"></textarea>' +
      '<label class="check"><input type="checkbox" id="gPush"> Also push to GitHub</label>' +
      '<div class="hint">Unticked = saved on this Mac only. You can push later.</div>' +
      '<div class="buttons"><button onclick="closeDialog()">Cancel</button><button class="primary" id="gOk">Save</button></div>');
    var push = document.getElementById('gPush'), ok = document.getElementById('gOk');
    push.onchange = function () { ok.textContent = push.checked ? 'Save and push' : 'Save'; };
    ok.onclick = function () {
      var body = { message: document.getElementById('gMsg').value, description: document.getElementById('gDesc').value, push: push.checked };
      if (!body.message.trim()) { document.getElementById('gMsg').focus(); return; }
      closeDialog();
      var go = function () { api('gitSave', body).then(startPolling).catch(function (e) { showMsg('err', e.message); }); };
      if (body.push) confirmBox('Push to GitHub?', '<p>This sends your save to github.com/solwatk3/ZayaImari. Your .env keys are never included.</p>', 'Push', go);
      else go();
    };
  }

  // ---------- Job progress ----------

  function startPolling() {
    document.getElementById('runBtn').disabled = document.getElementById('batchBtn').disabled = true;
    clearTimeout(jobTimer);
    pollJob();
  }

  function pollJob() {
    api('jobStatus').then(function (d) {
      var j = d.job;
      if (!j) return;
      showJob(j);
      if (j.status === 'running') { jobTimer = setTimeout(pollJob, 1000); return; }
      document.getElementById('runBtn').disabled = document.getElementById('batchBtn').disabled = false;
      load().then(function () {
        if (j.title === 'Automatic checks' && D.checks) {
          // Say how the checks went, not just whether the job finished.
          var c = D.checks;
          showMsg(c.passed === c.total ? 'ok' : 'err', c.passed === c.total ? 'All ' + c.total + ' automatic checks passed.' :
            (c.total - c.passed) + ' of ' + c.total + ' automatic checks failed. See the log below.');
        } else if (j.status === 'stopped') {
          showMsg('info', j.title + ' stopped. Runs that finished are saved in History.');
        } else if (j.status === 'done') {
          showMsg('ok', j.title + ' finished.');
          if (j.title === 'Backtest') showTab('results');
        } else {
          showMsg('err', j.title + ' did not finish. See the log below.');
        }
      });
    }).catch(function (e) { document.getElementById('runBtn').disabled = document.getElementById('batchBtn').disabled = false; showMsg('err', e.message); });
  }

  function showJob(j) {
    var box = document.getElementById('jobBox');
    box.style.display = '';
    box.className = 'job ' + j.status;
    document.getElementById('jobTitle').textContent = j.title;
    document.getElementById('jobProgress').textContent =
      j.status === 'running' ? 'Working... ' + jobTimeText(j) : j.status === 'done' ? 'Done' :
      j.status === 'stopped' ? 'Stopped by you' : 'Stopped with a problem';
    document.getElementById('jobStop').style.display = j.status === 'running' && j.stoppable ? '' : 'none';
    if (j.runs) lastBatchRuns = j.runs;
    document.getElementById('jobRuns').innerHTML = batchChecklistHtml(j);
    var log = document.getElementById('jobLog');
    var atBottom = log.scrollTop + log.clientHeight >= log.scrollHeight - 20;
    log.textContent = j.log;
    if (atBottom) log.scrollTop = log.scrollHeight;
  }

  function closeJob() { document.getElementById('jobBox').style.display = 'none'; }

  // "2:05 so far, about 3 min left": the estimate uses how long the finished
  // runs of this batch took, so it only appears after the first one is done.
  function jobTimeText(j) {
    var mins = function (sec) { sec = Math.max(0, Math.round(sec)); return Math.floor(sec / 60) + ':' + ('0' + sec % 60).slice(-2); };
    var text = mins(Date.now() / 1000 - j.started) + ' so far';
    var done = (j.runs || []).filter(function (r) { return r.seconds; });
    if (done.length) {
      var avg = done.reduce(function (a, r) { return a + r.seconds; }, 0) / done.length;
      var left = j.runs.filter(function (r) { return r.status === 'waiting'; }).length * avg;
      var cur = j.runs.filter(function (r) { return r.status === 'running'; })[0];
      if (cur && cur.startedAt) left += Math.max(0, avg - (Date.now() / 1000 - cur.startedAt));
      text += left < 1 ? ', almost done' : left < 60 ? ', under a minute left' : ', about ' + Math.round(left / 60) + ' min left';
    }
    return text;
  }

  // Stop: ends the run in progress and skips the rest (asks first).
  function stopJob() {
    if (!confirm('Stop now? The run in progress is not saved. Runs that already finished stay in History.')) return;
    api('stopJob').then(function (d) { showMsg('info', d.message); }).catch(function (e) { showMsg('err', e.message); });
  }

  // ---------- Quit ----------

  function quitDashboard() {
    api('quit').then(function (d) {
      document.querySelector('main').innerHTML = '<div class="card"><div class="empty">' + esc(d.message) + ' You can close this tab.</div></div>';
    }).catch(function (e) { showMsg('err', e.message); });
  }

  // Other buttons that just show a message when done.
  function doAction(name) {
    api(name).then(function (d) { showMsg('ok', d.message); }).catch(function (e) { showMsg('err', e.message); });
  }

