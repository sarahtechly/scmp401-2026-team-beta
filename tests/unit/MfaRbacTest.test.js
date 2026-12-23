import test from 'node:test';
import assert from 'node:assert/strict';
process.env.JWT_SECRET = 'x'.repeat(32);
const { startApp, cookieFor, call, User } = await import('./_helpers.js');

test('SR-1.3 and RBAC: MFA is required, and only an auditor reads the audit log', async () => {
  const s = startApp();
  try {
    User.findById = () => ({ select: async () => ({ totpEnabled: false }) });
    const noMfa = await call(s.base, 'GET', '/accounts/me', null, cookieFor());
    assert.equal(noMfa.body.code, 'ERR_MFA_REQUIRED');
    User.findById = () => ({ select: async () => ({ totpEnabled: true, role: 'admin' }) });
    assert.equal((await call(s.base, 'GET', '/audit', null, cookieFor())).status, 403);
  } finally { s.close(); }
});
