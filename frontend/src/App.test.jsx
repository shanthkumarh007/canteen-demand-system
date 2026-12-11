import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import App from "./App";
import { AuthProvider } from "./lib/auth";
import { CartProvider } from "./lib/cart";

describe("App", () => {
  it("sends logged-out visitors to the login page", async () => {
    localStorage.clear();
    render(
      <MemoryRouter initialEntries={["/admin"]}>
        <AuthProvider><CartProvider><App /></CartProvider></AuthProvider>
      </MemoryRouter>
    );
    expect(await screen.findByRole("heading", { name: "Log in" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /create a student account/i })).toBeInTheDocument();
  });
});
