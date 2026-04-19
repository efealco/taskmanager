import { Navigate } from "react-router-dom";
import { useAuth } from "../hooks/useAuth";

export default function ProtectedRoute({ children }) {
  const { user, loading } = useAuth();
  if (loading) return <div className="page"><p className="loading">Loading…</p></div>;
  if (!user) return <Navigate to="/login" replace />;
  return children;
}
