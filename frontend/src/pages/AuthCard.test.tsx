import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, expect, test, vi } from "vitest";
import AuthCard from "./AuthCard";
import { signIn, signUp } from "../auth";

vi.mock("../auth", () => ({ signUp: vi.fn(), signIn: vi.fn() }));
beforeEach(() => vi.resetAllMocks());

function fill() {
  fireEvent.change(screen.getByLabelText("Email"), { target: { value: "a@b.c" } });
  fireEvent.change(screen.getByLabelText("Password"), { target: { value: "secret1" } });
}

test("sign up then confirm message", async () => {
  render(<AuthCard mode="signup" onBack={() => {}} />);
  fill();
  fireEvent.click(screen.getByRole("button", { name: "Sign up" }));
  expect(await screen.findByText("Check your email to confirm your account, then log in.")).toBeInTheDocument();
  expect(signUp).toHaveBeenCalledWith("a@b.c", "secret1");
  expect(screen.queryByLabelText("Email")).not.toBeInTheDocument();
});

test("login error is shown", async () => {
  vi.mocked(signIn).mockRejectedValue(new Error("Email not confirmed"));
  render(<AuthCard mode="login" onBack={() => {}} />);
  fill();
  fireEvent.click(screen.getByRole("button", { name: "Log in" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Email not confirmed");
  expect(screen.getByLabelText("Email")).toHaveValue("a@b.c");
  expect(screen.getByLabelText("Password")).toHaveValue("secret1");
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
