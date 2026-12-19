  // Dashboard script, part 4 of 12 (package).
  // The server joins all parts in number order into ONE script (/app.js), so they share every name.
  // ---------- Mentor package (PDF + HTML + chart pictures + data, no zip) ----------

  var MAX_PACKAGE_STARS = 20;   // same cap as the server: each trade chart takes a moment

  // Step 1: ask what to call the package. The date is added in front for you,
  // and it is saved in the strategy's own folder.
  // runId = a run from the History tab; left out = the latest results.
  function makePackage(runId) {
    if (!runId && !D.results.trades.length) { showMsg('err', 'No results yet. Run the backtest first.'); return; }
    var me = D.strategies.filter(function (x) { return x.key === D.strategy; })[0];
    var last = runId ? D.history.runs.filter(function (r) { return r.id === runId; })[0] : D.history.runs[0];
    var suggest = (last && last.note) ? last.note : me.name + ' review';
    var today = new Date();
    var date = today.getFullYear() + '-' + String(today.getMonth() + 1).padStart(2, '0') + '-' + String(today.getDate()).padStart(2, '0');
    openDialog('<h3>Name this mentor package</h3>' +
      (runId ? '<p class="sub">From the run on <b>' + esc(last.when) + '</b>' + (last.note ? ' (' + esc(last.note) + ')' : '') + '.</p>' : '') +
      '<label for="pkgName">Package name</label>' +
      '<input type="text" id="pkgName" maxlength="60" value="' + esc(suggest) + '">' +
      '<div class="hint">Saved as <b id="pkgWhere"></b><br>The date is added in front for you, and each strategy has its own folder.</div>' +
      '<div class="buttons"><button onclick="closeDialog()">Cancel</button><button class="primary" id="pkgGo">Make package</button></div>');
    var box = document.getElementById('pkgName');
    // Same cleanup the server does, so the preview matches the real name.
    var clean = function () {
      var n = box.value.replace(/&/g, ' and ').replace(/[^A-Za-z0-9 ._-]+/g, ' ').replace(/\s+/g, ' ').replace(/^[ ._-]+|[ ._-]+$/g, '').slice(0, 60).trim();
      return n || 'Mentor package';
    };
    // The package is a folder: the PDF and HTML to send, plus images and data.
    var preview = function () {
      var n = date + ' ' + clean();
      document.getElementById('pkgWhere').textContent = 'mentor-packages/' + me.folder + '/' + n + '/';
    };
    box.oninput = preview;
    preview();
    box.select();
    document.getElementById('pkgGo').onclick = function () { buildPackage(clean(), runId); };
  }

  // Step 2: turns the charts into pictures, sends them to the server, and the
  // server builds the PDF, the HTML, images/ and data/ for the strategy on screen (no zip).
  function buildPackage(packageName, runId) {
    var fail = function (e) { closeDialog(); showMsg('err', e.message); };
    var backTo = runId ? 'history' : 'trades';
    openDialog('<h3>Making the mentor package</h3><p>Getting the results...</p>');
    // A past run: fetch that run's results first. Otherwise use what is on screen.
    if (runId) {
      api('runResults', { run: runId }).then(function (d) { build(d.results, d.analysis); }).catch(fail);
    } else {
      build(D.results, D.analysis);
    }

    function build(runRes, runAnalysis) {
      var starred = runRes.trades.filter(function (t) { return t.star; });
      var list = starred.slice(0, MAX_PACKAGE_STARS);
      var sampleCount = 0;
      var withRun = function (body) { if (runId) body.run = runId; return body; };

      // 1. The Results charts. Charts on a hidden tab have no size, so the
      //    Results tab is shown for a moment while they are drawn and saved.
      //    For a past run, its results are swapped in just for the drawing.
      var onScreen = { results: D.results, analysis: D.analysis };
      D.results = runRes; D.analysis = runAnalysis;
      showTab('results');
      exportMode = true;      // every box open while the charts are saved
      drawResults();
      var syms = Object.keys(D.results.symbols);
      var chartImages = {};
      charts.forEach(function (c) {
        var id = c.canvas.id;
        var name = id === 'cHour' ? 'wins-by-time' : id === 'cDist' ? 'how-trades-ended'
          : 'money-' + String(syms[Number(id.slice(3))] || id).toLowerCase();
        chartImages[name] = c.toBase64Image('image/png', 1);
      });
      exportMode = false;
      D.results = onScreen.results; D.analysis = onScreen.analysis;
      drawResults();          // back to the latest results and the boxes you had open
      showTab(backTo);

      // 2. Each starred trade's candle chart, one at a time (same pop-up as clicking a trade).
      var tradeImages = [], i = 0;
      function progress(text) {
        var box = document.createElement('p');
        box.className = 'warnbox'; box.style.margin = '0 0 10px'; box.textContent = text;
        document.getElementById('dlgBody').prepend(box);
      }
      function next() {
        if (i >= list.length) { send(); return; }
        var t = list[i];
        api('tradeChart', withRun({ key: t.key })).then(function (d) {
          drawTradeChart(d.trade, d.candles, d.lines);
          progress('Making the mentor package: trade chart ' + (i + 1) + ' of ' + list.length + '...');
          tradeImages.push({ key: t.key, image: tradeChart.toBase64Image('image/png', 1) });
          i++;
          next();
        }).catch(fail);
      }

      // 3. Send everything; the server writes the PDF and the HTML.
      function send() {
        openDialog('<h3>Making the mentor package</h3><p><span class="spin" style="display:inline-block;vertical-align:-2px"></span> Writing the PDF and the HTML...</p>');
        api('makePackage', withRun({ name: packageName, charts: chartImages, trades: tradeImages })).then(function (d) {
          load();   // so History lists the new package under its run
          openDialog('<h3>Mentor package ready</h3><p>' + esc(d.message) + '</p>' +
            '<p class="sub">Inside: <b>the PDF report</b>, named after the package (summary and analysis, charts, a page per starred trade, 10 sample trades with why each was picked, settings), ' +
            '<b>images/</b> (every chart as a picture) and <b>data/</b> (spreadsheets of the trades and the settings file). ' +
            'Send the PDF and the .html file by email, text or AirDrop.</p>' +
            '<div class="buttons"><button onclick="closeDialog()">Close</button><button onclick="openPackage(\'pdf\')">Open the PDF</button>' +
            '<button class="primary" onclick="openPackage(\'folder\')">Show in Finder</button></div>');
        }).catch(fail);
      }

      openDialog('<h3>Making the mentor package</h3><p>Picking 10 sample trades...</p>');
      // The server picks the 10 sample trades; add any that are not already starred.
      api('sampleTrades', withRun({})).then(function (d) {
        var have = {};
        list.forEach(function (t) { have[t.key] = true; });
        d.samples.forEach(function (smp) {
          if (!have[smp.key]) { list.push({ key: smp.key }); have[smp.key] = true; sampleCount++; }
        });
        openDialog('<h3>Making the mentor package</h3><p>Drawing ' + list.length + ' trade chart(s): ' +
          Math.min(starred.length, MAX_PACKAGE_STARS) + ' starred and ' + sampleCount + ' sample trades.' +
          (starred.length > MAX_PACKAGE_STARS ? ' Only the first ' + MAX_PACKAGE_STARS + ' starred trades fit in one package.' : '') + '</p>');
        next();
      }).catch(fail);
    }   // end of build()
  }

  // Opens the newest package: 'pdf' opens the report, 'folder' shows it in Finder.
  function openPackage(which) {
    api('openPackage', { which: which }).catch(function (e) { showMsg('err', e.message); });
  }

