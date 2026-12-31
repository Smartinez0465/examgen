import { fireEvent, render, screen, within } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import Welcome from "./Welcome";

test("welcome shows the pitch and steps", () => {
  render(<Welcome onSignUp={() => {}} onLogIn={() => {}} />);
  expect(screen.getByRole("heading", { level: 1, name: "Practice exams that check their own answers" })).toBeInTheDocument();
  const how = screen.getByRole("heading", { name: "How it works" }).closest("section")!;
  expect(within(how).getAllByRole("listitem")).toHaveLength(4);
  expect(screen.getByRole("heading", { name: "Ready to start studying?" })).toBeInTheDocument();
  expect(screen.getByRole("img", { name: "ExamGen robot logo" })).toHaveAttribute("src", "/robot.svg");
});

test("sign up buttons call onSignUp", () => {
  const onSignUp = vi.fn();
  render(<Welcome onSignUp={onSignUp} onLogIn={() => {}} />);
  const buttons = screen.getAllByRole("button", { name: "Sign up" });
  expect(buttons).toHaveLength(2);
  buttons.forEach((b) => fireEvent.click(b));
  expect(onSignUp).toHaveBeenCalledTimes(2);
});

test("log in buttons call onLogIn", () => {
  const onLogIn = vi.fn();
  render(<Welcome onSignUp={() => {}} onLogIn={onLogIn} />);
  const buttons = screen.getAllByRole("button", { name: "Log in" });
  expect(buttons).toHaveLength(2);
  fireEvent.click(buttons[0]);
  expect(onLogIn).toHaveBeenCalledTimes(1);
});
