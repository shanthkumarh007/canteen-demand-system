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

describe("Login demo accounts", () => {
  it("fills the form when a demo account is clicked", async () => {
    const { fireEvent } = await import("@testing-library/react");
    localStorage.clear();
    render(
      <MemoryRouter initialEntries={["/login"]}>
        <AuthProvider><CartProvider><App /></CartProvider></AuthProvider>
      </MemoryRouter>
    );
    fireEvent.click(await screen.findByRole("button", { name: /demo admin/i }));
    expect(screen.getByLabelText("Email")).toHaveValue("admin@canteen.local");
    expect(screen.getByLabelText("Password")).toHaveValue("admin123");
    fireEvent.click(screen.getByRole("button", { name: /demo student/i }));
    expect(screen.getByLabelText("Email")).toHaveValue("student@canteen.local");
  });
});

describe("Register sample student", () => {
  it("fills a new sample student", async () => {
    const { fireEvent } = await import("@testing-library/react");
    localStorage.clear();
    render(
      <MemoryRouter initialEntries={["/register"]}>
        <AuthProvider><CartProvider><App /></CartProvider></AuthProvider>
      </MemoryRouter>
    );
    fireEvent.click(await screen.findByRole("button", { name: /fill sample student/i }));
    expect(screen.getByLabelText("Name").value).toMatch(/^Sample Student \d{4}$/);
    expect(screen.getByLabelText("Email").value).toMatch(/^student\d{4}@canteen\.local$/);
    expect(screen.getByLabelText(/Password/).value).toBe("student123");
  });
});
