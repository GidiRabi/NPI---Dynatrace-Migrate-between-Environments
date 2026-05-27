window.NPI = window.NPI || {};

NPI.api = function (path, opts) {
  var root = (NPI.rootPath || '').replace(/\/$/, '');
  return fetch(root + '/api' + path, Object.assign({
    headers: { 'Content-Type': 'application/json' },
    credentials: 'same-origin',
  }, opts || {}));
};

NPI.alert = function (slot, type, message) {
  slot.innerHTML = '<div class="alert alert-' + type + '" role="alert">' + message + '</div>';
};

NPI.escape = function (s) {
  return (s == null ? '' : String(s))
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
};

/* ─── Theme Management ───────────────────────────────────── */

NPI.theme = {
  _pref: localStorage.getItem('npi-theme') || 'system',

  get: function () { return this._pref; },

  apply: function (pref) {
    this._pref = pref;
    localStorage.setItem('npi-theme', pref);
    var resolved = pref;
    if (pref === 'system') {
      resolved = window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
    }
    document.documentElement.setAttribute('data-theme', resolved);
    this._updateToggles();
  },

  toggle: function () {
    var current = document.documentElement.getAttribute('data-theme');
    this.apply(current === 'dark' ? 'light' : 'dark');
  },

  _updateToggles: function () {
    var pref = this._pref;
    document.querySelectorAll('.theme-option').forEach(function (el) {
      el.classList.toggle('active', el.dataset.themeValue === pref);
    });
  },

  init: function () {
    var self = this;
    self.apply(self._pref);

    var btn = document.getElementById('themeToggle');
    if (btn) {
      btn.addEventListener('click', function () { self.toggle(); });
    }

    document.querySelectorAll('.theme-option').forEach(function (el) {
      el.addEventListener('click', function () {
        self.apply(el.dataset.themeValue);
      });
    });

    window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', function () {
      if (self._pref === 'system') self.apply('system');
    });
  }
};

document.addEventListener('DOMContentLoaded', function () {
  NPI.theme.init();
});

/* ─── Toast Notifications ────────────────────────────────────────── */

NPI.toast = function (type, message, duration) {
  var container = document.getElementById('toastContainer');
  if (!container) return;
  var toast = document.createElement('div');
  toast.className = 'toast toast-' + type;
  toast.innerHTML = '<div class="toast-content">' + NPI.escape(message) + '</div><button class="toast-close">&times;</button>';
  container.appendChild(toast);
  // Trigger animation
  requestAnimationFrame(function () { toast.classList.add('show'); });
  var dismiss = function () {
    toast.classList.remove('show');
    setTimeout(function () { toast.remove(); }, 300);
  };
  toast.querySelector('.toast-close').addEventListener('click', dismiss);
  setTimeout(dismiss, duration || 5000);
};
