/// <reference types="vite/client" />
import { createClient, type Session as SupabaseSession, type SupabaseClient } from "@supabase/supabase-js";

export type Session = { email: string; token: string };

// Created on first use: createClient throws without its env vars, and tests import this module's users.
let client: SupabaseClient | undefined;
const auth = () =>
  (client ??= createClient(import.meta.env.VITE_SUPABASE_URL, import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY)).auth;

const toSession = (s: SupabaseSession | null): Session | null =>
  s && { email: s.user.email ?? "", token: s.access_token };

export async function signUp(email: string, password: string): Promise<void> {
  const { error } = await auth().signUp({ email, password, options: { emailRedirectTo: window.location.origin } });
  if (error) throw error;
}

export async function signIn(email: string, password: string): Promise<void> {
  const { error } = await auth().signInWithPassword({ email, password });
  if (error) throw error;
}

export async function signOut(): Promise<void> {
  const { error } = await auth().signOut({ scope: "local" }); // other devices stay logged in
  if (error) throw error;
}

export async function getSession(): Promise<Session | null> {
  const { data, error } = await auth().getSession();
  if (error) throw error;
  return toSession(data.session);
}

export function onAuthChange(cb: (s: Session | null) => void): () => void {
  const { data } = auth().onAuthStateChange((_event, s) => cb(toSession(s)));
  return () => data.subscription.unsubscribe();
}
