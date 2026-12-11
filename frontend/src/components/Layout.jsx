import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { useAuth } from "../lib/auth";
import { useCart } from "../lib/cart";

const STUDENT_LINKS = [
  ["/menu", "Menu"],
  ["/orders", "My orders"],
];
const ADMIN_LINKS = [
  ["/admin", "Dashboard"],
  ["/admin/orders", "Orders"],
  ["/admin/menu", "Menu"],
  ["/admin/analytics", "Analytics"],
  ["/admin/model", "ML model"],
];

export default function Layout() {
  const { user, isAdmin, logout } = useAuth();
  const { count } = useCart();
  const navigate = useNavigate();
  const links = isAdmin ? ADMIN_LINKS : STUDENT_LINKS;

  return (
    <div className="app">
      <header className="topbar">
        <div className="topbar-inner">
          <NavLink to={isAdmin ? "/admin" : "/menu"} className="brand">
            <img src="/favicon.svg" alt="" width="28" height="28" />
            <span>SVIT Canteen</span>
          </NavLink>
          <nav className="nav">
            {links.map(([to, label]) => (
              <NavLink key={to} to={to} end={to === "/admin"} className="nav-link">
                {label}
              </NavLink>
            ))}
          </nav>
          <div className="topbar-right">
            {!isAdmin && (
              <NavLink to="/cart" className="nav-link cart-link">
                Cart{count > 0 && <span className="pill">{count}</span>}
              </NavLink>
            )}
            <span className="muted user-name">
              {user?.name}
              {isAdmin && <span className="badge badge-admin">Admin</span>}
            </span>
            <button
              className="btn btn-ghost btn-small"
              onClick={() => {
                logout();
                navigate("/login");
              }}
            >
              Log out
            </button>
          </div>
        </div>
      </header>
      <main className="page">
        <Outlet />
      </main>
    </div>
  );
}
