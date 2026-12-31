import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import Topics from "./Topics";

vi.mock("../auth", () => ({ getSession: async () => ({ email: "a@b.c", token: "tok" }) }));

const LEVELS = [
  { id: "standard", label: "Standard", description: "Like the past exam" },
  { id: "hard", label: "Hard", description: "Multi-step" },
  { id: "challenge", label: "Challenge", description: "Tricky" },
];
const TOPICS = [{ id: "3.6.8", title: "Switch" }];
const exam = { id: "e1", course_id: "cs350", questions: [], difficulty: "hard" };

// routes by URL; `failLevels` makes /difficulties return a 500
function mockApi(opts: { topics?: unknown; failLevels?: boolean; topicsStatus?: number } = {}) {
  const fn = vi.fn(async (url: string, init?: RequestInit) => {
    if (url.endsWith("/difficulties"))
      return opts.failLevels ? new Response(JSON.stringify({ detail: "levels down" }), { status: 500 })
                             : new Response(JSON.stringify(LEVELS));
    if (url.endsWith("/topics")) return new Response(JSON.stringify(opts.topics ?? TOPICS), { status: opts.topicsStatus ?? 200 });
    if (url.endsWith("/exams") && init?.method === "POST") return new Response(JSON.stringify(exam));
    return new Response("{}", { status: 404 });
  });
  vi.stubGlobal("fetch", fn);
  return fn;
}

afterEach(() => vi.unstubAllGlobals());

test("says so when the course has no topics", async () => {
  mockApi({ topics: [] });
  render(<Topics course="cs350" onExam={() => {}} />);
  expect(await screen.findByText(/no topics yet/i)).toBeInTheDocument();
});

test("shows FastAPI validation errors readably", async () => {
  mockApi({ topicsStatus: 422, topics: { detail: [{ msg: "Input should be less than or equal to 50" }, { msg: "Field required" }] } });
  render(<Topics course="cs350" onExam={() => {}} />);
  expect(await screen.findByText("Input should be less than or equal to 50; Field required")).toBeInTheDocument();
});

test("renders difficulty radios, standard by default, and sends the chosen level", async () => {
  const fn = mockApi();
  render(<Topics course="cs350" onExam={() => {}} />);
  const group = await screen.findByRole("group", { name: "Difficulty" });
  expect(group).toBeInTheDocument();
  expect(await screen.findByLabelText(/Standard/)).toBeChecked();
  expect(screen.getByText(/Multi-step/)).toBeInTheDocument();
  fireEvent.click(screen.getByLabelText(/Hard/));
  fireEvent.click(await screen.findByLabelText(/3\.6\.8/));
  fireEvent.click(screen.getByRole("button", { name: "Generate" }));
  await waitFor(() => {
    const post = fn.mock.calls.find(([, i]) => i?.method === "POST")!;
    expect(JSON.parse(post[1]!.body as string)).toEqual({ topic_ids: ["3.6.8"], num_questions: 5, difficulty: "hard" });
  });
});

test("falls back to standard and shows the error when difficulties fail", async () => {
  mockApi({ failLevels: true });
  render(<Topics course="cs350" onExam={() => {}} />);
  expect(await screen.findByText("levels down")).toBeInTheDocument();
  expect(screen.getByLabelText(/Standard/)).toBeChecked();
  expect(screen.queryByLabelText(/Hard/)).toBeNull();
});

test("question count must be an integer 1-50", async () => {
  mockApi();
  render(<Topics course="cs350" onExam={() => {}} />);
  fireEvent.click(await screen.findByLabelText(/3\.6\.8/));
  const input = screen.getByLabelText(/Number of questions/);
  const gen = screen.getByRole("button", { name: "Generate" });
  expect(input).toHaveAttribute("step", "1");
  await waitFor(() => expect(gen).toBeEnabled());
  for (const bad of ["2.5", "0", "51", ""]) {
    fireEvent.change(input, { target: { value: bad } });
    expect(gen).toBeDisabled();
  }
  fireEvent.change(input, { target: { value: "7" } });
  expect(gen).toBeEnabled();
});
