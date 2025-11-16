const API_STORAGE_KEY = 'etl_api_base_url';
const storage = (() => {
  try {
    return window.localStorage;
  } catch (err) {
    return null;
  }
})();

const normalizeUrl = (value) => value?.replace(/\/+$/, '');

const resolveApiBase = () => {
  const stored = storage?.getItem(API_STORAGE_KEY);
  if (stored) return normalizeUrl(stored);

  const metaOverride = document.querySelector('meta[name="api-base-url"]')?.content;
  if (metaOverride) return normalizeUrl(metaOverride);

  const globalOverride = window.API_BASE_URL || window.__API_BASE_URL__;
  if (globalOverride) return normalizeUrl(globalOverride);

  const urlParam = new URLSearchParams(window.location.search).get('api');
  if (urlParam) return normalizeUrl(urlParam);

  const { protocol, hostname, port } = window.location;
  const safeProtocol = protocol === 'http:' || protocol === 'https:' ? protocol : 'http:';
  if (Number(port) === 3000) {
    return normalizeUrl(`${safeProtocol}//${hostname}:8000`);
  }
  const targetHost = hostname || '127.0.0.1';
  return normalizeUrl(`${safeProtocol}//${targetHost}:8000`);
};

let apiBaseUrl = resolveApiBase();

const elements = {
  apiTarget: document.getElementById('api-target'),
  apiForm: document.getElementById('api-config'),
  apiInput: document.getElementById('api-base-input'),
  errorBox: document.getElementById('error-box'),
  uploadForm: document.getElementById('upload-form'),
  sourceInput: document.getElementById('source-input'),
  fileInput: document.getElementById('file-input'),
  uploadBtn: document.getElementById('upload-btn'),
  uploadResult: document.getElementById('upload-result'),
  schemaBtn: document.getElementById('view-schema-btn'),
  recordsBtn: document.getElementById('view-records-btn'),
  historyBtn: document.getElementById('view-history-btn'),
  schemaContent: document.getElementById('schema-content'),
  recordsContent: document.getElementById('records-content'),
  historyContent: document.getElementById('history-content'),
  queryInput: document.getElementById('query-input'),
  runQueryBtn: document.getElementById('run-query-btn'),
  queryResults: document.getElementById('query-results'),
};

let currentSourceId = '';

const updateApiDisplay = () => {
  if (elements.apiTarget) {
    elements.apiTarget.textContent = apiBaseUrl || 'not set';
  }
  if (elements.apiInput && document.activeElement !== elements.apiInput) {
    elements.apiInput.value = apiBaseUrl || '';
  }
};

const applyApiBase = (value, { persist } = { persist: false }) => {
  const normalized = normalizeUrl(value);
  if (!normalized) return null;
  apiBaseUrl = normalized;
  if (persist && storage) {
    storage.setItem(API_STORAGE_KEY, normalized);
  }
  updateApiDisplay();
  return normalized;
};

applyApiBase(apiBaseUrl);

function showError(message = '') {
  if (!message) {
    elements.errorBox.hidden = true;
    elements.errorBox.textContent = '';
  } else {
    elements.errorBox.hidden = false;
    elements.errorBox.textContent = message;
  }
}

function toggleMuted(target, muted) {
  target.classList.toggle('muted', muted);
}

function updateBlock(target, content, muted = false) {
  target.innerHTML = '';
  toggleMuted(target, muted);
  if (typeof content === 'string') {
    target.textContent = content;
  } else if (Array.isArray(content)) {
    content.forEach((node) => target.appendChild(node));
  } else if (content instanceof Node) {
    target.appendChild(content);
  }
}

function setBusy(button, busy, text = 'Working…') {
  if (!button) return;
  if (busy) {
    if (!button.dataset.originalText) {
      button.dataset.originalText = button.textContent;
    }
    button.textContent = text;
    button.disabled = true;
  } else {
    button.textContent = button.dataset.originalText || button.textContent;
    button.disabled = false;
  }
}

function enableDataButtons(enabled) {
  [elements.schemaBtn, elements.recordsBtn, elements.historyBtn].forEach((btn) => {
    btn.disabled = !enabled;
  });
}

function formatValue(value) {
  if (value === null || value === undefined || value === '') return '—';
  if (typeof value === 'object') return JSON.stringify(value);
  return value;
}

