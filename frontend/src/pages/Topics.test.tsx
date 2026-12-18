import { render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import Topics from "./Topics";

const respond = (status: number, body: unknown) =>
  vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify(body), { status })));

afterEach(() => vi.unstubAllGlobals());

test("says so when the course has no topics", async () => {
  respond(200, []);
  render(<Topics course="cs350" onExam={() => {}} />);
  expect(await screen.findByText(/no topics yet/i)).toBeInTheDocument();
});

test("shows FastAPI validation errors readably", async () => {
  respond(422, { detail: [{ msg: "Input should be less than or equal to 50" }, { msg: "Field required" }] });
  render(<Topics course="cs350" onExam={() => {}} />);
  expect(await screen.findByText("Input should be less than or equal to 50; Field required")).toBeInTheDocument();
});
