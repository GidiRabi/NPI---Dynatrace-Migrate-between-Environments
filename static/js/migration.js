(function () {
  var sourceEnv = document.getElementById('sourceEnv');
  var targetEnv = document.getElementById('targetEnv');
  var nameFilter = document.getElementById('nameFilter');
  var objectIds = document.getElementById('objectIds');
  var typeGrid = document.getElementById('typeGrid');
  var btnPreview = document.getElementById('btnPreview');
  var btnExecute = document.getElementById('btnExecute');
  var busy = document.getElementById('busy');
  var alertSlot = document.getElementById('alertSlot');
  var resultCard = document.getElementById('resultCard');
  var resultTitle = document.getElementById('resultTitle');
  var resultMeta = document.getElementById('resultMeta');
  var resultBody = document.querySelector('#resultTable tbody');
  var envStatus = document.getElementById('envStatus');
  var resultSearch = document.getElementById('resultSearch');
  var resultSearchWrap = document.getElementById('resultSearchWrap');
  var selectAll = document.getElementById('selectAll');
  var executeCount = document.getElementById('executeCount');
  var selectionCount = document.getElementById('selectionCount');
  var btnSelectAll = document.getElementById('btnSelectAll');
  var btnDeselectAll = document.getElementById('btnDeselectAll');
  var advancedToggle = document.getElementById('advancedToggle');
  var advancedSection = document.getElementById('advancedSection');
  var swapEnvBtn = document.getElementById('swapEnvBtn');
  var sourceBadge = document.getElementById('sourceBadge');
  var targetBadge = document.getElementById('targetBadge');

  var selectedType = null;
  var previewItems = [];
  var selectedIds = new Set();
  var isPreviewMode = false;

  /* ─── Environment badges ──────────────────────────────────────────── */

  function getEnvBadgeHtml(envName) {
    if (!envName) return '';
    var upper = envName.toUpperCase();
    if (upper.indexOf('PROD') !== -1) {
      return '<span class="env-badge env-badge-prod">PROD</span>';
    } else if (upper.indexOf('TEST') !== -1 || upper.indexOf('STAG') !== -1) {
      return '<span class="env-badge env-badge-test">TEST</span>';
    } else if (upper.indexOf('DEV') !== -1) {
      return '<span class="env-badge env-badge-dev">DEV</span>';
    }
    return '<span class="env-badge env-badge-default">ENV</span>';
  }

  function updateEnvBadges() {
    if (sourceBadge) sourceBadge.innerHTML = getEnvBadgeHtml(sourceEnv.value);
    if (targetBadge) targetBadge.innerHTML = getEnvBadgeHtml(targetEnv.value);
  }

  /* ─── Same-environment prevention ─────────────────────────────────── */

  function preventSameEnv(changedSelect) {
    if (sourceEnv.value === targetEnv.value) {
      if (changedSelect === sourceEnv) {
        // Source changed: auto-switch target to a different env
        for (var i = 0; i < targetEnv.options.length; i++) {
          if (targetEnv.options[i].value !== sourceEnv.value) {
            targetEnv.selectedIndex = i;
            break;
          }
        }
      } else {
        // Target changed to match source: show warning
        targetEnv.classList.add('validation-error');
        targetEnv.classList.add('shake');
        NPI.toast('warning', 'Source and target environments cannot be the same.');
        setTimeout(function () {
          targetEnv.classList.remove('shake');
        }, 600);
        setTimeout(function () {
          targetEnv.classList.remove('validation-error');
        }, 3000);
      }
    } else {
      targetEnv.classList.remove('validation-error');
    }
    updateEnvBadges();
  }

  /* ─── Swap button ─────────────────────────────────────────────────── */

  function swapEnvironments() {
    var srcVal = sourceEnv.value;
    var tgtVal = targetEnv.value;

    // Add swap animation
    sourceEnv.classList.add('env-swapping');
    targetEnv.classList.add('env-swapping');

    setTimeout(function () {
      sourceEnv.value = tgtVal;
      targetEnv.value = srcVal;
      sourceEnv.classList.remove('env-swapping');
      targetEnv.classList.remove('env-swapping');
      updateEnvBadges();
    }, 250);
  }

  /* ─── KeyRequest info note ────────────────────────────────────────── */

  function updateTypeInfo() {
    var existing = document.getElementById('typeInfoNote');
    if (existing) existing.remove();

    if (selectedType === 'KeyRequest') {
      var note = document.createElement('div');
      note.id = 'typeInfoNote';
      note.className = 'type-info-note';
      note.innerHTML = '<svg width="16" height="16" viewBox="0 0 16 16" fill="currentColor" style="vertical-align:-2px;margin-right:6px;opacity:.7"><path d="M8 1a7 7 0 100 14A7 7 0 008 1zm.75 3v1.5h-1.5V4h1.5zm0 3v5h-1.5V7h1.5z"/></svg>' +
        'Key Requests are service-scoped. Items will be pulled from all services in the source environment.';
      typeGrid.parentNode.insertBefore(note, typeGrid.nextSibling);
    }
  }

  /* ─── Confirmation dialog ─────────────────────────────────────────── */

  function showExecuteConfirmation() {
    var isProd = targetEnv.value.toUpperCase().indexOf('PROD') !== -1;
    var summaryHtml =
      '<div class="confirm-summary">' +
        '<div class="confirm-route">' +
          '<span class="confirm-env">' + NPI.escape(sourceEnv.value) + '</span>' +
          ' <span class="confirm-arrow">→</span> ' +
          '<span class="confirm-env">' + NPI.escape(targetEnv.value) + '</span>' +
        '</div>' +
        '<div class="confirm-detail">Object type: <strong>' + NPI.escape(selectedType) + '</strong></div>' +
        '<div class="confirm-detail">Selected items: <strong>' + selectedIds.size + '</strong></div>' +
        (isProd ? '<div class="confirm-warning"><svg width="16" height="16" viewBox="0 0 16 16" fill="currentColor" style="vertical-align:-3px;margin-right:4px"><path d="M8.982 1.566a1.13 1.13 0 00-1.96 0L.305 13.75a1.123 1.123 0 00.977 1.688h13.44a1.124 1.124 0 00.976-1.688L8.982 1.566zM8 5c.535 0 .954.462.9.995l-.35 3.507a.552.552 0 01-1.1 0L7.1 5.995A.905.905 0 018 5zm.002 6a1 1 0 110 2 1 1 0 010-2z"/></svg>You are migrating TO a production environment!</div>' : '') +
      '</div>';

    NPI.alert(alertSlot, isProd ? 'warning' : 'info', summaryHtml);

    return confirm(
      'Execute migration of ' + selectedIds.size + ' item(s) from ' +
      sourceEnv.value + ' to ' + targetEnv.value + '?' +
      (isProd ? '\n\n⚠ WARNING: Target is a PRODUCTION environment!' : '')
    );
  }

  /* ─── Loading states ──────────────────────────────────────────────── */

  var loadingMessages = {
    preview: [
      { delay: 0, text: 'Connecting to source environment…' },
      { delay: 2000, text: 'Pulling items from source…' },
      { delay: 5000, text: 'Processing results…' },
    ],
    execute: [
      { delay: 0, text: 'Connecting to source environment…' },
      { delay: 1500, text: 'Pulling items from source…' },
      { delay: 4000, text: 'Pushing to target environment…' },
      { delay: 8000, text: 'Verifying migration…' },
    ],
  };

  var loadingTimers = [];

  function showProgressMessages(mode) {
    clearProgressMessages();
    var progressEl = document.getElementById('progressMessage');
    if (!progressEl) return;
    progressEl.textContent = '';
    progressEl.classList.remove('d-none');

    var msgs = loadingMessages[mode] || loadingMessages.preview;
    msgs.forEach(function (m) {
      var timer = setTimeout(function () {
        progressEl.textContent = m.text;
        progressEl.classList.add('progress-pulse');
      }, m.delay);
      loadingTimers.push(timer);
    });
  }

  function clearProgressMessages() {
    loadingTimers.forEach(function (t) { clearTimeout(t); });
    loadingTimers = [];
    var progressEl = document.getElementById('progressMessage');
    if (progressEl) {
      progressEl.textContent = '';
      progressEl.classList.add('d-none');
      progressEl.classList.remove('progress-pulse');
    }
  }

  /* ─── Init ────────────────────────────────────────────────────────── */

  function init() {
    if (sourceEnv.options.length > 1) {
      for (var i = 0; i < targetEnv.options.length; i++) {
        if (targetEnv.options[i].value !== sourceEnv.value) {
          targetEnv.selectedIndex = i;
          break;
        }
      }
    }

    // Environment change listeners
    sourceEnv.addEventListener('change', function () { preventSameEnv(sourceEnv); });
    targetEnv.addEventListener('change', function () { preventSameEnv(targetEnv); });

    // Swap button
    if (swapEnvBtn) {
      swapEnvBtn.addEventListener('click', swapEnvironments);
    }

    // Type grid
    typeGrid.querySelectorAll('.type-chip').forEach(function (b) {
      b.addEventListener('click', function () {
        typeGrid.querySelectorAll('.type-chip').forEach(function (x) { x.classList.remove('active'); });
        b.classList.add('active');
        selectedType = b.dataset.value;
        updateTypeInfo();
      });
    });

    if (advancedToggle) {
      advancedToggle.addEventListener('click', function () {
        var open = advancedSection.style.display !== 'none';
        advancedSection.style.display = open ? 'none' : 'block';
        advancedToggle.classList.toggle('open', !open);
      });
    }

    btnPreview.addEventListener('click', function () { runPreview(); });
    if (btnExecute) {
      btnExecute.addEventListener('click', function () {
        if (selectedIds.size === 0) {
          NPI.alert(alertSlot, 'warning', 'Select at least one item to migrate.');
          NPI.toast('warning', 'Select at least one item to migrate.');
          return;
        }
        if (!showExecuteConfirmation()) return;
        runExecute();
      });
    }

    if (selectAll) {
      selectAll.addEventListener('change', function () {
        var checked = selectAll.checked;
        previewItems.forEach(function (item) {
          if (isItemVisible(item)) {
            if (checked) selectedIds.add(item.id); else selectedIds.delete(item.id);
          }
        });
        syncCheckboxes();
        updateSelectionUI();
      });
    }

    if (btnSelectAll) {
      btnSelectAll.addEventListener('click', function () {
        previewItems.forEach(function (item) { selectedIds.add(item.id); });
        if (selectAll) selectAll.checked = true;
        syncCheckboxes();
        updateSelectionUI();
      });
    }

    if (btnDeselectAll) {
      btnDeselectAll.addEventListener('click', function () {
        selectedIds.clear();
        if (selectAll) selectAll.checked = false;
        syncCheckboxes();
        updateSelectionUI();
      });
    }

    if (resultSearch) {
      resultSearch.addEventListener('input', filterResults);
    }

    // Init badges
    updateEnvBadges();

    refreshStatus();
  }

  function isItemVisible(item) {
    var query = (resultSearch ? resultSearch.value : '').toLowerCase();
    if (!query) return true;
    return (item.name || '').toLowerCase().indexOf(query) !== -1 ||
           (item.id || '').toLowerCase().indexOf(query) !== -1;
  }

  function filterResults() {
    var rows = resultBody.querySelectorAll('tr[data-id]');
    var query = (resultSearch.value || '').toLowerCase();
    rows.forEach(function (row) {
      var name = (row.dataset.name || '').toLowerCase();
      var id = (row.dataset.id || '').toLowerCase();
      row.style.display = (!query || name.indexOf(query) !== -1 || id.indexOf(query) !== -1) ? '' : 'none';
    });
  }

  function gatherPreviewRequest() {
    if (!selectedType) {
      NPI.alert(alertSlot, 'warning', 'Pick an object type first.');
      NPI.toast('warning', 'Pick an object type first.');
      return null;
    }
    if (sourceEnv.value === targetEnv.value) {
      NPI.alert(alertSlot, 'warning', 'Source and target must differ.');
      NPI.toast('warning', 'Source and target environments cannot be the same.');
      return null;
    }
    var ids = objectIds ? (objectIds.value || '').split(',').map(function (s) { return s.trim(); }).filter(Boolean) : [];
    return {
      sourceEnvironment: sourceEnv.value,
      targetEnvironment: targetEnv.value,
      objectType: selectedType,
      objectIds: ids.length ? ids : null,
      nameFilter: (nameFilter.value || '').trim() || null,
    };
  }

  function setBusy(on) {
    busy.classList.toggle('d-none', !on);
    btnPreview.disabled = on;
    if (btnExecute) btnExecute.disabled = on;
  }

  function runPreview() {
    var body = gatherPreviewRequest();
    if (!body) return;
    alertSlot.innerHTML = '';
    setBusy(true);
    showProgressMessages('preview');
    NPI.api('/migration/preview', { method: 'POST', body: JSON.stringify(body) })
      .then(function (r) {
        return r.text().then(function (text) {
          var data;
          try { data = JSON.parse(text); } catch (_) { data = { raw: text }; }
          if (!r.ok) {
            NPI.alert(alertSlot, 'danger', NPI.escape(data.detail || text || ('HTTP ' + r.status)));
            NPI.toast('error', data.detail || text || ('HTTP ' + r.status));
            return;
          }
          renderPreview(data);
          NPI.toast('success', data.count + ' item(s) found in preview.');
        });
      })
      .catch(function (err) {
        NPI.alert(alertSlot, 'danger', NPI.escape(err.message || String(err)));
        NPI.toast('error', err.message || String(err));
      })
      .finally(function () {
        setBusy(false);
        clearProgressMessages();
      });
  }

  function runExecute() {
    var ids = Array.from(selectedIds);
    var body = {
      sourceEnvironment: sourceEnv.value,
      targetEnvironment: targetEnv.value,
      objectType: selectedType,
      objectIds: ids,
      nameFilter: null,
    };
    alertSlot.innerHTML = '';
    setBusy(true);
    showProgressMessages('execute');
    NPI.api('/migration/execute', { method: 'POST', body: JSON.stringify(body) })
      .then(function (r) {
        return r.text().then(function (text) {
          var data;
          try { data = JSON.parse(text); } catch (_) { data = { raw: text }; }
          if (!r.ok) {
            NPI.alert(alertSlot, 'danger', NPI.escape(data.detail || text || ('HTTP ' + r.status)));
            NPI.toast('error', data.detail || text || ('HTTP ' + r.status));
            return;
          }
          renderExecuteResult(data);
          if (data.success) {
            NPI.toast('success', 'Migration completed successfully! ' + data.items_migrated + ' item(s) migrated.');
          } else {
            NPI.toast('warning', 'Migration completed with ' + data.items_failed + ' failure(s).');
          }
        });
      })
      .catch(function (err) {
        NPI.alert(alertSlot, 'danger', NPI.escape(err.message || String(err)));
        NPI.toast('error', err.message || String(err));
      })
      .finally(function () {
        setBusy(false);
        clearProgressMessages();
      });
  }

  function renderPreview(data) {
    previewItems = data.items || [];
    selectedIds = new Set(previewItems.map(function (i) { return i.id; }));
    isPreviewMode = true;

    resultCard.classList.remove('d-none');
    resultTitle.textContent = 'Preview · ' + data.object_type;
    resultMeta.textContent = data.count + ' item(s) from ' + data.source_env;

    if (selectAll) { selectAll.checked = true; selectAll.closest('th').style.display = ''; }
    if (resultSearchWrap) resultSearchWrap.style.display = '';
    if (resultSearch) resultSearch.value = '';
    if (btnSelectAll) btnSelectAll.style.display = '';
    if (btnDeselectAll) btnDeselectAll.style.display = '';
    updateSelectionUI();

    resultBody.innerHTML = '';
    if (!previewItems.length) {
      resultBody.innerHTML = '<tr><td colspan="6" class="empty-state">No items found matching your criteria.</td></tr>';
      return;
    }

    previewItems.forEach(function (item, i) {
      var tr = document.createElement('tr');
      tr.className = 'result-row result-row-animate';
      tr.dataset.id = item.id;
      tr.dataset.name = item.name || '';
      tr.style.animationDelay = Math.min(i * 40, 600) + 'ms';
      tr.innerHTML =
        '<td><input type="checkbox" class="check-input item-check" data-id="' + NPI.escape(item.id) + '" checked /></td>' +
        '<td>' + NPI.escape(item.name) + '</td>' +
        '<td class="text-mono text-muted" style="font-size:.8125rem">' + NPI.escape(item.id) + '</td>' +
        '<td class="text-muted">—</td>' +
        '<td><span class="badge badge-accent">Ready</span></td>' +
        '<td></td>';
      resultBody.appendChild(tr);
    });

    resultBody.querySelectorAll('.item-check').forEach(function (cb) {
      cb.addEventListener('change', function () {
        if (cb.checked) selectedIds.add(cb.dataset.id); else selectedIds.delete(cb.dataset.id);
        updateSelectionUI();
        updateSelectAllState();
      });
    });

    if (btnExecute) btnExecute.disabled = false;
  }

  function renderExecuteResult(data) {
    isPreviewMode = false;
    resultTitle.textContent = data.success ? 'Migration succeeded' : 'Migration completed with errors';
    resultMeta.textContent = 'Migrated ' + data.items_migrated + ' · Failed ' + data.items_failed
      + ' · Job ' + (data.job_id || '').slice(0, 8);

    if (selectAll) selectAll.closest('th').style.display = 'none';
    if (resultSearchWrap) resultSearchWrap.style.display = 'none';
    if (btnSelectAll) btnSelectAll.style.display = 'none';
    if (btnDeselectAll) btnDeselectAll.style.display = 'none';
    if (selectionCount) selectionCount.textContent = '';

    resultBody.innerHTML = '';
    (data.items || []).forEach(function (item, i) {
      var ok = !!item.success;
      var tr = document.createElement('tr');
      tr.className = 'result-row result-row-animate';
      tr.style.animationDelay = Math.min(i * 50, 800) + 'ms';
      tr.innerHTML =
        '<td></td>' +
        '<td>' + NPI.escape(item.name) + '</td>' +
        '<td class="text-mono text-muted" style="font-size:.8125rem">' + NPI.escape(item.source_id || '') + '</td>' +
        '<td class="text-mono text-muted" style="font-size:.8125rem">' + NPI.escape(item.target_id || '—') + '</td>' +
        '<td>' + (ok
          ? '<span class="badge badge-success">OK</span>'
          : '<span class="badge badge-danger">FAIL</span>') + '</td>' +
        '<td style="font-size:.8125rem;color:var(--text-secondary)">' + NPI.escape(item.error || '') + '</td>';
      resultBody.appendChild(tr);
    });

    NPI.alert(alertSlot, data.success ? 'success' : 'warning',
      data.success ? 'Migration completed successfully.' : 'Migration completed with failures.');

    if (btnExecute) btnExecute.disabled = true;
  }

  function syncCheckboxes() {
    resultBody.querySelectorAll('.item-check').forEach(function (cb) {
      cb.checked = selectedIds.has(cb.dataset.id);
    });
  }

  function updateSelectAllState() {
    if (!selectAll) return;
    var checks = Array.from(resultBody.querySelectorAll('.item-check'));
    var visible = checks.filter(function (cb) { return cb.closest('tr').style.display !== 'none'; });
    selectAll.checked = visible.length > 0 && visible.every(function (cb) { return cb.checked; });
  }

  function updateSelectionUI() {
    if (selectionCount) {
      selectionCount.textContent = selectedIds.size + ' of ' + previewItems.length + ' selected';
    }
    if (executeCount) {
      executeCount.textContent = selectedIds.size > 0 ? '(' + selectedIds.size + ')' : '';
    }
  }

  function refreshStatus() {
    NPI.api('/system/status').then(function (r) { return r.json(); }).then(function (s) {
      var parts = (s.environments || []).map(function (e) {
        return '<span class="status-dot ' + (e.reachable ? 'up' : 'down') + '"></span>' + NPI.escape(e.name);
      });
      envStatus.innerHTML = parts.join('&nbsp;&nbsp;&nbsp;');
    }).catch(function () { envStatus.textContent = 'status unavailable'; });
  }

  if (window.NPI && NPI.api) {
    init();
  } else {
    document.addEventListener('DOMContentLoaded', init);
  }
})();
