import { useCallback, useEffect, useState } from 'react';
export function useFetch(fn, deps = []) {
  const [state,setState] = useState({data:null,loading:true,error:null});
  const [tick,setTick] = useState(0);
  useEffect(()=>{
    let cancelled=false;
    setState(s=>({...s,loading:true,error:null}));
    Promise.resolve().then(fn).then(data=>{if(!cancelled)setState({data,loading:false,error:null});}).catch(e=>{if(!cancelled)setState({data:null,loading:false,error:e.message||String(e)});});
    return ()=>{cancelled=true;};
  },[...deps,tick]);
  const reload=useCallback(()=>setTick(t=>t+1),[]);
  return {...state,reload};
}
export function useDebounce(value, ms=400) {
  const [v,setV]=useState(value);
  useEffect(()=>{const t=setTimeout(()=>setV(value),ms); return ()=>clearTimeout(t);},[value,ms]);
  return v;
}