async function request(path, options = {}) {
  let response;
  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), 30000); // 30 second timeout
  
  try {
    const startTime = performance.now();
    response = await fetch(`${apiBaseUrl}${path}`, {
      ...options,
      signal: controller.signal,
    });
    const endTime = performance.now();
    console.debug(`API request to ${path} took ${(endTime - startTime).toFixed(0)}ms`);
  } catch (err) {
    if (err.name === 'AbortError') {
      throw new Error(`Request timeout. The API at ${apiBaseUrl} took too long to respond.`);
    }
    throw new Error(`Could not reach the API at ${apiBaseUrl}. Is it running and accessible?`);
  } finally {
    clearTimeout(timeoutId);
  }

  const text = await response.text();
  let data = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch (err) {
      data = text;
    }
  }

  if (!response.ok) {
    const message = typeof data === 'string' ? data : data?.detail || data?.message;
    throw new Error(message || 'Request failed');
  }

  return data ?? null;
}

function buildTable(rows) {
  if (!Array.isArray(rows) || !rows.length) return null;
  const columns = Array.from(
    rows.reduce((set, row) => {
      if (row && typeof row === 'object') {
        Object.keys(row).forEach((key) => set.add(key));
      }
      return set;
    }, new Set())
  );
  if (!columns.length) return null;

  const table = document.createElement('table');
  const thead = document.createElement('thead');
  const headerRow = document.createElement('tr');
  columns.forEach((col) => {
    const th = document.createElement('th');
    th.textContent = col;
    headerRow.appendChild(th);
  });
  thead.appendChild(headerRow);

  const tbody = document.createElement('tbody');
  rows.forEach((row) => {
    const tr = document.createElement('tr');
    columns.forEach((col) => {
      const td = document.createElement('td');
      td.textContent = formatValue(row?.[col]);
      tr.appendChild(td);
    });
    tbody.appendChild(tr);
  });

  table.append(thead, tbody);
  return table;
}

function renderUploadDetails(data) {
  const fragment = document.createDocumentFragment();
  ['source_id', 'file_id', 'schema_id'].forEach((key) => {
    const p = document.createElement('p');
    const label = key.replace(/_/g, ' ');
    const strong = document.createElement('strong');
    strong.textContent = label + ':';
    const valueSpan = document.createElement('span');
    valueSpan.textContent = ' ' + formatValue(data?.[key]);
    p.appendChild(strong);
    p.appendChild(valueSpan);
    fragment.appendChild(p);
  });

  if (data?.parsed_fragments_summary) {
    const summary = document.createElement('pre');
    summary.textContent = JSON.stringify(data.parsed_fragments_summary, null, 2);
    fragment.appendChild(summary);
  }

  updateBlock(elements.uploadResult, fragment);
}

function requireSourceId() {
  const value = (currentSourceId || elements.sourceInput.value || '').trim();
  if (!value) {
    showError('Enter a source ID first.');
    return null;
  }
  return value;
}

async function handleUpload(event) {
  event.preventDefault();
  showError('');

  const sourceId = elements.sourceInput.value.trim();
  const file = elements.fileInput.files[0];
  if (!sourceId || !file) {
    showError('Provide both a source ID and a file.');
    return;
  }

  const formData = new FormData();
  formData.append('source_id', sourceId);
  formData.append('file', file);

  setBusy(elements.uploadBtn, true, 'Uploading…');
  updateBlock(elements.uploadResult, 'Uploading file…', true);

  try {
    const data = await request('/upload', { method: 'POST', body: formData });
    currentSourceId = data?.source_id || sourceId;
    elements.sourceInput.value = currentSourceId;
    renderUploadDetails(data);
    enableDataButtons(true);
  } catch (err) {
    updateBlock(elements.uploadResult, 'Upload failed. Try again.', true);
    showError(err.message);
  } finally {
    setBusy(elements.uploadBtn, false);
  }
}

async function loadSchema() {
  const sourceId = requireSourceId();
  if (!sourceId) return;
  showError('');
  updateBlock(elements.schemaContent, 'Loading schema…', true);
  setBusy(elements.schemaBtn, true, 'Loading…');
  try {
    const data = await request(`/schema?source_id=${encodeURIComponent(sourceId)}`);
    const nodes = [];
    const meta = document.createElement('p');
    const metaStrong = document.createElement('strong');
    metaStrong.textContent = 'Schema: ';
    const schemaSpan = document.createElement('span');
    schemaSpan.textContent = formatValue(data.schema_id) + ' | ';
    const genStrong = document.createElement('strong');
    genStrong.textContent = 'Generated: ';
    const genSpan = document.createElement('span');
    genSpan.textContent = formatValue(data.generated_at);
    meta.appendChild(metaStrong);
    meta.appendChild(schemaSpan);
    meta.appendChild(genStrong);
    meta.appendChild(genSpan);
    nodes.push(meta);

    const fields = Array.isArray(data.fields) ? data.fields : [];
    if (fields.length) {
      const table = buildTable(fields);
      if (table) nodes.push(table);
    } else {
      const p = document.createElement('p');
      p.textContent = 'No fields returned.';
      nodes.push(p);
    }
    updateBlock(elements.schemaContent, nodes);
  } catch (err) {
    updateBlock(elements.schemaContent, 'Failed to load schema.', true);
    showError(err.message);
  } finally {
    setBusy(elements.schemaBtn, false);
  }
}

