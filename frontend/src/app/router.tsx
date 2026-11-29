import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import type { ReactNode } from "react";

import { useAuth } from "@/app/auth";
import { Guide } from "@/components/template/Guide";
import { useScrollReveal } from "@/lib/motion";
import { Spinner } from "@/components/template/ui";

import Landing from "@/pages/Landing";
import SignIn from "@/pages/SignIn";
import SignUp from "@/pages/SignUp";
import Dashboard from "@/pages/Dashboard";
import ProfileBot from "@/pages/ProfileBot";
import Assistant from "@/pages/Assistant";
import QuestionAlert from "@/pages/QuestionAlert";
import Explain from "@/pages/Explain";
import MedicalReport from "@/pages/MedicalReport";
import News from "@/pages/News";
import Forums from "@/pages/Forums";
import Quiz from "@/pages/Quiz";
import Game from "@/pages/Game";
import Admin from "@/pages/Admin";
import Settings from "@/pages/Settings";
import About from "@/pages/About";
import NotFound from "@/pages/NotFound";

function Protected({
  children,
  roles,
}: {
  children: ReactNode;
  roles?: Array<"patient" | "clinician" | "admin">;
}) {
  const { user, loading, hasRole } = useAuth();
  const location = useLocation();

  if (loading) {
    return (
      <div className="min-h-screen grid place-items-center">
        <Spinner label="Checking your session" />
      </div>
    );
  }
  if (!user) {
    // Remember where they were headed so sign-in can return them there.
    return <Navigate to="/signin" state={{ from: location.pathname }} replace />;
  }
  if (roles && !hasRole(...roles)) {
    return <Navigate to="/dashboard" replace />;
  }
  return <>{children}</>;
}

function PublicOnly({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <div className="min-h-screen grid place-items-center">
        <Spinner label="Loading" />
      </div>
    );
  }
  return user ? <Navigate to="/dashboard" replace /> : <>{children}</>;
}

export function AppRoutes() {
  useScrollReveal();
  const { user } = useAuth();
  return (
    <>
    {user && <Guide />}
    <Routes>
      <Route path="/" element={<Landing />} />
      <Route path="/signin" element={<PublicOnly><SignIn /></PublicOnly>} />
      <Route path="/signup" element={<PublicOnly><SignUp /></PublicOnly>} />

      <Route path="/dashboard" element={<Protected><Dashboard /></Protected>} />
      <Route path="/profile-bot" element={<Protected><ProfileBot /></Protected>} />
      <Route path="/assistant" element={<Protected><Assistant /></Protected>} />
      <Route path="/screening" element={<Navigate to="/assistant" replace />} />
      <Route path="/explain" element={<Protected><Explain /></Protected>} />
      <Route path="/question" element={<Protected><QuestionAlert /></Protected>} />
      <Route path="/report" element={<Protected><MedicalReport /></Protected>} />
      <Route path="/news" element={<Protected><News /></Protected>} />
      <Route path="/news/:slug" element={<Protected><News /></Protected>} />
      <Route path="/forums" element={<Protected><Forums /></Protected>} />
      <Route path="/forums/:topicId" element={<Protected><Forums /></Protected>} />
      <Route path="/learn" element={<Protected><Quiz /></Protected>} />
      <Route path="/game" element={<Protected><Game /></Protected>} />
      <Route path="/settings" element={<Protected><Settings /></Protected>} />
      <Route path="/about" element={<Protected><About /></Protected>} />

      <Route
        path="/admin"
        element={
          <Protected roles={["admin", "clinician"]}>
            <Admin />
          </Protected>
        }
      />

      <Route path="*" element={<NotFound />} />
    </Routes>
    </>
  );
}
