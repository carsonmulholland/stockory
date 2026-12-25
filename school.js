/* Shared by the class page and the teacher kit: market calendar, prices, entry codes. Nothing here sends data anywhere. */
const DAY=864e5,EPOCH=Date.UTC(2026,0,5);
// New York Stock Exchange closed days and 1 PM closes, published through 2028. Add 2029 before then.
const HOL=new Set(['2026-12-25','2027-01-01','2027-01-18','2027-02-15','2027-03-26','2027-05-31','2027-06-18','2027-07-05','2027-09-06','2027-11-25','2027-12-24','2028-01-17','2028-02-21','2028-04-14','2028-05-29','2028-06-19','2028-07-04','2028-09-04','2028-11-23','2028-12-25']);
const EARLY=new Set(['2026-12-24','2027-11-26','2028-07-03','2028-11-24']);
const dY=ms=>new Date(ms).toISOString().slice(0,10),wkStart=w=>EPOCH+w*7*DAY;
const isTD=s=>{const g=new Date(s+'T12:00:00Z').getUTCDay();return g>0&&g<6&&!HOL.has(s)};
const openH=ms=>{const y=new Date(ms).getUTCFullYear(),sun=(m,n)=>Date.UTC(y,m,1+(7-new Date(Date.UTC(y,m,1)).getUTCDay())%7+(n-1)*7);return ms>=sun(2,2)&&ms<sun(10,1)?13.5:14.5};
const openAt=s=>{const t=Date.parse(s+'T00:00:00Z');return t+openH(t)*36e5},closeOf=s=>openAt(s)+(EARLY.has(s)?3.5:6.5)*36e5;
const days=w=>[0,1,2,3,4].map(i=>dY(wkStart(w)+i*DAY)),firstTD=w=>days(w).find(isTD),lastTD=w=>days(w).filter(isTD).pop();
const lockAt=w=>openAt(firstTD(w)),closeAt=w=>closeOf(lastTD(w)),buyDay=w=>lastTD(w-1);
const nowWk=()=>Math.floor((Date.now()-EPOCH)/(7*DAY)),openWk=()=>Date.now()<lockAt(nowWk())?nowWk():nowWk()+1;
const pretty=(s,long)=>new Date(s+'T12:00:00Z').toLocaleDateString('en-US',{timeZone:'UTC',month:long?'long':'short',day:'numeric',...(long?{weekday:'long'}:{})});
const wkLabel=w=>pretty(firstTD(w))+' to '+pretty(lastTD(w))+', '+lastTD(w).slice(0,4);
const when=ms=>{const o={weekday:'short',month:'short',day:'numeric',hour:'numeric',minute:'2-digit'},a=new Date(ms).toLocaleString('en-US',{...o,timeZone:'America/New_York'}),b=new Date(ms).toLocaleString('en-US',o);return a===b?a+' ET':a+' ET ('+new Date(ms).toLocaleString('en-US',{...o,timeZoneName:'short'})+' your time)'};
const wkNote=w=>{const off=days(w).filter(s=>!isTD(s)),half=days(w).filter(s=>EARLY.has(s));return(off.length?`The market is closed ${off.map(s=>pretty(s,1)).join(' and ')}. `:'')+(half.length?`It closes early, at 1:00 PM ET, on ${half.map(s=>pretty(s,1)).join(' and ')}.`:'')};
const NAMES={SPY:'S&P 500 index fund',AAPL:'Apple',MSFT:'Microsoft',NVDA:'Nvidia',AMZN:'Amazon',GOOGL:'Alphabet (Google)',META:'Meta',TSLA:'Tesla',JPM:'JPMorgan Chase',XOM:'Exxon Mobil',WMT:'Walmart',KO:'Coca-Cola',NFLX:'Netflix',AVGO:'Broadcom','BRK.B':'Berkshire Hathaway',LLY:'Eli Lilly',MU:'Micron',AMD:'AMD',V:'Visa',JNJ:'Johnson & Johnson',MA:'Mastercard',CSCO:'Cisco',PLTR:'Palantir',PG:'Procter & Gamble',ORCL:'Oracle',GE:'GE Aerospace',MRK:'Merck',HD:'Home Depot',BAC:'Bank of America',INTC:'Intel',UNH:'UnitedHealth',ANET:'Arista Networks',IBM:'IBM'};
let PX={},ASOF='';
async function loadPrices(){let A=window.STOCKORY_DEMO_PRICES;if(!A){const r=await fetch('prices.json',{cache:'no-store'});if(!r.ok)throw new Error('prices');A=await r.json()}for(const x of A){if(x.id==='_meta'){ASOF=x.d.asOf;continue}const t=String(x.d?.t||x.id);if(!NAMES[t]||!Array.isArray(x.d.dates))continue;PX[t]=x.d.dates.map((d,i)=>[String(d),+x.d.closes[i]]).filter(a=>a[1]>0).sort((a,b)=>a[0]<b[0]?-1:1)}if(!PX.SPY)throw new Error('prices')}
const closeOn=(t,d)=>{let r=null;for(const x of PX[t]||[]){if(x[0]<=d)r=x;else break}return r};
const START=100000,money=v=>'$'+Math.round(v).toLocaleString('en-US'),sg=(x,d=2)=>(x<0?'−':'+')+Math.abs(x).toFixed(d);
/* value of an entry: buys at the last close before the week, valued at the latest close in the week */
function value(c,w){const b=buyDay(w),e=lastTD(w)<ASOF?lastTD(w):ASOF;let v=START;const parts=[];for(const t in c){const p=closeOn(t,b),q=closeOn(t,e);if(!p||!q||p[0]!==b)return null;const g=q[1]/p[1]-1;v+=c[t]*g;parts.push([t,c[t],g*100])}return{v,r:(v/START-1)*100,parts}}
const isFinal=w=>ASOF>=lastTD(w),hasBuy=w=>ASOF>=buyDay(w);
const cleanName=t=>String(t||'').replace(/[^\p{L}\p{N} .'-]/gu,'').replace(/\s+/g,' ').trim().slice(0,24);
const sum32=s=>{let h=2166136261;for(const ch of s)h=Math.imul(h^ch.charCodeAt(0),16777619);return(h>>>0).toString(36)};
const enc=o=>{const s=btoa(String.fromCharCode(...new TextEncoder().encode(JSON.stringify(o)))).replace(/\+/g,'-').replace(/\//g,'_').replace(/=+$/,'');return'STOCKORY.'+s+'.'+sum32(s)};
function dec(code){const m=/^STOCKORY\.([\w-]+)\.([0-9a-z]+)$/.exec(code);if(!m||sum32(m[1])!==m[2])return null;try{const o=JSON.parse(new TextDecoder().decode(Uint8Array.from(atob(m[1].replace(/-/g,'+').replace(/_/g,'/')),c=>c.charCodeAt(0)))),c={};let s=0;for(const t in o.c||{}){const v=+o.c[t];if(!NAMES[t]||!(v>0)||v>START)return null;c[t]=v;s+=v}if(!Number.isInteger(o.w)||s>START+1||!s)return null;return{w:o.w,n:cleanName(o.n)||'No name',c,t:+o.t||0}}catch(e){return null}}
const el=(t,p={},...k)=>{const n=document.createElement(t);for(const a in p)a in n&&a!=='list'?n[a]=p[a]:n.setAttribute(a,p[a]);n.append(...k);return n};
const $=i=>document.getElementById(i);
async function copy(text,say){try{await navigator.clipboard.writeText(text);say.textContent='Copied.'}catch(e){say.textContent='Select the text and copy it.'}}
