/**
 * Plomberie déterministe V6 — Google Workspace (ADR 0032).
 *
 * Ce script vit dans le compte Google d'Amadeus et ne lit que des sources publiques :
 *   - la projection publique du WorkGraph (Supabase, ADR 0004), sans jeton ;
 *   - l'API publique de GitHub et raw.githubusercontent.com (dépôt V6 public), sans jeton ;
 *   - le statut « Vercel » que Vercel pose sur chaque commit de main.
 * Il écrit seulement dans Google : un classeur « tableau de cohérence », un dossier de miroirs
 * en lecture seule et un agenda dédié aux jalons, sans invité.
 * Aucune clé, aucun jeton, aucun secret. Le Drive ne fait jamais foi (ADR 0016) : ce qui est ici
 * est régénéré depuis Git et Supabase, et une modification faite à la main est mise de côté
 * dans « Écarts à verser » avant d'être écrasée.
 *
 * Installation : coller ce fichier et appsscript.json dans un projet Apps Script, puis lancer
 * installer() une fois. Les déclencheurs se posent seuls.
 */

var V6 = {
  repo: 'Amdkn/Aspace-OS-V6-Amadeus-Neo',
  branch: 'main',
  projectionUrl: 'https://lzduhdqzgcuxzvdjlqqt.supabase.co/functions/v1/v6-workgraph-public',
  driveRootName: 'Aspace OS V6 - Amadeus Neo',
  techOsName: 'Tech OS',
  mirrorFolderName: 'Miroir Git (lecture seule)',
  gapFolderName: 'Écarts à verser',
  sheetName: 'V6 — Tableau de cohérence (miroir)',
  calendarName: 'V6 — Jalons (miroir)',
  // Fichiers de Git recopiés en Google Docs. Le reste du dépôt n'a pas sa place dans le Drive.
  mirrorPrefixes: ['docs/'],
  mirrorExtension: '.md',
  maxDocsPerRun: 15,
  journalMaxRows: 500
};

var TABS = {
  workgraph: 'WorkGraph',
  etat: 'État',
  jalons: 'Jalons',
  index: 'Index Git',
  journal: 'Journal'
};

// ---------------------------------------------------------------------------------------------
// Fonctions pures (testées hors de Google par workspace/tests/test_apps_script.js)
// ---------------------------------------------------------------------------------------------

/** Lignes du WorkGraph, triées, à partir de la réponse JSON de la projection publique. */
function workgraphRows_(payload) {
  if (!payload || payload.schema !== 'aspace.v6.workgraph-public.v1' || !Array.isArray(payload.missions)) {
    throw new Error('projection illisible');
  }
  var idOk = /^V6-W(0[1-9]|10)-M[0-9]{2}$/;
  var states = ['capture', 'ready', 'running', 'review', 'done', 'blocked'];
  var rows = payload.missions
    .filter(function (m) {
      return m && idOk.test(m.mission_id) && states.indexOf(m.state) >= 0 && typeof m.title === 'string';
    })
    .map(function (m) {
      return [m.mission_id, String(m.title).slice(0, 300), m.state, String(m.updated_at || '')];
    });
  rows.sort(function (a, b) { return a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : 0; });
  return rows;
}

/** Compte par état, dans l'ordre du cycle de vie. */
function countByState_(rows) {
  var counts = { capture: 0, ready: 0, running: 0, review: 0, done: 0, blocked: 0 };
  rows.forEach(function (r) { counts[r[2]] += 1; });
  return counts;
}

/** Fichiers de l'arbre Git à recopier : chemin et empreinte de blob. */
function mirrorEntries_(tree, prefixes, extension) {
  if (!tree || !Array.isArray(tree.tree)) throw new Error('arbre Git illisible');
  return tree.tree
    .filter(function (e) {
      return e.type === 'blob' && e.path.slice(-extension.length) === extension &&
        prefixes.some(function (p) { return e.path.indexOf(p) === 0; });
    })
    .map(function (e) { return { path: e.path, sha: e.sha }; })
    .sort(function (a, b) { return a.path < b.path ? -1 : a.path > b.path ? 1 : 0; });
}

/**
 * Compare l'arbre Git à l'index déjà recopié.
 * index : { chemin: { sha, fileId } }. Rend les fichiers à créer ou mettre à jour, et ceux qui
 * ont quitté Git (leur copie Drive est marquée retirée, jamais supprimée).
 */
