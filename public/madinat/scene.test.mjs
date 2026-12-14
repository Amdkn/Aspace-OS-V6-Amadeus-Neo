import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { validateScene, valueAt } from './scene.js';

const accueil = JSON.parse(readFileSync(new URL('./accueil.scene.json', import.meta.url), 'utf8'));
const schema = JSON.parse(readFileSync(new URL('./scene.schema.json', import.meta.url), 'utf8'));

test('la scène d\'accueil est valide', () => {
  assert.deepEqual(validateScene(accueil), []);
});

test('une scène sans caméra ou de durée nulle est refusée', () => {
  const { camera, ...sans } = accueil;
  assert.ok(validateScene(sans).some((m) => m.startsWith('camera')));
  assert.ok(validateScene({ ...accueil, duration_ms: 0 }).some((m) => m.startsWith('duration_ms')));
});

test('cibles, propriétés, temps et opacité sont vérifiés', () => {
  const bad = structuredClone(accueil);
  bad.tracks.push({ target: { kind: 'surface', id: 'fantome' }, property: 'opacity', keyframes: [{ time_ms: 10, value: 2 }, { time_ms: 5, value: 0 }] });
  bad.tracks.push({ target: { kind: 'camera' }, property: 'opacity', keyframes: [{ time_ms: 9000, value: 1, easing: 'rebond' }] });
  const issues = validateScene(bad).join('\n');
  for (const word of ['surface inconnue', 'opacité', 'croissants', 'interdite', 'hors de la scène', 'courbe inconnue']) assert.match(issues, new RegExp(word));
});

test('une image se calcule sans horloge, aux bouts exacts', () => {
  const z = accueil.tracks[0];
  assert.equal(valueAt(z, 0), 30);
  assert.equal(valueAt(z, 5000), 14);
  assert.equal(valueAt(z, 8000), 9);
  const times = [7000, 100, 4000, 2500];
  assert.deepEqual(times.map((t) => valueAt(z, t)), [...times].reverse().map((t) => valueAt(z, t)).reverse());
  const mid = valueAt(z, 2500);
  assert.ok(mid < 30 && mid > 14);
});

test('le schéma JSON et le validateur parlent des mêmes champs', () => {
  assert.deepEqual(schema.required, ['id', 'duration_ms', 'camera']);
  assert.deepEqual(schema.properties.tracks.items.properties.keyframes.items.properties.easing.enum, ['linear', 'easeInOut', 'cinematic']);
});
