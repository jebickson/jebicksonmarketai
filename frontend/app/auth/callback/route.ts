import { createServerClient } from "@supabase/ssr";
import { cookies } from "next/headers";
import { NextResponse } from "next/server";

export async function GET(request: Request) {
  const url = new URL(request.url);
  const site = process.env.NEXT_PUBLIC_SITE_URL || url.origin;
  const recovery = url.searchParams.get("flow") === "recovery";
  const failure = () => NextResponse.redirect(new URL(recovery ? "/forgot-password" : "/verify-email", site));
  const endpoint = process.env.NEXT_PUBLIC_SUPABASE_URL;
  const key = process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY;
  const code = url.searchParams.get("code");
  if (!endpoint || !key || !code) return failure();
  const store = await cookies();
  const client = createServerClient(endpoint, key, {
    cookies: {
      getAll: () => store.getAll(),
      setAll: items => items.forEach(({ name, value, options }) => store.set(name, value, options)),
    },
  });
  const { error } = await client.auth.exchangeCodeForSession(code);
  return error ? failure() : NextResponse.redirect(new URL(recovery ? "/reset-password" : "/dashboard", site));
}
