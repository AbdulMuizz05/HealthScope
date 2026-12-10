import { useState } from 'react';
import { extended } from '../api/extended';
import { useDebounce, useFetch } from '../hooks/useFetch';
import { Async, PageHeader, Pagination, SearchBar, ResultTable, Notice, Empty } from '../components/common';
import { asList, pick, text } from '../utils/format';
import { RecordFields, Trust } from './ExtendedDirectory';

const excluded = /^(system\.|lab_(?:crud_practice|transaction_practice)|healthscope_legacy_|facilities_lab_view$|facilities_materialized_lab$)/;
const sensitive = /password|secret|token|api.?key/i;
const demoCollections = new Set(['blood_centres_demo','dialysis_centres','physiotherapy_centres','rehabilitation_centres','diagnostic_packages','diagnostic_package_items','facility_service_offerings']);
function inventory(data) {
  const out=[];
  function add(db, entries) {
    const arr=Array.isArray(entries)?entries:Object.entries(entries||{}).map(([name,v])=>typeof v==='number'?{name,count:v}:{name,...v});
    for(const e of arr){
      const name=typeof e==='string'?e:pick(e,'collection','collection_name','name');
      const raw=pick(e,'database','db','database_name','db_alias')||db;
      const alias=raw==='medicine_real'||raw==='primary'?'primary':raw==='healthscope'||raw==='osm'?'osm':null;
      if(alias&&typeof name==='string'&&!excluded.test(name)&&!sensitive.test(name)&&!(alias==='osm'&&name==='companies'))out.push({db:alias,name,count:pick(e,'count','document_count','documents','total'),fields:e?.fields});
    }
  }
  const roots=data?.databases||data;
  if(Array.isArray(roots)) {
    for(const r of roots) {if(r?.collections)add(pick(r,'database','name','db','alias'),r.collections);else add(null,[r]);}
  } else {
    for(const db of ['primary','medicine_real','osm','healthscope'])if(roots?.[db])add(db,roots[db].collections||roots[db]);
    if(Array.isArray(data?.collections))add(null,data.collections);
    if(Array.isArray(data?.items))add(null,data.items);
  }
  return [...new Map(out.map(x=>[`${x.db}/${x.name}`,x])).values()].sort((a,b)=>(a.db+'/'+a.name).localeCompare(b.db+'/'+b.name));
}
function Explorer() {
  const inv=useFetch(()=>extended.collections(),[]);
  const [key,setKey]=useState('');
  return <><Notice text="Read-only database explorer for coursework and source inspection. Primary and OSM collections remain separate. Practice and legacy copies are not included here."/><Async q={inv}>{d=>{
    const choices=inventory(d);
    const c=choices.find(x=>`${x.db}/${x.name}`===key)||choices[0];
    if(!c)return <Empty>No supported collection metadata returned by the backend.</Empty>;
    return <><div className="filters"><label>Database / collection<select value={`${c.db}/${c.name}`} onChange={e=>setKey(e.target.value)}>{choices.map(x=><option key={`${x.db}/${x.name}`} value={`${x.db}/${x.name}`}>{x.db==='primary'?'medicine_real':'healthscope'} / {x.name}{x.count!=null?` (${x.count})`:''}</option>)}</select></label></div><Collection key={`${c.db}/${c.name}`} config={c}/></>;
  }}</Async></>;
}
function Collection({config:c}) {
  const [q,setQ]=useState('');const [page,setPage]=useState(1);const [selected,setSelected]=useState(null);const [schema,setSchema]=useState(false);const [filterField,setFilterField]=useState('');const [filterValue,setFilterValue]=useState('');const [sort,setSort]=useState('');const [order,setOrder]=useState('asc');const [showDemo,setShowDemo]=useState(false);
  const demo=demoCollections.has(c.name);const enabled=!demo||showDemo;
  const dq=useDebounce(q);const dv=useDebounce(filterValue);
  const data=useFetch(()=>enabled?extended.collection(c.db,c.name,{q:dq,page,page_size:20,filter:filterField&&dv?`${filterField}:${dv}`:undefined,sort,order:sort?order:undefined}):Promise.resolve(null),[c.db,c.name,dq,page,filterField,dv,sort,order,enabled]);
  const meta=useFetch(()=>schema?extended.schema(c.db,c.name):Promise.resolve(null),[c.db,c.name,schema]);
  const detail=useFetch(()=>selected?extended.document(c.db,c.name,selected):Promise.resolve(null),[selected,c.db,c.name]);
  const fieldNames=[...new Set((Array.isArray(c.fields)?c.fields.map(f=>typeof f==='string'?f:pick(f,'name','field','path')):Object.keys(c.fields||{})).filter(x=>typeof x==='string'&&/^[A-Za-z_][\w.]*$/.test(x)&&!sensitive.test(x)))];
  const reset=fn=>v=>{fn(v);setPage(1);setSelected(null);};
  return <>{demo&&<><Notice text="This collection contains illustrative demo records, not verified healthcare information."/><label className="row"><input className="ext-check" type="checkbox" checked={showDemo} onChange={e=>{setShowDemo(e.target.checked);setSelected(null);}}/> Show demo collection</label></>}
    {enabled&&<><div className="filters"><SearchBar value={q} onChange={reset(setQ)} placeholder="Search collection…"/><label>Filter field<select value={filterField} onChange={e=>reset(setFilterField)(e.target.value)}><option value="">None</option>{fieldNames.map(f=><option key={f}>{f}</option>)}</select></label>{filterField&&<label>Value<input value={filterValue} onChange={e=>reset(setFilterValue)(e.target.value)}/></label>}<label>Sort field<select value={sort} onChange={e=>reset(setSort)(e.target.value)}><option value="">Default</option>{fieldNames.map(f=><option key={f}>{f}</option>)}</select></label>{sort&&<label>Order<select value={order} onChange={e=>reset(setOrder)(e.target.value)}><option value="asc">Ascending</option><option value="desc">Descending</option></select></label>}<button className="ghost" onClick={()=>setSchema(v=>!v)}>{schema?'Hide schema':'Show schema'}</button></div>
    {schema&&<div className="card"><Async q={meta}>{d=><RecordFields record={d}/>}</Async></div>}
    <Async q={data}>{d=>{const rows=asList(d);const fields=(fieldNames.length?fieldNames:Object.keys(rows[0]||{})).filter(f=>f!=='_id'&&!sensitive.test(f)).slice(0,5);return <><Notice text={d?.notice}/><ResultTable rows={rows} columns={[...fields.map(f=>({label:f.replace(/_/g,' '),render:r=>{const v=pick(r,f);return typeof v==='object'&&v!==null?'[details]':text(v);}})),{label:'Status',render:r=><Trust row={r} config={{demo}}/>},{label:'Details',render:r=>r._id!=null?<button className="ghost sm" onClick={()=>setSelected(String(r._id))}>View</button>:null}]}/><Pagination data={d} page={page} setPage={reset(setPage)}/></>;}}</Async>
    {selected&&<div className="card" style={{marginTop:18}}><div className="row" style={{justifyContent:'space-between'}}><h2>Document details</h2><button className="ghost sm" onClick={()=>setSelected(null)}>Close</button></div><Async q={{...detail,data:detail.loading?null:detail.data}}>{d=><RecordFields record={d}/>}</Async></div>}</>}
  </>;
}
function LabManual() {
  const [mode,setMode]=useState('coverage');
  const [db,setDb]=useState('primary');
  const [collection,setCollection]=useState('products');
  const [source,setSource]=useState('view');
  const data=useFetch(()=>({coverage:extended.coverage,cluster:extended.cluster,views:extended.views,indexes:()=>extended.indexes(db,collection),viewRecords:()=>extended.viewFacilities({source,page:1,page_size:20})})[mode](),[mode,db,collection,source]);
  return <><p className="sub">Read-only course demonstrations. Existing CRUD Lab remains available separately.</p><div className="tabs">{[['coverage','Lab coverage'],['cluster','Cluster / sharding'],['views','Views'],['indexes','Indexes'],['viewRecords','View records']].map(([k,label])=><button key={k} className={mode===k?'on':''} onClick={()=>setMode(k)}>{label}</button>)}</div>{mode==='indexes'&&<div className="filters"><label>Database<select value={db} onChange={e=>{setDb(e.target.value);setCollection(e.target.value==='osm'?'facilities':'products');}}><option value="primary">medicine_real</option><option value="osm">healthscope</option></select></label><label>Collection<select value={collection} onChange={e=>setCollection(e.target.value)}>{(db==='osm'?['facilities','services']:['products','companies','packs','price_observations','price_changes','facilities','lab_test_prices','diagnostic_packages','blood_centres']).map(x=><option key={x}>{x}</option>)}</select></label></div>}{mode==='viewRecords'&&<div className="filters"><label>Source<select value={source} onChange={e=>setSource(e.target.value)}><option value="view">Live view</option><option value="materialized">Materialized copy</option></select></label></div>}<Async q={{...data,data:data.loading?null:data.data}}>{d=>{const rows=asList(d,'items','labs','coverage','records');return <div className="card">{mode==='coverage'&&rows.length?<ResultTable rows={rows} columns={[{label:'Lab',render:r=>text(pick(r,'lab','lab_no','number','id'))},{label:'Topic',render:r=>text(pick(r,'topic','title','name'))},{label:'Implementation',render:r=>text(pick(r,'implementation','implemented','description','coverage','evidence'))}]}/>:mode==='viewRecords'&&rows.length?<ResultTable rows={rows} columns={[{label:'Name',key:'name'},{label:'Type',key:'facility_type'},{label:'City',key:'city'},{label:'Status',render:r=><Trust row={r}/>} ]}/>:<RecordFields record={Array.isArray(d)?{items:d}:d}/>}</div>;}}</Async><p className="muted small">Transaction, lock and protected security operations remain in the backend Swagger documentation; this page does not execute database writes.</p></>;
}
export default function ProjectTools(){const [tab,setTab]=useState('explorer');return <><PageHeader title="Project Tools" sub="Explore collection structures and advanced database coursework without changing real records."/><div className="tabs"><button className={tab==='explorer'?'on':''} onClick={()=>setTab('explorer')}>Data Explorer</button><button className={tab==='lab'?'on':''} onClick={()=>setTab('lab')}>Lab Manual</button></div>{tab==='explorer'?<Explorer/>:<LabManual/>}</>;}
