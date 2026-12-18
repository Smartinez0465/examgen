import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import Exam from "./Exam";

test("header shows the difficulty level", () => {
  render(<Exam exam={{ id: "e", course_id: "c", difficulty: "challenge", questions: [] }} onDone={() => {}} />);
  expect(screen.getByRole("heading", { name: /Challenge/ })).toBeInTheDocument();
});
