import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { STATES, layout } from './layout.js';
import { TRANSITIONS, MAX_ROUNDS, canMove, apply, replay } from './states.js';

test('chaque état a ses transitions, et seulement vers des états connus', () => {
  assert.deepEqual(Object.keys(TRANSITIONS).sort(), [...STATES].sort());
  for (const [from, tos] of Object.entries(TRANSITIONS)) for (const to of tos) assert.ok(STATES.includes(to), `${from}->${to}`);
});

test('toute transition hors de la table est refusée', () => {
  for (const from of STATES) for (const to of STATES) {
    if (TRANSITIONS[from].includes(to)) continue;
    assert.equal(canMove(from, to), false, `${from}->${to}`);
  }
  assert.throws(() => apply({ mission_id: 'V6-W01-M01', state: 'capture' }, { type: 'start' }), /refusée/);
  assert.throws(() => apply({ mission_id: 'V6-W01-M01', state: 'done' }, { type: 'start' }), /refusée/);
});

test('une mission prouvée du premier coup va jusqu\'à done', () => {
  const m = replay('V6-W01-M01', [
    { type: 'assign', producer: 'antigravity' }, { type: 'start' }, { type: 'submit' },
    { type: 'verdict', judge: 'claude', pass: true },
  ]);
  assert.equal(m.state, 'done');
  assert.equal(m.round, 1);
  assert.equal(m.judge, 'claude');
});

test('le producteur ne juge jamais sa propre preuve', () => {
  const m = replay('V6-W01-M01', [{ type: 'assign', producer: 'claude' }, { type: 'start' }, { type: 'submit' }]);
  assert.throws(() => apply(m, { type: 'verdict', judge: 'claude', pass: true }), /producteur/);
});

test('un échec repart en correction, et après trop de tours la mission attend un humain', () => {
  const ev = [{ type: 'assign', producer: 'antigravity' }, { type: 'start' }];
  for (let i = 0; i < MAX_ROUNDS; i++) ev.push({ type: 'submit' }, { type: 'verdict', judge: 'claude', pass: false });
  const m = replay('V6-W02-M01', ev);
  assert.equal(m.state, 'blocked');
  assert.match(m.reason, /humain/);
  const back = apply(m, { type: 'unblock' });
  assert.equal(back.state, 'ready');
  assert.equal(back.round, 0);
});

test('la vue Madinat place chaque état de la machine', () => {
  const fixture = JSON.parse(readFileSync(new URL('./fixture.json', import.meta.url), 'utf8')).missions;
  const shown = new Set(layout(fixture).map((p) => p.state));
  for (const s of shown) assert.ok(s in TRANSITIONS, s);
});
