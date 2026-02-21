const uploadZone = document.getElementById('uploadZone');
const fileInput = document.getElementById('fileInput');
const fileName = document.getElementById('fileName');
const processBtn = document.getElementById('processBtn');
const loading = document.getElementById('loading');
const errorMsg = document.getElementById('errorMsg');
const results = document.getElementById('results');
const extractedDataEl = document.getElementById('extractedData');
const verificationReportEl = document.getElementById('verificationReport');
const sealCard = document.getElementById('sealCard');
const sealImage = document.getElementById('sealImage');
const downloadJson = document.getElementById('downloadJson');
const downloadXlsx = document.getElementById('downloadXlsx');

let selectedFile = null;
let lastResult = null;

// Drag & drop
uploadZone.addEventListener('click', () => fileInput.click());
uploadZone.addEventListener('dragover', (e) => {
  e.preventDefault();
  uploadZone.classList.add('dragover');
});
uploadZone.addEventListener('dragleave', () => uploadZone.classList.remove('dragover'));
uploadZone.addEventListener('drop', (e) => {
  e.preventDefault();
  uploadZone.classList.remove('dragover');
  const file = e.dataTransfer.files[0];
  const ext = file?.name.toLowerCase().slice(-4);
  if (file && (ext === '.pdf' || ext === '.jpg' || file.name.toLowerCase().endsWith('.jpeg'))) {
    setFile(file);
  } else {
    showError('Please drop a PDF or JPG file.');
  }
});

fileInput.addEventListener('change', (e) => {
  const file = e.target.files[0];
  if (file) setFile(file);
});

function setFile(file) {
  selectedFile = file;
  fileName.textContent = file.name;
  processBtn.disabled = false;
  hideError();
}

function showError(msg) {
  errorMsg.textContent = msg;
  errorMsg.classList.add('visible');
}

function hideError() {
  errorMsg.classList.remove('visible');
}

processBtn.addEventListener('click', async () => {
  if (!selectedFile) return;
  processBtn.disabled = true;
  loading.classList.add('visible');
  results.classList.remove('visible');
  hideError();

  const formData = new FormData();
  formData.append('file', selectedFile);

  try {
    const res = await fetch('/api/process', {
      method: 'POST',
      body: formData,
    });
    const data = await res.json();

    if (!res.ok) {
      throw new Error(data.detail || data.message || 'Processing failed');
    }

    lastResult = data;
    renderResults(data);
    results.classList.add('visible');
    results.scrollIntoView({ behavior: 'smooth' });
  } catch (err) {
    showError(err.message || 'Failed to process invoice. Ensure Ollama is running (ollama run llama3.2).');
  } finally {
    loading.classList.remove('visible');
    processBtn.disabled = false;
  }
});

function renderResults(data) {
  const ext = data.extracted || {};
  const report = data.report || {};
  const summary = data.summary || report.summary || {};

  // Extracted data
  const fields = [
    ['invoice_number', 'Invoice Number'],
    ['invoice_date', 'Invoice Date'],
    ['supplier_gst_number', 'Supplier GST'],
    ['bill_to_gst_number', 'Bill To GST'],
    ['po_number', 'PO Number'],
    ['shipping_address', 'Shipping Address'],
    ['seal_and_sign_present', 'Seal/Sign Present'],
    ['no_items', 'Line Items Count'],
    ['subtotal', 'Subtotal'],
    ['discount', 'Discount'],
    ['gst', 'GST'],
    ['final_total', 'Final Total'],
  ];

  let html = '<div class="data-grid">';
  for (const [key, label] of fields) {
    let val = ext[key];
    if (val === null || val === undefined) val = '—';
    else if (typeof val === 'boolean') val = val ? 'Yes' : 'No';
    html += `<div class="data-item"><label>${label}</label><span class="value">${escapeHtml(String(val))}</span></div>`;
  }
  html += '</div>';

  if (ext.line_items && ext.line_items.length > 0) {
    html += '<h4 style="margin: 1rem 0 0.5rem; font-size: 0.9rem;">Line Items</h4>';
    html += '<table class="line-items-table"><thead><tr>';
    for (const h of ['Description', 'HSN/SAC', 'Qty', 'Unit Price', 'Total']) {
      html += `<th>${h}</th>`;
    }
    html += '</tr></thead><tbody>';
    for (const row of ext.line_items) {
      html += '<tr>';
      html += `<td>${escapeHtml(row.description || '—')}</td>`;
      html += `<td>${escapeHtml(String(row.hsn_sac ?? '—'))}</td>`;
      html += `<td>${row.quantity ?? '—'}</td>`;
      html += `<td>${row.unit_price ?? '—'}</td>`;
      html += `<td>${row.total_amount ?? '—'}</td>`;
      html += '</tr>';
    }
    html += '</tbody></table>';
  }
  extractedDataEl.innerHTML = html;

  // Verification report
  const fv = report.field_verification || {};
  let vHtml = '<div class="verification-badges">';
  vHtml += `<span class="badge ${summary.all_fields_confident ? 'success' : 'warning'}">Fields: ${summary.all_fields_confident ? 'OK' : 'Review'}</span>`;
  vHtml += `<span class="badge ${summary.all_line_items_verified ? 'success' : 'warning'}">Line Items: ${summary.all_line_items_verified ? 'OK' : 'Review'}</span>`;
  vHtml += `<span class="badge ${summary.totals_verified ? 'success' : 'error'}">Totals: ${summary.totals_verified ? 'OK' : 'Failed'}</span>`;
  vHtml += '</div>';

  if (summary.issues && summary.issues.length > 0) {
    vHtml += '<p style="margin-bottom: 0.5rem; font-size: 0.85rem;">Issues for manual review:</p>';
    vHtml += '<ul class="issues-list">';
    for (const i of summary.issues) {
      vHtml += `<li>${escapeHtml(i)}</li>`;
    }
    vHtml += '</ul>';
  }

  verificationReportEl.innerHTML = vHtml;

  // Seal image
  if (data.seal_url) {
    sealCard.style.display = 'block';
    sealImage.src = data.seal_url;
  } else {
    sealCard.style.display = 'none';
  }

  // Download links - create blob URLs from JSON, and use xlsx_url for Excel
  const jsonBlob = new Blob([JSON.stringify(ext, null, 2)], { type: 'application/json' });
  downloadJson.href = URL.createObjectURL(jsonBlob);
  downloadJson.download = 'extracted_data.json';

  if (data.xlsx_url) {
    downloadXlsx.href = data.xlsx_url;
    downloadXlsx.style.display = 'inline-flex';
  } else {
    downloadXlsx.style.display = 'none';
  }
}

function escapeHtml(s) {
  const div = document.createElement('div');
  div.textContent = s;
  return div.innerHTML;
}
