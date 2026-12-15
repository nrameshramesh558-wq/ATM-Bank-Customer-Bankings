let adminToken = sessionStorage.getItem('atmAdminToken') || '';
const $ = id => document.getElementById(id);
const money = value => Number(value).toLocaleString('en-IN', {minimumFractionDigits: 2, maximumFractionDigits: 2});
function showMessage(text, ok = false) {
  $('adminLoginMessage').textContent = text || '';
  $('adminLoginMessage').style.color = ok ? '#16845b' : '#c44343';
}
function errorText(detail) {
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) return detail.map(item => item.msg || 'Invalid input').join(' ');
  return detail?.message || detail?.msg || 'Request failed.';
}
async function api(path, method = 'GET', body = null) {
  const headers = {};
  if (adminToken) headers.Authorization = `Bearer ${adminToken}`;
  if (body !== null) headers['Content-Type'] = 'application/json';
  const response = await fetch(path, {method, headers, body: body === null ? undefined : JSON.stringify(body)});
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(errorText(data.detail));
  return data;
}
function cell(row, value) {
  const td = document.createElement('td');
  td.textContent = value ?? '';
  row.appendChild(td);
  return td;
}
function actionButton(label, className, handler) {
  const button = document.createElement('button');
  button.type = 'button';
  button.className = className;
  button.textContent = label;
  button.addEventListener('click', handler);
  return button;
}
async function loadDashboard() {
  const [summary, accounts] = await Promise.all([
    api('/admin/summary'),
    api(`/admin/accounts?q=${encodeURIComponent($('accountSearch').value.trim())}&include_closed=${$('showClosed').checked}`)
  ]);
  $('totalAccounts').textContent = summary.total_accounts;
  $('blockedAccounts').textContent = summary.blocked_accounts;
  $('closedAccounts').textContent = summary.closed_accounts;
  $('totalBalance').textContent = money(summary.total_balance);
  const tbody = $('accountRows');
  tbody.replaceChildren();
  if (!accounts.length) {
    const row = document.createElement('tr');
    const td = cell(row, 'No matching customer accounts.');
    td.colSpan = 6;
    tbody.appendChild(row);
    return;
  }
  accounts.forEach(account => {
    const row = document.createElement('tr');
    cell(row, account.account_no);
    cell(row, account.name);
    const contact = `${account.email}\n${account.mobile}`;
    const contactCell = cell(row, contact);
    contactCell.className = 'contact-cell';
    cell(row, `₹${money(account.balance)}`);
    const status = account.closed ? 'Closed' : account.blocked ? 'Blocked' : 'Active';
    cell(row, status).className = account.closed ? 'status-closed' : account.blocked ? 'status-blocked' : 'status-active';
    const actions = document.createElement('td');
    actions.className = 'action-cell';
    actions.appendChild(actionButton('Statement', 'small-action', () => viewStatement(account)));
    if (!account.closed) {
      actions.appendChild(actionButton(account.blocked ? 'Unblock' : 'Block', 'small-action', () => toggleBlock(account)));
      actions.appendChild(actionButton('Delete', 'small-action danger-outline', () => closeAccount(account)));
    }
    row.appendChild(actions);
    tbody.appendChild(row);
  });
}
async function viewStatement(account) {
  try {
    const rows = await api(`/admin/accounts/${account.account_no}/statement`);
    $('statementTitle').textContent = `${account.name} — ${account.account_no}`;
    const tbody = $('adminStatementRows');
    tbody.replaceChildren();
    rows.forEach(item => {
      const row = document.createElement('tr');
      cell(row, item.time);
      cell(row, item.type);
      cell(row, item.related_account || '—');
      cell(row, `₹${money(item.amount)}`);
      cell(row, `₹${money(item.balance)}`);
      tbody.appendChild(row);
    });
    if (!rows.length) {
      const row = document.createElement('tr');
      const td = cell(row, 'No transactions available.');
      td.colSpan = 5;
      tbody.appendChild(row);
    }
    $('customerStatementPanel').classList.remove('hidden');
    $('customerStatementPanel').scrollIntoView({behavior: 'smooth', block: 'start'});
  } catch (error) {
    window.alert(error.message);
  }
}
async function toggleBlock(account) {
  const action = account.blocked ? 'unblock' : 'block';
  if (!window.confirm(`${action[0].toUpperCase() + action.slice(1)} ${account.name}'s account?`)) return;
  try {
    await api(`/admin/accounts/${account.account_no}/block?blocked=${!account.blocked}`, 'PATCH');
    await loadDashboard();
  } catch (error) {
    window.alert(error.message);
  }
}
async function closeAccount(account) {
  if (!window.confirm(`Delete/close account ${account.account_no}? The account must have a zero balance. Transaction history will be retained for audit.`)) return;
  try {
    const result = await api(`/admin/accounts/${account.account_no}`, 'DELETE');
    window.alert(result.message);
    await loadDashboard();
  } catch (error) {
    window.alert(error.message);
  }
}
function showAdminDashboard() {
  $('adminLoginView').classList.add('hidden');
  $('adminView').classList.remove('hidden');
}
$('adminLoginForm').addEventListener('submit', async event => {
  event.preventDefault();
  showMessage('Signing in…');
  try {
    const result = await api('/admin/login', 'POST', {admin_key: $('adminKey').value});
    adminToken = result.access_token;
    sessionStorage.setItem('atmAdminToken', adminToken);
    $('adminKey').value = '';
    await loadDashboard();
    showAdminDashboard();
  } catch (error) {
    adminToken = '';
    sessionStorage.removeItem('atmAdminToken');
    showMessage(error.message);
  }
});
$('adminRefreshBtn').addEventListener('click', () => loadDashboard().catch(error => window.alert(error.message)));
$('accountSearch').addEventListener('input', () => {
  clearTimeout(window.adminSearchDelay);
  window.adminSearchDelay = setTimeout(() => loadDashboard().catch(error => window.alert(error.message)), 250);
});
$('showClosed').addEventListener('change', () => loadDashboard().catch(error => window.alert(error.message)));
$('closeStatementBtn').addEventListener('click', () => $('customerStatementPanel').classList.add('hidden'));
$('adminLogoutBtn').addEventListener('click', async () => {
  try { await api('/logout', 'POST'); } catch (_) { /* session may have expired */ }
  adminToken = '';
  sessionStorage.removeItem('atmAdminToken');
  $('adminView').classList.add('hidden');
  $('adminLoginView').classList.remove('hidden');
});
if (adminToken) {
  loadDashboard().then(showAdminDashboard).catch(() => {
    adminToken = '';
    sessionStorage.removeItem('atmAdminToken');
  });
}
