import { describe, expect, it } from 'vitest';
import { start, getRun } from 'workflow/api';
import { verifyRelease } from './verify-release';

const sha = 'd'.repeat(40);
const fixture = () => ({
  repositoryId: 1493262659, sourceEvent: '42', head: sha, approvedHead: sha,
  checks: ['Mission receipt proof', 'Release canary policy',
    'STAP-001 reproducible migration', 'WorkGraph V2 PostgreSQL 17']
    .map(name => ({name, head: sha, appId: 15368, conclusion: 'success'})),
});
describe('W09 isolated release proof', () => {
  it('retries a transient failure and emits the same receipt on replay', async () => {
    const a = await start(verifyRelease, [{...fixture(), simulateUnavailable: true}]);
    const afterRetry = await getRun(a.runId).returnValue;
    const b = await start(verifyRelease, [fixture()]);
    const direct = await b.returnValue;
    expect(a.runId).not.toBe(b.runId);
    expect(afterRetry.attempt).toBe(2);
    expect(direct.attempt).toBe(1);
    expect(afterRetry.digest).toBe(direct.digest);
    expect(afterRetry.evidence).toEqual(direct.evidence);
    expect(direct.evidence.effect).toBe('none');
  });
  for (const field of ['wrong revision', 'foreign CI provider', 'failed CI', 'duplicate check']) {
    it('fails closed on ' + field, async () => {
      const row = fixture();
      if (field === 'wrong revision') row.checks[0].head = 'e'.repeat(40);
      if (field === 'foreign CI provider') row.checks[0].appId = 1;
      if (field === 'failed CI') row.checks[0].conclusion = 'failure';
      if (field === 'duplicate check') row.checks[0] = row.checks[1];
      const run = await start(verifyRelease, [row]);
      await expect(run.returnValue).rejects.toThrow();
      expect(await run.status).toBe('failed');
    });
  }
});
