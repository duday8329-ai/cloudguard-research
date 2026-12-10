import React, { useState } from 'react';
import { Download, FileSearch, FileText, RefreshCw } from 'lucide-react';

export default function ScanHistory({ rows, open, refresh }) {
  const [loading, setLoading] = useState(false);
  const update = async () => { setLoading(true); try { await refresh(); } finally { setLoading(false); } };
  return <section>
    <div className="page-heading"><div><span className="eyebrow">Local scan records</span><h1>Scan history</h1><p>Open a saved scan or download its report. Records are stored in the local SQLite database.</p></div><button className="secondary-button" disabled={loading} onClick={update}><RefreshCw size={15} className={loading?'spin':''}/> {loading?'Refreshing…':'Refresh'}</button></div>
    {rows.length ? <div className="history-list">{rows.map(row=><article className="history-row panel" key={row.id}><span className="history-icon"><FileSearch size={19}/></span><div className="history-main"><h3>{new Date(row.created_at).toLocaleString()}</h3><p>{row.file_count} file(s) · {row.finding_count} finding(s) · lowest file score {row.score}/100</p><small>Scan {row.id.slice(0,8)} · threshold {row.threshold}</small></div><div className="history-links"><button className="secondary-button" onClick={()=>open(row.id)}><FileText size={15}/> Open</button><a className="secondary-button" href={`/api/scans/${row.id}/report.csv`}><Download size={15}/> CSV</a></div></article>)}</div> : <div className="empty-card"><FileSearch size={21}/>No saved scans yet. Run a scan to create the first local record.</div>}
  </section>;
}
