/* Minimal console interactions: no JSON/API calls. */
(function () {
  'use strict';

  const ERP = {
    toggleSidebar(open) {
      const sidebar = document.getElementById('erpSidebar');
      const overlay = document.getElementById('erpOverlay');
      if (!sidebar) return;
      sidebar.classList.toggle('-translate-x-full', !open);
      if (overlay) overlay.classList.toggle('hidden', !open);
    },
  };
  window.ERP = ERP;

  document.addEventListener('DOMContentLoaded', function () {
    // Confirm destructive forms.
    document.querySelectorAll('form[data-confirm]').forEach(function (form) {
      form.addEventListener('submit', function (event) {
        if (!window.confirm(form.getAttribute('data-confirm'))) {
          event.preventDefault();
        }
      });
    });

    // Auto-submit filter forms when a select changes.
    document.querySelectorAll('form[data-autosubmit] select').forEach(function (select) {
      select.addEventListener('change', function () {
        select.form.submit();
      });
    });

    // Select-all checkbox for tables with row checkboxes.
    const selectAll = document.getElementById('selectAll');
    if (selectAll) {
      selectAll.addEventListener('change', function () {
        document.querySelectorAll('input[name="ids"]').forEach(function (box) {
          box.checked = selectAll.checked;
        });
      });
    }
  });
})();
