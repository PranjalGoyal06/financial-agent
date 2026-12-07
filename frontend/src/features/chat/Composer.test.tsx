import { fireEvent, screen } from "@testing-library/react";

import { renderWithProviders } from "../../test/render";
import { Composer } from "./Composer";

describe("Composer", () => {
  beforeEach(() => {
    // No backend in tests: leave every request pending.
    vi.stubGlobal(
      "fetch",
      vi.fn(() => new Promise(() => {})),
    );
  });
  afterEach(() => vi.unstubAllGlobals());

  it("sends the text with the selected lenses", () => {
    const onSubmit = vi.fn();
    renderWithProviders(<Composer onSubmit={onSubmit} initialValue="Is TCS cheap?" />);

    fireEvent.click(screen.getByText("Valuation"));
    fireEvent.click(screen.getByText("Risk"));
    fireEvent.click(screen.getByRole("button", { name: "Send" }));

    expect(onSubmit).toHaveBeenCalledWith("Is TCS cheap?", [], ["valuation", "risk"]);
  });

  it("does not send an empty message", () => {
    const onSubmit = vi.fn();
    renderWithProviders(<Composer onSubmit={onSubmit} />);
    expect(screen.getByRole("button", { name: "Send" })).toBeDisabled();
  });
});
