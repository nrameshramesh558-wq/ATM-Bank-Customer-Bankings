let accountNo = '';
let activeTab = 'deposit';
let accessToken = sessionStorage.getItem('atmCustomerToken') || '';
const $ = id => document.getElementById(id);
const money = value => Number(value).toLocaleString('en-IN', {minimumFractionDigits: 2, maximumFractionDigits: 2});

function normalizeGmailAddress(value) {
  const email = String(value || '').trim().toLowerCase();
  return /^[a-z0-9][a-z0-9._+-]*@gmail\.com$/.test(email) ? email : null;
}

function normalizeIndianMobile(value) {
  let phone = String(value || '').replace(/[\s()-]/g, '');
  if (phone.startsWith('+91')) phone = phone.slice(3);
  else if (phone.startsWith('0091')) phone = phone.slice(4);
  else if (phone.startsWith('91') && phone.length === 12) phone = phone.slice(2);
  else if (phone.startsWith('0') && phone.length === 11) phone = phone.slice(1);
  return /^[6-9]\d{9}$/.test(phone) ? phone : null;
}

function message(id, text, ok = false) {
  const element = $(id);
  element.textContent = text || '';
  element.style.color = ok ? '#16845b' : '#c44343';
}
function readableError(detail) {
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) return detail.map(item => {
    const where = Array.isArray(item.loc) ? item.loc.slice(1).join(' → ') : '';
    return `${where ? where + ': ' : ''}${item.msg || 'Invalid input'}`;
  }).join(' ');
  if (detail && typeof detail === 'object') return detail.message || detail.msg || JSON.stringify(detail);
  return 'Request failed. Please check your details and try again.';
}
async function api(path, method = 'GET', body = null) {
  const headers = {};
  if (accessToken) headers.Authorization = `Bearer ${accessToken}`;
  if (body !== null) headers['Content-Type'] = 'application/json';
  const response = await fetch(path, {method, headers, body: body === null ? undefined : JSON.stringify(body)});
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(readableError(data.detail ?? data.message));
  return data;
}
function addCell(row, text, className = '') {
  const cell = document.createElement('td');
  cell.textContent = text;
  if (className) cell.className = className;
  row.appendChild(cell);
  return cell;
}
function renderTransactionRows(items, target, showAll = false) {
  target.replaceChildren();
  if (!items.length) {
    const row = document.createElement('tr');
    const cell = addCell(row, 'No transactions available.');
    cell.colSpan = 5;
    target.appendChild(row);
    return;
  }
  items.forEach(item => {
    const row = document.createElement('tr');
    addCell(row, item.time || '');
    addCell(row, item.type || '');
    addCell(row, item.related_account || '—');
    const amount = Number(item.amount || 0);
    const credit = ['Deposit', 'Opening Deposit', 'Transfer Received'].includes(item.type);
    addCell(row, `${credit ? '+' : item.type === 'Account Closed' ? '' : '−'} ₹${money(amount)}`, credit ? 'credit' : 'debit');
    addCell(row, `₹${money(item.balance || 0)}`);
    target.appendChild(row);
  });
}
async function refresh() {
  const [profile, balance, statement] = await Promise.all([
    api('/me'), api('/me/balance'), api('/me/statement')
  ]);
  accountNo = profile.account_no;
  $('customerName').textContent = profile.name;
  $('accountEnding').textContent = accountNo.slice(-4);
  $('statementAccountLabel').textContent = `${profile.name} · Account ${accountNo}`;
  $('balance').textContent = money(balance.balance);
  $('transactions').replaceChildren();
  statement.slice(0, 5).forEach(item => {
    const row = document.createElement('div');
    row.className = 'transaction';
    const left = document.createElement('div');
    left.textContent = item.type;
    const date = document.createElement('span');
    date.className = 'tx-date';
    date.textContent = item.time;
    left.appendChild(date);
    const amount = document.createElement('span');
    const credit = ['Deposit', 'Opening Deposit', 'Transfer Received'].includes(item.type);
    amount.className = credit ? 'credit' : 'debit';
    amount.textContent = `${credit ? '+' : '−'} ₹${money(item.amount)}`;
    row.append(left, amount);
    $('transactions').appendChild(row);
  });
  renderTransactionRows(statement, $('statementRows'), true);
}
function showAuthForm(which) {
  $('loginForm').classList.toggle('hidden', which !== 'login');
  $('registerForm').classList.toggle('hidden', which !== 'register');
  $('forgotPinForm').classList.toggle('hidden', which !== 'forgot');
  message('loginMessage', '');
  message('registerMessage', '');
  message('forgotPinMessage', '');
}
function showCustomerView() {
  $('loginView').classList.add('hidden');
  $('appView').classList.remove('hidden');
}
function showLoginView() {
  $('appView').classList.add('hidden');
  $('loginView').classList.remove('hidden');
}

