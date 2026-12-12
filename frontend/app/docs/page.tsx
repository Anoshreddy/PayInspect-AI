import Link from "next/link";
import { ArrowLeft, ArrowRight, FileText, ShieldCheck } from "lucide-react";

const docs = [
  ["Architecture", "The two-app boundary, orchestration and evidence model."],
  ["Scenarios", "The 15 scenario catalogue and provenance rules."],
  ["Payment Gateway & Sandbox", "Mock Sandbox contracts and optional genuine Razorpay Test Mode setup."],
  ["Security", "Target allowlists, secrets, redaction and demo controls."],
  ["Evaluation", "How measured detection and retesting accuracy are computed."],
  ["Demo script", "A five-minute walkthrough for the product vertical slice."],
];

export default function Docs() {
  return <div className="docs-page"><header><Link href="/" className="docs-back"><ArrowLeft size={15} /> Dashboard</Link><span className="docs-brand"><img src="/brand/svg/logo-primary.svg" alt="PayInspect AI" /> <span>/ Docs</span></span><span className="docs-mode"><ShieldCheck size={14} /> Payment Gateway &amp; Sandbox</span></header><main><div className="docs-kicker">DOCUMENTATION</div><h1>Build confidence into checkout.</h1><p className="docs-intro">PayInspect runs controlled payment reliability audits against an authorised ChaiCart environment. These notes describe the safe operating boundaries and the implementation contract.</p><div className="docs-grid">{docs.map(([title, description]) => <Link href="#" className="docs-card" key={title}><FileText size={16} /><span><strong>{title}</strong><small>{description}</small></span><ArrowRight size={14} /></Link>)}</div></main><footer><img src="/brand/svg/logo-primary.svg" alt="PayInspect AI" /><Link href="/chaicart">Open ChaiCart <ArrowRight size={13} /></Link></footer></div>;
}
