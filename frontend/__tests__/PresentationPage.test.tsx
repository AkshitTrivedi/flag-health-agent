import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import PresentationPage from "@/app/presentation/page";

describe("Flag Health Agent HTML Presentation (/presentation)", () => {
  afterEach(() => {
    cleanup();
  });

  it("renders Slide 1 hero, design principle, slide counter, and navigation controls", () => {
    render(<PresentationPage />);

    expect(screen.getByRole("heading", { name: /Flag Health Agent/i })).toBeInTheDocument();
    expect(
      screen.getByText(/The model explains\. Code decides\. A human acts\./i)
    ).toBeInTheDocument();
    expect(screen.getByText("1 / 7")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Next slide/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Previous slide/i })).toBeDisabled();
    expect(screen.getByRole("link", { name: /Live App/i })).toHaveAttribute("href", "/");
  });

  it("navigates forward and backward with ArrowRight, ArrowLeft, Home, and End keys", () => {
    render(<PresentationPage />);

    fireEvent.keyDown(window, { key: "ArrowRight" });
    expect(screen.getByText("2 / 7")).toBeInTheDocument();
    expect(screen.getByText(/Priya/i)).toBeInTheDocument();

    fireEvent.keyDown(window, { key: "ArrowRight" });
    expect(screen.getByText("3 / 7")).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: /One Agent, Three Lifecycle Tools/i })
    ).toBeInTheDocument();

    fireEvent.keyDown(window, { key: "End" });
    expect(screen.getByText("7 / 7")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Open Live Demo/i })).toHaveAttribute("href", "/");

    fireEvent.keyDown(window, { key: "ArrowLeft" });
    expect(screen.getByText("6 / 7")).toBeInTheDocument();
    expect(screen.getByText(/8\.20s/i)).toBeInTheDocument();

    fireEvent.keyDown(window, { key: "Home" });
    expect(screen.getByText("1 / 7")).toBeInTheDocument();
  });

  it("supports dot navigation directly to Slide 4 (Why Flagsmith) and Slide 5 (Built)", () => {
    render(<PresentationPage />);

    fireEvent.click(screen.getByRole("button", { name: /Go to slide 4/i }));
    expect(screen.getByText("4 / 7")).toBeInTheDocument();
    expect(screen.getByText(/Why Flagsmith/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Go to slide 5/i }));
    expect(screen.getByText("5 / 7")).toBeInTheDocument();
    expect(screen.getByText(/100\+/i)).toBeInTheDocument();
  });
});
