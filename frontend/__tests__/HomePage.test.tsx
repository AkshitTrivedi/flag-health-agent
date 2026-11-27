import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import Home from "@/app/page";

describe("Flag Health Agent Home Page (M0 Skeleton)", () => {
  it("renders the Flag Health Agent title, design principle, and three lifecycle tool tabs", () => {
    render(<Home />);
    expect(screen.getByRole("heading", { name: /Flag Health Agent/i })).toBeInTheDocument();
    expect(screen.getByText(/The model explains\. Code decides\. A human acts\./i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Pre-launch Check/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Post-launch Results/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Stale Flags/i })).toBeInTheDocument();
  });
});
