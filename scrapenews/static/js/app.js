const toastRegion = document.getElementById('toast-region');
const toastIcons = {
  success: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m5 12.5 4.35 4.2L19.5 6.9"></path></svg>',
  error: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m12 7.5v5M12 16.2v.1"></path><circle cx="12" cy="12" r="8.5"></circle></svg>',
  warning: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 4.5 20 19H4L12 4.5Z"></path><path d="M12 9v4.5M12 16.2v.1"></path></svg>',
  info: '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="8.5"></circle><path d="M12 10.8v5M12 7.8v.1"></path></svg>'
};
const showToast = (message, { type = 'info', title, duration = 5000 } = {}) => {
  if (!toastRegion) return;
  const toast = document.createElement('article');
  toast.className = `toast toast--${type}`;
  toast.style.setProperty('--toast-duration', `${duration}ms`);
  toast.setAttribute('role', type === 'error' ? 'alert' : 'status');
  const label = title || ({ success: 'Berhasil', error: 'Perlu perhatian', warning: 'Perhatian', info: 'Info' }[type]);
  toast.innerHTML = `<span class="toast__icon">${toastIcons[type] || toastIcons.info}</span><div class="toast__content"><strong>${label}</strong><p></p></div><button class="toast__close" type="button" aria-label="Tutup notifikasi"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="m7 7 10 10M17 7 7 17"></path></svg></button><span class="toast__timer" aria-hidden="true"></span>`;
  toast.querySelector('p').textContent = message;
  const dismiss = () => { if (!toast.dataset.closing) { toast.dataset.closing = 'true'; toast.classList.add('is-leaving'); window.setTimeout(() => toast.remove(), 220); } };
  toast.querySelector('.toast__close').addEventListener('click', dismiss);
  toastRegion.append(toast);
  requestAnimationFrame(() => toast.classList.add('is-visible'));
  if (duration > 0) window.setTimeout(dismiss, duration);
  return toast;
};
window.showToast = showToast;

// Keep a notification when an action navigates to another page.  A regular
// toast would be removed together with the current document before it is seen.
const queuedToastKey = 'scrapenews:queued-toast';
const queueToast = (message, options = {}) => {
  try {
    sessionStorage.setItem(queuedToastKey, JSON.stringify({ message, options }));
  } catch (_) {
    // The action itself must still work if browser storage is unavailable.
  }
};
const showQueuedToast = () => {
  try {
    const queued = sessionStorage.getItem(queuedToastKey);
    if (!queued) return;
    sessionStorage.removeItem(queuedToastKey);
    const { message, options } = JSON.parse(queued);
    if (typeof message === 'string') showToast(message, options);
  } catch (_) {
    sessionStorage.removeItem(queuedToastKey);
  }
};
showQueuedToast();

