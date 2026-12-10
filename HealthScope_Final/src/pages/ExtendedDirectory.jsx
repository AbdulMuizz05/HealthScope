import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { extended } from '../api/extended';
import { useDebounce, useFetch } from '../hooks/useFetch';
import { Async, PageHeader, Pagination, ResultTable, SearchBar, Notice, SourceBadge, DemoBadge, Empty } from '../components/common';
import { asList, pick, text, moneyOr, fmtDate } from '../utils/format';

export const resources = {
  'blood-centres': { title: 'Blood Centres', path: '/blood-centres', id: 'blood_centre_id', fields: ['q','city','province','district','sector'] },
  'specialty-centres': { title: 'Specialty Centres', path: '/specialty-centres', id: 'centre_id', fields: ['city','centre_type'], caution: true },
  'dialysis-centres': { title: 'Dialysis Centres', path: '/dialysis-centres', id: 'facility_id', demo: true },
  'physiotherapy-centres': { title: 'Physiotherapy Centres', path: '/physiotherapy-centres', id: 'facility_id', demo: true },
  'rehabilitation-centres': { title: 'Rehabilitation Centres', path: '/rehabilitation-centres', id: 'facility_id', demo: true },
  'blood-centres-demo': { title: 'Blood Centre Examples', path: '/blood-centres-demo', id: 'facility_id', demo: true },
  'diagnostic-packages': { title: 'Diagnostic Packages', path: '/diagnostic-packages', id: 'package_id', fields: ['city'], demo: true, price: true },
  offerings: { title: 'Service Offerings', path: '/offerings', demo: true, price: true },
};
const labels = {q:'Search', city:'City', province:'Province', district:'District', sector:'Sector', centre_type:'Centre type'};
export const displayName = r => pick(r,'name','centre_name','blood_centre_name','facility_name','package_name','service_name','title');
const idOf = (r,c) => c.id && pick(r,c.id);
export function Trust({row, config={}}) {
  return <><DemoBadge show={config.demo || row.is_synthetic === true}/>{config.caution && !row.is_synthetic && <span className="badge b-warn">Check provenance</span>}<SourceBadge status={row.verification_status} url={typeof row.source_url === 'string' && /^https?:\/\//i.test(row.source_url) ? row.source_url : undefined}/>{!row.verification_status && <span className="badge b-gray">Status not stated</span>}</>;
}
export function RecordFields({record}) {
  if (!record || typeof record !== 'object') return <Empty>No record returned.</Empty>;
  return <dl className="kv">{Object.entries(record).filter(([k])=>!['_id'].includes(k) && !/password|secret|token|api.?key/i.test(k)).map(([k,v])=><div className="ext-field" key={k}><dt>{k.replace(/_/g,' ')}</dt><dd>{v == null ? '—' : typeof v === 'object' ? <pre className="ext-json">{JSON.stringify(v,(key,value)=>/password|secret|token|api.?key/i.test(key)?undefined:value,2)}</pre> : /price_pkr|mrp_pkr/.test(k) ? moneyOr(v) : typeof v === 'string' && /^https?:\/\//i.test(v) ? <a href={v} target="_blank" rel="noreferrer">{v}</a> : text(v)}</dd></div>)}</dl>;
}
export function ResourceLinks({active}) {
  return <div className="tabs ext-links">{Object.entries(resources).map(([key,c])=><Link key={key} className={'chip '+(active===key?'ext-active':'')} to={`/directory/${key}`}>{c.title}</Link>)}</div>;
}
export default function ExtendedDirectory() {
  const { kind = 'blood-centres' } = useParams();
  const c = resources[kind];
  if (!c) return <Empty>Unknown resource.</Empty>;
  return <><PageHeader title="Healthcare Directory" sub="Explore additional centres, diagnostic packages and service listings from the expanded database."/><ResourceLinks active={kind}/><DirectoryList key={kind} config={c}/></>;
}
function DirectoryList({config:c}) {
  const [filters,setFilters]=useState({});
  const [page,setPage]=useState(1);
  const [enabled,setEnabled]=useState(!c.demo);
  const [showSynthetic,setShowSynthetic]=useState(false);
  const [selected,setSelected]=useState(null);
  const [sort,setSort]=useState('');
  const df=useDebounce(filters);
  const res=useFetch(()=>enabled?extended.list(c.path,{...df,page,page_size:20,...(sort?{sort}: {}),...(!c.demo?{synthetic:showSynthetic?"include":"exclude"}:{})}):Promise.resolve(null),[c.path,df,page,enabled,sort,showSynthetic]);
  const detail=useFetch(()=>idOf(selected,c)?extended.detail(c.path,idOf(selected,c)):Promise.resolve(null),[selected,c.path]);
  const set=(k,v)=>{setFilters(f=>({...f,[k]:v}));setPage(1);setSelected(null);};
  return <><h2>{c.title}</h2>{c.demo && <Notice text="These collections contain demonstration or AI-generated records. They are illustrative, not confirmed prices, availability or real-provider services."/>}{c.caution && <Notice text="Specialty-centre provenance is not fully established. Confirm all details with the provider."/>}
    {c.demo && <label className="row" style={{marginBottom:14}}><input type="checkbox" className="ext-check" checked={enabled} onChange={e=>{setEnabled(e.target.checked);setSelected(null);}}/> Show demonstration records</label>}
    {enabled && <><div className="filters">{(c.fields||[]).map(k=>k==='q'?<SearchBar key={k} value={filters[k]||''} onChange={v=>set(k,v)} placeholder="Centre name…"/>:<label key={k}>{labels[k]}<input value={filters[k]||''} onChange={e=>set(k,e.target.value)}/></label>)}{c.path==='/diagnostic-packages'&&<><label>Min price (PKR)<input type="number" min="0" value={filters.min_price||''} onChange={e=>set('min_price',e.target.value)}/></label><label>Max price (PKR)<input type="number" min="0" value={filters.max_price||''} onChange={e=>set('max_price',e.target.value)}/></label><label>Sort<select value={sort} onChange={e=>{setSort(e.target.value);setPage(1);setSelected(null);}}><option value="">Default</option><option value="price_asc">Price: low to high</option><option value="price_desc">Price: high to low</option></select></label></>}{!c.demo && <label>Demo records<select value={showSynthetic?'include':'exclude'} onChange={e=>{setShowSynthetic(e.target.value==='include');setPage(1);setSelected(null);}}><option value="exclude">Hide</option><option value="include">Include</option></select></label>}</div>
    <Async q={res}>{d=>{if(!d)return <Empty/>;const rows=asList(d).filter(r=>c.demo||showSynthetic||r.is_synthetic!==true);return <><Notice text={d.notice}/><ResultTable rows={rows} columns={[
      {label:c.path==='/offerings'?'Service':'Name',render:r=><b>{text(c.path==='/offerings'?r.service_name:displayName(r))}</b>},
      ...(c.path==='/offerings'?[{label:'Facility',render:r=>text(pick(r,'facility_name','facility.name','facility_id'))}]:[]),
      {label:'City / district',render:r=>text(pick(r,'city','district','facility.city'))},
      ...(c.path==='/blood-centres'?[{label:'Province',key:'province'},{label:'Sector',key:'sector'},{label:'Licence',render:r=>text(pick(r,'licence_no','license_no','licence_number','license_number'))}]:[]),
      ...(c.price?[{label:'Price (PKR)',align:'r',render:r=>moneyOr(r.price_pkr)}]:[]),
      {label:'Source / status',render:r=><Trust row={r} config={c}/>},
      {label:'Details',render:r=><button className="ghost sm" onClick={()=>setSelected(r)}>View</button>},
    ]}/>{!c.demo&&!showSynthetic&&rows.length<asList(d).length&&<p className="muted small">Demo rows hidden on this page; total includes all server records.</p>}<Pagination data={d} page={page} setPage={p=>{setPage(p);setSelected(null);}}/></>;}}</Async></>}
    {selected&&enabled&&<div className="card" style={{marginTop:18}}><div className="row" style={{justifyContent:'space-between'}}><h2>{text(displayName(selected))}</h2><button className="ghost sm" onClick={()=>setSelected(null)}>Close</button></div><Trust row={selected} config={c}/><RecordFields record={selected}/>{idOf(selected,c)&&<Async q={{...detail,data:detail.loading?null:detail.data}}>{d=>{if(!d)return null;const base=d.package||d.centre||d.facility||d;const items=asList(d.items||d.tests||d.package_items||base.items||base.tests);return <><h3 style={{marginTop:18}}>Full record</h3><RecordFields record={base}/>{c.path==='/diagnostic-packages'&&items.length>0&&<><h3>Included tests</h3><ResultTable rows={items} columns={[{label:'Test',render:r=>text(pick(r,'test_name','service_name','name'))},{label:'Code',key:'test_code'}]}/></>}</>;}}</Async>}</div>}
  </>;
}
