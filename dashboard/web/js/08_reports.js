  // Dashboard script, part 8 of 12 (reports).
  // The server joins all parts in number order into ONE script (/app.js), so they share every name.
  // ---------- Reports tab ----------

  // Lists every mentor report folder (newest first) with its headline and an Open PDF button.
  // Sizing, pause, ladder and breakdown results live only here (they are not dashboard runs).
  function drawReports() {
    var box = document.getElementById('reportsBody');
    box.innerHTML = '<div class="card"><div class="empty">Loading reports...</div></div>';
    api('reports', {}).then(function (data) {
      var list = data.reports || [];
      reportList = list;
      var html = '<div class="card"><h2>Mentor reports <span class="count">' + list.length + ' total</span></h2>' +
        '<div class="sub" style="padding:0 18px 10px">Every report in mentor-packages, newest first. Some tests (sizing, pauses, ladder, ' +
        'breakdowns) were worked out from trade lists, so their results are only in these reports, not in History.</div>';
      if (!list.length) {
        box.innerHTML = html + '<div class="empty">No reports yet.</div></div>';
        return;
      }
      // Search and date filters (drawn once, so typing never loses its place), then the list.
      var f = repFilter, opt = function (v, t) { return '<option value="' + v + '"' + (f.when === v ? ' selected' : '') + '>' + t + '</option>'; };
      html += '<div class="bar rep-filters">' +
        '<input type="search" id="rfText" placeholder="Search titles, results or dates" title="Try words like ladder, or dates like Dec 16 or Wed" value="' + esc(f.text) + '" oninput="setRepFilter()">' +
        '<select id="rfWhen" onchange="setRepFilter()">' + opt('', 'Any date') + opt('today', 'Today') + opt('thisweek', 'This week (Mon-Sun)') +
          opt('lastweek', 'Last week') + opt('last7', 'Last 7 days') + opt('last30', 'Last 30 days') + opt('thismonth', 'This month') +
          opt('day', 'One day...') + opt('range', 'Date range...') + '</select>' +
        '<span id="rfDay" class="rf-dates"><input type="date" id="rfOn" value="' + esc(f.on) + '" onchange="setRepFilter()"></span>' +
        '<span id="rfRange" class="rf-dates"><input type="date" id="rfFrom" value="' + esc(f.from) + '" onchange="setRepFilter()"> to ' +
          '<input type="date" id="rfTo" value="' + esc(f.to) + '" onchange="setRepFilter()"></span>' +
        '<button class="small" id="rfClear" onclick="clearRepFilter()">Clear</button>' +
        '<span class="sub" id="rfCount"></span></div>' +
        '<div class="rep-list" id="repItems"></div></div>';
      box.innerHTML = html;
      renderReportItems();
    }).catch(function (e) { box.innerHTML = '<div class="card"><div class="empty">' + esc(e.message) + '</div></div>'; });
  }

  var reportList = [];      // the list drawReports last showed, for the Open PDF buttons
  // Reports filters and which months are open (kept while you switch tabs, not between visits).
  var repFilter = { text: '', when: '', on: '', from: '', to: '' };
  var repOpenMonths = null;  // month name -> true when open; null = only the newest month open

  function setRepFilter() {
    repFilter = { text: document.getElementById('rfText').value, when: document.getElementById('rfWhen').value,
                  on: document.getElementById('rfOn').value, from: document.getElementById('rfFrom').value, to: document.getElementById('rfTo').value };
    renderReportItems();
  }

  function clearRepFilter() {
    repFilter = { text: '', when: '', on: '', from: '', to: '' };
    ['rfText', 'rfWhen', 'rfOn', 'rfFrom', 'rfTo'].forEach(function (id) { document.getElementById(id).value = ''; });
    renderReportItems();
  }

  // A date as "YYYY-MM-DD" (local time), for comparing with report dates.
  function isoDay(d) { return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0'); }

  // The first and last day the date filter allows, as "YYYY-MM-DD" (null = no limit). Weeks run Monday to Sunday.
  function repDateLimits(f) {
    var now = new Date(), day = function (n) { var d = new Date(now); d.setDate(d.getDate() + n); return isoDay(d); };
    var monday = -((now.getDay() + 6) % 7);   // days back to this week's Monday
    switch (f.when) {
      case 'today': return [day(0), day(0)];
      case 'thisweek': return [day(monday), day(monday + 6)];
      case 'lastweek': return [day(monday - 7), day(monday - 1)];
      case 'last7': return [day(-6), day(0)];
      case 'last30': return [day(-29), day(0)];
      case 'thismonth': return [isoDay(new Date(now.getFullYear(), now.getMonth(), 1)), isoDay(new Date(now.getFullYear(), now.getMonth() + 1, 0))];
      case 'day': return f.on ? [f.on, f.on] : [null, null];
      case 'range': return [f.from || null, f.to || null];
      default: return [null, null];
    }
  }

  // Draws the report cards that match the filters, in collapsible month sections.
  function renderReportItems() {
    var f = repFilter, lim = repDateLimits(f), filtering = !!(f.text.trim() || f.when);
    document.getElementById('rfDay').style.display = f.when === 'day' ? '' : 'none';
    document.getElementById('rfRange').style.display = f.when === 'range' ? '' : 'none';
    document.getElementById('rfClear').style.display = filtering ? '' : 'none';
    var phrase = f.text.trim().toLowerCase().replace(/\s+/g, ' '), words = phrase.split(' ').filter(Boolean);
    // Searchable text: title, result, strategy, and the date written several ways ("Dec 16", "Wed", "December").
    var textOf = function (r) {
      var iso = String(r.date).slice(0, 10), d = new Date(iso + 'T12:00:00'), ok = !isNaN(d);
      return [r.title, r.headline, r.group, iso, ok ? d.toLocaleDateString('en-US', { weekday: 'long', month: 'long', day: 'numeric' }) : '',
              ok ? d.toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric' }) : ''].join(' ').toLowerCase().replace(/,/g, '');
    };
    // If the whole phrase appears somewhere (like "dec 16"), show only those; otherwise every word must appear somewhere.
    var byPhrase = phrase && reportList.some(function (r) { return textOf(r).indexOf(phrase) >= 0; });
    var months = [], byMonth = {};
    reportList.forEach(function (r, i) {
      var iso = String(r.date).slice(0, 10), d = new Date(iso + 'T12:00:00'), ok = !isNaN(d), text = textOf(r);
      if (byPhrase ? text.indexOf(phrase) < 0 : !words.every(function (w) { return text.indexOf(w) >= 0; })) return;
      if ((lim[0] && iso < lim[0]) || (lim[1] && iso > lim[1])) return;
      var m = ok ? d.toLocaleDateString('en-US', { month: 'long', year: 'numeric' }) : 'No date';
      if (!byMonth[m]) { byMonth[m] = []; months.push(m); }
      byMonth[m].push(
        '<div class="rep-item">' +
        '<div class="rep-date">' + (ok ? '<b>' + d.getDate() + '</b><span>' + esc(d.toLocaleDateString('en-US', { weekday: 'short' })) + '</span>' : esc(r.date)) + '</div>' +
        '<div class="rep-main"><div class="rep-title">' + esc(r.title) + ' <span class="rep-group">' + esc(r.group) + '</span></div>' +
        '<div class="rep-head">' + (esc(r.headline) || '<span class="sub">No headline yet</span>') + '</div></div>' +
        '<div class="rep-act"><button class="small" onclick="openReport(' + i + ')">Open PDF</button></div></div>');
    });
    var shown = months.reduce(function (n, m) { return n + byMonth[m].length; }, 0);
    document.getElementById('rfCount').textContent = filtering ? 'Showing ' + shown + ' of ' + reportList.length : '';
    // Months: the newest is open to start; while filtering, every month with a match is open.
    if (!repOpenMonths) { repOpenMonths = {}; if (months.length) repOpenMonths[months[0]] = true; }
    document.getElementById('repItems').innerHTML = !months.length ? '<div class="empty">No reports match. Try other words or dates.</div>' :
      months.map(function (m) {
        var open = filtering || repOpenMonths[m];
        return '<details class="rep-month-box"' + (open ? ' open' : '') + ' ontoggle="repMonthToggled(this)" data-month="' + esc(m) + '">' +
          '<summary class="rep-month">' + esc(m) + ' <span class="count">' + byMonth[m].length + ' report' + (byMonth[m].length === 1 ? '' : 's') + '</span></summary>' +
          byMonth[m].join('') + '</details>';
      }).join('');
  }

  // Remembers which months are open (not while a filter is on, since then every match is shown).
  function repMonthToggled(el) {
    if (repFilter.text.trim() || repFilter.when) return;
    repOpenMonths[el.dataset.month] = el.open;
  }

  // Opens one report's PDF on the Mac.
  function openReport(i) {
    api('openReport', { pdf: reportList[i].pdf }).catch(function (e) { showMsg('err', e.message); });
  }

