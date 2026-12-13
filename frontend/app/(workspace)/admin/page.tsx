import { AdminPage } from "@/components/account-pages";
import { PageHeading } from "@/components/common";
import { requireAdministrator } from "@/lib/server-auth";

export default async function Page() {
  return await requireAdministrator()
    ? <AdminPage />
    : <PageHeading title="Access restricted" description="This page requires administrator permission." />;
}
