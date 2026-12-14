// Brief STAP « flute » (ADR 0031, chaînes 3 et 4, P07 : tout est plugin, par contrat).
// Concept relevé dans flute (MIT, révision 4ab8c4a) et réécrit, rien n'est copié :
// une scène cinématique est une donnée (caméra, surfaces, pistes de mouvement à images clés),
// validée avant tout rendu, et chaque image est calculée sans horloge : même temps, même valeur.
// Aucune dépendance : navigateur et node --test.

export const EASINGS = ['linear', 'easeInOut', 'cinematic'];
export const PROPERTIES = {
  camera: ['x', 'y', 'z', 'rotateX', 'rotateY', 'rotateZ', 'fov'],
  focus: ['distance', 'aperture'],
  surface: ['x', 'y', 'z', 'rotateX', 'rotateY', 'rotateZ', 'scale', 'opacity'],
};
const finite = (v) => typeof v === 'number' && Number.isFinite(v);

// Renvoie la liste des problèmes ; une liste vide veut dire scène valide.
export function validateScene(scene) {
  const issues = [];
  const add = (path, msg) => issues.push(`${path} : ${msg}`);
  if (!scene || typeof scene !== 'object') return ['scène : objet attendu'];
  if (typeof scene.id !== 'string' || !scene.id) add('id', 'identifiant requis');
  if (!finite(scene.duration_ms) || scene.duration_ms <= 0) add('duration_ms', 'durée strictement positive requise');
  const cam = scene.camera;
  if (!cam || typeof cam !== 'object') add('camera', 'caméra requise');
  else {
    for (const k of ['x', 'y', 'z', 'fov']) if (!finite(cam[k])) add(`camera.${k}`, 'nombre requis');
    if (finite(cam.fov) && (cam.fov <= 0 || cam.fov >= 180)) add('camera.fov', 'entre 0 et 180 degrés');
  }
  const surfaces = new Set((scene.surfaces ?? []).map((s) => s?.id));
  (scene.tracks ?? []).forEach((t, i) => {
    const p = `tracks[${i}]`;
    const kind = t?.target?.kind;
    if (!(kind in PROPERTIES)) return add(p, `cible inconnue ${kind}`);
    if (kind === 'surface' && !surfaces.has(t.target.id)) add(p, `surface inconnue ${t.target.id}`);
    if (!PROPERTIES[kind].includes(t.property)) add(p, `propriété ${t.property} interdite pour ${kind}`);
    const kf = t.keyframes ?? [];
    if (!kf.length) add(p, 'au moins une image clé');
    let last = -1;
    kf.forEach((k, j) => {
      const q = `${p}.keyframes[${j}]`;
      if (!finite(k.time_ms) || k.time_ms < 0 || k.time_ms > scene.duration_ms) add(q, 'temps hors de la scène');
      else if (k.time_ms <= last) add(q, 'temps strictement croissants');
      else last = k.time_ms;
      if (!finite(k.value)) add(q, 'valeur numérique requise');
      if (k.easing !== undefined && !EASINGS.includes(k.easing)) add(q, `courbe inconnue ${k.easing}`);
      if (t.property === 'opacity' && finite(k.value) && (k.value < 0 || k.value > 1)) add(q, 'opacité entre 0 et 1');
    });
  });
  return issues;
}

const CURVES = {
  linear: (u) => u,
  easeInOut: (u) => (u < 0.5 ? 2 * u * u : 1 - (-2 * u + 2) ** 2 / 2),
  cinematic: (u) => u * u * u * (u * (u * 6 - 15) + 10), // vitesse et accélération nulles aux bouts
};

// Valeur d'une piste au temps t, sans état : la même pour le même t, dans n'importe quel ordre.
export function valueAt(track, t) {
  const kf = track.keyframes;
  if (t <= kf[0].time_ms) return kf[0].value;
  for (let i = 0; i < kf.length - 1; i++) {
    const a = kf[i], b = kf[i + 1];
    if (t <= b.time_ms) {
      const u = (t - a.time_ms) / (b.time_ms - a.time_ms);
      return a.value + (b.value - a.value) * CURVES[a.easing ?? 'cinematic'](u);
    }
  }
  return kf[kf.length - 1].value;
}
