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
