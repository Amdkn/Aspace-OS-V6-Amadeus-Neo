import { expect, it } from 'vitest';
import { getRun, resumeHook } from 'workflow/api';
import { waitForSleep } from '@workflow/vitest';
import { admitRelease } from './admit-release';
import { verifyAfterCallback } from './verify-release';

const head = 'a'.repeat(40);
const admission = (sourceEvent: string) => ({repositoryId: 1493262659, sourceEvent, approvedHead: head});
const callback = (sourceEvent: string) => ({
  kind: 'ci_completed', repositoryId: 1493262659, sourceEvent, head,
  checkSet: ['Mission receipt proof', 'Release canary policy',
      'STAP-001 reproducible migration', 'WorkGraph V2 PostgreSQL 17']
    .map(name => ({name, head, appId: 15368, conclusion: 'success'})),
});

it('admits one run under eight concurrent requests, rejects stale heads and stays admitted after completion', async () => {
  const requests = await Promise.all(Array.from({length:8}, () => admitRelease(admission('43'))));
  const accepted = requests.filter(x => !x.duplicate);
  expect(accepted).toHaveLength(1);
  const {runId,token} = accepted[0];
  expect(new Set(requests.map(r => r.runId))).toEqual(new Set([runId]));
  await resumeHook(token, {...callback('43'), head: 'b'.repeat(40)});
  await resumeHook(token, {...callback('43'), kind: 'ci_queued'});
  await resumeHook(token, callback('43'));
  const run = getRun<typeof verifyAfterCallback>(runId);
  const result = await run.returnValue;
  expect(result).toMatchObject({status:'verified', evidence:{sourceEvent:'43',head,effect:'none'}});
  await expect(resumeHook(token, callback('43'))).rejects.toThrow();
  await expect(admitRelease(admission('43'))).resolves.toMatchObject({runId,duplicate:true});
});

it('ends without evidence if the deadline expires before matching CI', async () => {
  const {runId,token} = await admitRelease(admission('44'));
  const run = getRun<typeof verifyAfterCallback>(runId);
  await resumeHook(token, callback('45'));
  const timer = await waitForSleep(run);
  await run.wakeUp({correlationIds:[timer]});
  await expect(run.returnValue).resolves.toEqual({status:'timeout'});
});

it('refuses bad admission identity before creating a run', async () => {
  await expect(admitRelease({...admission('46'),repositoryId:1})).rejects.toThrow('bad admission');
});
