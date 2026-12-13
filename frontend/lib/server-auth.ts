import { createServerClient } from "@supabase/ssr";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";

export async function requireAdministrator() {
  const endpoint = process.env.NEXT_PUBLIC_SUPABASE_URL;
  const key = process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY;
  if (!endpoint || !key) redirect("/login");
  const store = await cookies();
  const client = createServerClient(endpoint, key, { cookies: { getAll: () => store.getAll(), setAll: () => {} } });
  const { data: { user } } = await client.auth.getUser();
  if (!user) redirect("/login");
  const { data: { session } } = await client.auth.getSession();
  if (!session) redirect("/login");
  const response = await fetch((process.env.BACKEND_URL || "http://127.0.0.1:8000") + "/v1/profile", {
    headers: { Authorization: "Bearer " + session.access_token }, cache: "no-store",
  });
  return response.ok && (await response.json()).administrator === true;
}
