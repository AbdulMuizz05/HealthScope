export function pick(obj,...keys) {
  if(!obj)return undefined;
  for(const k of keys){const v=k.split('.').reduce((a,p)=>a==null?undefined:a[p],obj);if(v!==undefined&&v!==null&&v!=='')return v;}
}
const missing=v=>v===null||v===undefined||v===''||isNaN(Number(v));
export const money=v=>missing(v)?'—':'Rs '+Number(v).toLocaleString('en-PK',{maximumFractionDigits:2});
export const num=v=>missing(v)?'—':Number(v).toLocaleString('en-PK');
export const fmtDate=v=>{if(!v)return '—';const d=new Date(v);return isNaN(d.getTime())?String(v):d.toLocaleDateString('en-GB',{day:'2-digit',month:'short',year:'numeric'});};
export const pct=v=>v===null||v===undefined||isNaN(Number(v))?'—':`${Number(v).toFixed(2)}%`;
export const text=v=>v===null||v===undefined||v===''?'—':String(v);
export function asList(data,...preferred){if(Array.isArray(data))return data;if(data&&typeof data==='object'){for(const k of [...preferred,'items','results','data','rows'])if(Array.isArray(data[k]))return data[k];return Object.values(data).find(Array.isArray)||[];}return [];}
export const medName=m=>pick(m,'product_name','name','brand_name','medicine_name','product.name','title');
export const medReg=m=>pick(m,'registration_no','reg_no','registration_number','product_registration_no');
export const medComposition=m=>pick(m,'composition','generic_name','active_ingredient','formula','ingredients');
export const medCompany=m=>pick(m,'company_name','company.company_name','company.name','manufacturer','company');
export const medCategory=m=>pick(m,'category','product_category');
function findPrice(obj,depth=0){if(obj==null||depth>3)return undefined;if(Array.isArray(obj)){const found=obj.map(x=>findPrice(x,depth+1)).filter(x=>x!==undefined);return found.length?Math.min(...found):undefined;}if(typeof obj!=='object')return undefined;const entries=Object.entries(obj);const keys=entries.filter(([k,v])=>/price|mrp/i.test(k)&&v!==''&&v!==null&&isFinite(Number(v))&&typeof v!=='boolean'&&typeof v!=='object');if(keys.length)return Number((keys.find(([k])=>/^(min|lowest|current)/i.test(k))||keys[0])[1]);for(const [,v] of entries){if(v&&typeof v==='object'){const r=findPrice(v,depth+1);if(r!==undefined)return r;}}}
export function medPrice(m){const direct=pick(m,'price_range.min','current_mrp_pkr','mrp','price','price_pkr','current_price','min_price','min_mrp','pack_price');return direct!==undefined&&isFinite(Number(direct))?direct:findPrice(m);}
export const packSize=p=>pick(p,'pack_size','pack','size','pack_label');
export const packPrice=p=>{const d=pick(p,'current_mrp_pkr','mrp','price','price_pkr','current_price','current_mrp');return d!==undefined&&isFinite(Number(d))?d:findPrice(p);};
export function getCoords(f){if(!f)return null;const pairs=[[f.lat,f.lng],[f.lat,f.lon],[f.latitude,f.longitude],[f.location?.lat,f.location?.lng],[f.location?.lat,f.location?.lon],[f.location?.latitude,f.location?.longitude],[f.coordinates?.lat,f.coordinates?.lng],[f.coordinates?.lat,f.coordinates?.lon]];for(const [a,b] of pairs){if(a!=null&&b!=null&&a!==''&&b!==''){const la=Number(a),lo=Number(b);if(isFinite(la)&&isFinite(lo))return [la,lo];}}const arr=f.location?.coordinates||f.geometry?.coordinates||f.coordinates;if(Array.isArray(arr)&&arr.length>=2){const lo=Number(arr[0]),la=Number(arr[1]);if(isFinite(la)&&isFinite(lo))return [la,lo];}return null;}
export function toChartRows(data,preferredValueKeys=[]){let rows=asList(data);if(!rows.length&&data&&typeof data==='object')return Object.entries(data).filter(([,v])=>typeof v==='number').map(([label,value])=>({label,value}));const lp=['label','name','band','range','category','company_name','company','provider','_id'];const vp=[...preferredValueKeys,'count','total','n','products','product_count','packs','value'];return rows.map(r=>{if(!r||typeof r!=='object')return null;let label;if(r.min!==undefined&&r.max!==undefined&&r.band===undefined&&r.label===undefined)label=`${r.min}–${r.max}`;else{const lk=lp.find(k=>r[k]!==undefined&&typeof r[k]!=='object')||Object.keys(r).find(k=>typeof r[k]==='string');label=lk?r[lk]:'';if(label==null||label==='')label='(none)';}const vk=vp.find(k=>typeof r[k]==='number')||Object.keys(r).find(k=>typeof r[k]==='number');return vk?{label:String(label),value:r[vk]}:null;}).filter(Boolean);}
export function flattenNumbers(obj,prefix='',depth=0){const out=[];if(!obj||typeof obj!=='object'||Array.isArray(obj))return out;Object.entries(obj).forEach(([k,v])=>{const label=(prefix?prefix+' · ':'')+k.replace(/_/g,' ');if(typeof v==='number')out.push([label,v]);else if(v&&typeof v==='object'&&!Array.isArray(v)&&depth<1)out.push(...flattenNumbers(v,label,depth+1));});return out;}
export const moneyOr=(v,alt='Not published')=>missing(v)?alt:money(v);
