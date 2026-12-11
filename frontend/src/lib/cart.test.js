import { describe, expect, it } from "vitest";
import { cartReducer, cartTotals, MAX_QTY } from "./cart";

const dosa = { id: "d1", name: "Dosa", price: 40 };
const tea = { id: "t1", name: "Tea", price: 12 };

describe("cart", () => {
  it("adds, totals and removes items", () => {
    let s = cartReducer({}, { type: "add", item: dosa });
    s = cartReducer(s, { type: "add", item: dosa });
    s = cartReducer(s, { type: "add", item: tea });
    expect(cartTotals(s)).toMatchObject({ count: 3, total: 92 });
    s = cartReducer(s, { type: "set", id: "d1", quantity: 0 });
    expect(Object.keys(s)).toEqual(["t1"]);
  });

  it("caps quantity at the backend limit", () => {
    let s = {};
    for (let i = 0; i < MAX_QTY + 5; i++) s = cartReducer(s, { type: "add", item: tea });
    expect(s.t1.quantity).toBe(MAX_QTY);
    expect(cartReducer(s, { type: "set", id: "t1", quantity: 99 }).t1.quantity).toBe(MAX_QTY);
  });
});