$('showRegister').addEventListener('click', () => showAuthForm('register'));
$('showLogin').addEventListener('click', () => showAuthForm('login'));
$('showForgotPin').addEventListener('click', () => showAuthForm('forgot'));
$('backToLogin').addEventListener('click', () => showAuthForm('login'));

$('registerForm').addEventListener('submit', async event => {
  event.preventDefault();
  const email = normalizeGmailAddress($('regEmail').value);
  const mobile = normalizeIndianMobile($('regMobile').value);
  const pin = $('regPin').value.trim();
  const deposit = Number($('openingDeposit').value);
  if (!email) return message('registerMessage', 'Use a valid Gmail address ending with @gmail.com.');
  if (!mobile) return message('registerMessage', 'Enter a valid Indian mobile number starting with 6, 7, 8 or 9.');
  if (!/^\d{4}$/.test(pin)) return message('registerMessage', 'PIN must contain exactly 4 digits.');
  if (!Number.isFinite(deposit) || deposit <= 0) return message('registerMessage', 'Opening deposit must be greater than zero.');
  message('registerMessage', 'Creating your account…');
  try {
    const result = await api('/register', 'POST', {
      name: $('regName').value.trim(), email, mobile, pin, opening_deposit: deposit
    });
    $('accountNo').value = result.account_no;
    $('pin').value = '';
    showAuthForm('login');
    message('loginMessage', `Account created! Your account number is ${result.account_no}. Please sign in with your PIN.`, true);
  } catch (error) {
    message('registerMessage', error.message);
  }
});

$('forgotPinForm').addEventListener('submit', async event => {
  event.preventDefault();
  const account = $('recoveryAccountNo').value.trim();
  const email = normalizeGmailAddress($('recoveryEmail').value);
  const mobile = normalizeIndianMobile($('recoveryMobile').value);
  const newPin = $('recoveryNewPin').value.trim();
  const confirmPin = $('recoveryConfirmPin').value.trim();
  if (!/^\d{14}$/.test(account)) return message('forgotPinMessage', 'Enter a valid 14-digit account number.');
  if (!email) return message('forgotPinMessage', 'Enter the registered Gmail address ending with @gmail.com.');
  if (!mobile) return message('forgotPinMessage', 'Enter the registered Indian mobile number.');
  if (!/^\d{4}$/.test(newPin)) return message('forgotPinMessage', 'New PIN must contain exactly four digits.');
  if (newPin !== confirmPin) return message('forgotPinMessage', 'New PIN and confirmation do not match.');
  message('forgotPinMessage', 'Verifying account details…', true);
  const submitButton = $('forgotPinForm').querySelector('button[type="submit"]');
  submitButton.disabled = true;
  try {
    const result = await api('/forgot-pin', 'POST', {account_no: account, email, mobile, new_pin: newPin});
    $('accountNo').value = account;
    $('pin').value = '';
    $('forgotPinForm').reset();
    showAuthForm('login');
    message('loginMessage', result.message || 'PIN reset. Sign in using your new PIN.', true);
  } catch (error) {
    message('forgotPinMessage', error.message);
  } finally {
    submitButton.disabled = false;
  }
});

$('loginForm').addEventListener('submit', async event => {
  event.preventDefault();
  message('loginMessage', 'Signing in…');
  try {
    const result = await api('/login', 'POST', {account_no: $('accountNo').value.trim(), pin: $('pin').value.trim()});
    accessToken = result.access_token;
    sessionStorage.setItem('atmCustomerToken', accessToken);
    await refresh();
    showCustomerView();
    $('pin').value = '';
  } catch (error) {
    accessToken = '';
    sessionStorage.removeItem('atmCustomerToken');
    message('loginMessage', error.message);
  }
});

function setTab(tab) {
  activeTab = tab;
  document.querySelectorAll('.tab').forEach(button => button.classList.toggle('active', button.dataset.tab === tab));
  $('recipientGroup').classList.toggle('hidden', tab !== 'transfer');
  $('transactionButton').textContent = tab === 'deposit' ? 'Deposit funds' : tab === 'withdraw' ? 'Withdraw cash' : 'Transfer funds';
  message('transactionMessage', '');
}
document.querySelectorAll('.tab').forEach(button => button.addEventListener('click', () => setTab(button.dataset.tab)));

