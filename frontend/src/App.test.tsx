import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import App from "./App";
import { getSession, onAuthChange, signOut, type Session } from "./auth";

vi.mock("./auth", () => ({ getSession: vi.fn(), onAuthChange: vi.fn(), signOut: vi.fn(), signUp: vi.fn(), signIn: vi.fn() }));

const me = { email: "a@b.c", token: "tok" };
const welcome = "Practice exams that check their own answers";
let authChange: (s: Session | null) => void;

beforeEach(() => {
  vi.resetAllMocks();
  vi.mocked(getSession).mockResolvedValue(me);
  vi.mocked(signOut).mockResolvedValue();
  vi.mocked(onAuthChange).mockImplementation((cb) => { authChange = cb; return () => {}; });
});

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
  await screen.findByRole("heading", { name: "Upload" });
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

async function signedIn() {
  render(<App />);
  await screen.findByRole("heading", { name: "Upload" });
}

test("logged out shows welcome", async () => {
  vi.mocked(getSession).mockResolvedValue(null);
  render(<App />);
  expect(await screen.findByRole("heading", { name: welcome })).toBeInTheDocument();
});

test("rejected session shows welcome", async () => {
  vi.mocked(getSession).mockRejectedValue(new Error("refresh failed"));
  render(<App />);
  expect(await screen.findByRole("heading", { name: welcome })).toBeInTheDocument();
});

test("welcome buttons open the card, Back returns", async () => {
  vi.mocked(getSession).mockResolvedValue(null);
  render(<App />);
  fireEvent.click((await screen.findAllByRole("button", { name: "Sign up" }))[0]);
  expect(screen.getByRole("heading", { name: "Create your account" })).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Back" }));
  expect(screen.getByRole("heading", { name: welcome })).toBeInTheDocument();
});

test("existing session skips welcome", async () => {
  await signedIn();
  expect(screen.getByText("a@b.c")).toBeInTheDocument();
  expect(screen.queryByRole("heading", { name: welcome })).not.toBeInTheDocument();
});

test("log out returns to welcome", async () => {
  await signedIn();
  fireEvent.click(screen.getByRole("button", { name: "Log out" }));
  expect(signOut).toHaveBeenCalled();
  act(() => authChange(null));
  expect(screen.getByRole("heading", { name: welcome })).toBeInTheDocument();
  expect(screen.queryByText("Your session ended. Please log in again.")).not.toBeInTheDocument();
});

test("failed log out is shown and a later session end still explains itself", async () => {
  vi.mocked(signOut).mockRejectedValue(new Error("network down"));
  await signedIn();
  fireEvent.click(screen.getByRole("button", { name: "Log out" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("network down");
  act(() => authChange(null));
  expect(screen.getByText("Your session ended. Please log in again.")).toBeInTheDocument();
});

test("session ended message", async () => {
  await signedIn();
  act(() => authChange(null));
  expect(screen.getByText("Your session ended. Please log in again.")).toBeInTheDocument();
  expect(screen.getByRole("heading", { name: "Log in" })).toBeInTheDocument();
});

test("the next account does not see the previous account's screen", async () => {
  await toReview();
  act(() => authChange({ email: "z@b.c", token: "t2" })); // direct switch, no logged-out step in between
  expect(screen.getByRole("heading", { name: "Upload" })).toBeInTheDocument();
});

test("a log out that fails after signing out leaves no error for the next login", async () => {
  // auth-js removes the session first, then returns the revoke request's error
  vi.mocked(signOut).mockImplementation(async () => { authChange(null); throw new Error("Failed to fetch"); });
  await signedIn();
  await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Log out" })); });
  expect(screen.getByRole("heading", { name: welcome })).toBeInTheDocument();
  act(() => authChange({ email: "z@b.c", token: "t2" }));
  expect(screen.queryByRole("alert")).not.toBeInTheDocument();
});
