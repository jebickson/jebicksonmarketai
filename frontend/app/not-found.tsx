import Link from "next/link";
export default function NotFound() {
  return <main className="center-page"><div className="panel center-card"><p className="eyebrow">404</p><h1>Page not found</h1><p className="muted">This page may have moved or the address may be incorrect.</p><Link className="button button-primary" href="/dashboard">Open dashboard</Link></div></main>;
}
