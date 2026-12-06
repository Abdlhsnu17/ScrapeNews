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
      alert('Pilih minimal satu sumber berita.');
      return;
    }
    submitButton.disabled = true;
    submitButton.setAttribute('aria-label', 'Pencarian sedang berjalan');
    submitButton.innerHTML = '<span class="spinner spinner-button" aria-hidden="true"></span><span class="button-label">Mengumpulkan artikel dari portal yang dipilih. Proses dapat memerlukan waktu.</span>';
    searchForm.setAttribute('aria-busy', 'true');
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
      if (job.status === 'completed' || job.status === 'failed') {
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

  const resultRows = [...document.querySelectorAll('.result-row')];
  const paginationBar = document.getElementById('results-pagination');
  const paginationSummary = document.getElementById('pagination-summary');
  const paginationControls = document.getElementById('pagination-controls');
  const platformFilters = [...document.querySelectorAll('[data-platform-filter]')];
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
      resetButton.hidden = !activePlatform && !query && !sortKey && pageSize === 10;
    };

    const renderPage = () => {
      let filteredRows = activePlatform
        ? resultRows.filter(row => row.querySelector('.platform-tag')?.textContent.trim() === activePlatform)
        : resultRows;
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
      query = '';
      sortKey = '';
      pageSize = 10;
      currentPage = 1;
      if (searchInput) searchInput.value = '';
      if (pageSizeSelect) pageSizeSelect.value = '10';
      platformFilters.forEach((item, index) => {
        const active = index === 0;
        item.classList.toggle('is-active', active);
        item.setAttribute('aria-pressed', String(active));
      });
      renderPage();
    });
    renderPage();
  }
