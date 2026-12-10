import { useState } from 'react';
import { extended } from '../api/extended';
import { useFetch } from '../hooks/useFetch';
import { Async, BarCard, Notice, Tiles, ResultTable } from '../components/common';
import { asList, pick, text, moneyOr } from '../utils/format';

// Accept documented aggregations without inventing values when a field is absent.
function rowsOf(data, keys) {
  for (const k of keys) if (Array.isArray(data?.[k])) return data[k];
  return asList(data);
}
function chartRows(data, arrays, labels, values) {
  return rowsOf(data, arrays).flatMap(r => {
    const label = pick(r, ...labels);
    const value = pick(r, ...values);
    return label != null && typeof label !== 'object' && value != null && Number.isFinite(Number(value))
      ? [{label:String(label), value:Number(value)}] : [];
  });
}
export default function ExtendedAnalytics() {
  const [demo, setDemo] = useState(false);
  const summary = useFetch(() => extended.centresSummary(), []);
  const cities = useFetch(() => extended.centresByCity(), []);
  const packages = useFetch(() => demo ? extended.packagePrices() : Promise.resolve(null), [demo]);
  return <section className="section">
    <div className="section-head"><h2>Healthcare directory analytics</h2></div>
    <p className="muted small">Live collection counts describe stored records, not confirmed service availability. City counts may include demonstration or overlapping records.</p>
    <Async q={summary}>{d=>{
      const rows = rowsOf(d,['centres','collections','summary','counts']);
      const raw = d?.counts || d?.summary || d;
      const normalized = rows.length ? rows : Object.entries(raw||{}).filter(([,v])=>typeof v==='number'||(v&&typeof v==='object'&&!Array.isArray(v))).map(([name,v])=>typeof v==='number'?{name,count:v}:{name,...v});
      const totals = normalized.flatMap(r=>{const n=pick(r,'collection','name','centre_type','type','_id');const v=pick(r,'total','count','document_count','total_count');return n!=null&&v!=null&&Number.isFinite(Number(v))?[[String(n).replace(/_/g,' '),Number(v)]]:[];});
      return <><Notice text={d?.notice}/><Tiles items={totals}/><ResultTable rows={normalized.filter(r=>pick(r,'collection','name','centre_type','type','_id')!=null)} columns={[{label:'Collection',render:r=>text(pick(r,'collection','name','centre_type','type','_id'))},{label:'Records',align:'r',render:r=>text(pick(r,'total','count','document_count','total_count'))},{label:'Demo records',align:'r',render:r=>text(pick(r,'synthetic','synthetic_count','synthetic_records','demo_count'))}]}/></>;
    }}</Async>
    <Async q={cities}>{d=> <><Notice text={d?.notice}/><BarCard title="Facilities by city (stored records)" rows={chartRows(d,['cities','centres','items','results','by_city'],['city','label','_id.city','_id'],['count','total','facility_count','centre_count','value']).slice(0,15)} horizontal height={380}/></>}</Async>
    <label className="row" style={{marginBottom:14}}><input className="ext-check" type="checkbox" checked={demo} onChange={e=>setDemo(e.target.checked)}/> Show demo diagnostic-package analytics</label>
    {demo&&<><Notice text="Diagnostic package prices are illustrative demonstration data, not confirmed provider rates."/><Async q={packages}>{d=>{
      const rows=rowsOf(d,['cities','packages','items','results','by_city','providers']);
      return <><Notice text={d?.notice}/><BarCard title="Demo package average price (PKR)" rows={chartRows(d,['cities','packages','items','results','by_city','providers'],['city','provider','label','_id.city','_id'],['average_price','average_price_pkr','avg_price','avg_price_pkr','avg']).slice(0,15)} horizontal height={280}/><ResultTable rows={rows} columns={[{label:'Group',render:r=>text(pick(r,'city','provider','label','_id.city','_id'))},{label:'Count',render:r=>text(pick(r,'count','package_count','total'))},{label:'Average',render:r=>moneyOr(pick(r,'average_price','average_price_pkr','avg_price','avg_price_pkr','avg'))},{label:'Minimum',render:r=>moneyOr(pick(r,'minimum_price','min_price','min_price_pkr','min'))},{label:'Maximum',render:r=>moneyOr(pick(r,'maximum_price','max_price','max_price_pkr','max'))}]}/></>;
    }}</Async></>}
  </section>;
}
