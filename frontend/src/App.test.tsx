import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import App from "./App";

vi.mock("./auth", () => ({ getSession: async () => ({ email: "a@b.c", token: "tok" }) }));

afterEach(() => vi.unstubAllGlobals());

async function toReview() {
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const body = (b: unknown) => new Response(JSON.stringify(b));
    if (url.endsWith("/materials")) return body({ sections: 1 });
    if (url.endsWith("/difficulties")) return body([{ id: "standard", label: "Standard", description: "d" }]);
    if (url.endsWith("/topics")) return body([{ id: "3.1", title: "T" }]);
    if (url.endsWith("/exams") && init?.method === "POST") return body({ id: "e1", course_id: "cs350", difficulty: "standard", questions: [] });
    if (url.endsWith("/grade")) return body({ score: 0, total: 0, review: [] });
    if (url.endsWith("/key")) return body({ id: "e1", course_id: "cs350", difficulty: "standard", questions: [] });
    return new Response("{}", { status: 404 });
  }));
  render(<App />);
  fireEvent.change(screen.getByLabelText(/Course materials/), { target: { files: [new File(["x"], "a.pdf")] } });
  fireEvent.click(screen.getByRole("button", { name: "Upload" }));
  fireEvent.click(await screen.findByLabelText(/3\.1/));
  fireEvent.click(screen.getByRole("button", { name: "Generate" }));
  fireEvent.click(await screen.findByRole("button", { name: "Submit" }));
  fireEvent.click(await screen.findByRole("button", { name: "Review" }));
  await screen.findByRole("button", { name: "Start over" });
}

test("Start over on Review returns to Upload", async () => {
  await toReview();
  fireEvent.click(await screen.findByRole("button", { name: "Start over" }));
  expect(screen.getByRole("heading", { name: "Upload" })).toBeInTheDocument();
});

test("New exam on Review returns to Topics", async () => {
  await toReview();
  fireEvent.click(screen.getByRole("button", { name: "New exam" }));
  expect(await screen.findByRole("button", { name: "Generate" })).toBeInTheDocument();
});
