/* Prüft den Import von Portfolio-Performance-Dateien in index.html end-to-end.
   Enthält einen minimalen XML-Parser als DOMParser-Ersatz.
   Aufruf im Repo-Wurzelverzeichnis: node tools/check_pp_xml.js
   oder jsc tools/check_pp_xml.js */

var base = typeof __dirname !== 'undefined' ? __dirname + '/..' : '.';
var readText = typeof readFile === 'function' ? function(p){return readFile(p);} : function(p){return require('fs').readFileSync(p,'utf8');};
var out = typeof print === 'function' ? print : console.log;

function makeNode(raw){
  var node={tagName:(raw.match(/^[^\s\/]+/)||[''])[0], children:[], parentNode:null, _text:'', _attrs:{}};
  var ar=/[^\s=]+="([^"]*)"/g, am;
  var attrPart=raw.slice(node.tagName.length);
  while((am=ar.exec(attrPart))){var kv=attrPart.slice(0,am.index).trim();}
  var pairs=attrPart.match(/([^\s=]+)="([^"]*)"/g)||[];
  pairs.forEach(function(p){var m=/^([^\s=]+)="([^"]*)"$/.exec(p); if(m) node._attrs[m[1]]=m[2];});
  Object.defineProperty(node,'textContent',{get:function(){ if(!this.children.length) return this._text; var t=''; for(var i=0;i<this.children.length;i++)t+=this.children[i].textContent; return t; }});
  node.getAttribute=function(n){return this._attrs[n]!==undefined?this._attrs[n]:null;};
  node.getElementsByTagName=function(n){var acc=[];(function walk(x){for(var i=0;i<x.children.length;i++){var c=x.children[i]; if(c.tagName===n)acc.push(c); walk(c);}})(this);return acc;};
  return node;
}
function parseXml(str){
  var root={tagName:'#doc', children:[], parentNode:null, _text:'', _attrs:{}};
  var ids=new Map();
  root.getElementById=function(id){return ids.get(id)||null;};
  Object.defineProperty(root,'textContent',{get:function(){return '';}});
  root.getAttribute=function(){return null;};
  root.getElementsByTagName=function(n){var acc=[];(function walk(x){for(var i=0;i<x.children.length;i++){var c=x.children[i]; if(c.tagName===n)acc.push(c); walk(c);}})(this);return acc;};
  var stack=[root], re=/<!--[\s\S]*?-->|<\?[\s\S]*?\?>|<[^>]+>|[^<]+/g, m;
  while((m=re.exec(str))){
    var tok=m[0];
    if(tok.indexOf('<!--')===0||tok.indexOf('<?')===0) continue;
    if(tok[0]==='<'){
      var inner=tok.slice(1,-1).trim();
      if(inner[0]==='/'){ if(stack.length>1)stack.pop(); continue; }
      if(inner[0]==='!') continue;
      var self=inner[inner.length-1]==='/';
      var node=makeNode(self?inner.slice(0,-1):inner);
      node.ownerDocument=root;
      if(node.getAttribute('id'))ids.set(node.getAttribute('id'),node);
      node.parentNode=stack[stack.length-1];
      stack[stack.length-1].children.push(node);
      if(!self)stack.push(node);
    } else if(stack.length>1&&tok.trim()){
      stack[stack.length-1]._text+=tok;
    }
  }
  return root;
}
function DOMParser(){}
DOMParser.prototype.parseFromString=function(s){return parseXml(s);};

var src=readText(base+'/index.html');
var start=src.indexOf('function ppXmlResolve(el,ref){');
var end=src.indexOf('const imFile=');
if(start<0||end<0)throw new Error('XML-Funktionen nicht gefunden');
var api=new Function('DOMParser', src.slice(start,end)+'; return {ppXmlToCsv:ppXmlToCsv};')(DOMParser);

function check(file){
  var r=api.ppXmlToCsv(readText(base+'/tools/fixtures/'+file));
  out('--- '+file);
  out(r.csv);
  return r;
}
var a=check('pp-normal.portfolio'), b=check('pp-scaled.portfolio');
var qa=a.csv.split('\n')[1].split(';'), qb=b.csv.split('\n')[1].split(';');
var ok = a.info===1&&b.info===1&&qa[3]==='17.098'&&qb[3]==='17.098'&&Math.abs(parseFloat(qa[2])-parseFloat(qb[2]))<0.02&&Math.abs(parseFloat(qa[2])-58.5443)<0.01;
out(ok?'ERGEBNIS ok: beide Dateien liefern 17.098 Stueck und denselben Preis':'ERGEBNIS FEHLER');
if(!ok) throw new Error('ppXmlToCsv-Test fehlgeschlagen');

// Auch die Spaltenzuordnung muss alle acht Nachkommastellen bis ins Depot übernehmen.
var client=check('pp-client.xml');
var convert=new Function('dbFind',src.slice(src.indexOf('/*IM-START*/'),src.indexOf('/*IM-END*/'))+
  'return function(csv){const rows=csvParse(csv),header=rows.shift();return imConvert(rows,imSuggest(header,rows)).csv;}'
)(function(){return null;});
var lines=convert(client.csv).split('\n').slice(1).map(function(line){return line.split(';');});
function number(s){return Number(s.replace(',','.'));}
if(client.info!==4||lines.length!==4)throw new Error('Anzahl der Depotbuchungen falsch');
if(number(lines[0][3])!==17.0987||Math.abs(number(lines[0][2])*17.0987-2500)>1e-6)
  throw new Error('Cent-Betrag oder Stückzahl falsch skaliert');
if(lines.slice(1).some(function(row){return number(row[3])!==0.00012345;})||
   Math.abs(number(lines[1][2])*0.00012345-0.02)>1e-8)
  throw new Error('Bruchstücke oder Kleinbeträge falsch importiert');
if(lines[2][5]!=='Auslieferung'||lines[3][5]!=='Einlieferung')
  throw new Error('Depotübertrag unvollständig');
out('ERGEBNIS ok: Cent-Beträge, Bruchstücke und beide Seiten des Depotübertrags');

// Derselbe Export mit numerischen Referenzen, auch für die Gegenbuchung.
var byId=readText(base+'/tools/fixtures/pp-client.xml')
  .replace('<security>','<security id="7">')
  .replace(/<security reference="[^"]+"/g,'<security reference="7"')
  .replace('<transactionTo>','<transactionTo id="1537">')
  .replace(/<portfolio-transaction reference="[^"]+"/,'<portfolio-transaction reference="1537"');
if(api.ppXmlToCsv(byId).csv!==client.csv)
  throw new Error('Numerische Referenzen und relative Pfade liefern unterschiedliche Buchungen');
out('ERGEBNIS ok: identische Buchungen mit numerischen IDs und relativen Pfaden');
