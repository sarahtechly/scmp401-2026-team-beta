/* Team Beta Bank — Larin, System Architect
 * Plain JavaScript client. Access tokens remain in memory only.
 * API paths, page IDs and JSON field names follow the shared Milestone 3 team rules.
 */
'use strict';

(() => {
  const API_BASE = '/api/v1';
  const TOKEN_LIFETIME_SECONDS = 1800;

  // Security: never persist either token in localStorage/sessionStorage/cookies.
  let token = null;
  let mfaToken = null;
  let currentUser = null;
  let accounts = [];
  let currentHistoryPage = 1;
  let currentAuditPage = 1;
  let sessionExpiresAt = null;
  let pendingConfirmAction = null;
  let sessionTimerInterval = null;

  const $ = (id) => document.getElementById(id);
  const all = (selector, root = document) => Array.from(root.querySelectorAll(selector));
  const text = (value) => value === null || value === undefined ? '' : String(value);
  const moneyNumber = (value) => {
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : 0;
  };
  const formatMoney = (value) => {
    const n = moneyNumber(value);
    return `${n < 0 ? '−' : ''}$${Math.abs(n).toFixed(2)}`;
  };
  const escapeText = (value) => text(value); // Always assigned with textContent, never parsed as HTML.

  function setText(id, value) {
    const node = $(id);
    if (node) node.textContent = escapeText(value);
  }

  function showBanner(viewId, message) {
    const view = $(viewId);
    if (!view) return;
    const banner = view.querySelector('[role="alert"]');
    if (!banner) return;
    banner.textContent = message;
    banner.hidden = !message;
  }

  function clearBanners() {
    all('[role="alert"]').forEach((node) => {
      node.textContent = '';
      node.hidden = true;
    });
  }

  function showError(code, message, details = {}) {
    setText('me-heading', 'Something needs your attention');
    setText('me-code', code || 'ERR_INTERNAL');
    let detailText = message || 'The request could not be completed.';
    if (details && typeof details === 'object' && details.available !== undefined) {
      detailText += ` Available: ${formatMoney(details.available)}.`;
    }
    setText('me-body', detailText);
    const dialog = $('modal-error');
    if (dialog && typeof dialog.showModal === 'function') dialog.showModal();
    else window.alert(`${code || 'Error'}: ${detailText}`);
  }

  function closeDialog(id) {
    const dialog = $(id);
    if (dialog && typeof dialog.close === 'function' && dialog.open) dialog.close();
  }

  function showConfirm({ title, message, extra = null, confirmLabel = 'Confirm', onConfirm }) {
    setText('mc-title', title);
    setText('mc-body', message);
    const extraHost = $('mc-extra');
    if (extraHost) {
      // Clear existing controls safely.
      extraHost.replaceChildren();
      if (extra) {
        const label = document.createElement('label');
        label.htmlFor = extra.id;
        label.textContent = extra.label;
        const input = document.createElement('input');
        input.id = extra.id;
        input.name = extra.name || extra.id;
        input.type = extra.type || 'text';
        input.required = Boolean(extra.required);
        input.maxLength = extra.maxLength || 200;
        input.autocomplete = 'off';
        extraHost.append(label, input);
      }
    }
    const ok = $('mc-ok');
    if (ok) ok.textContent = confirmLabel;
    pendingConfirmAction = onConfirm;
    const dialog = $('modal-confirm');
    if (dialog && typeof dialog.showModal === 'function') {
      dialog.showModal();
      // The safe action receives initial focus.
      const cancel = $('mc-cancel');
      if (cancel) cancel.focus();
    } else if (window.confirm(message)) {
      Promise.resolve(onConfirm && onConfirm()).catch(handleUnexpectedError);
    }
  }

  function activateView(viewId, updateHash = true) {
    const valid = [
      'view-login', 'view-mfa', 'view-register', 'view-enroll',
      'view-dashboard', 'view-transfer', 'view-receipt', 'view-move',
      'view-history', 'view-open-account', 'view-admin-customers',
      'view-admin-params', 'view-audit'
    ];
    if (!valid.includes(viewId)) viewId = 'view-login';
    valid.forEach((id) => {
      const section = $(id);
      if (section) section.hidden = id !== viewId;
    });
    const isSignedIn = Boolean(token);
    const nav = $('main-nav');
    if (nav) nav.hidden = !isSignedIn;
    const header = $('user-name');
    if (header) header.textContent = currentUser ? text(currentUser.name || currentUser.role) : '';
    if (updateHash) {
      const route = viewId.replace(/^view-/, '');
      const hash = `#/${route}`;
      if (window.location.hash !== hash) window.history.replaceState(null, '', hash);
    }
    clearBanners();
    const main = $('main');
    if (main) main.focus({ preventScroll: true });
  }

  function roleHome(role) {
    if (role === 'BANK_ADMIN') return 'view-admin-customers';
    if (role === 'AUDITOR') return 'view-audit';
    return 'view-dashboard';
  }

  function routeFromHash() {
    if (!token) return 'view-login';
    const route = window.location.hash.replace(/^#\/?/, '').split('?')[0];
    const map = {
      dashboard: 'view-dashboard', transfer: 'view-transfer', receipt: 'view-receipt',
      move: 'view-move', history: 'view-history', 'open-account': 'view-open-account',
      'admin-customers': 'view-admin-customers', 'admin-params': 'view-admin-params',
      audit: 'view-audit'
    };
    const destination = map[route];
    if (!destination) return roleHome(currentUser && currentUser.role);
    const role = currentUser && currentUser.role;
    if (destination.startsWith('view-admin') && role !== 'BANK_ADMIN') return roleHome(role);
    if (destination === 'view-audit' && role !== 'AUDITOR') return roleHome(role);
    if (['view-dashboard', 'view-transfer', 'view-receipt', 'view-move', 'view-history', 'view-open-account'].includes(destination) && role !== 'CUSTOMER') return roleHome(role);
    return destination;
  }

  function handleUnexpectedError(error) {
    console.error(error);
    showError(error && error.code ? error.code : 'ERR_INTERNAL',
      error && error.message ? error.message : 'An unexpected error occurred. Please try again.');
  }

  async function api(method, path, body, options = {}) {
    const headers = { Accept: 'application/json' };
    const authToken = options.authToken !== undefined ? options.authToken : token;
    if (authToken) headers.Authorization = `Bearer ${authToken}`;
    if (body !== undefined && body !== null) headers['Content-Type'] = 'application/json';

    let response;
    try {
      response = await fetch(API_BASE + path, {
        method,
        headers,
        body: body === undefined || body === null ? undefined : JSON.stringify(body),
        credentials: 'same-origin'
      });
    } catch (networkError) {
      const error = new Error('Cannot reach the banking server. Check that Flask is running and try again.');
      error.code = 'ERR_NETWORK';
      throw error;
    }

    let data = null;
    if (response.status !== 204) {
      const raw = await response.text();
      if (raw) {
        try { data = JSON.parse(raw); }
        catch (_) { data = { error: { code: 'ERR_INTERNAL', message: 'The server returned an unreadable response.' } }; }
      }
    }

    if (!response.ok) {
      const payload = data && data.error ? data.error : {};
      const error = new Error(payload.message || `Request failed (${response.status}).`);
      error.code = payload.code || (response.status === 401 ? 'ERR_UNAUTHORIZED' : 'ERR_INTERNAL');
      error.status = response.status;
      error.details = payload.details || {};
      if (response.status === 401 && token && !options.keepSessionOn401) {
        await signOut('Your session has expired. Please sign in again.', false);
      }
      throw error;
    }
    return data;
  }

  async function signOut(message = '', callApi = true) {
    const oldToken = token;
    token = null;
    mfaToken = null;
    currentUser = null;
    accounts = [];
    sessionExpiresAt = null;
    if (sessionTimerInterval) window.clearInterval(sessionTimerInterval);
    sessionTimerInterval = null;
    if (callApi && oldToken) {
      try { await api('POST', '/auth/logout', undefined, { authToken: oldToken, keepSessionOn401: true }); }
      catch (error) { console.warn('Logout endpoint did not complete:', error); }
    }
    activateView('view-login');
    if (message) showBanner('view-login', message);
  }

  function startSessionTimer() {
    if (sessionTimerInterval) window.clearInterval(sessionTimerInterval);
    sessionExpiresAt = Date.now() + TOKEN_LIFETIME_SECONDS * 1000;
    const update = () => {
      if (!sessionExpiresAt) return;
      const seconds = Math.max(0, Math.floor((sessionExpiresAt - Date.now()) / 1000));
      const minutes = String(Math.floor(seconds / 60)).padStart(2, '0');
      const remainder = String(seconds % 60).padStart(2, '0');
      setText('session-timer', `${minutes}:${remainder}`);
      if (seconds <= 0) signOut('Your session has expired. Please sign in again.', false);
    };
    update();
    sessionTimerInterval = window.setInterval(update, 1000);
  }

  function setOptions(select, rows, valueKey, labelFn, placeholder) {
    if (!select) return;
    const previous = select.value;
    select.replaceChildren();
    if (placeholder) {
      const option = document.createElement('option');
      option.value = '';
      option.textContent = placeholder;
      select.append(option);
    }
    rows.forEach((row) => {
      const option = document.createElement('option');
      option.value = text(row[valueKey]);
      option.textContent = labelFn(row);
      select.append(option);
    });
    if (rows.some((row) => text(row[valueKey]) === previous)) select.value = previous;
  }

  function fillAccountSelects() {
    const active = accounts.filter((a) => a.status === 'ACTIVE');
    const label = (a) => `${a.type} • ${a.account_number} • ${formatMoney(a.balance)}`;
    setOptions($('tr-source'), active, 'account_id', label, 'Choose source account');
    setOptions($('tr-target-own'), active, 'account_id', label, 'Choose your other account');
    setOptions($('mv-account'), active, 'account_id', label, 'Choose account');
    setOptions($('hf-account'), accounts, 'account_id', label, 'All accounts');
    updateAvailableHint();
  }

  function accountById(id) {
    return accounts.find((a) => text(a.account_id) === text(id));
  }

  function availableFor(account) {
    if (!account) return 0;
    if (account.available !== undefined) return moneyNumber(account.available);
    const balance = moneyNumber(account.balance);
    const floor = account.floor !== undefined
      ? moneyNumber(account.floor)
      : (account.type === 'CURRENT' ? -moneyNumber(account.overdraft_limit || '500.00') : 100);
    return balance - floor;
  }

  function updateAvailableHint() {
    const account = accountById($('tr-source') && $('tr-source').value);
    setText('tr-available', account ? `Available: ${formatMoney(availableFor(account))}` : 'Choose a source account to see available funds.');
  }

  function createCell(row, value) {
    const cell = document.createElement('td');
    cell.textContent = escapeText(value);
    row.append(cell);
    return cell;
  }

  function renderAccountCards() {
    const host = $('account-cards');
    if (!host) return;
    host.replaceChildren();
    if (!accounts.length) {
      const p = document.createElement('p');
      p.textContent = 'No accounts found. Open an account to get started.';
      host.append(p);
      return;
    }
    accounts.forEach((account) => {
      const card = document.createElement('article');
      card.className = `account-card account-card--${text(account.type).toLowerCase()}`;
      const heading = document.createElement('h3');
      heading.textContent = `${text(account.type)} Account`;
      const number = document.createElement('p');
      number.textContent = `Account number: ${text(account.account_number)}`;
      const balance = document.createElement('p');
      balance.className = 'account-card__balance';
      balance.textContent = formatMoney(account.balance);
      const details = document.createElement('dl');
      const fields = [
        ['Status', account.status],
        ['Overdraft limit', account.overdraft_limit],
        ['Minimum balance', account.minimum_balance],
        ['Available', account.available],
        ['Interest rate', account.interest_rate]
      ];
      fields.forEach(([label, value]) => {
        if (value === undefined || value === null) return;
        const dt = document.createElement('dt'); dt.textContent = label;
        const dd = document.createElement('dd'); dd.textContent = label.includes('balance') || label === 'Available' || label === 'Overdraft limit' ? formatMoney(value) : text(value);
        details.append(dt, dd);
      });
      card.append(heading, number, balance, details);
      host.append(card);
    });
  }

  function renderRecentActivity(items) {
    const host = $('recent-feed');
    if (!host) return;
    host.replaceChildren();
    (Array.isArray(items) ? items.slice(0, 5) : []).forEach((item) => {
      const li = document.createElement('li');
      const title = document.createElement('strong');
      title.textContent = text(item.tx_type || item.type || 'Transaction');
      const description = document.createElement('span');
      description.textContent = ` ${text(item.description || item.created_at || '')}`;
      li.append(title, description);
      host.append(li);
    });
    if (!host.childElementCount) {
      const li = document.createElement('li');
      li.textContent = 'No recent activity.';
      host.append(li);
    }
  }

  async function refreshDashboard() {
    const data = await api('GET', '/accounts/me');
    accounts = Array.isArray(data && data.accounts) ? data.accounts : [];
    renderAccountCards();
    fillAccountSelects();
    try {
      const history = await api('GET', '/transactions/history?page=1');
      renderRecentActivity(history && history.items);
    } catch (error) {
      // Dashboard accounts remain useful even if the optional activity panel fails.
      renderRecentActivity([]);
      console.warn('Recent activity could not be loaded:', error);
    }
  }

  function queryString(values) {
    const params = new URLSearchParams();
    Object.entries(values).forEach(([key, value]) => {
      if (value !== undefined && value !== null && String(value).trim() !== '') params.set(key, value);
    });
    const result = params.toString();
    return result ? `?${result}` : '';
  }

  function renderReceipt(receipt) {
    const host = $('receipt-details');
    if (!host) return;
    host.replaceChildren();
    const fields = [
      ['Transaction ID', receipt.tx_id],
      ['Date', receipt.created_at],
      ['Type', receipt.type],
      ['Status', receipt.status],
      ['Amount', receipt.amount === undefined ? undefined : formatMoney(receipt.amount)],
      ['From', receipt.source_account_number],
      ['To', receipt.target_account_number],
      ['Source balance after', receipt.source_balance_after === undefined ? undefined : formatMoney(receipt.source_balance_after)],
      ['Target balance after', receipt.target_balance_after === undefined ? undefined : formatMoney(receipt.target_balance_after)],
      ['Overdraft used', receipt.overdraft_used === undefined ? undefined : (receipt.overdraft_used ? 'Yes' : 'No')]
    ];
    const dl = document.createElement('dl');
    fields.forEach(([label, value]) => {
      if (value === undefined || value === null || value === '') return;
      const dt = document.createElement('dt'); dt.textContent = label;
      const dd = document.createElement('dd'); dd.textContent = text(value);
      dl.append(dt, dd);
    });
    host.append(dl);
    activateView('view-receipt');
  }

  function selectedRadio(name, fallback = '') {
    const selected = document.querySelector(`input[name="${name}"]:checked`);
    return selected ? selected.value : fallback;
  }

  function amountIsValid(amount) {
    return typeof amount === 'string' && /^(?:0|[1-9]\d*)(?:\.\d{1,2})?$/.test(amount) && Number(amount) > 0;
  }

  async function submitTransfer(event) {
    event.preventDefault();
    const sourceId = $('tr-source') && $('tr-source').value;
    const source = accountById(sourceId);
    const mode = selectedRadio('tr-mode', 'own');
    const ownTarget = $('tr-target-own') && $('tr-target-own').value;
    const otherTarget = $('tr-target-other') && $('tr-target-other').value.trim();
    const amount = $('tr-amount') && $('tr-amount').value.trim();
    const description = $('tr-desc') ? $('tr-desc').value.trim() : '';

    if (!source) return showError('ERR_VALIDATION', 'Choose a source account.');
    if (!amountIsValid(amount)) return showError('ERR_INVALID_AMOUNT', 'Enter an amount greater than zero with no more than two decimal places.');
    if (mode === 'own' && (!ownTarget || ownTarget === sourceId)) return showError('ERR_SAME_ACCOUNT', 'Choose a different account as the destination.');
    if (mode === 'other' && !/^\d{10}$/.test(otherTarget)) return showError('ERR_VALIDATION', 'Enter the recipient account number as exactly 10 digits.');

    const available = availableFor(source);
    if (Number(amount) > available) {
      return showError('ERR_INSUFFICIENT_FUNDS', `The requested amount exceeds the available amount of ${formatMoney(available)}.`, { available: available.toFixed(2) });
    }

    const projected = moneyNumber(source.balance) - Number(amount);
    const floor = source.floor !== undefined
      ? moneyNumber(source.floor)
      : (source.type === 'CURRENT' ? -moneyNumber(source.overdraft_limit || '500.00') : 100);
    if (source.type === 'SAVINGS' && projected < 100) {
      return showError('ERR_INSUFFICIENT_FUNDS', 'Savings must keep a minimum balance of $100.00.', { available: available.toFixed(2) });
    }

    const perform = async () => {
      const targetAccount = mode === 'own' ? accountById(ownTarget) : null;
      const targetNumber = mode === 'own' && targetAccount ? targetAccount.account_number : otherTarget;
      try {
        const receipt = await api('POST', '/transfers', {
          source_account_id: sourceId,
          target_account_number: targetNumber,
          amount,
          description
        });
        renderReceipt(receipt || {});
        await refreshDashboard();
      } catch (error) {
        showError(error.code, error.message, error.details);
      }
    };

    if (source.type === 'CURRENT' && projected < 0 && projected >= floor) {
      showConfirm({
        title: 'Use your overdraft?',
        message: `This transfer will use your Current account overdraft. Your estimated balance after the transfer is ${formatMoney(projected)}. The maximum permitted overdraft is $500.00.`,
        confirmLabel: 'Confirm transfer',
        onConfirm: perform
      });
    } else if (projected < floor) {
      showError('ERR_INSUFFICIENT_FUNDS', 'This transfer would go below the permitted balance floor.', { available: available.toFixed(2) });
    } else {
      await perform();
    }
  }

  async function submitMoneyMovement(event) {
    event.preventDefault();
    const accountId = $('mv-account') && $('mv-account').value;
    const amount = $('mv-amount') && $('mv-amount').value.trim();
    const kind = selectedRadio('mv-kind', 'deposit');
    if (!accountById(accountId)) return showError('ERR_VALIDATION', 'Choose an account.');
    if (!amountIsValid(amount)) return showError('ERR_INVALID_AMOUNT', 'Enter an amount greater than zero with no more than two decimal places.');
    const endpoint = kind === 'withdraw' ? '/transactions/withdraw' : '/transactions/deposit';
    try {
      const receipt = await api('POST', endpoint, { account_id: accountId, amount });
      renderReceipt(receipt || {});
      await refreshDashboard();
    } catch (error) {
      showError(error.code, error.message, error.details);
    }
  }

  async function loadHistory(page = 1) {
    currentHistoryPage = Math.max(1, page);
    const query = queryString({
      account_id: $('hf-account') && $('hf-account').value,
      type: $('hf-type') && $('hf-type').value,
      status: $('hf-status') && $('hf-status').value,
      page: currentHistoryPage
    });
    try {
      const data = await api('GET', `/transactions/history${query}`);
      const host = $('history-rows');
      if (host) {
        host.replaceChildren();
        (data.items || []).forEach((item) => {
          const row = document.createElement('tr');
          createCell(row, item.created_at || '');
          createCell(row, item.tx_type || item.type || '');
          createCell(row, item.status || '');
          createCell(row, item.amount === undefined ? (item.amount_cents === undefined ? '' : (moneyNumber(item.amount_cents) / 100).toFixed(2)) : formatMoney(item.amount));
          createCell(row, item.description || '');
          host.append(row);
        });
      }
      setText('history-page', `Page ${data.page || currentHistoryPage} of ${Math.max(1, Math.ceil((data.total || 0) / (data.page_size || 20)))}`);
      const prev = $('history-prev'); if (prev) prev.disabled = currentHistoryPage <= 1;
      const next = $('history-next'); if (next) next.disabled = currentHistoryPage * (data.page_size || 20) >= (data.total || 0);
    } catch (error) { showError(error.code, error.message, error.details); }
  }

  async function loadAdminCustomers() {
    try {
      const data = await api('GET', '/admin/customers');
      const host = $('ac-list');
      if (!host) return;
      host.replaceChildren();
      const customers = Array.isArray(data.customers) ? data.customers : [];
      customers.forEach((customer) => {
        const card = document.createElement('article');
        card.className = 'customer-row';
        const title = document.createElement('h3');
        title.textContent = text(customer.full_name || customer.name || customer.username || 'Customer');
        const meta = document.createElement('p');
        meta.textContent = `User: ${text(customer.username || customer.user_id || '')}`;
        card.append(title, meta);
        const customerAccounts = Array.isArray(customer.accounts) ? customer.accounts : [];
        customerAccounts.forEach((account) => {
          const line = document.createElement('p');
          line.textContent = `${text(account.type)} ${text(account.account_number)} — ${text(account.status)}`;
          const action = document.createElement('button');
          action.type = 'button';
          action.textContent = account.status === 'FROZEN' ? 'Unfreeze' : 'Freeze';
          action.addEventListener('click', () => confirmFreeze(account, account.status === 'FROZEN'));
          line.append(' ', action);
          card.append(line);
        });
        host.append(card);
      });
      if (!customers.length) host.textContent = 'No customers found.';
    } catch (error) { showError(error.code, error.message, error.details); }
  }

  function confirmFreeze(account, unfreeze) {
    showConfirm({
      title: unfreeze ? 'Unfreeze account?' : 'Freeze account?',
      message: `You are about to ${unfreeze ? 'unfreeze' : 'freeze'} account ${text(account.account_number)}. This action affects whether money can move.`,
      extra: { id: 'admin-reason', label: 'Reason', required: true, maxLength: 200 },
      confirmLabel: unfreeze ? 'Unfreeze account' : 'Freeze account',
      onConfirm: async () => {
        const reason = $('admin-reason') ? $('admin-reason').value.trim() : '';
        if (!reason) return showError('ERR_VALIDATION', 'A reason is required.');
        try {
          await api('POST', `/admin/accounts/${encodeURIComponent(account.account_id)}/${unfreeze ? 'unfreeze' : 'freeze'}`, { reason });
          closeDialog('modal-confirm');
          await loadAdminCustomers();
        } catch (error) { closeDialog('modal-confirm'); showError(error.code, error.message, error.details); }
      }
    });
  }

  async function loadAdminParameters() {
    try {
      const data = await api('GET', '/admin/parameters');
      const host = $('ap-forms');
      if (!host) return;
      host.replaceChildren();
      (data.parameters || []).forEach((parameter) => {
        const pre = document.createElement('pre');
        pre.textContent = JSON.stringify(parameter, null, 2);
        host.append(pre);
      });
      if (!(data.parameters || []).length) host.textContent = 'No parameter records returned.';
      // The team guide does not define PUT /admin/parameters/{type} payload fields.
      // Do not send a guessed update body; confirm the exact fields with Aryan first.
    } catch (error) { showError(error.code, error.message, error.details); }
  }

  async function loadAudit(page = 1) {
    currentAuditPage = Math.max(1, page);
    const query = queryString({
      from: $('af-from') && $('af-from').value,
      to: $('af-to') && $('af-to').value,
      tx_id: $('af-tx') && $('af-tx').value.trim(),
      event_type: $('af-event') && $('af-event').value,
      outcome: $('af-outcome') && $('af-outcome').value,
      page: currentAuditPage,
      page_size: 20
    });
    try {
      const data = await api('GET', `/audit/logs${query}`);
      const host = $('audit-rows');
      if (host) {
        host.replaceChildren();
        (data.items || []).forEach((item) => {
          const row = document.createElement('tr');
          createCell(row, item.audit_id || '');
          createCell(row, item.created_at || '');
          createCell(row, item.event_type || '');
          createCell(row, item.outcome || '');
          createCell(row, item.tx_id || '');
          createCell(row, item.username_attempted || item.user_id || '');
          host.append(row);
        });
      }
      setText('audit-page', `Page ${data.page || currentAuditPage} of ${Math.max(1, Math.ceil((data.total || 0) / (data.page_size || 20)))}`);
    } catch (error) { showError(error.code, error.message, error.details); }
  }

  async function verifyAudit() {
    try {
      const result = await api('GET', '/audit/verify');
      setText('audit-verify-result', result.valid
        ? `Integrity verified. ${result.entries} audit entries checked.`
        : `Integrity check failed at audit entry ${result.broken_at_audit_id}.`);
    } catch (error) { showError(error.code, error.message, error.details); }
  }

  async function afterLogin(accessToken, user) {
    token = accessToken;
    currentUser = user || {};
    startSessionTimer();
    const home = roleHome(currentUser.role);
    activateView(home);
    if (currentUser.role === 'CUSTOMER') await refreshDashboard();
    else if (currentUser.role === 'BANK_ADMIN') await loadAdminCustomers();
    else if (currentUser.role === 'AUDITOR') await loadAudit(1);
  }

  function bind(id, eventName, handler) {
    const node = $(id);
    if (node) node.addEventListener(eventName, (event) => {
      Promise.resolve(handler(event)).catch(handleUnexpectedError);
    });
  }

  function bindForms() {
    bind('login-form', 'submit', async (event) => {
      event.preventDefault();
      const username = $('login-username') && $('login-username').value.trim();
      const password = $('login-password') && $('login-password').value;
      if (!username || !password) return showBanner('view-login', 'Enter your user ID and password.');
      try {
        const data = await api('POST', '/auth/login', { username, password }, { authToken: null, keepSessionOn401: true });
        mfaToken = data.mfa_token;
        activateView('view-mfa');
      } catch (error) { showBanner('view-login', `${error.code || 'ERROR'}: ${error.message}`); }
    });

    bind('mfa-form', 'submit', async (event) => {
      event.preventDefault();
      const code = $('mfa-code') && $('mfa-code').value.trim();
      if (!/^\d{6}$/.test(code)) return showBanner('view-mfa', 'Enter the 6-digit verification code.');
      try {
        const data = await api('POST', '/auth/mfa/verify', { code }, { authToken: mfaToken, keepSessionOn401: true });
        mfaToken = null;
        await afterLogin(data.access_token, data.user);
      } catch (error) { showBanner('view-mfa', `${error.code || 'ERROR'}: ${error.message}`); }
    });

    bind('register-form', 'submit', async (event) => {
      event.preventDefault();
      const password = $('reg-password') && $('reg-password').value;
      const confirm = $('reg-confirm') && $('reg-confirm').value;
      if (password !== confirm) return showBanner('view-register', 'The passwords do not match.');
      if (!password || password.length < 10 || !/[A-Za-z]/.test(password) || !/\d/.test(password)) {
        return showBanner('view-register', 'Password must contain at least 10 characters, a letter and a number.');
      }
      // The team's shared API list does not define the exact registration request keys.
      // This payload follows the labels in Haima's registration form; confirm with Aryan.
      const body = {
        full_name: $('reg-name') ? $('reg-name').value.trim() : '',
        username: $('reg-username') ? $('reg-username').value.trim() : '',
        email: $('reg-email') ? $('reg-email').value.trim() : '',
        phone: $('reg-phone') ? $('reg-phone').value.trim() : '',
        password
      };
      try {
        const data = await api('POST', '/auth/register', body, { authToken: null, keepSessionOn401: true });
        setText('enroll-secret', data.mfa_secret || '');
        mfaToken = data.mfa_token || null;
        activateView('view-enroll');
      } catch (error) { showBanner('view-register', `${error.code || 'ERROR'}: ${error.message}`); }
    });

    bind('enroll-form', 'submit', async (event) => {
      event.preventDefault();
      const code = $('enroll-code') && $('enroll-code').value.trim();
      if (!/^\d{6}$/.test(code)) return showBanner('view-enroll', 'Enter the 6-digit verification code.');
      try {
        const data = await api('POST', '/auth/mfa/verify', { code }, { authToken: mfaToken, keepSessionOn401: true });
        mfaToken = null;
        await afterLogin(data.access_token, data.user);
      } catch (error) { showBanner('view-enroll', `${error.code || 'ERROR'}: ${error.message}`); }
    });

    bind('transfer-form', 'submit', submitTransfer);
    bind('move-form', 'submit', submitMoneyMovement);
    bind('history-filters', 'submit', (event) => { event.preventDefault(); return loadHistory(1); });
    bind('audit-filters', 'submit', (event) => { event.preventDefault(); return loadAudit(1); });
    bind('open-form', 'submit', async (event) => {
      event.preventDefault();
      const type = selectedRadio('open-type');
      if (!['CURRENT', 'SAVINGS'].includes(type)) return showError('ERR_VALIDATION', 'Choose an account type.');
      try {
        await api('POST', '/accounts', { type });
        await refreshDashboard();
        activateView('view-dashboard');
      } catch (error) { showError(error.code, error.message, error.details); }
    });
    bind('ac-search-form', 'submit', async (event) => {
      event.preventDefault();
      // GET /admin/customers has no search query specified in the shared endpoint list.
      // Fetch the defined endpoint and apply the text filter client-side.
      await loadAdminCustomers();
      const query = $('ac-search') ? $('ac-search').value.trim().toLowerCase() : '';
      if (query) {
        all('.customer-row', $('ac-list')).forEach((row) => {
          row.hidden = !row.textContent.toLowerCase().includes(query);
        });
      }
    });
  }

  function bindNavigation() {
    all('[data-route]').forEach((node) => {
      node.addEventListener('click', () => {
        const target = node.getAttribute('data-route');
        const routes = {
          dashboard: 'view-dashboard', transfer: 'view-transfer', move: 'view-move',
          history: 'view-history', 'open-account': 'view-open-account',
          'admin-customers': 'view-admin-customers', 'admin-params': 'view-admin-params',
          audit: 'view-audit'
        };
        const view = routes[target];
        if (!view) return;
        activateView(view);
        if (view === 'view-dashboard') refreshDashboard().catch(handleUnexpectedError);
        if (view === 'view-history') loadHistory(1);
        if (view === 'view-admin-customers') loadAdminCustomers();
        if (view === 'view-admin-params') loadAdminParameters();
        if (view === 'view-audit') loadAudit(1);
      });
    });
    bind('sign-out', 'click', () => signOut('You have signed out.'));
    bind('mc-cancel', 'click', () => closeDialog('modal-confirm'));
    bind('mc-ok', 'click', async () => {
      const action = pendingConfirmAction;
      pendingConfirmAction = null;
      try { if (action) await action(); }
      catch (error) { handleUnexpectedError(error); }
      finally { closeDialog('modal-confirm'); }
    });
    bind('me-ok', 'click', () => closeDialog('modal-error'));
    bind('receipt-print', 'click', () => window.print());
    bind('history-prev', 'click', () => loadHistory(currentHistoryPage - 1));
    bind('history-next', 'click', () => loadHistory(currentHistoryPage + 1));
    bind('audit-verify', 'click', verifyAudit);
    bind('tr-source', 'change', updateAvailableHint);
    bind('tr-mode', 'change', () => {
      const mode = selectedRadio('tr-mode', 'own');
      const own = $('tr-target-own');
      const other = $('tr-target-other');
      if (own) own.hidden = mode !== 'own';
      if (other) other.hidden = mode !== 'other';
    });
  }

  function initialize() {
    bindForms();
    bindNavigation();
    window.addEventListener('hashchange', () => activateView(routeFromHash(), false));
    // Do not restore a token from browser storage. A page refresh requires signing in again.
    activateView('view-login', false);
    if ($('tr-target-other')) $('tr-target-other').hidden = true;
    if ($('tr-target-own')) $('tr-target-own').hidden = false;
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', initialize);
  else initialize();

  // Small read-only hook for browser-console debugging during team integration.
  // It exposes no token and performs no privileged operation.
  window.TeamBetaBankClient = Object.freeze({
    refreshDashboard: () => token ? refreshDashboard() : Promise.reject(new Error('Not signed in')),
    currentRole: () => currentUser ? currentUser.role : null
  });
})();
