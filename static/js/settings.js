(function () {
  var sysStatus = document.getElementById('sysStatus');
  var configInfo = document.getElementById('configInfo');
  var btnReload = document.getElementById('btnReload');
  var usersBody = document.getElementById('usersBody');
  var btnAddUser = document.getElementById('btnAddUser');

  function refreshSysStatus() {
    NPI.api('/system/status').then(function (r) { return r.json(); }).then(function (s) {
      sysStatus.innerHTML =
        '<div>AD auth: <strong>' + (s.ad_enabled ? 'Enabled' : 'Disabled') + '</strong></div>' +
        '<div style="margin-top:.5rem">' + (s.environments || []).map(function (e) {
          return '<span class="status-dot ' + (e.reachable ? 'up' : 'down') + '"></span>' + NPI.escape(e.name);
        }).join('&nbsp;&nbsp;&nbsp;') + '</div>' +
        '<div style="margin-top:.5rem;color:var(--text-tertiary);font-size:.75rem">Version ' + NPI.escape(s.version) + '</div>';
    }).catch(function () { sysStatus.textContent = 'Unable to load status.'; });
  }

  function refreshConfigInfo() {
    NPI.api('/admin/config-info').then(function (r) { return r.json(); }).then(function (d) {
      configInfo.textContent = JSON.stringify(d, null, 2);
    }).catch(function (err) { configInfo.textContent = 'error: ' + (err.message || err); });
  }

  btnReload.addEventListener('click', function () {
    btnReload.disabled = true;
    NPI.api('/admin/reload-config', { method: 'POST' })
      .then(function () { refreshConfigInfo(); refreshSysStatus(); })
      .finally(function () { btnReload.disabled = false; });
  });

  usersBody.addEventListener('click', function (e) {
    var row = e.target.closest('tr[data-id]');
    if (!row) return;
    var id = row.dataset.id;
    if (e.target.classList.contains('remove-user')) {
      if (!confirm('Remove this entry?')) return;
      NPI.api('/users/' + encodeURIComponent(id), { method: 'DELETE' })
        .then(function (r) { if (r.ok) row.remove(); });
    }
  });

  usersBody.addEventListener('change', function (e) {
    var row = e.target.closest('tr[data-id]');
    if (!row || !e.target.classList.contains('role-select')) return;
    var id = row.dataset.id;
    NPI.api('/users/' + encodeURIComponent(id) + '/role', {
      method: 'PATCH', body: JSON.stringify({ role: e.target.value }),
    });
  });

  btnAddUser.addEventListener('click', function () {
    var type = document.getElementById('newType').value;
    var name = document.getElementById('newName').value.trim();
    var role = document.getElementById('newRole').value;
    if (!name) return;
    NPI.api('/users', {
      method: 'POST', body: JSON.stringify({ type: type, name: name, role: role }),
    }).then(function (r) { return r.json(); }).then(function (u) {
      var tr = document.createElement('tr');
      tr.dataset.id = u.id;
      tr.className = 'result-row';
      tr.innerHTML =
        '<td><span class="badge badge-secondary">' + (u.type === 'adGroup' ? 'Group' : 'User') + '</span></td>' +
        '<td class="text-mono">' + NPI.escape(u.name) + '</td>' +
        '<td><select class="form-select form-select-sm role-select" style="width:8rem">'
          + ['Admin', 'Operator', 'Viewer'].map(function (r) {
              return '<option ' + (r === u.role ? 'selected' : '') + '>' + r + '</option>';
            }).join('')
          + '</select></td>' +
        '<td class="text-end"><button class="btn btn-outline-danger btn-sm remove-user">Remove</button></td>';
      usersBody.appendChild(tr);
      bootstrap.Modal.getInstance(document.getElementById('addUserModal')).hide();
      document.getElementById('newName').value = '';
    });
  });

  refreshSysStatus();
  refreshConfigInfo();
})();
