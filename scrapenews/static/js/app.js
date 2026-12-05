const searchForm = document.getElementById('search-form');
  const sourceChecks = [...searchForm.querySelectorAll('input[name="site"]')];
  const selectedCount = document.getElementById('selected-count');
  const submitButton = document.getElementById('submit-button');
  const searchProgress = document.getElementById('search-progress');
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

  searchForm.addEventListener('submit', event => {
    if (!sourceChecks.some(item => item.checked)) {
      event.preventDefault();
      alert('Pilih minimal satu sumber berita.');
      return;
    }
    submitButton.disabled = true;
    submitButton.setAttribute('aria-label', 'Pencarian sedang berjalan');
    submitButton.innerHTML = '<span class="spinner spinner-button" aria-hidden="true"></span><span class="button-label">Sedang mencari</span>';
    searchProgress.hidden = false;
    searchForm.setAttribute('aria-busy', 'true');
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

  const resultRows = [...document.querySelectorAll('.result-row')];
  const paginationBar = document.getElementById('results-pagination');
  const paginationSummary = document.getElementById('pagination-summary');
  const paginationControls = document.getElementById('pagination-controls');
  const platformFilters = [...document.querySelectorAll('[data-platform-filter]')];
  const pageSize = 10;
  const visiblePageCount = 4;
  if (paginationBar && resultRows.length) {
    let currentPage = 1;
    let activePlatform = '';

    const renderPage = () => {
      const filteredRows = activePlatform
        ? resultRows.filter(row => row.querySelector('.platform-tag')?.textContent.trim() === activePlatform)
        : resultRows;
      const pageTotal = Math.max(1, Math.ceil(filteredRows.length / pageSize));
      currentPage = Math.min(currentPage, pageTotal);
      const firstIndex = (currentPage - 1) * pageSize;
      resultRows.forEach(row => { row.hidden = true; });
      filteredRows.forEach((row, index) => {
        row.hidden = index < firstIndex || index >= firstIndex + pageSize;
      });
      const sourceLabel = activePlatform ? ` dari ${activePlatform}` : '';
      paginationSummary.textContent = `Menampilkan ${firstIndex + 1}–${Math.min(firstIndex + pageSize, filteredRows.length)} dari ${filteredRows.length} artikel${sourceLabel}`;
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
    renderPage();
  }
