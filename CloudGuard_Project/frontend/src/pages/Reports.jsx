import React from 'react';
import { AlertCircle, Download, FileJson, FileSpreadsheet } from 'lucide-react';

export default function Reports({ scan }) {
  return <section>
    <div className="page-heading"><div><span className="eyebrow">Export and share</span><h1>Reports</h1><p>Download a machine-readable summary for the current scan.</p></div></div>
    {scan ? <><div className="report-summary panel"><div><span className="eyebrow">Current scan</span><h2>{scan.file_count} file(s) reviewed</h2><p>{scan.finding_count} configured finding(s) · lowest file score {scan.score}/100</p><small>{new Date(scan.created_at).toLocaleString()} · {scan.id}</small></div><div className="report-actions"><a className="primary-button" href={`/api/scans/${scan.id}/report.csv`}><FileSpreadsheet size={17}/> Download CSV</a><a className="secondary-button" href={`/api/scans/${scan.id}/report.json`}><FileJson size={17}/> Download JSON</a></div></div><div className="report-notice"><AlertCircle size={17}/><span>Reports contain matched source evidence and guidance. Review them before sharing; they are local analysis results, not an AWS compliance attestation.</span></div></> : <div className="empty-card">Run a scan or open one from Scan history before exporting a report.</div>}
  </section>;
}
