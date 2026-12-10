import React from 'react';
import { ArrowLeft, ExternalLink, FileCode2, ShieldAlert } from 'lucide-react';

export default function FindingDetails({ finding, onBack }) {
  if (!finding) return <><div className="page-heading"><div><span className="eyebrow">Finding record</span><h1>Finding details</h1></div><button className="secondary-button" onClick={onBack}><ArrowLeft size={15}/> Back to findings</button></div><div className="empty-card">Choose a finding from the scan report to inspect its evidence.</div></>;
  return <section>
    <div className="page-heading"><div><span className="eyebrow">Finding record · {finding.policy_sid}</span><h1>Finding details</h1><p>Review the exact matched evidence and the limits of the suggested next step.</p></div><button className="secondary-button" onClick={onBack}><ArrowLeft size={15}/> Back to findings</button></div>
    <article className="detail-card panel"><div className="detail-title"><span className={`severity-mark ${finding.severity.toLowerCase()}`}/><div><span className={`severity-tag ${finding.severity.toLowerCase()}`}>{finding.severity}</span><h2>{finding.policy_name}</h2></div></div>
      <div className="detail-grid"><div><span>Policy identifier</span><b>{finding.policy_sid}</b></div><div><span>Risk deduction</span><b>−{finding.points} heuristic points</b></div><div><span>Source file</span><b><FileCode2 size={14}/>{finding.filename}</b></div><div><span>Matched line</span><b>{finding.line_number}</b></div></div>
      <section className="detail-section"><h3><ShieldAlert size={16}/> Matched source evidence</h3><pre className="evidence detail-evidence">{finding.evidence || 'No source excerpt was stored for this match.'}</pre><p>The analyzer uses deterministic text patterns. A match identifies a configuration indicator; it does not establish effective exposure or full resource semantics.</p></section>
      <section className="detail-section"><h3>Recommended review</h3><p>{finding.guidance}</p><div className="detail-note"><ExternalLink size={15}/> Confirm the intended architecture and validate the change with native Terraform or CloudFormation tooling before use.</div></section>
    </article>
  </section>;
}
