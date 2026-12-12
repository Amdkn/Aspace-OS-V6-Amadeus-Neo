import { createHash } from 'node:crypto';
import { FatalError, RetryableError, createHook, getStepMetadata, sleep } from 'workflow';

const required = [
  'Mission receipt proof', 'Release canary policy',
  'STAP-001 reproducible migration', 'WorkGraph V2 PostgreSQL 17',
];
export type Candidate = {
  repositoryId: number;
  sourceEvent: string;
  head: string;
  approvedHead: string;
  checks: Array<{ name: string; head: string; appId: number; conclusion: string }>;
  simulateUnavailable?: boolean;
};

async function checkCandidate(input: Candidate) {
  'use step';
  if (input.repositoryId !== 1493262659 || !/^[1-9][0-9]{0,18}$/.test(input.sourceEvent) ||
      !/^[0-9a-f]{40}$/.test(input.head) || input.head !== input.approvedHead ||
      input.checks.length !== required.length ||
      !required.every(name => input.checks.some(c => c.name === name &&
          c.head === input.head && c.appId === 15368 && c.conclusion === 'success'))) {
    throw new FatalError('candidate identity or CI receipt mismatch');
  }
  return { repositoryId: input.repositoryId, sourceEvent: input.sourceEvent, head: input.head };
}

async function produceReceipt(id: Awaited<ReturnType<typeof checkCandidate>>, simulateUnavailable: boolean) {
  'use step';
  const {attempt} = getStepMetadata();
  if (simulateUnavailable && attempt === 1) {
    throw new RetryableError('synthetic temporary evidence outage', {retryAfter: '1s'});
  }
  // Same source event and revision -> identical receipt across separate runs.
  // This proves deterministic evidence only, not exactly-once run admission.
  const evidence = {schema: 'aspace.v6.w09.receipt-preview.v1', ...id, effect: 'none'};
  const digest = createHash('sha256').update(JSON.stringify(evidence)).digest('hex');
  return {evidence, digest, attempt};
}
produceReceipt.maxRetries = 1;

export async function verifyRelease(input: Candidate) {
  'use workflow';
  const id = await checkCandidate(input);
  return await produceReceipt(id, input.simulateUnavailable === true);
}

export type Admission = Pick<Candidate, 'repositoryId' | 'sourceEvent' | 'approvedHead'>;
type Callback = {
  kind: 'ci_completed' | 'ci_queued',
  repositoryId: number,
  sourceEvent: string,
  head: string,
  checkSet: Candidate['checks'],
};

export async function verifyAfterCallback(admission: Admission, token: string) {
  'use workflow';
  // The start hook is the admission key. Do not dispose: it owns the retention window.
  const hook = createHook<Callback>({token});
  const iter = hook[Symbol.asyncIterator]();
  const expiry = sleep('2m').then(() => ({expired: true as const}));
  for (let i = 0; i < 8; i++) {
    const event = await Promise.race([iter.next(), expiry]);
    if ('expired' in event || event.done) return {status: 'timeout' as const};
    const row = event.value;
    if (!row || row.kind !== 'ci_completed' || row.repositoryId !== admission.repositoryId ||
        row.sourceEvent !== admission.sourceEvent || row.head !== admission.approvedHead) continue;
    const id = await checkCandidate({...admission, head: row.head, checks: row.checkSet});
    return {status: 'verified' as const, ...(await produceReceipt(id, false))};
  }
  return {status: 'callback_limit' as const};
}
