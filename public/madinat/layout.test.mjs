import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { layout, districtOf, RING_RADIUS, STATES } from './layout.js';

const fixture = JSON.parse(readFileSync(new URL('./fixture.json', import.meta.url), 'utf8')).missions;

test('la fixture a 30 missions synthétiques', () => {
  assert.equal(fixture.length, 30);
});

test('même résultat quel que soit l\'ordre', () => {
  const a = layout(fixture);
  const b = layout([...fixture].reverse());
  assert.deepEqual(a, b);
});

test('les missions V6-Wnn vont dans leur district, hors de l\'anneau', () => {
  for (const p of layout(fixture)) {
    const r = Math.hypot(p.x, p.z);
    if (p.district === 'citadel') assert.ok(r < RING_RADIUS, p.mission_id);
    else { assert.equal(p.district, districtOf(p.mission_id)); assert.ok(r > RING_RADIUS, p.mission_id); }
  }
});

test('les identifiants hors V6-Wnn vont dans la citadelle', () => {
  assert.equal(districtOf('SAGA-001'), null);
  assert.equal(districtOf('V6-W11-M01'), null);
  assert.equal(districtOf('V6-W10-M03'), 'W10');
});

test('deux missions ne partagent jamais une place', () => {
  const seen = new Set();
  for (const p of layout(fixture)) {
    const k = `${p.x},${p.z}`;
    assert.ok(!seen.has(k), k);
    seen.add(k);
  }
});

test('un état inconnu devient capture, la hauteur suit l\'état', () => {
  const [p] = layout([{ mission_id: 'V6-W02-M01', title: 'x', state: 'inventé' }]);
  assert.equal(p.state, 'capture');
  for (const s of STATES) assert.ok(layout([{ mission_id: 'V6-W01-M01', state: s }])[0].height > 0);
});
