import { afterEach, expect, test, vi } from "vitest";
import { createExam, getTopics } from "./api";
import { signOut } from "./auth";

vi.mock("./auth", () => ({
  getSession: vi.fn(async () => ({ email: "a@b.c", token: "tok" })),
  signOut: vi.fn(async () => {}),
}));

afterEach(() => { vi.unstubAllGlobals(); vi.clearAllMocks(); });

test("api sends the bearer token", async () => {
  const fn = vi.fn(async (_url: string, _init?: RequestInit) => new Response("[]"));
  vi.stubGlobal("fetch", fn);
  await getTopics("cs350");
  await createExam("cs350", ["3.1"], 1, "hard");
  const headers = fn.mock.calls.map(([, init]) => new Headers(init?.headers));
  expect(headers[0].get("Authorization")).toBe("Bearer tok");
  expect(headers[1].get("Authorization")).toBe("Bearer tok");
  expect(headers[1].get("Content-Type")).toBe("application/json");
  expect(signOut).not.toHaveBeenCalled();
});

test("api signs out on 401", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ detail: "not logged in" }), { status: 401 })));
  await expect(getTopics("cs350")).rejects.toThrow("not logged in");
  expect(signOut).toHaveBeenCalledTimes(1);
});
