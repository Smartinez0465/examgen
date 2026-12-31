import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, expect, test, vi } from "vitest";
import AuthCard, { PASSWORD_RULES } from "./AuthCard";
import { signIn, signUp } from "../auth";

vi.mock("../auth", () => ({ signUp: vi.fn(), signIn: vi.fn() }));
beforeEach(() => vi.resetAllMocks());

function fill() {
  fireEvent.change(screen.getByLabelText("Email"), { target: { value: "a@b.c" } });
  fireEvent.change(screen.getByLabelText("Password"), { target: { value: "Secret1!" } });
}

test("sign up then confirm message", async () => {
  render(<AuthCard mode="signup" onBack={() => {}} />);
  fill();
  fireEvent.click(screen.getByRole("button", { name: "Sign up" }));
  expect(await screen.findByText("Check your email to confirm your account, then log in.")).toBeInTheDocument();
  expect(signUp).toHaveBeenCalledWith("a@b.c", "Secret1!");
  expect(screen.queryByLabelText("Email")).not.toBeInTheDocument();
});

test("login error is shown", async () => {
  vi.mocked(signIn).mockRejectedValue(new Error("Email not confirmed"));
  render(<AuthCard mode="login" onBack={() => {}} />);
  fill();
  fireEvent.click(screen.getByRole("button", { name: "Log in" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Email not confirmed");
  expect(screen.getByLabelText("Email")).toHaveValue("a@b.c");
  expect(screen.getByLabelText("Password")).toHaveValue("Secret1!");
});

test("switches modes", () => {
  render(<AuthCard mode="signup" onBack={() => {}} />);
  expect(screen.getByRole("heading", { name: "Create your account" })).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Already have an account? Log in" }));
  expect(screen.getByRole("heading", { name: "Log in" })).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "New here? Sign up" }));
  expect(screen.getByRole("heading", { name: "Create your account" })).toBeInTheDocument();
});

test("Back calls onBack", () => {
  const onBack = vi.fn();
  render(<AuthCard mode="login" onBack={onBack} />);
  fireEvent.click(screen.getByRole("button", { name: "Back" }));
  expect(onBack).toHaveBeenCalled();
});

test("shows the brand top bar", () => {
  render(<AuthCard mode="login" onBack={() => {}} />);
  expect(screen.getByRole("img", { name: "ExamGen robot logo" })).toBeInTheDocument();
});

function type(value: string) {
  fireEvent.change(screen.getByLabelText("Password"), { target: { value } });
}

function met() {
  return screen.getAllByRole("listitem")
    .filter((li) => !li.textContent!.includes("not met"))
    .map((li) => li.querySelector(".rule-label")!.textContent);
}

const LABELS = ["At least 6 characters", "A lowercase letter", "A capital letter", "A number", "A symbol (like ! @ # $)"];

test("password checklist tracks each rule", () => {
  render(<AuthCard mode="signup" onBack={() => {}} />);
  const button = screen.getByRole("button", { name: "Sign up" });
  expect(screen.getAllByRole("listitem")).toHaveLength(5);
  expect(met()).toEqual([]);

  type("abc");
  expect(met()).toEqual(["A lowercase letter"]);
  expect(button).toBeDisabled();

  type("Abcde1!");
  expect(met()).toEqual(LABELS);
  expect(button).toBeEnabled();

  type("ABCDEF1!");
  expect(met()).toEqual(LABELS.filter((l) => l !== "A lowercase letter"));
  expect(button).toBeDisabled();

  type("      ");
  expect(met()).toEqual(["At least 6 characters"]);
  type("!@#$%^");
  expect(met()).toEqual(["At least 6 characters", "A symbol (like ! @ # $)"]);
  expect(button).toBeDisabled();
});

test("length rule needs 6 characters", () => {
  render(<AuthCard mode="signup" onBack={() => {}} />);
  const button = screen.getByRole("button", { name: "Sign up" });
  type("Ab1!x");
  expect(met()).toEqual(LABELS.slice(1));
  expect(button).toBeDisabled();
  type("Ab1!xy");
  expect(met()).toEqual(LABELS);
  expect(button).toBeEnabled();
});

test("symbol rule matches exactly the Supabase set", () => {
  const symbol = PASSWORD_RULES[4].test;
  for (const c of `!@#$%^&*()_+-=[]{};'\\:"|<>?,./\`~`) expect(symbol(c), c).toBe(true);
  for (const c of ["a", "Z", "5", " ", "\u00a3", "\u00e9"]) expect(symbol(c), c).toBe(false);
});

test("login mode has no checklist", () => {
  render(<AuthCard mode="login" onBack={() => {}} />);
  type("abc");
  expect(screen.queryByRole("list")).not.toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Log in" })).toBeEnabled();
});

test("Supabase password error still shows", async () => {
  const message = "Password should contain at least one character of each: abcdefghijklmnopqrstuvwxyz";
  vi.mocked(signUp).mockRejectedValue(new Error(message));
  render(<AuthCard mode="signup" onBack={() => {}} />);
  fill();
  fireEvent.click(screen.getByRole("button", { name: "Sign up" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(message);
});