async function loadRecords() {
  const sourceId = requireSourceId();
  if (!sourceId) return;
  showError('');
  updateBlock(elements.recordsContent, 'Loading records…', true);
  setBusy(elements.recordsBtn, true, 'Loading…');
  try {
    const data = await request(
      `/records?source_id=${encodeURIComponent(sourceId)}&query_id=raw_extract`
    );
    const rows = data?.records || data?.rows || [];
    if (!rows.length) {
      updateBlock(elements.recordsContent, 'No records available yet.', true);
    } else {
      const table = buildTable(rows);
      if (table) {
        updateBlock(elements.recordsContent, table);
      } else {
        const pre = document.createElement('pre');
        pre.textContent = JSON.stringify(rows, null, 2);
        updateBlock(elements.recordsContent, pre);
      }
    }
  } catch (err) {
    updateBlock(elements.recordsContent, 'Failed to load records.', true);
    showError(err.message);
  } finally {
    setBusy(elements.recordsBtn, false);
  }
}

async function loadHistory() {
  const sourceId = requireSourceId();
  if (!sourceId) return;
  showError('');
  updateBlock(elements.historyContent, 'Loading history…', true);
  setBusy(elements.historyBtn, true, 'Loading…');
  try {
    const data = await request(`/schema/history?source_id=${encodeURIComponent(sourceId)}`);
    const history = Array.isArray(data) ? data : data?.history || [];
    if (!history.length) {
      updateBlock(elements.historyContent, 'No history yet.', true);
      return;
    }
    const list = document.createElement('ul');
    history
      .slice()
      .reverse()
      .forEach((item) => {
        const li = document.createElement('li');
        const strong = document.createElement('strong');
        strong.textContent = item.schema_id || 'Unknown';
        const dateBr = document.createElement('br');
        const small = document.createElement('small');
        const diffSummary = JSON.stringify(item.diff_summary || item.diff || {}, null, 0);
        small.textContent = ` — ${item.generated_at || 'Unknown'} `;
        const diffSmall = document.createElement('small');
        diffSmall.textContent = diffSummary;
        li.appendChild(strong);
        li.textContent += ' — ';
        li.appendChild(strong);
        li.appendChild(dateBr);
        li.appendChild(diffSmall);
        list.appendChild(li);
      });
    updateBlock(elements.historyContent, list);
  } catch (err) {
    updateBlock(elements.historyContent, 'Failed to load schema history.', true);
    showError(err.message);
  } finally {
    setBusy(elements.historyBtn, false);
  }
}

async function runQuery() {
  const sourceId = requireSourceId();
  if (!sourceId) return;
  const nlQuery = elements.queryInput.value.trim();
  if (!nlQuery) {
    showError('Type a natural language question first.');
    return;
  }
  showError('');
  updateBlock(elements.queryResults, 'Running query…', true);
  setBusy(elements.runQueryBtn, true, 'Running…');
  try {
    const data = await request('/query', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ source_id: sourceId, nl_query: nlQuery }),
    });
    const rows = data?.rows || [];
    if (!rows.length) {
      updateBlock(elements.queryResults, 'No rows returned for this question.', true);
    } else {
      const table = buildTable(rows);
      if (table) {
        updateBlock(elements.queryResults, table);
      } else {
        const pre = document.createElement('pre');
        pre.textContent = JSON.stringify(rows, null, 2);
        updateBlock(elements.queryResults, pre);
      }
      if (data.query_id) {
        const p = document.createElement('p');
        p.style.marginTop = '0.75rem';
        p.style.fontSize = '0.9rem';
        p.style.color = '#6c7687';
        p.textContent = `Query ID: ${data.query_id}`;
        elements.queryResults.appendChild(p);
      }
    }
  } catch (err) {
    updateBlock(elements.queryResults, 'Query failed.', true);
    showError(err.message);
  } finally {
    setBusy(elements.runQueryBtn, false);
  }
}

if (elements.apiForm && elements.apiInput) {
  elements.apiForm.addEventListener('submit', (event) => {
    event.preventDefault();
    const value = elements.apiInput.value.trim();
    if (!value) {
      showError('Enter an API base URL.');
      return;
    }
    applyApiBase(value, { persist: true });
    showError('');
  });
}

// Wire up events
elements.uploadForm.addEventListener('submit', handleUpload);
elements.schemaBtn.addEventListener('click', loadSchema);
elements.recordsBtn.addEventListener('click', loadRecords);
elements.historyBtn.addEventListener('click', loadHistory);
elements.runQueryBtn.addEventListener('click', runQuery);
