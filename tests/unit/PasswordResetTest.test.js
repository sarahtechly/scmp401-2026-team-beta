// UR-1 [Security] · Forgot / reset password: single-use, expiring, hashed token; no account enumeration
import test from 'node:test';
import assert from 'node:assert/strict';
import crypto from 'node:crypto';
import { startApp, call, bcrypt, User, Audit } from './_helpers.js';
Audit.create = async () => ({});
const NEW = 'Brand-New-Pass1';

function fakeUsers() {
  const u = { _id: 'u1', name: 'Test', email: 'a@b.co', password: 'old', failed: 3, lockUntil: new Date(Date.now() + 1e6) };
  User.findOne = async (q) => (q.email === u.email ? { ...u } : null);
  User.updateOne = async (_f, up) => Object.assign(u, up);
  User.findOneAndUpdate = async (f, up) => {                       // honours the token hash + expiry filter, then applies the update
    if (!u.resetHash || f.resetHash !== u.resetHash || !(u.resetExpires > f.resetExpires.$gt)) return null;
    const before = { ...u }; Object.assign(u, up.$set); for (const k of Object.keys(up.$unset)) delete u[k]; return before;
  };
  return u;
}
async function requestLink(base, email = 'a@b.co') {
  const logs = []; const orig = console.log; console.log = (...a) => logs.push(a.join(' '));
  try {
    const r = await call(base, 'POST', '/auth/forgot', { email });
    for (let i = 0; i < 40 && !logs.length; i++) await new Promise((x) => setTimeout(x, 25));
    return { r, token: logs.join('\n').match(/#reset=([0-9a-f]{64})/)?.[1] };
  } finally { console.log = orig; }
}

test('forgot: same answer for known and unknown e-mail, and the token is never in the response', async () => {
  const u = fakeUsers(); const { base, close } = startApp();
  const a = await requestLink(base, 'a@b.co'); const b = await requestLink(base, 'nobody@b.co');
  assert.equal(a.r.status, 200); assert.deepEqual(a.r.body, b.r.body);
  assert.ok(a.token); assert.ok(!JSON.stringify(a.r.body).includes(a.token));
  assert.equal(b.token, undefined);
  assert.equal(u.resetHash, crypto.createHash('sha256').update(a.token).digest('hex')); assert.notEqual(u.resetHash, a.token);   // only the hash is stored
  close();
});
test('forgot: invalid e-mail is rejected with 400', async () => {
  fakeUsers(); const { base, close } = startApp();
  assert.equal((await call(base, 'POST', '/auth/forgot', { email: 'nope' })).status, 400);
  assert.equal((await call(base, 'POST', '/auth/forgot', { email: { $ne: null } })).status, 400); close();
});
test('reset: valid link sets a BCrypt password, clears the lock and works only once', async () => {
  const u = fakeUsers(); const { base, close } = startApp(); const { token } = await requestLink(base);
  const r = await call(base, 'POST', '/auth/reset', { token, password: NEW });
  assert.equal(r.status, 200); assert.ok(await bcrypt.compare(NEW, u.password)); assert.equal(u.failed, 0); assert.equal(u.lockUntil, undefined); assert.equal(u.resetHash, undefined);
  assert.equal((await call(base, 'POST', '/auth/reset', { token, password: 'Another-Pass1x' })).status, 400);   // replay
  close();
});
test('reset: wrong, malformed and expired tokens are refused', async () => {
  const u = fakeUsers(); const { base, close } = startApp(); const { token } = await requestLink(base);
  assert.equal((await call(base, 'POST', '/auth/reset', { token: 'f'.repeat(64), password: NEW })).status, 400);
  assert.equal((await call(base, 'POST', '/auth/reset', { token: 'short', password: NEW })).status, 400);
  assert.equal((await call(base, 'POST', '/auth/reset', { token: { $ne: null }, password: NEW })).status, 400);
  u.resetExpires = new Date(Date.now() - 1000);
  assert.equal((await call(base, 'POST', '/auth/reset', { token, password: NEW })).status, 400); assert.equal(u.password, 'old'); close();
});
test('reset: the new password must meet the password policy', async () => {
  const u = fakeUsers(); const { base, close } = startApp(); const { token } = await requestLink(base);
  for (const password of ['short1A', 'alllowercase123', 'NOLOWERCASE123']) assert.equal((await call(base, 'POST', '/auth/reset', { token, password })).status, 400, password);
  assert.equal(u.password, 'old'); close();
});
