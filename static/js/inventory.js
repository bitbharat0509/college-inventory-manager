let allItems = [];
let editId = null;
let deleteId = null;
let currentPage = 1;
let requestItemId = null;

const PAGE_SIZE = 12;

async function loadItems() {
  allItems = await api('/api/items');
  populateFilters();
  renderTable();
}

function populateFilters() {
  const depts = [...new Set(allItems.map(i => i.department).filter(Boolean))].sort();
  const cats = [...new Set(allItems.map(i => i.category).filter(Boolean))].sort();

  const deptSel = document.getElementById('filterDept');
  const catSel = document.getElementById('filterCat');

  deptSel.innerHTML =
    '<option value="">All Departments</option>' +
    depts.map(d => `<option>${d}</option>`).join('');

  catSel.innerHTML =
    '<option value="">All Categories</option>' +
    cats.map(c => `<option>${c}</option>`).join('');
}

function filterItems() {
  currentPage = 1;
  renderTable();
}

function getFiltered() {
  const search = document.getElementById('searchInput').value.toLowerCase();
  const dept = document.getElementById('filterDept').value;
  const status = document.getElementById('filterStatus').value;
  const cat = document.getElementById('filterCat').value;

  return allItems.filter(i => {
    if (
      search &&
      !i.name.toLowerCase().includes(search) &&
      !i.category.toLowerCase().includes(search)
    ) return false;

    if (dept && i.department !== dept) return false;
    if (status && i.status !== status) return false;
    if (cat && i.category !== cat) return false;

    return true;
  });
}

function renderTable() {
  const filtered = getFiltered();

  const total = filtered.length;
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  currentPage = Math.min(currentPage, pages);

  const start = (currentPage - 1) * PAGE_SIZE;
  const items = filtered.slice(start, start + PAGE_SIZE);

  document.getElementById('pageInfo').textContent =
    total === 0
      ? 'No items found'
      : `Showing ${start + 1}–${Math.min(start + PAGE_SIZE, total)} of ${total} items`;

  // Pagination
  const pb = document.getElementById('pageBtns');
  pb.innerHTML = '';

  for (let p = 1; p <= pages; p++) {
    pb.innerHTML += `
      <button class="page-btn ${p === currentPage ? 'active' : ''}"
        onclick="gotoPage(${p})">
        ${p}
      </button>
    `;
  }

  const tbody = document.getElementById('itemsBody');

  if (items.length === 0) {
    tbody.innerHTML = `
      <tr>
        <td colspan="8">
          <div class="empty-state">
            <i class="fas fa-box-open"></i>
            No items found
          </div>
        </td>
      </tr>
    `;
    return;
  }

  tbody.innerHTML = items.map(i => {

    const statusClass = {
      'Available': 'badge-available',
      'In Use': 'badge-inuse',
      'Damaged': 'badge-damaged'
    }[i.status] || '';

    const isLow = i.quantity <= (i.threshold || 5);

    const qtyHtml = `
      <span class="${isLow ? 'low-qty' : ''}">
        ${i.quantity}${isLow ? ' ⚠' : ''}
      </span>
    `;

    const actions = `
      <div class="row-actions">

        <button class="btn btn-ghost btn-sm btn-icon"
          title="QR Code"
          onclick="showQR('${i.id}')">
          <i class="fas fa-qrcode"></i>
        </button>

        ${
          isAdmin
            ? `
              <button class="btn btn-ghost btn-sm btn-icon"
                title="Edit"
                onclick="openEdit('${i.id}')">
                <i class="fas fa-pen"></i>
              </button>

              <button class="btn btn-danger btn-sm btn-icon"
                title="Delete"
                onclick="openDelete('${i.id}','${i.name.replace(/'/g, "\\'")}')">
                <i class="fas fa-trash"></i>
              </button>
            `
            : `
              <button class="btn btn-primary btn-sm"
                onclick="openRequest('${i.id}','${i.name.replace(/'/g, "\\'")}')">
                <i class="fas fa-bell"></i>
                Request
              </button>
            `
        }

      </div>
    `;

    return `
      <tr>
        <td>
          <code style="font-size:.8rem;color:var(--accent)">
            ${i.id}
          </code>
        </td>

        <td><strong>${i.name}</strong></td>
        <td>${i.category}</td>
        <td>${i.department}</td>
        <td>${qtyHtml}</td>

        <td>
          <span class="badge ${statusClass}">
            ${i.status}
          </span>
        </td>

        <td style="color:var(--muted);font-size:.8rem">
          ${i.updated_at || '—'}
        </td>

        <td>${actions}</td>
      </tr>
    `;
  }).join('');
}

function gotoPage(p) {
  currentPage = p;
  renderTable();
}

// MODALS