$('transactionForm').addEventListener('submit', async event => {
  event.preventDefault();
  const amount = Number($('amount').value);
  if (!Number.isFinite(amount) || amount <= 0) return message('transactionMessage', 'Enter an amount greater than zero.');
  try {
    let result;
    if (activeTab === 'deposit') result = await api('/me/deposit', 'POST', {amount});
    else if (activeTab === 'withdraw') result = await api('/me/withdraw', 'POST', {amount});
    else {
      const recipient = $('recipient').value.trim();
      if (!/^\d{14}$/.test(recipient)) throw new Error('Enter a valid 14-digit recipient account number.');
      result = await api('/me/transfer', 'POST', {to_account: recipient, amount});
    }
    message('transactionMessage', result.message || 'Transaction successful.', true);
    $('amount').value = '';
    $('recipient').value = '';
    await refresh();
  } catch (error) {
    message('transactionMessage', error.message);
  }
});

$('refreshBtn').addEventListener('click', () => refresh().catch(error => message('transactionMessage', error.message)));
$('changePinToggle').addEventListener('click', () => {
  const panel = $('changePinPanel');
  const opening = panel.classList.contains('hidden');
  panel.classList.toggle('hidden', !opening);
  $('changePinToggle').setAttribute('aria-expanded', String(opening));
  $('changePinToggle').textContent = opening ? 'Cancel PIN change' : 'Change PIN';
  if (opening) {
    panel.scrollIntoView({behavior: 'smooth', block: 'center'});
    $('oldPin').focus({preventScroll: true});
  } else {
    $('changePinForm').reset();
    message('pinMessage', '');
  }
});
$('changePinForm').addEventListener('submit', async event => {
  event.preventDefault();
  const oldPin = $('oldPin').value.trim();
  const newPin = $('newPin').value.trim();
  const confirmPin = $('confirmPin').value.trim();
  if (!/^\d{4}$/.test(oldPin) || !/^\d{4}$/.test(newPin)) return message('pinMessage', 'PIN values must contain exactly four digits.');
  if (newPin !== confirmPin) return message('pinMessage', 'New PIN and confirmation do not match.');
  if (oldPin === newPin) return message('pinMessage', 'Choose a PIN different from your current PIN.');
  const submitButton = $('changePinSubmit');
  submitButton.disabled = true;
  submitButton.textContent = 'Updating…';
  try {
    const result = await api('/me/change-pin', 'POST', {old_pin: oldPin, new_pin: newPin});
    message('pinMessage', result.message || 'PIN changed successfully.', true);
    $('changePinForm').reset();
    $('newPin').focus();
  } catch (error) {
    message('pinMessage', error.message);
  } finally {
    submitButton.disabled = false;
    submitButton.textContent = 'Update PIN';
  }
});

$('printStatementBtn').addEventListener('click', () => window.print());
$('downloadPdfBtn').addEventListener('click', async () => {
  try {
    const response = await fetch('/me/statement.pdf', {headers: {Authorization: `Bearer ${accessToken}`}});
    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      throw new Error(readableError(data.detail));
    }
    const blob = await response.blob();
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = `ATM_Statement_${accountNo}.pdf`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  } catch (error) {
    window.alert(error.message);
  }
});

async function signOut() {
  try { await api('/logout', 'POST'); } catch (_) { /* Expired sessions are already unusable. */ }
  accessToken = '';
  accountNo = '';
  sessionStorage.removeItem('atmCustomerToken');
  $('loginForm').reset();
  $('changePinForm').reset();
  showLoginView();
  message('loginMessage', '');
  setTab('deposit');
}
$('logoutBtn').addEventListener('click', signOut);
$('closeAccountBtn').addEventListener('click', async () => {
  const confirmed = window.confirm('Close this account? You must have a zero balance. Transaction records will be retained for audit. This action cannot be undone.');
  if (!confirmed) return;
  try {
    const result = await api('/me/account', 'DELETE');
    window.alert(result.message);
    accessToken = '';
    sessionStorage.removeItem('atmCustomerToken');
    accountNo = '';
    showLoginView();
    showAuthForm('login');
  } catch (error) {
    window.alert(error.message);
  }
});

// Restore a still-valid session after a page refresh. The server remains authoritative.
if (accessToken) {
  refresh().then(showCustomerView).catch(() => {
    accessToken = '';
    sessionStorage.removeItem('atmCustomerToken');
  });
}
