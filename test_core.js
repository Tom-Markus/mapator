// Teste le cœur (accrochage + A*) extrait de index.html.
// Usage : node test_core.js graph.json pairs_out.json [nb_paires]
// - nb_paires trajets au hasard, plus jusqu'à 200 trajets « ciblés » qui partent du premier tronçon d'une interdiction
//   de tourner et arrivent sur son dernier tronçon (le chemin le plus direct est justement interdit) ;
// - pour chaque trajet et chaque critère : A* = Dijkstra, coût reconstitué = coût trouvé, tracé continu,
//   arcs bien enchaînés et aucun motif interdit dans la suite des arcs parcourus ;
// - carte des temps : pour des points au hasard, le temps lu sur la carte = le temps du trajet calculé par route() ;
// - itinéraire alternatif : mêmes contrôles d'enchaînement et d'interdits, jamais plus rapide que le meilleur ;
// - sans autoroute : A* = Dijkstra, aucun tronçon d'autoroute ni de bretelle d'autoroute, jamais meilleur qu'avec autoroutes,
//   aucun interdit, et la carte des temps sans autoroute = route() sans autoroute.
const fs = require('fs');
const { performance } = require('perf_hooks');
const html = fs.readFileSync(__dirname + '/index.html', 'utf8');
const core = html.split('/*CORE-START*/')[1].split('/*CORE-END*/')[0];
const C = new Function('performance', core + '; return { parseGraph, buildSnapGrid, snap, route, slicePiece, isochrone, isoAt, alternative, costs };')(performance);
const [, , graphPath, outPath, nPairsArg] = process.argv;
const t0 = performance.now();
const G = C.parseGraph(JSON.parse(fs.readFileSync(graphPath, 'utf8')));
C.buildSnapGrid(G);
console.log(`graphe : ${G.N} sommets, ${G.E} arêtes, ${G.gx.length} points, vmax ${(G.vmax * 3.6).toFixed(1)} km/h, ${G.patterns.length} motifs interdits, ${G.S - 2 * G.E} états intermédiaires, chargé en ${(performance.now() - t0).toFixed(0)} ms`);
let seed = 42;
const rnd = () => (seed = (seed * 1103515245 + 12345) % 2147483648) / 2147483648;
let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
for (let n = 0; n < G.N; n++) { x0 = Math.min(x0, G.nx[n]); x1 = Math.max(x1, G.nx[n]); y0 = Math.min(y0, G.ny[n]); y1 = Math.max(y1, G.ny[n]); }

const forbidden = new Set(G.patterns.map(p => p.join(',')));
const maxLen = G.patterns.reduce((m, p) => Math.max(m, p.length), 0);
const head = a => (a & 1) ? G.eu[a >> 1] : G.ev[a >> 1], tail = a => (a & 1) ? G.ev[a >> 1] : G.eu[a >> 1];
const at = (e, t) => { const q = []; C.slicePiece(G, e, t, t, q); return { e, t, x: q[0], y: q[1] }; };

const out = [];
function run(pairs) {
  const s = { n: pairs.length, mism: 0, notFound: 0, pieceErr: 0, contErr: 0, viol: 0, chainErr: 0, settledA: 0, settledD: 0, msA: 0, msD: 0 };
  for (const [A, B] of pairs) {
    const rec = { A: [A.e, A.t, A.x, A.y], B: [B.e, B.t, B.x, B.y] };
    for (const crit of ['time', 'dist']) {
      const ra = C.route(G, A, B, crit, 'astar');
      const rd = C.route(G, A, B, crit, 'dijkstra');
      rec[crit] = ra.found ? ra.cost : null;
      if (ra.found !== rd.found) s.mism++;
      if (!ra.found) { s.notFound++; continue; }
      if (Math.abs(ra.cost - rd.cost) > 1e-7 * Math.max(1, ra.cost)) s.mism++;
      // le coût des morceaux reconstitués doit égaler le coût trouvé
      const sum = ra.pieces.reduce((t, [e, a, b]) => t + Math.abs(b - a) * (crit === 'time' ? G.etime[e] : G.elen[e]), 0);
      if (Math.abs(sum - ra.cost) > 1e-6 * Math.max(1, ra.cost)) s.pieceErr++;
      // arcs : un par morceau, bien enchaînés, et aucun motif interdit dans la suite
      const arcs = ra.arcs;
      if (arcs.length !== ra.pieces.length || arcs[0] >> 1 !== A.e || arcs[arcs.length - 1] >> 1 !== B.e ||
          ra.pieces.some((p, i) => p[0] !== arcs[i] >> 1) || arcs.some((a, i) => i > 0 && tail(a) !== head(arcs[i - 1]))) s.chainErr++;
      for (let i = 0; i < arcs.length; i++) for (let L = 2; L <= maxLen && i + L <= arcs.length; L++) if (forbidden.has(arcs.slice(i, i + L).join(','))) s.viol++;
      // continuité géométrique du tracé
      const pts = [];
      for (const [e, a, b] of ra.pieces) { const before = pts.length; C.slicePiece(G, e, a, b, pts); if (before > 0 && Math.hypot(pts[before] - pts[before - 2], pts[before + 1] - pts[before - 1]) > 0.5) s.contErr++; }
      if (Math.hypot(pts[0] - A.x, pts[1] - A.y) > 0.5 || Math.hypot(pts[pts.length - 2] - B.x, pts[pts.length - 1] - B.y) > 0.5) s.contErr++;
      if (crit === 'time') { s.settledA += ra.settled; s.settledD += rd.settled; s.msA += ra.ms; s.msD += rd.ms; }
    }
    out.push(rec);
  }
  return s;
}