function openAdd() {
  editId = null;

  document.getElementById('modalTitle').textContent = 'Add New Item';

  document.getElementById('f-id').disabled = false;

  ['id', 'name', 'qty', 'threshold'].forEach(f => {
    document.getElementById(`f-${f}`).value = '';
  });

  document.getElementById('f-qty').value = 1;
  document.getElementById('f-threshold').value = 5;

  document.getElementById('itemModal').classList.add('open');
}

function openEdit(id) {
  const item = allItems.find(i => i.id === id);

  if (!item) return;

  editId = id;

  document.getElementById('modalTitle').textContent = 'Edit Item';

  document.getElementById('f-id').value = id;
  document.getElementById('f-id').disabled = true;

  document.getElementById('f-name').value = item.name;
  document.getElementById('f-category').value = item.category;
  document.getElementById('f-dept').value = item.department;
  document.getElementById('f-qty').value = item.quantity;
  document.getElementById('f-threshold').value = item.threshold || 5;
  document.getElementById('f-status').value = item.status;

  document.getElementById('itemModal').classList.add('open');
}

function closeModal(id) {
  document.getElementById(id).classList.remove('open');
}

async function saveItem() {
  const payload = {
    id: document.getElementById('f-id').value.trim(),
    name: document.getElementById('f-name').value.trim(),
    category: document.getElementById('f-category').value,
    department: document.getElementById('f-dept').value,
    quantity: +document.getElementById('f-qty').value,
    threshold: +document.getElementById('f-threshold').value,
    status: document.getElementById('f-status').value,
  };

  if (!payload.name || !payload.id) {
    showToast('Please fill required fields', 'error');
    return;
  }

  const btn = document.getElementById('saveBtn');
  btn.disabled = true;

  let res;

  if (editId) {
    res = await api(`/api/items/${editId}`, {
      method: 'PUT',
      body: JSON.stringify(payload)
    });
  } else {
    res = await api('/api/items', {
      method: 'POST',
      body: JSON.stringify(payload)
    });
  }

  btn.disabled = false;

  if (res.success) {
    closeModal('itemModal');
    showToast(editId ? 'Item updated!' : 'Item added!');
    loadItems();
  } else {
    showToast(res.error || 'Error saving item', 'error');
  }
}

function openDelete(id, name) {
  deleteId = id;

  document.getElementById('deleteItemName').textContent = name;

  document.getElementById('deleteModal').classList.add('open');
}

async function confirmDelete() {
  if (!deleteId) return;

  const res = await api(`/api/items/${deleteId}`, {
    method: 'DELETE'
  });

  closeModal('deleteModal');

  if (res.success) {
    showToast('Item deleted');
    loadItems();
  } else {
    showToast(res.error || 'Error deleting', 'error');
  }
}

// REQUEST

function openRequest(id, name) {
  requestItemId = id;

  document.getElementById('req-item').value = name;
  document.getElementById('req-reason').value = '';
  document.getElementById('req-qty').value = 1;

  document.getElementById('requestModal').classList.add('open');
}

async function submitRequest() {

  const payload = {
    item_id: requestItemId,
    reason: document.getElementById('req-reason').value.trim(),
    quantity: +document.getElementById('req-qty').value
  };

  if (!payload.reason) {
    showToast('Please enter request reason', 'error');
    return;
  }

  const res = await api('/api/requests', {
    method: 'POST',
    body: JSON.stringify(payload)
  });

  if (res.success) {
    closeModal('requestModal');
    showToast('Request sent successfully!');
  } else {
    showToast(res.error || 'Failed to send request', 'error');
  }
}

// QR

async function showQR(id) {

  document.getElementById('qrContent').innerHTML = `
    <div style="color:var(--muted);padding:30px;text-align:center">
      <i class="fas fa-spinner fa-spin"></i>
      Generating…
    </div>
  `;

  document.getElementById('qrModal').classList.add('open');

  const data = await api(`/api/qr/${id}`);

  if (data.qr) {

    const item = data.item;

    document.getElementById('qrContent').innerHTML = `
      <img src="${data.qr}"
        alt="QR"
        style="max-width:180px;border-radius:10px;border:1px solid var(--border);" />

      <div class="qr-details">
        <table>
          <tr><td>ID</td><td>${item.id}</td></tr>
          <tr><td>Name</td><td>${item.name}</td></tr>
          <tr><td>Department</td><td>${item.department}</td></tr>
          <tr><td>Status</td><td>${item.status}</td></tr>
        </table>
      </div>
    `;

    document.getElementById('downloadQr').onclick = () => {
      const a = document.createElement('a');
      a.href = data.qr;
      a.download = `qr-${id}.png`;
      a.click();
    };
  }
}

if (location.search.includes('action=add') && isAdmin) {
  openAdd();
}

loadItems();