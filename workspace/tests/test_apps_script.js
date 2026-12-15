// Tests des fonctions pures de workspace/apps-script/Code.gs, hors de Google (ADR 0032).
// node workspace/tests/test_apps_script.js
'use strict';
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const assert = require('assert');

const code = fs.readFileSync(path.join(__dirname, '..', 'apps-script', 'Code.gs'), 'utf8');
const ctx = {};
vm.createContext(ctx);
vm.runInContext(code, ctx);

let n = 0;
function test(name, fn) { fn(); n += 1; console.log('ok', name); }

test('le WorkGraph garde seulement les missions bien formées, triées', () => {
  const rows = ctx.workgraphRows_({
    schema: 'aspace.v6.workgraph-public.v1',
    missions: [
      { mission_id: 'V6-W02-M01', title: 'B', state: 'running', updated_at: '2026-12-14T00:00:00Z' },
      { mission_id: 'V6-W01-M03', title: 'A', state: 'done', updated_at: '2026-12-13T00:00:00Z' },
      { mission_id: 'pas-une-mission', title: 'X', state: 'done' },
      { mission_id: 'V6-W03-M01', title: 'C', state: 'inconnu' }
    ]
  });
  assert.deepStrictEqual(JSON.parse(JSON.stringify(rows)), [
    ['V6-W01-M03', 'A', 'done', '2026-12-13T00:00:00Z'],
    ['V6-W02-M01', 'B', 'running', '2026-12-14T00:00:00Z']
  ]);
  const c = ctx.countByState_(rows);
  assert.strictEqual(c.done, 1);
  assert.strictEqual(c.running, 1);
});

test('une projection au mauvais schéma est refusée', () => {
  assert.throws(() => ctx.workgraphRows_({ schema: 'autre', missions: [] }), /illisible/);
});

test('le miroir ne prend que les .md de docs/', () => {
  const entries = ctx.mirrorEntries_({ tree: [
    { type: 'blob', path: 'docs/adr/0001-a.md', sha: 'a1' },
    { type: 'blob', path: 'docs/GOUVERNANCE.md', sha: 'g1' },
    { type: 'blob', path: 'supabase/migrations/x.sql', sha: 's1' },
    { type: 'tree', path: 'docs/adr', sha: 't1' },
    { type: 'blob', path: 'README.md', sha: 'r1' }
  ] }, ['docs/'], '.md');
  assert.deepStrictEqual(JSON.parse(JSON.stringify(entries.map(e => e.path))), ['docs/GOUVERNANCE.md', 'docs/adr/0001-a.md']);
});

test('le plan ne réécrit que ce qui a changé, plafonne et marque les retraits', () => {
  const entries = [
    { path: 'docs/a.md', sha: '1' }, { path: 'docs/b.md', sha: '2' },
    { path: 'docs/c.md', sha: '3' }, { path: 'docs/d.md', sha: '4' }
  ];
  const index = {
    'docs/a.md': { sha: '1', fileId: 'A' },
    'docs/b.md': { sha: 'ancien', fileId: 'B' },
    'docs/z.md': { sha: '9', fileId: 'Z' },
    'docs/y.md': { sha: '8', fileId: 'Y', gone: true }
  };
  const plan = ctx.planMirror_(entries, index, 2);
  assert.deepStrictEqual(JSON.parse(JSON.stringify(plan.todo.map(t => [t.path, t.fileId]))), [['docs/b.md', 'B'], ['docs/c.md', '']]);
  assert.strictEqual(plan.deferred, 1);
  assert.deepStrictEqual(Array.from(plan.gone), ['docs/z.md']);
});

test('un passage sans changement ne prévoit aucune écriture', () => {
  const plan = ctx.planMirror_([{ path: 'docs/a.md', sha: '1' }], { 'docs/a.md': { sha: '1', fileId: 'A' } }, 15);
  assert.strictEqual(plan.todo.length + plan.gone.length, 0);
});

test('le titre d’une copie suit le chemin Git', () => {
  assert.strictEqual(ctx.mirrorTitle_('docs/adr/0031-x.md'), 'docs › adr › 0031-x');
});

test('les jalons gardent leur échéance au jour près', () => {
  const rows = ctx.milestoneRows_([
    { title: 'M01', state: 'open', due_on: '2027-01-31T08:00:00Z', open_issues: 2, closed_issues: 1, html_url: 'u1' },
    { title: 'M00', state: 'open', due_on: null, open_issues: 0, closed_issues: 3, html_url: 'u0' }
  ]);
  assert.deepStrictEqual(JSON.parse(JSON.stringify(rows)), [
    ['M00', 'open', '', 0, 3, 'u0'], ['M01', 'open', '2027-01-31', 2, 1, 'u1']
  ]);
});

test('le statut Vercel est lu, ou dit absent', () => {
  assert.strictEqual(ctx.vercelState_({ statuses: [{ context: 'Vercel', state: 'success', target_url: 'v' }] }).state, 'success');
  assert.strictEqual(ctx.vercelState_({ statuses: [] }).state, 'absent');
});

test('le script ne contient ni clé ni jeton', () => {
  assert.ok(!/(service_role|Bearer\s|ghp_|github_pat_|sk-|eyJ[A-Za-z0-9_-]{10,}\.)/.test(code));
});

console.log(`OK WORKSPACE-PLUMBING ${n} tests`);
