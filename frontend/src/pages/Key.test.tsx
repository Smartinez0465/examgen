import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import Key from "./Key";
import "../index.css";
import type { Exam, Question } from "../api";

const q = (id: string, badge: Question["badge"]): Question => ({
  id, kind: "trace", points: 2, prompt: "p", answer: `ans-${id}`,
  source_section: "3.6.8", verify: null, badge,
});
const exam: Exam = {
  id: "e1", course_id: "cs350", difficulty: "hard",
  questions: [q("q1", "verified"), q("q2", "unverified"), q("q3", "rejected")],
};

test("renders one distinctly colored badge per status and the score", () => {
  render(<Key exam={exam} result={{ score: 2, total: 4, review: [] }} onNext={() => {}} />);
  expect(screen.getByText("Verified")).toHaveAttribute("data-badge", "verified");
  expect(screen.getByText("Unverified")).toHaveAttribute("data-badge", "unverified");
  expect(screen.getByText("Rejected")).toHaveAttribute("data-badge", "rejected");
  expect(screen.getByText("Verified")).toHaveStyle({ background: "#2e7d32" });
  expect(screen.getByText("Unverified")).toHaveStyle({ background: "#757575" });
  expect(screen.getByText("Rejected")).toHaveStyle({ background: "#c62828" });
  expect(screen.getByText("2/4")).toBeInTheDocument();
});

test("shows the exam's difficulty", () => {
  render(<Key exam={exam} result={{ score: 2, total: 4, review: [] }} onNext={() => {}} />);
  expect(screen.getByText(/Difficulty:/)).toHaveTextContent("Difficulty: Hard");
});
