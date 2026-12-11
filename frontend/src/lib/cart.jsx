import { createContext, useContext, useEffect, useReducer } from "react";

export const MAX_QTY = 20; // same limit as the backend (MAX_QTY_PER_LINE)
const KEY = "canteen.cart";

// cart state: { [menu_item_id]: { item, quantity } }
export function cartReducer(state, action) {
  switch (action.type) {
    case "add": {
      const cur = state[action.item.id]?.quantity || 0;
      return { ...state, [action.item.id]: { item: action.item, quantity: Math.min(MAX_QTY, cur + 1) } };
    }
    case "set": {
      const q = Math.max(0, Math.min(MAX_QTY, Math.floor(action.quantity)));
      if (!q) {
        const { [action.id]: _gone, ...rest } = state;
        return rest;
      }
      return { ...state, [action.id]: { ...state[action.id], quantity: q } };
    }
    case "clear":
      return {};
    default:
      return state;
  }
}

export function cartTotals(state) {
  const lines = Object.values(state);
  return {
    lines,
    count: lines.reduce((s, l) => s + l.quantity, 0),
    total: lines.reduce((s, l) => s + l.quantity * l.item.price, 0),
  };
}

const CartContext = createContext(null);

export function CartProvider({ children }) {
  const [state, dispatch] = useReducer(cartReducer, undefined, () => {
    try {
      return JSON.parse(localStorage.getItem(KEY)) || {};
    } catch {
      return {};
    }
  });
  useEffect(() => {
    localStorage.setItem(KEY, JSON.stringify(state));
  }, [state]);
  return <CartContext.Provider value={{ state, dispatch, ...cartTotals(state) }}>{children}</CartContext.Provider>;
}

export const useCart = () => useContext(CartContext);