const searchForm = document.getElementById('search-form');
if (searchForm) {
  const sourceChecks = [...searchForm.querySelectorAll('input[name="site"]')];
  const selectedCount = document.getElementById('selected-count');
  const submitButton = document.getElementById('submit-button');
  const updateSelectedCount = () => { selectedCount.textContent = `${sourceChecks.filter(item => item.checked).length} dari ${sourceChecks.length} dipilih`; };
  sourceChecks.forEach(item => item.addEventListener('change', updateSelectedCount));
  const selectAllSources = document.getElementById('select-all-sources');
  if (selectAllSources) {
    const updateSelectAllLabel = () => {
      const allSelected = sourceChecks.every(item => item.checked);
      selectAllSources.textContent = allSelected ? 'Kosongkan pilihan' : 'Pilih semua';
    };
    selectAllSources.addEventListener('click', () => {
      const shouldSelect = !sourceChecks.every(item => item.checked);
      sourceChecks.forEach(item => { item.checked = shouldSelect; });
      updateSelectedCount();
      updateSelectAllLabel();
      showToast(shouldSelect ? 'Semua portal berita telah dipilih.' : 'Pilihan portal telah dikosongkan.', { type: 'success', title: shouldSelect ? 'Semua sumber dipilih' : 'Pilihan diperbarui', duration: 3200 });
    });
    sourceChecks.forEach(item => item.addEventListener('change', updateSelectAllLabel));
    updateSelectAllLabel();
  }

  const formSteps = [...searchForm.querySelectorAll('[data-form-step]')];
  const stepIndicators = [...searchForm.querySelectorAll('[data-step-indicator]')];
  const setActiveStep = step => {
    formSteps.forEach(panel => { panel.hidden = Number(panel.dataset.formStep) !== step; });
    stepIndicators.forEach(indicator => {
      indicator.classList.toggle('is-active', Number(indicator.dataset.stepIndicator) === step);
    });
  };
  searchForm.querySelector('[data-next-step]')?.addEventListener('click', () => {
    const invalidInput = [...formSteps[0].querySelectorAll('input')].find(input => !input.checkValidity());
    if (invalidInput) {
      invalidInput.reportValidity();
      showToast('Lengkapi topik dan periode publikasi sebelum melanjutkan.', { type: 'warning', title: 'Data belum lengkap' });
      return;
    }
    setActiveStep(2);
    searchForm.querySelector('.source-section')?.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  });
  searchForm.querySelector('[data-previous-step]')?.addEventListener('click', () => {
    setActiveStep(1);
    searchForm.querySelector('[name="keyword"]')?.focus();
  });

  searchForm.addEventListener('submit', event => {
    if (!sourceChecks.some(item => item.checked)) {
      event.preventDefault();
      showToast('Pilih minimal satu sumber berita untuk memulai pencarian.', { type: 'error', title: 'Sumber belum dipilih', duration: 6000 });
      return;
    }
    submitButton.disabled = true;
    submitButton.setAttribute('aria-label', 'Pencarian sedang berjalan');
    submitButton.innerHTML = '<span class="spinner spinner-button" aria-hidden="true"></span><span class="button-label">Mengumpulkan artikel dari portal yang dipilih. Proses dapat memerlukan waktu.</span>';
    searchForm.setAttribute('aria-busy', 'true');
    queueToast('Pencarian sedang diproses. Statusnya akan diperbarui otomatis.', { type: 'info', title: 'Pencarian dimulai' });
  });
}

const scrapeJob = document.getElementById('scrape-job');
if (scrapeJob) {
  const statusUrl = scrapeJob.dataset.statusUrl;
  const statusMessage = document.getElementById('job-status-message');
  const progressBar = document.getElementById('job-progress-bar');
  const progressTrack = progressBar?.parentElement;
  const refreshStatus = async () => {
    try {
      const response = await fetch(statusUrl, { headers: { Accept: 'application/json' }, cache: 'no-store' });
      if (!response.ok) return;
      const job = await response.json();
      if (job.status === 'completed' || job.status === 'failed' || job.status === 'cancelled' || job.status === 'interrupted') {
        const messages = {
          completed: ['Pencarian selesai. Hasil dan file ekspor sudah siap.', { type: 'success', title: 'Pencarian selesai' }],
          failed: ['Pencarian tidak dapat diselesaikan. Silakan coba lagi.', { type: 'error', title: 'Pencarian gagal', duration: 6500 }],
          cancelled: ['Pencarian dihentikan. Hasil parsial tetap tersedia bila ada.', { type: 'warning', title: 'Pencarian dihentikan' }],
          interrupted: ['Proses terputus karena server dimulai ulang.', { type: 'error', title: 'Proses terputus', duration: 6500 }]
        };
        const [message, options] = messages[job.status];
        queueToast(message, options);
        window.location.reload();
        return;
      }
      if (statusMessage && job.progress) {
        const { completed = 0, total = 0, current } = job.progress;
        statusMessage.textContent = `${completed} dari ${total} sumber selesai${current ? ` · Memproses ${current}` : ''}.`;
        if (progressBar) progressBar.style.width = `${total ? (completed / total) * 100 : 0}%`;
        progressTrack?.setAttribute('aria-valuenow', String(completed));
      }
    } catch (_) {
      // A temporary connection failure must not imply that the background job stopped.
    }
  };
  window.setInterval(refreshStatus, 2000);
  refreshStatus();
}

const deleteHistoryDialog = document.getElementById('delete-history-dialog');
let pendingDeleteForm = null;
document.querySelectorAll('[data-delete-history]').forEach(form => {
  form.addEventListener('submit', event => {
    event.preventDefault();
    pendingDeleteForm = form;
    deleteHistoryDialog?.showModal();
  });
});
deleteHistoryDialog?.addEventListener('close', () => {
  if (deleteHistoryDialog.returnValue === 'confirm' && pendingDeleteForm) {
    queueToast('Riwayat pencarian beserta file ekspornya telah dihapus.', { type: 'success', title: 'Riwayat dihapus' });
    pendingDeleteForm.submit();
  }
  pendingDeleteForm = null;
});

