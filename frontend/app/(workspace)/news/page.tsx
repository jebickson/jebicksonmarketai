import { Suspense } from "react";
import { NewsPage } from "@/components/account-pages";

export default function Page() { return <Suspense fallback={<div className="skeleton loading-page" />}><NewsPage /></Suspense>; }
