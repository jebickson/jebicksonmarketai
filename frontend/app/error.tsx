"use client";
import { Button } from "@/components/ui/button";
export default function ErrorPage({ reset }: { reset: () => void }) {
  return <main className="center-page"><div className="panel center-card"><h1>Something went wrong</h1><p className="muted">Try loading this page again.</p><Button onClick={reset}>Retry</Button></div></main>;
}
