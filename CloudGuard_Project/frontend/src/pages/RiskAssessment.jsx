import React from 'react';
import { Activity, AlertTriangle, ShieldCheck } from 'lucide-react';

function band(score) { return score < 40 ? ['Critical', 'critical'] : score < 70 ? ['Elevated', 'high'] : ['Lower', 'low']; }

export default function RiskAssessment({ scan }) {
  if (!scan) return <><div className="page-heading"><div><span className="eyebrow">Heuristic prioritization</span><h1>Risk assessment</h1><p>Scores summarize configured deductions; they are not calibrated risk probabilities.</p></div></div><div className="empty-card">Run a scan to see file scores and the findings behind them.</div></>;
  return <section>
    <div className="page-heading"><div><span className="eyebrow">Heuristic prioritization · scan {scan.id.slice(0, 8)}</span><h1>Risk assessment</h1><p>Each file starts at 100 points and loses the configured points for matched policy conditions.</p></div><div className="summary-badge"><Activity size={15}/> {scan.file_count} file(s) reviewed</div></div>
    <div className="risk-explainer panel"><div className="risk-explainer-icon"><Activity size={20}/></div><div><b>How to read this score</b><p>The score is a transparent prioritization aid. A lower number means more configured deductions were triggered. It is not a probability of compromise, compliance percentage, or substitute for contextual review.</p></div></div>
    <div className="section-head"><div><h2>File-level results</h2><span>Sorted by lowest score first</span></div></div>
    <div className="risk-file-list">{[...scan.files].sort((a,b)=>a.score-b.score).map(file=>{const [label,tone]=band(file.score);const deductions=file.findings.reduce((sum,f)=>sum+f.points,0);return <article className="risk-file panel" key={file.id}><div className="risk-file-head"><div><h3>{file.filename}</h3><span>{file.format} · {file.findings.length} finding(s) · {deductions} points deducted</span></div><div className={`risk-score ${tone}`}><b>{file.score}</b><small>/100 · {label}</small></div></div><div className="score-track" aria-label={`Heuristic score ${file.score} out of 100`}><span className={tone} style={{width:`${file.score}%`}}/></div>{file.findings.length?<div className="deduction-list">{file.findings.map(f=><div className="deduction-row" key={f.id}><span className={`severity-dot ${f.severity.toLowerCase()}`}/><span>{f.policy_name}<small>{f.policy_sid} · line {f.line_number}</small></span><b>−{f.points}</b></div>)}</div>:<div className="risk-clean"><ShieldCheck size={16}/> No configured policy patterns matched. This does not prove the file is secure.</div>}</article>})}</div>
    <p className="subtle risk-footnote"><AlertTriangle size={13}/> Scores use the prototype’s fixed per-policy deductions. Findings may be missed when configuration is expressed through unsupported syntax, variables, or indirection.</p>
  </section>;
}
