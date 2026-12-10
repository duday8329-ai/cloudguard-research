import React, { useCallback, useEffect, useState } from 'react';
import Layout from './layouts/Layout.jsx';
import Dashboard from './pages/Dashboard.jsx';
import Upload from './pages/Upload.jsx';
import Findings from './pages/Findings.jsx';
import RiskAssessment from './pages/RiskAssessment.jsx';
import FindingDetails from './pages/FindingDetails.jsx';
import ScanHistory from './pages/ScanHistory.jsx';
import Reports from './pages/Reports.jsx';

const request = async (url, options) => {
  const response = await fetch(url, options);
  if (!response.ok) { const body = await response.json().catch(() => ({})); throw new Error(body.detail || `Request failed (${response.status})`); }
  return response.json();
};

export default function App() {
  const [page, setPage] = useState('Dashboard');
  const [scan, setScan] = useState(null);
  const [history, setHistory] = useState([]);
  const [gate, setGate] = useState(null);
  const [threshold, setThreshold] = useState('HIGH');
  const [previews, setPreviews] = useState({});
  const [notice, setNotice] = useState(null);
  const [apiState, setApiState] = useState('checking');

  const refreshHistory = useCallback(async () => {
    try { setHistory(await request('/api/scans?limit=100')); setApiState('online'); }
    catch { setApiState('offline'); }
  }, []);
  const checkApi = useCallback(async () => {
    try { await request('/api/health'); setApiState('online'); }
    catch { setApiState('offline'); }
  }, []);
  useEffect(() => {
    refreshHistory();
    const timer = window.setInterval(checkApi, 5000);
    return () => window.clearInterval(timer);
  }, [refreshHistory, checkApi]);

  const runScan = async (files) => {
    const data = await request('/api/scans', { method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify({files, threshold}) });
    setScan(data); setPreviews({}); setGate(null); setNotice({type:'success',text:`Scanned ${data.file_count} file(s); found ${data.finding_count} configured issue(s).`}); setPage('Findings'); await refreshHistory();
  };
  const openScan = async id => { try { const data=await request(`/api/scans/${id}`);setScan(data);setPreviews({});setGate(null);setPage('Findings'); } catch(e) { setNotice({type:'error',text:e.message}); } };
  const previewFix = async finding => {
    try {
      const file=scan?.files.find(x=>x.id===finding.file_id);
      if(!file) throw new Error('The source file for this finding is no longer available.');
      const result=await request(`/api/scans/${scan.id}/repair-preview`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({file_id:file.id,policy_sid:finding.policy_sid,source:previews[file.id]??file.source})});
      if(!result.changed){setNotice({type:'warning',text:result.message});return;}
      setPreviews(current=>({...current,[file.id]:result.source}));setNotice({type:'success',text:`Preview prepared for ${file.filename}. Re-scan it before evaluating the gate.`});
    } catch(e) { setNotice({type:'error',text:e.message}); }
  };
  const rescan = async () => {
    if(!scan)return;
    const files=scan.files.map(f=>({filename:f.filename,content:previews[f.id]??f.source}));
    const data=await request(`/api/scans/${scan.id}/rescan`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({files,threshold})});
    setScan(data);setPreviews({});setGate(null);setPage('Findings');setNotice({type:'success',text:`Re-scan saved. ${data.comparison?.resolved_policy_sids?.length||0} policy type(s) cleared.`});await refreshHistory();
  };
  const evaluateGate = async () => { if(!scan)return;try{setGate(await request(`/api/scans/${scan.id}/gate`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({threshold})}));setPage('Dashboard');}catch(e){setNotice({type:'error',text:e.message});} };
  const selectPage = key => {setNotice(null);setPage(key);};
  const pages={
    Dashboard:<Dashboard scan={scan} history={history} go={selectPage} gate={gate} onGate={evaluateGate} threshold={threshold} setThreshold={setThreshold} hasPreviews={Object.keys(previews).length>0}/>,
    Upload:<Upload onScan={runScan}/>,
    Findings:<Findings scan={scan} onPreview={previewFix} previews={previews} open={f=>{setScan(s=>({...s,selectedFinding:f}));setPage('FindingDetails');}}/>,
    RiskAssessment:<RiskAssessment scan={scan}/>,
    FindingDetails:<FindingDetails finding={scan?.selectedFinding} onBack={()=>setPage('Findings')}/>,
    ScanHistory:<ScanHistory rows={history} refresh={refreshHistory} open={openScan}/>,
    Reports:<Reports scan={scan}/>
  };
  return <Layout page={page} go={selectPage} apiState={apiState} notice={notice} onCloseNotice={()=>setNotice(null)}>{pages[page]}{scan&&Object.keys(previews).length>0&&<div className="sticky-action"><span>{Object.keys(previews).length} modified file preview(s) · re-scan before gate</span><button onClick={()=>rescan().catch(e=>setNotice({type:'error',text:e.message}))}>Re-scan modified copy</button></div>}</Layout>;
}