// 1. trajets au hasard
const nPairs = +nPairsArg || 300;
const random = [];
let snapMs = 0;
for (let i = 0; i < nPairs; i++) {
  let A = null, B = null;
  while (!A) { const t = performance.now(); A = C.snap(G, x0 + rnd() * (x1 - x0), y0 + rnd() * (y1 - y0)); snapMs += performance.now() - t; }
  while (!B) B = C.snap(G, x0 + rnd() * (x1 - x0), y0 + rnd() * (y1 - y0));
  if (i % 37 === 0) B = at(A.e, Math.min(1, A.t + 0.3));   // même tronçon
  random.push([A, B]);
}
const r = run(random);
console.log(`${r.n} paires × 2 critères : écarts A*/Dijkstra = ${r.mism}, sans trajet = ${r.notFound}, erreurs de reconstitution = ${r.pieceErr}, ruptures de tracé = ${r.contErr}`);
console.log(`moyenne (temps) : A* ${Math.round(r.settledA / r.n)} tronçons, ${(r.msA / r.n).toFixed(1)} ms | Dijkstra ${Math.round(r.settledD / r.n)} tronçons, ${(r.msD / r.n).toFixed(1)} ms | accrochage ${(snapMs / r.n).toFixed(2)} ms`);

// 2. trajets ciblés sur des interdictions (répartis sur toute la liste des motifs)
const targeted = [];
const nT = Math.min(200, G.patterns.length);
for (let k = 0; k < nT; k++) {
  const p = G.patterns[Math.floor(k * G.patterns.length / nT)];
  targeted.push([at(p[0] >> 1, 0.5), at(p[p.length - 1] >> 1, 0.5)]);
}
const q = run(targeted);
console.log(`${q.n} paires ciblées sur des interdits × 2 critères : écarts A*/Dijkstra = ${q.mism}, sans trajet = ${q.notFound}, erreurs de reconstitution = ${q.pieceErr}, ruptures de tracé = ${q.contErr}`);
console.log(`interdits : ${G.patterns.length} motifs, violations = ${r.viol + q.viol}, enchaînements invalides = ${r.chainErr + q.chainErr}`);

// 3. carte des temps : 20 départs, 40 points chacun (30 atteints en moins de 30 min, 10 au hasard)
{
  const LIM = 1800;
  let n = 0, err = 0, errOut = 0, nOut = 0, ms = 0;
  for (let k = 0; k < 20; k++) {
    const A = random[k * 7 % random.length][0], I = C.isochrone(G, A, LIM);
    ms += I.ms;
    const reached = [];
    for (let e = 0; e < G.E; e++) if (C.isoAt(G, I, e, 0.5) <= LIM) reached.push(e);
    for (let j = 0; j < 40; j++) {
      const e = j < 30 && reached.length ? reached[Math.floor(rnd() * reached.length)] : Math.floor(rnd() * G.E);
      const x = rnd(), B = at(e, x), T = C.isoAt(G, I, e, B.t);
      const r = C.route(G, A, B, 'time', 'dijkstra');
      if (T <= LIM) { n++; if (!r.found || Math.abs(r.cost - T) > 1e-6 * Math.max(1, T)) err++; }
      else { nOut++; if (r.found && r.cost < LIM - 1e-6) errOut++; }
    }
  }
  console.log(`carte des temps : ${n} points à moins de 30 min, écarts avec route() = ${err} ; ${nOut} points au-delà, erreurs = ${errOut} ; ${(ms / 20).toFixed(0)} ms par carte`);
}