document.querySelectorAll('.history-rerun').forEach(button => {
  button.closest('form')?.addEventListener('submit', () => {
    queueToast('Parameter pencarian telah dimuat. Anda dapat menyesuaikannya sebelum mencari ulang.', { type: 'info', title: 'Pencarian diulangi' });
  });
});

document.querySelectorAll('[data-history-open]').forEach(link => {
  link.addEventListener('click', () => {
    queueToast('Arsip hasil pencarian dibuka.', { type: 'info', title: 'Riwayat dibuka', duration: 3200 });
  });
});

document.querySelectorAll('.article-link[data-article-open]').forEach(link => {
  link.addEventListener('click', () => {
    showToast('Artikel akan dibuka di tab baru.', { type: 'info', title: 'Membuka artikel', duration: 3200 });
  });
});

document.querySelectorAll('.dl').forEach(link => {
  link.addEventListener('click', () => {
    const format = link.textContent.replace(/^\s*↓\s*/, '').trim() || 'file';
    showToast(`Unduhan ${format} sedang dimulai.`, { type: 'success', title: 'File disiapkan', duration: 3500 });
  });
});

  const timeNode = document.getElementById('current-time');
  const dateNode = document.getElementById('current-date');
  const jakartaTime = new Intl.DateTimeFormat('id-ID', {
    timeZone: 'Asia/Jakarta', hour: '2-digit', minute: '2-digit', hour12: false
  });
  const jakartaDate = new Intl.DateTimeFormat('id-ID', {
    timeZone: 'Asia/Jakarta', weekday: 'long', day: 'numeric', month: 'long', year: 'numeric'
  });
  const updateJakartaClock = () => {
    const now = new Date();
    timeNode.textContent = `${jakartaTime.format(now)} WIB`;
    dateNode.textContent = jakartaDate.format(now);
  };
  updateJakartaClock();
  window.setInterval(updateJakartaClock, 60_000);

  document.querySelector('[data-open-history]')?.addEventListener('click', () => {
    document.getElementById('search-history').open = true;
  });

