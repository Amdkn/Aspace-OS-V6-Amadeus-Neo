import { start } from 'workflow/api';
import { HookConflictError } from 'workflow/errors';
import { verifyAfterCallback, type Admission } from './verify-release';

// Local lab entry point only. A hosted adapter must authenticate the provider
// and derive these fields from verified data, never from a public request body.
export async function admitRelease(data: Admission) {
  if (data.repositoryId !== 1493262659 || !/^[1-9][0-9]{0,18}$/.test(data.sourceEvent) ||
      !/^[0-9a-f]{40}$/.test(data.approvedHead)) throw new Error('bad admission');
  const token = `v6:w09:${data.repositoryId}:${data.sourceEvent}:${data.approvedHead}`;
  try {
    const run = await start(verifyAfterCallback, [data, token], {
      hook: {token, minRetention: '1h'},
    });
    return {runId: run.runId, duplicate: false, token};
  } catch (e) {
    if (!HookConflictError.is(e)) throw e;
    return {runId: e.conflictingRunId, duplicate: true, token};
  }
}
