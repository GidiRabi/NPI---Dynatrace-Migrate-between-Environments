(function () {
  var body = document.getElementById('historyBody');
  var pager = document.getElementById('historyPager');

  function render(page) {
    body.innerHTML = '<tr><td colspan="8" class="text-center" style="padding:2rem;color:var(--text-tertiary)">Loading…</td></tr>';
    NPI.api('/migration/history?page=' + page + '&page_size=25')
      .then(function (r) { return r.json(); })
      .then(function (data) {
        var items = data.items || [];
        if (!items.length) {
          body.innerHTML = '<tr><td colspan="8" class="empty-state">No migration history yet.</td></tr>';
          pager.innerHTML = '';
          return;
        }
        body.innerHTML = items.map(function (it, i) {
          return '<tr class="result-row" style="animation-delay:' + Math.min(i * 30, 300) + 'ms">' +
            '<td class="text-mono" style="font-size:.8125rem">' + NPI.escape((it.started_at || '').replace('T', ' ').slice(0, 19)) + '</td>' +
            '<td>' + NPI.escape(it.initiated_by || '') + '</td>' +
            '<td>' + NPI.escape(it.object_type) + '</td>' +
            '<td class="text-mono" style="font-size:.8125rem">' + NPI.escape(it.source_env) + ' → ' + NPI.escape(it.target_env) + '</td>' +
            '<td>' + it.items_migrated + '</td>' +
            '<td>' + it.items_failed + '</td>' +
            '<td>' + (it.success
              ? '<span class="badge badge-success">OK</span>'
              : '<span class="badge badge-danger">FAIL</span>') + '</td>' +
            '<td style="font-size:.8125rem;color:var(--text-secondary)">' + NPI.escape(it.error_summary || '') + '</td>' +
          '</tr>';
        }).join('');

        var totalPages = Math.max(1, Math.ceil(data.total / data.page_size));
        pager.innerHTML =
          '<span style="font-size:.8125rem;color:var(--text-tertiary)">Page ' + data.page + ' of ' + totalPages
          + ' · ' + data.total + ' total</span>' +
          '<div class="d-flex gap-2">' +
            '<button class="btn btn-secondary btn-sm" ' + (data.page <= 1 ? 'disabled' : '')
              + ' data-page="' + (data.page - 1) + '">Prev</button>' +
            '<button class="btn btn-secondary btn-sm" ' + (data.page >= totalPages ? 'disabled' : '')
              + ' data-page="' + (data.page + 1) + '">Next</button>' +
          '</div>';
        pager.querySelectorAll('button[data-page]').forEach(function (b) {
          b.addEventListener('click', function () { render(parseInt(b.dataset.page, 10)); });
        });
      })
      .catch(function (err) {
        body.innerHTML = '<tr><td colspan="8" class="text-center" style="padding:2rem;color:var(--danger)">'
          + NPI.escape(err.message || 'Error loading history') + '</td></tr>';
      });
  }

  render(1);
})();
