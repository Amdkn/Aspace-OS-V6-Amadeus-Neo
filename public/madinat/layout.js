// P20 (ADR 0026, 0027) : Madinat, un monde spatial unique pour voir le travail.
// Disposition déterministe : même liste de missions, mêmes positions, quel que soit l'ordre d'arrivée.
// Valeur reprise de city-office (V5, sans licence) par réécriture : citadelle au centre, anneau, districts.
// Aucune dépendance : ce fichier tourne dans le navigateur et sous node --test.

export const STATES = ['capture', 'ready', 'running', 'review', 'done', 'blocked'];
export const RING_RADIUS = 8;
export const DISTRICTS = Array.from({ length: 10 }, (_, i) => `W${String(i + 1).padStart(2, '0')}`);

const ID = /^V6-(W(0[1-9]|10))(?:-M(\d{2}))?$/;

export function districtOf(missionId) {
  const m = ID.exec(missionId);
  return m ? m[1] : null; // null : la mission va dans la citadelle
}

function districtAngle(code) {
  const i = DISTRICTS.indexOf(code);
  return (i / DISTRICTS.length) * Math.PI * 2;
}

// Place chaque mission. Le résultat est trié par identifiant.
export function layout(missions) {
  const clean = missions
    .filter((m) => m && typeof m.mission_id === 'string')
    .map((m) => ({ mission_id: m.mission_id, title: String(m.title ?? ''), state: STATES.includes(m.state) ? m.state : 'capture' }))
    .sort((a, b) => (a.mission_id < b.mission_id ? -1 : a.mission_id > b.mission_id ? 1 : 0));

  const byPlace = new Map();
  for (const m of clean) {
    const key = districtOf(m.mission_id) ?? 'citadel';
    if (!byPlace.has(key)) byPlace.set(key, []);
    byPlace.get(key).push(m);
  }

  const out = [];
  for (const [key, list] of byPlace) {
    list.forEach((m, k) => {
      let x, z;
      if (key === 'citadel') {
        const a = (k / Math.max(list.length, 1)) * Math.PI * 2;
        const r = list.length === 1 ? 0 : 2;
        x = Math.cos(a) * r; z = Math.sin(a) * r;
      } else {
        // Un quartier par vague, les missions en grille de 3 colonnes vers l'extérieur.
        const a = districtAngle(key);
        const col = k % 3 - 1;
        const row = Math.floor(k / 3);
        const radial = RING_RADIUS + 2 + row * 1.5;
        x = Math.cos(a) * radial - Math.sin(a) * col * 1.5;
        z = Math.sin(a) * radial + Math.cos(a) * col * 1.5;
      }
      out.push({ ...m, district: key, x: round(x), z: round(z), height: heightOf(m.state) });
    });
  }
  return out.sort((a, b) => (a.mission_id < b.mission_id ? -1 : 1));
}

export function heightOf(state) {
  return { capture: 0.4, ready: 0.8, running: 1.6, review: 1.2, done: 2.2, blocked: 0.6 }[state];
}

function round(v) { return Math.round(v * 1000) / 1000; }
