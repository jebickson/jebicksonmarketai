import { Suspense } from "react";
import { Terminal } from "@/components/trading-pages";

export default function Page() { return <Suspense fallback={<div className="skeleton loading-page" />}><Terminal /></Suspense>; }