const historySearch = document.getElementById('history-search');
const historyRows = [...document.querySelectorAll('.history-row')];
const historyPageSize = document.getElementById('history-page-size');
const historyReset = document.getElementById('reset-history-table');
const historyStatus = document.getElementById('history-table-status');
const historyNoResults = document.getElementById('history-no-results');
const historyPagination = document.getElementById('history-pagination');
const historySummary = document.getElementById('history-pagination-summary');
const historyControls = document.getElementById('history-pagination-controls');
const historySortButtons = [...document.querySelectorAll('[data-history-sort]')];
if (historyRows.length) {
  let historyQuery = '';
  let historyPage = 1;
  let historySize = Number(historyPageSize?.value || 10);
  let historySort = '';
  let historyDirection = 'asc';
  const historyValue = (row, key) => {
    const index = { topic: 0, period: 1, articles: 2, saved: 3 }[key];
    const value = row.cells[index]?.textContent.trim() || '';
    return key === 'articles' ? Number(value) : value.toLocaleLowerCase('id-ID');
  };
  const renderHistory = () => {
    let rows = historyQuery ? historyRows.filter(row => row.textContent.toLocaleLowerCase('id-ID').includes(historyQuery)) : historyRows;
    if (historySort) {
      rows = [...rows].sort((a, b) => {
        const left = historyValue(a, historySort);
        const right = historyValue(b, historySort);
        const result = typeof left === 'number' ? left - right : left.localeCompare(right, 'id-ID', { numeric: true });
        return result * (historyDirection === 'asc' ? 1 : -1);
      });
      rows.forEach(row => row.parentElement.append(row));
    }
    const pages = Math.max(1, Math.ceil(rows.length / historySize));
    historyPage = Math.min(historyPage, pages);
    const start = (historyPage - 1) * historySize;
    historyRows.forEach(row => { row.hidden = true; });
    rows.forEach((row, index) => { row.hidden = index < start || index >= start + historySize; });
    historyStatus.textContent = `${rows.length} dari ${historyRows.length} sesi ditemukan`;
    historyNoResults.hidden = rows.length !== 0;
    historyPagination.hidden = rows.length <= historySize;
    historySummary.textContent = `Menampilkan ${rows.length ? start + 1 : 0}–${Math.min(start + historySize, rows.length)} dari ${rows.length} sesi`;
    historyControls.innerHTML = Array.from({ length: pages }, (_, index) => `<button class="page-number" type="button" data-history-page="${index + 1}" ${index + 1 === historyPage ? 'aria-current="page"' : ''}>${index + 1}</button>`).join('');
    historyControls.querySelectorAll('button').forEach(button => button.addEventListener('click', () => { historyPage = Number(button.dataset.historyPage); renderHistory(); }));
    historySortButtons.forEach(button => {
      const active = button.dataset.historySort === historySort;
      button.classList.toggle('is-sorted', active);
      button.dataset.direction = active ? historyDirection : '';
    });
    historyReset.hidden = !historyQuery && !historySort && historySize === 10;
  };
  historySearch?.addEventListener('input', () => { historyQuery = historySearch.value.trim().toLocaleLowerCase('id-ID'); historyPage = 1; renderHistory(); });
  historyPageSize?.addEventListener('change', () => { historySize = Number(historyPageSize.value); historyPage = 1; renderHistory(); });
  historySortButtons.forEach(button => button.addEventListener('click', () => { const key = button.dataset.historySort; historyDirection = historySort === key && historyDirection === 'asc' ? 'desc' : 'asc'; historySort = key; historyPage = 1; renderHistory(); }));
  historyReset?.addEventListener('click', () => { historyQuery = ''; historySort = ''; historyDirection = 'asc'; historySize = 10; historyPage = 1; if (historySearch) historySearch.value = ''; if (historyPageSize) historyPageSize.value = '10'; renderHistory(); });
  renderHistory();
}

  const resultRows = [...document.querySelectorAll('.result-row')];
  const paginationBar = document.getElementById('results-pagination');
  const paginationSummary = document.getElementById('pagination-summary');
  const paginationControls = document.getElementById('pagination-controls');
  const platformFilters = [...document.querySelectorAll('[data-platform-filter]')];
  const methodFilters = [...document.querySelectorAll('[data-method-filter]')];
  const platformSelect = document.getElementById('results-platform-filter');
  const methodSelect = document.getElementById('results-method-filter');
  const searchInput = document.getElementById('results-search');
  const pageSizeSelect = document.getElementById('results-page-size');
  const resetButton = document.getElementById('reset-results-table');
  const tableStatus = document.getElementById('table-status');
  const noResults = document.getElementById('table-no-results');
  const sortButtons = [...document.querySelectorAll('[data-sort]')];
  let pageSize = Number(pageSizeSelect?.value || 10);
  const visiblePageCount = 4;
  if (paginationBar && resultRows.length) {
    let currentPage = 1;
    let activePlatform = '';
    let activeMethod = '';
    let query = '';
    let sortKey = '';
    let sortDirection = 'asc';

    const cellValue = (row, key) => {
      const cells = row.cells;
      const values = { source: cells[1], date: cells[2], scraped: cells[3], title: cells[4], score: cells[5] };
      const text = values[key]?.textContent.trim() || '';
      return key === 'score' ? Number.parseInt(text, 10) || 0 : text.toLocaleLowerCase('id-ID');
    };

    const updateResetButton = () => {
      resetButton.hidden = !activePlatform && !activeMethod && !query && !sortKey && pageSize === 10;
    };

    const renderPage = () => {
      let filteredRows = activePlatform
        ? resultRows.filter(row => row.querySelector('.platform-tag')?.textContent.trim() === activePlatform)
        : resultRows;
      if (activeMethod) filteredRows = filteredRows.filter(row => row.dataset.retrievedVia === activeMethod);
      if (query) filteredRows = filteredRows.filter(row => row.textContent.toLocaleLowerCase('id-ID').includes(query));
      if (sortKey) {
        filteredRows = [...filteredRows].sort((a, b) => cellValue(a, sortKey).localeCompare
          ? cellValue(a, sortKey).localeCompare(cellValue(b, sortKey), 'id-ID', { numeric: true }) * (sortDirection === 'asc' ? 1 : -1)
          : (cellValue(a, sortKey) - cellValue(b, sortKey)) * (sortDirection === 'asc' ? 1 : -1));
        filteredRows.forEach(row => row.parentElement.append(row));
      }
      const pageTotal = Math.max(1, Math.ceil(filteredRows.length / pageSize));
      currentPage = Math.min(currentPage, pageTotal);
      const firstIndex = (currentPage - 1) * pageSize;
      resultRows.forEach(row => { row.hidden = true; });
      filteredRows.forEach((row, index) => {
        row.hidden = index < firstIndex || index >= firstIndex + pageSize;
      });
      const sourceLabel = activePlatform ? ` dari ${activePlatform}` : '';
      const shownStart = filteredRows.length ? firstIndex + 1 : 0;
      paginationSummary.textContent = `Menampilkan ${shownStart}–${Math.min(firstIndex + pageSize, filteredRows.length)} dari ${filteredRows.length} artikel${sourceLabel}`;
      tableStatus.textContent = `${filteredRows.length} dari ${resultRows.length} artikel ditemukan`;
      noResults.hidden = filteredRows.length !== 0;
      paginationBar.hidden = filteredRows.length <= pageSize;

      const firstPage = Math.floor((currentPage - 1) / visiblePageCount) * visiblePageCount + 1;
      const lastPage = Math.min(firstPage + visiblePageCount - 1, pageTotal);
      const buttons = [
        `<button class="page-control" type="button" data-page="${currentPage - 1}" aria-label="Halaman sebelumnya" ${currentPage === 1 ? 'disabled' : ''}>‹</button>`
      ];
      for (let page = firstPage; page <= lastPage; page += 1) {
        buttons.push(`<button class="page-number" type="button" data-page="${page}" aria-label="Halaman ${page}" ${page === currentPage ? 'aria-current="page"' : ''}>${page}</button>`);
      }
      buttons.push(`<button class="page-control" type="button" data-page="${currentPage + 1}" aria-label="Halaman berikutnya" ${currentPage === pageTotal ? 'disabled' : ''}>›</button>`);
      paginationControls.innerHTML = buttons.join('');
      paginationControls.querySelectorAll('button:not(:disabled)').forEach(button => {
        button.addEventListener('click', () => {
          currentPage = Number(button.dataset.page);
          renderPage();
        });
      });
      sortButtons.forEach(button => {
        const isActive = button.dataset.sort === sortKey;
        button.classList.toggle('is-sorted', isActive);
        button.dataset.direction = isActive ? sortDirection : '';
        button.setAttribute('aria-label', `${button.textContent.trim().replace('↕', '')}, ${isActive ? `diurutkan ${sortDirection === 'asc' ? 'menaik' : 'menurun'}` : 'urutkan'}`);
      });
      updateResetButton();
    };

    platformFilters.forEach(filter => {
      filter.addEventListener('click', () => {
        activePlatform = filter.dataset.platformFilter;
        currentPage = 1;
        platformFilters.forEach(item => {
          const active = item === filter;
          item.classList.toggle('is-active', active);
          item.setAttribute('aria-pressed', String(active));
        });
        renderPage();
      });
    });
    methodFilters.forEach(filter => {
      filter.addEventListener('click', () => {
        activeMethod = filter.dataset.methodFilter;
        currentPage = 1;
        methodFilters.forEach(item => {
          const active = item === filter;
          item.classList.toggle('is-active', active);
          item.setAttribute('aria-pressed', String(active));
        });
        renderPage();
      });
    });
    platformSelect?.addEventListener('change', () => {
      activePlatform = platformSelect.value;
      currentPage = 1;
      renderPage();
    });
    methodSelect?.addEventListener('change', () => {
      activeMethod = methodSelect.value;
      currentPage = 1;
      renderPage();
    });
    searchInput?.addEventListener('input', () => {
      query = searchInput.value.trim().toLocaleLowerCase('id-ID');
      currentPage = 1;
      renderPage();
    });
    pageSizeSelect?.addEventListener('change', () => {
      pageSize = Number(pageSizeSelect.value);
      currentPage = 1;
      renderPage();
    });
    sortButtons.forEach(button => button.addEventListener('click', () => {
      const key = button.dataset.sort;
      sortDirection = sortKey === key && sortDirection === 'asc' ? 'desc' : 'asc';
      sortKey = key;
      currentPage = 1;
      renderPage();
    }));
    resetButton?.addEventListener('click', () => {
      activePlatform = '';
      activeMethod = '';
      query = '';
      sortKey = '';
      pageSize = 10;
      currentPage = 1;
      if (searchInput) searchInput.value = '';
      if (pageSizeSelect) pageSizeSelect.value = '10';
      if (platformSelect) platformSelect.value = '';
      if (methodSelect) methodSelect.value = '';
      platformFilters.forEach((item, index) => {
        const active = index === 0;
        item.classList.toggle('is-active', active);
        item.setAttribute('aria-pressed', String(active));
      });
      methodFilters.forEach((item, index) => {
        const active = index === 0;
        item.classList.toggle('is-active', active);
        item.setAttribute('aria-pressed', String(active));
      });
      renderPage();
    });
    renderPage();
  }
