// Teste le cœur (accrochage + A*) extrait de index.html.
// Usage : node test_core.js graph.json pairs_out.json [nb_paires]
const fs = require('fs');
const { performance } = require('perf_hooks');
const html = fs.readFileSync(__dirname + '/index.html', 'utf8');
const core = html.split('/*CORE-START*/')[1].split('/*CORE-END*/')[0];
const C = new Function('performance', core + '; return { parseGraph, buildSnapGrid, snap, route, slicePiece };')(performance);
const [, , graphPath, outPath, nPairsArg] = process.argv;
const t0 = performance.now();
const G = C.parseGraph(JSON.parse(fs.readFileSync(graphPath, 'utf8')));
C.buildSnapGrid(G);
console.log(`graphe : ${G.N} sommets, ${G.E} arêtes, ${G.gx.length} points, vmax ${(G.vmax * 3.6).toFixed(1)} km/h, chargé en ${(performance.now() - t0).toFixed(0)} ms`);
let seed = 42;
const rnd = () => (seed = (seed * 1103515245 + 12345) % 2147483648) / 2147483648;
let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
for (let n = 0; n < G.N; n++) { x0 = Math.min(x0, G.nx[n]); x1 = Math.max(x1, G.nx[n]); y0 = Math.min(y0, G.ny[n]); y1 = Math.max(y1, G.ny[n]); }
const nPairs = +nPairsArg || 300;
const out = [];
let mism = 0, notFound = 0, pieceErr = 0, settledA = 0, settledD = 0, msA = 0, msD = 0, snapMs = 0, contErr = 0;
for (let i = 0; i < nPairs; i++) {
  let A = null, B = null;
  while (!A) { const t = performance.now(); A = C.snap(G, x0 + rnd() * (x1 - x0), y0 + rnd() * (y1 - y0)); snapMs += performance.now() - t; }
  while (!B) B = C.snap(G, x0 + rnd() * (x1 - x0), y0 + rnd() * (y1 - y0));
  if (i % 37 === 0) { const t = Math.min(1, A.t + 0.3), q = []; C.slicePiece(G, A.e, t, t, q); B = { e: A.e, t, x: q[0], y: q[1] }; }   // même tronçon
  const rec = { A: [A.e, A.t, A.x, A.y], B: [B.e, B.t, B.x, B.y] };
  for (const crit of ['time', 'dist']) {
    const ra = C.route(G, A, B, crit, 'astar');
    const rd = C.route(G, A, B, crit, 'dijkstra');
    rec[crit] = ra.found ? ra.cost : null;
    if (ra.found !== rd.found) mism++;
    if (!ra.found) { notFound++; continue; }
    if (Math.abs(ra.cost - rd.cost) > 1e-7 * Math.max(1, ra.cost)) mism++;
    // le coût des morceaux reconstitués doit égaler le coût trouvé
    const sum = ra.pieces.reduce((s, [e, a, b]) => s + Math.abs(b - a) * (crit === 'time' ? G.etime[e] : G.elen[e]), 0);
    if (Math.abs(sum - ra.cost) > 1e-6 * Math.max(1, ra.cost)) pieceErr++;
    // continuité géométrique du tracé
    const pts = [];
    for (const [e, a, b] of ra.pieces) { const before = pts.length; C.slicePiece(G, e, a, b, pts); if (before > 0 && Math.hypot(pts[before] - pts[before - 2], pts[before + 1] - pts[before - 1]) > 0.5) contErr++; }
    if (Math.hypot(pts[0] - A.x, pts[1] - A.y) > 0.5 || Math.hypot(pts[pts.length - 2] - B.x, pts[pts.length - 1] - B.y) > 0.5) contErr++;
    if (crit === 'time') { settledA += ra.settled; settledD += rd.settled; msA += ra.ms; msD += rd.ms; }
  }
  out.push(rec);
}
fs.writeFileSync(outPath, JSON.stringify(out));
console.log(`${nPairs} paires × 2 critères : écarts A*/Dijkstra = ${mism}, sans trajet = ${notFound}, erreurs de reconstitution = ${pieceErr}, ruptures de tracé = ${contErr}`);
console.log(`moyenne (temps) : A* ${Math.round(settledA / nPairs)} carrefours, ${(msA / nPairs).toFixed(1)} ms | Dijkstra ${Math.round(settledD / nPairs)} carrefours, ${(msD / nPairs).toFixed(1)} ms | accrochage ${(snapMs / nPairs).toFixed(2)} ms`);