// 4. itinéraire alternatif sur 100 trajets
{
  let tried = 0, found = 0, viol = 0, chain = 0, faster = 0, pieceErr = 0, contErr = 0;
  for (const [A, B] of random.slice(0, 100)) {
    for (const crit of ['time', 'dist']) {
      const best = C.route(G, A, B, crit, 'astar');
      if (!best.found) continue;
      tried++;
      const r = C.alternative(G, A, B, crit, best);
      if (!r) continue;
      found++;
      const arcs = r.arcs;
      if (arcs.length !== r.pieces.length || arcs[0] >> 1 !== A.e || arcs[arcs.length - 1] >> 1 !== B.e ||
          r.pieces.some((p, i) => p[0] !== arcs[i] >> 1) || arcs.some((a, i) => i > 0 && tail(a) !== head(arcs[i - 1]))) chain++;
      for (let i = 0; i < arcs.length; i++) for (let L = 2; L <= maxLen && i + L <= arcs.length; L++) if (forbidden.has(arcs.slice(i, i + L).join(','))) viol++;
      const v = crit === 'time' ? r.time : r.len, bv = crit === 'time' ? best.time : best.len;
      if (v < bv - 1e-6 * Math.max(1, bv)) faster++;
      const sum = r.pieces.reduce((t, [e, a, b]) => t + Math.abs(b - a) * (crit === 'time' ? G.etime[e] : G.elen[e]), 0);
      if (Math.abs(sum - v) > 1e-6 * Math.max(1, v)) pieceErr++;
      const pts = [];
      for (const [e, a, b] of r.pieces) { const before = pts.length; C.slicePiece(G, e, a, b, pts); if (before > 0 && Math.hypot(pts[before] - pts[before - 2], pts[before + 1] - pts[before - 1]) > 0.5) contErr++; }
    }
  }
  console.log(`itinéraire alternatif : ${found} trouvés sur ${tried}, violations = ${viol}, enchaînements invalides = ${chain}, plus rapides que le meilleur = ${faster}, erreurs de reconstitution = ${pieceErr}, ruptures de tracé = ${contErr}`);
}

// 5. sans autoroute (classes 0 et 8 interdites)
{
  let n = 0, nf = 0, mism = 0, mw = 0, better = 0, viol = 0, chain = 0, pieceErr = 0, altBad = 0, isoN = 0, isoErr = 0;
  for (const [A, B] of random.slice(0, 150)) {
    for (const crit of ['time', 'dist']) {
      const c = C.costs(G, crit, true), ra = C.route(G, A, B, crit, 'astar', c), rd = C.route(G, A, B, crit, 'dijkstra', c);
      n++;
      if (ra.found !== rd.found) mism++;
      if (!ra.found) { nf++; continue; }
      if (Math.abs(ra.cost - rd.cost) > 1e-7 * Math.max(1, ra.cost)) mism++;
      if (ra.pieces.some(([e]) => G.ec[e] === 0 || G.ec[e] === 8)) mw++;
      const rn = C.route(G, A, B, crit, 'astar');
      if (ra.cost < rn.cost - 1e-6 * Math.max(1, rn.cost)) better++;
      const v = crit === 'time' ? ra.time : ra.len;
      if (Math.abs(v - ra.cost) > 1e-6 * Math.max(1, v)) pieceErr++;
      const arcs = ra.arcs;
      if (arcs.length !== ra.pieces.length || arcs.some((a, i) => i > 0 && tail(a) !== head(arcs[i - 1]))) chain++;
      for (let i = 0; i < arcs.length; i++) for (let L = 2; L <= maxLen && i + L <= arcs.length; L++) if (forbidden.has(arcs.slice(i, i + L).join(','))) viol++;
      const al = C.alternative(G, A, B, crit, ra, c);
      if (al && (al.pieces.some(([e]) => G.ec[e] === 0 || G.ec[e] === 8) || (crit === 'time' ? al.time : al.len) < v - 1e-6 * Math.max(1, v))) altBad++;
    }
  }
  for (let k = 0; k < 10; k++) {
    const A = random[k * 11 % random.length][0], c = C.costs(G, 'time', true), I = C.isochrone(G, A, 1800, c);
    for (let j = 0; j < 30; j++) {
      const e = Math.floor(rnd() * G.E), B = at(e, rnd()), T = C.isoAt(G, I, e, B.t);
      if (G.ec[e] === 0 || G.ec[e] === 8) { if (T < Infinity && e !== A.e) isoErr++; continue; }
      const r = C.route(G, A, B, 'time', 'dijkstra', c);
      isoN++;
      if (T <= 1800) { if (!r.found || Math.abs(r.cost - T) > 1e-6 * Math.max(1, T)) isoErr++; }
      else if (r.found && r.cost < 1800 - 1e-6) isoErr++;
    }
  }
  console.log(`sans autoroute : ${n} trajets, sans trajet = ${nf}, écarts A*/Dijkstra = ${mism}, tronçons d'autoroute = ${mw}, meilleurs qu'avec autoroutes = ${better}, erreurs de reconstitution = ${pieceErr}, enchaînements invalides = ${chain}, violations = ${viol}, alternatifs incorrects = ${altBad}, carte des temps : ${isoN} points, écarts = ${isoErr}`);
}
fs.writeFileSync(outPath, JSON.stringify(out));
