/* Prüft ppXmlScale aus index.html gegen typische Portfolio-Performance-Dateien.
   Aufruf im Repo-Wurzelverzeichnis: node tools/check_pp_scale.js  oder
   jsc tools/check_pp_scale.js */

var out = typeof print === 'function' ? print : console.log;
var base = typeof __dirname !== 'undefined' ? __dirname + '/..' : '.';
var readText = typeof readFile === 'function'
  ? function (p) { return readFile(p); }
  : function (p) { return require('fs').readFileSync(p, 'utf8'); };

var src = readText(base + '/index.html');
var start = src.indexOf('function ppXmlScale(q,amt,intQ){');
var end = src.indexOf('function ppXmlToCsv(text){');
if (start < 0 || end < 0) throw new Error('ppXmlScale nicht in index.html gefunden');
var ppXmlScale = new Function(src.slice(start, end) + '; return ppXmlScale;')();

var cases = [
  ['Dezimalwerte wie im Standard-Export', 17.098, 999.99, false, {q: 1, amt: 1}],
  ['Ganzzahlen mit 10^8 (Stueck und Betrag)', 1709870000, 99999000000, true, {q: 1e8, amt: 1e8}],
  ['Ganzzahlen ohne Betrag (Uebertrag)', 1709870000, 0, true, {q: 1e8, amt: 1e8}],
  ['nur Stueckzahl skaliert', 1709870000, 999.99, true, {q: 1e8, amt: 1}],
  ['nur Betrag skaliert', 17.098, 99999000000, false, {q: 1, amt: 1e8}],
  ['kleine Stueckzahl bleibt unveraendert', 0.5, 50, false, {q: 1, amt: 1}],
  ['grosse echte Stueckzahl mit Dezimalpunkt', 1234567.5, 999999999, false, {q: 1, amt: 1}]
];

var fails = 0;
cases.forEach(function (c) {
  var got = ppXmlScale(c[1], c[2], c[3]);
  var ok = got.q === c[4].q && got.amt === c[4].amt;
  if (!ok) fails++;
  out((ok ? 'ok   ' : 'FAIL ') + c[0] + ' -> q/' + got.q + ' amt/' + got.amt +
      (ok ? '' : ' (erwartet q/' + c[4].q + ' amt/' + c[4].amt + ')'));
});
out(fails ? fails + ' Fall/Faelle fehlgeschlagen' : 'alle Faelle ok');
if (fails) throw new Error('ppXmlScale-Test fehlgeschlagen');
