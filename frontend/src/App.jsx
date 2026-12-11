import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import Layout from "./components/Layout";
import { Spinner } from "./components/ui";
import { useAuth } from "./lib/auth";
import AdminAnalytics from "./pages/admin/Analytics";
import AdminDashboard from "./pages/admin/Dashboard";
import AdminMenu from "./pages/admin/MenuManager";
import AdminModel from "./pages/admin/Model";
import AdminOrders from "./pages/admin/Orders";
import Cart from "./pages/Cart";
import Login from "./pages/Login";
import Menu from "./pages/Menu";
import MyOrders from "./pages/MyOrders";
import Register from "./pages/Register";

function RequireAuth({ admin = false, children }) {
  const { user, ready, isAdmin } = useAuth();
  const location = useLocation();
  if (!ready) return <Spinner />;
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  if (admin && !isAdmin) return <Navigate to="/menu" replace />;
  if (!admin && isAdmin) return <Navigate to="/admin" replace />;
  return children;
}

function Home() {
  const { user, ready, isAdmin } = useAuth();
  if (!ready) return <Spinner />;
  return <Navigate to={!user ? "/login" : isAdmin ? "/admin" : "/menu"} replace />;
}

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Home />} />
      <Route path="/login" element={<Login />} />
      <Route path="/register" element={<Register />} />
      <Route element={<RequireAuth><Layout /></RequireAuth>}>
        <Route path="/menu" element={<Menu />} />
        <Route path="/cart" element={<Cart />} />
        <Route path="/orders" element={<MyOrders />} />
      </Route>
      <Route element={<RequireAuth admin><Layout /></RequireAuth>}>
        <Route path="/admin" element={<AdminDashboard />} />
        <Route path="/admin/orders" element={<AdminOrders />} />
        <Route path="/admin/menu" element={<AdminMenu />} />
        <Route path="/admin/analytics" element={<AdminAnalytics />} />
        <Route path="/admin/model" element={<AdminModel />} />
      </Route>
      <Route path="*" element={<Home />} />
    </Routes>
  );
}