function planMirror_(entries, index, max) {
  var seen = {};
  var todo = [];
  entries.forEach(function (e) {
    seen[e.path] = true;
    var known = index[e.path];
    if (!known || known.sha !== e.sha) todo.push({ path: e.path, sha: e.sha, fileId: known ? known.fileId : '' });
  });
  var gone = Object.keys(index).filter(function (p) { return !seen[p] && !index[p].gone; }).sort();
  return { todo: todo.slice(0, max), deferred: Math.max(0, todo.length - max), gone: gone };
}

/** Nom lisible d'une copie : le chemin Git, sans extension, avec des séparateurs visibles. */
function mirrorTitle_(path) {
  return path.replace(/\.md$/, '').split('/').join(' › ');
}

/** Lignes des jalons GitHub, et ceux qui portent une échéance (pour l'agenda). */
function milestoneRows_(milestones) {
  if (!Array.isArray(milestones)) throw new Error('jalons illisibles');
  return milestones
    .map(function (m) {
      return [m.title, m.state, m.due_on ? String(m.due_on).slice(0, 10) : '', m.open_issues, m.closed_issues, m.html_url];
    })
    .sort(function (a, b) { return a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : 0; });
}

/** Statut Vercel d'un commit, à partir de la réponse /commits/{sha}/status. */
function vercelState_(status) {
  var s = (status && status.statuses || []).filter(function (x) { return x.context === 'Vercel'; })[0];
  return s ? { state: s.state, url: s.target_url || '', at: s.updated_at || '' } : { state: 'absent', url: '', at: '' };
}

/** Empreinte stable d'un tableau de lignes. */
function rowsKey_(rows) {
  return JSON.stringify(rows);
}

// ---------------------------------------------------------------------------------------------
// Entrées / sorties Google
// ---------------------------------------------------------------------------------------------

function props_() { return PropertiesService.getScriptProperties(); }

function fetchJson_(url) {
  var res = UrlFetchApp.fetch(url, {
    muteHttpExceptions: true,
    followRedirects: true,
    headers: { Accept: 'application/json', 'User-Agent': 'aspace-v6-workspace-mirror' }
  });
  var code = res.getResponseCode();
  if (code === 403 || code === 429) {
    var e = new Error('quota GitHub atteint, repris au passage suivant');
    e.skip = true;
    throw e;
  }
  if (code < 200 || code >= 300) throw new Error('HTTP ' + code + ' sur ' + url.split('?')[0]);
  return JSON.parse(res.getContentText());
}

function fetchText_(url) {
  var res = UrlFetchApp.fetch(url, { muteHttpExceptions: true, followRedirects: true });
  if (res.getResponseCode() !== 200) throw new Error('HTTP ' + res.getResponseCode() + ' sur ' + url);
  return res.getContentText('UTF-8');
}

function gh_(path) { return fetchJson_('https://api.github.com/repos/' + V6.repo + path); }

function childFolder_(parent, name) {
  var it = parent.getFoldersByName(name);
  return it.hasNext() ? it.next() : parent.createFolder(name);
}

function techOs_() {
  var roots = DriveApp.getRootFolder().getFoldersByName(V6.driveRootName);
  if (!roots.hasNext()) throw new Error('dossier « ' + V6.driveRootName + ' » introuvable à la racine du Drive');
  return childFolder_(roots.next(), V6.techOsName);
}

function spreadsheet_() {
  var id = props_().getProperty('sheetId');
  if (id) return SpreadsheetApp.openById(id);
  var ss = SpreadsheetApp.create(V6.sheetName);
  DriveApp.getFileById(ss.getId()).moveTo(techOs_());
  props_().setProperty('sheetId', ss.getId());
  return ss;
}

function tab_(ss, name, header) {
  var sh = ss.getSheetByName(name);
  if (!sh) {
    sh = ss.insertSheet(name);
    sh.getRange(1, 1, 1, header.length).setValues([header]).setFontWeight('bold');
    sh.setFrozenRows(1);
    // Avertit qui tente d'écrire : ce classeur est régénéré, il ne fait pas foi.
    sh.protect().setDescription('Miroir régénéré depuis Git et Supabase (ADR 0016)').setWarningOnly(true);
  }
  return sh;
}

function replaceBody_(sh, rows, width) {
  var last = sh.getLastRow();
  if (last > 1) sh.getRange(2, 1, last - 1, sh.getLastColumn()).clearContent();
  if (rows.length) sh.getRange(2, 1, rows.length, width).setValues(rows);
}

function journal_(flow, outcome, detail) {
  var sh = tab_(spreadsheet_(), TABS.journal, ['Quand', 'Flux', 'Résultat', 'Détail']);
  sh.appendRow([new Date(), flow, outcome, String(detail || '').slice(0, 500)]);
  var extra = sh.getLastRow() - 1 - V6.journalMaxRows;
  if (extra > 0) sh.deleteRows(2, extra);
}

