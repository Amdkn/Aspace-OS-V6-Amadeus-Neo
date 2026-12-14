// Brief STAP « cubefarm » (ADR 0031, chaîne 7, P20 et P12).
// Concept relevé dans cubefarm (MIT, révision cd268af) et réécrit, rien n'est copié :
// une mission est confiée, sa preuve passe en revue, un échec repart en correction,
// et après trop de tours elle attend un humain. Le juge n'est jamais le producteur (ADR 0012).
// V6 garde la machine d'états ; le rendu 3D reste dans layout.js.

import { STATES } from './layout.js';

export const MAX_ROUNDS = 3;

// Transitions permises. Toute autre est refusée.
export const TRANSITIONS = {
  capture: ['ready'],
  ready: ['running', 'blocked'],
  running: ['review', 'blocked'],
  review: ['done', 'running', 'blocked'],
  done: [],
  blocked: ['ready'],
};

export function canMove(from, to) {
  return STATES.includes(from) && (TRANSITIONS[from] ?? []).includes(to);
}

// Applique un événement à une mission. Renvoie une nouvelle mission, ou lève une erreur.
// Événements : assign {producer}, start, submit, verdict {judge, pass}, unblock.
export function apply(mission, event) {
  const m = { round: 0, producer: null, judge: null, ...mission };
  const move = (to, extra = {}) => {
    if (!canMove(m.state, to)) throw new Error(`transition refusée : ${m.state} -> ${to}`);
    return { ...m, ...extra, state: to };
  };
  switch (event.type) {
    case 'assign':
      if (!event.producer) throw new Error('un producteur est requis');
      return move('ready', { producer: event.producer, round: 0 });
    case 'start':
      return move('running');
    case 'submit':
      return move('review', { round: m.round + 1 });
    case 'verdict': {
      if (!event.judge) throw new Error('un juge est requis');
      if (event.judge === m.producer) throw new Error('le producteur ne juge jamais sa propre preuve');
      if (event.pass) return move('done', { judge: event.judge });
      if (m.round >= MAX_ROUNDS) return move('blocked', { judge: event.judge, reason: 'trop de tours : arbitrage humain' });
      return move('running', { judge: event.judge });
    }
    case 'unblock':
      return move('ready', { round: 0, reason: undefined });
    default:
      throw new Error(`événement inconnu : ${event.type}`);
  }
}

// Rejoue une suite d'événements depuis l'état « capture ».
export function replay(missionId, events) {
  return events.reduce((m, e) => apply(m, e), { mission_id: missionId, state: 'capture' });
}
