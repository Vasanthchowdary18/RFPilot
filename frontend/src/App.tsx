import { Navigate, Route, Routes } from "react-router-dom";
import Dashboard from "./Dashboard";
import "./workspace.css";
import "./demo.css";
import "./studio.css";
import AuthPage from "./pages/AuthPage";
import { inDemo, enterDemo } from "./demoSession";
import { useEffect } from "react";
import { useNavigate } from "react-router-dom";
import "./pages/guest.css";
import UploadPage from "./pages/UploadPage";
import ReportPage from "./pages/ReportPage";

function isLoggedIn(): boolean {
  return inDemo() || (import.meta.env.MODE !== "portfolio" && !!localStorage.getItem("access_token"));
}

function RequireAuth({ children }: { children: JSX.Element }) {
  return isLoggedIn() ? children : <Navigate to="/auth" replace />;
}

function StartDemo() {
  const navigate = useNavigate();
  useEffect(() => {
    enterDemo();
    navigate("/dashboard", { replace: true });
  }, [navigate]);
  return null;
}

export default function App() {
  return (
    <Routes>
      {import.meta.env.MODE === "portfolio" && <Route path="/demo" element={<StartDemo />} />}
      <Route path="/dashboard" element={<RequireAuth><Dashboard /></RequireAuth>} />
      <Route path="/auth" element={<AuthPage />} />
      <Route
        path="/upload"
        element={
          <RequireAuth>
            <UploadPage />
          </RequireAuth>
        }
      />
      <Route
        path="/report/:reportId"
        element={
          <RequireAuth>
            <ReportPage />
          </RequireAuth>
        }
      />
      <Route path="*" element={<Navigate to={isLoggedIn() ? "/dashboard" : "/auth"} replace />} />
    </Routes>
  );
}
