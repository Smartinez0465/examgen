import { expect, test, vi } from "vitest";
import { signOut } from "./auth";

const sdk = vi.hoisted(() => ({ signOut: vi.fn(async () => ({ error: null })) }));
vi.mock("@supabase/supabase-js", () => ({ createClient: () => ({ auth: sdk }) }));

test("sign out ends only this browser's session", async () => {
  await signOut();
  expect(sdk.signOut).toHaveBeenCalledWith({ scope: "local" });
});