/** Exécute un flux sous verrou ; une erreur est journalisée, jamais avalée en silence. */
function run_(flow, fn) {
  var lock = LockService.getScriptLock();
  if (!lock.tryLock(20000)) return;
  try {
    var detail = fn();
    if (detail !== null) journal_(flow, 'ok', detail);
  } catch (e) {
    journal_(flow, e.skip ? 'reporté' : 'erreur', e.message);
    if (!e.skip) throw e;
  } finally {
    lock.releaseLock();
  }
}

// ---------------------------------------------------------------------------------------------
// F1 — WorkGraph (Supabase) → onglet WorkGraph, toutes les 15 minutes
// ---------------------------------------------------------------------------------------------

function syncWorkgraph() {
  run_('F1 WorkGraph', function () {
    var payload = fetchJson_(V6.projectionUrl);
    var rows = workgraphRows_(payload);
    var key = Utilities.base64Encode(Utilities.computeDigest(Utilities.DigestAlgorithm.SHA_256, rowsKey_(rows)));
    if (props_().getProperty('workgraphKey') === key) return null; // rien n'a changé : rien n'est écrit
    var sh = tab_(spreadsheet_(), TABS.workgraph, ['Mission', 'Titre', 'État', 'Mise à jour (Supabase)']);
    replaceBody_(sh, rows, 4);
    props_().setProperty('workgraphKey', key);
    var c = countByState_(rows);
    return rows.length + ' missions — ' + Object.keys(c).map(function (k) { return k + ' ' + c[k]; }).join(', ');
  });
}

// ---------------------------------------------------------------------------------------------
// F2 — Documents Git (docs/) → Google Docs en lecture seule, toutes les heures
// ---------------------------------------------------------------------------------------------

function loadIndex_() { return JSON.parse(props_().getProperty('mirrorIndex') || '{}'); }
function saveIndex_(index) { props_().setProperty('mirrorIndex', JSON.stringify(index)); }

function syncDocs() {
  run_('F2 Documents', function () {
    var head = gh_('/commits/' + V6.branch);
    var tree = gh_('/git/trees/' + head.commit.tree.sha + '?recursive=1');
    var index = loadIndex_();
    var plan = planMirror_(mirrorEntries_(tree, V6.mirrorPrefixes, V6.mirrorExtension), index, V6.maxDocsPerRun);
    if (!plan.todo.length && !plan.gone.length) return null;
    var tech = techOs_();
    var mirror = childFolder_(tech, V6.mirrorFolderName);
    var gaps = null;
    var kept = 0;
    plan.todo.forEach(function (t) {
      var raw = 'https://raw.githubusercontent.com/' + V6.repo + '/' + head.sha + '/' + t.path;
      var blob = Utilities.newBlob(fetchText_(raw), 'text/markdown', mirrorTitle_(t.path) + '.md');
      var prev = index[t.path];
      if (prev && prev.fileId) {
        // Écart : la copie a été modifiée dans le Drive depuis notre dernière écriture.
        var meta = Drive.Files.get(prev.fileId, { fields: 'modifiedTime,trashed' });
        if (!meta.trashed && prev.writtenAt && new Date(meta.modifiedTime) > new Date(prev.writtenAt)) {
          gaps = gaps || childFolder_(tech, V6.gapFolderName);
          Drive.Files.copy({ name: mirrorTitle_(t.path) + ' — écart ' + new Date().toISOString().slice(0, 16), parents: [gaps.getId()] }, prev.fileId);
          kept += 1;
        }
        if (!meta.trashed) {
          var up = Drive.Files.update({ name: mirrorTitle_(t.path) }, prev.fileId, blob, { fields: 'id,modifiedTime' });
          index[t.path] = { sha: t.sha, fileId: up.id, writtenAt: up.modifiedTime };
          return;
        }
      }
      var made = Drive.Files.create(
        { name: mirrorTitle_(t.path), mimeType: 'application/vnd.google-apps.document', parents: [mirror.getId()],
          description: 'Miroir de ' + V6.repo + '/' + t.path + ' — ne fait pas foi (ADR 0016).' },
        blob, { fields: 'id,modifiedTime' });
      index[t.path] = { sha: t.sha, fileId: made.id, writtenAt: made.modifiedTime };
    });
    plan.gone.forEach(function (p) {
      if (index[p].fileId) Drive.Files.update({ name: '[retiré de Git] ' + mirrorTitle_(p) }, index[p].fileId);
      index[p].gone = true;
    });
    saveIndex_(index);
    var sh = tab_(spreadsheet_(), TABS.index, ['Chemin Git', 'Empreinte du blob', 'Copie Drive', 'Retiré de Git']);
    replaceBody_(sh, Object.keys(index).sort().map(function (p) {
      var i = index[p];
      return [p, i.sha, i.fileId ? 'https://docs.google.com/document/d/' + i.fileId : '', i.gone ? 'oui' : ''];
    }), 4);
    return plan.todo.length + ' copiés' + (plan.deferred ? ', ' + plan.deferred + ' au passage suivant' : '') +
      (plan.gone.length ? ', ' + plan.gone.length + ' retirés' : '') + (kept ? ', ' + kept + ' écarts mis de côté' : '') +
      ' @ ' + head.sha.slice(0, 7);
  });
}

// ---------------------------------------------------------------------------------------------
// F3 — État de main (Vercel, PR ouvertes) et jalons → onglets État et Jalons, agenda dédié
// ---------------------------------------------------------------------------------------------

function syncEtat() {
  run_('F3 État', function () {
    var head = gh_('/commits/' + V6.branch);
    var vercel = vercelState_(gh_('/commits/' + head.sha + '/status'));
    var pulls = gh_('/pulls?state=open&per_page=100');
    var milestones = milestoneRows_(gh_('/milestones?state=all&per_page=100'));
    var ss = spreadsheet_();
    var etat = tab_(ss, TABS.etat, ['Mesure', 'Valeur', 'Lien']);
    replaceBody_(etat, [
      ['Dernier passage', new Date().toISOString(), ''],
      ['Commit de main', head.sha.slice(0, 7) + ' — ' + head.commit.message.split('\n')[0].slice(0, 120), head.html_url],
      ['Déploiement Vercel de main', vercel.state, vercel.url],
      ['PR ouvertes', pulls.length, 'https://github.com/' + V6.repo + '/pulls']
    ], 3);
    var key = rowsKey_(milestones);
    if (props_().getProperty('milestonesKey') !== key) {
      replaceBody_(tab_(ss, TABS.jalons, ['Jalon', 'État', 'Échéance', 'Issues ouvertes', 'Issues fermées', 'Lien']), milestones, 6);
      syncCalendar_(milestones);
      props_().setProperty('milestonesKey', key);
    }
    return 'main ' + head.sha.slice(0, 7) + ', Vercel ' + vercel.state + ', ' + pulls.length + ' PR ouvertes';
  });
}

/** Un événement d'une journée par jalon qui a une échéance ; agenda dédié, sans invité. */
function syncCalendar_(milestones) {
  var dated = milestones.filter(function (m) { return m[2]; });
  var calId = props_().getProperty('calendarId');
  if (!dated.length && !calId) return; // pas d'échéance dans GitHub : pas d'agenda créé pour rien
  var cal = calId ? CalendarApp.getCalendarById(calId) : CalendarApp.createCalendar(V6.calendarName, { summary: 'Miroir des jalons GitHub de V6 — ne fait pas foi.' });
  props_().setProperty('calendarId', cal.getId());
  var known = JSON.parse(props_().getProperty('calendarEvents') || '{}');
  var next = {};
  dated.forEach(function (m) {
    var title = 'V6 · ' + m[0];
    var day = new Date(m[2] + 'T12:00:00Z');
    var ev = known[m[0]] ? cal.getEventById(known[m[0]]) : null;
    if (ev) { ev.setTitle(title); ev.setAllDayDate(day); }
    else ev = cal.createAllDayEvent(title, day, { description: m[5] });
    next[m[0]] = ev.getId();
  });
  Object.keys(known).forEach(function (t) {
    if (!next[t]) { var old = cal.getEventById(known[t]); if (old) old.setTitle('[sans échéance] V6 · ' + t); }
  });
  props_().setProperty('calendarEvents', JSON.stringify(next));
}

// ---------------------------------------------------------------------------------------------
// Installation
// ---------------------------------------------------------------------------------------------

/** À lancer une fois : crée le classeur, pose les déclencheurs, fait un premier passage complet. */
function installer() {
  ScriptApp.getProjectTriggers().forEach(function (t) { ScriptApp.deleteTrigger(t); });
  ScriptApp.newTrigger('syncWorkgraph').timeBased().everyMinutes(15).create();
  ScriptApp.newTrigger('syncDocs').timeBased().everyHours(1).create();
  ScriptApp.newTrigger('syncEtat').timeBased().everyHours(1).create();
  spreadsheet_();
  syncWorkgraph();
  syncEtat();
  syncDocs();
  return spreadsheet_().getUrl();
}
