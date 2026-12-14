import { HashRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthScreen } from "./components/auth/AuthScreen";
import { AppProvider, useApp } from "./context/AppContext";
import { AppShell } from "./layouts/AppShell";
import { AssistantPage } from "./pages/AssistantPage";
import { CalendarPage } from "./pages/CalendarPage";
import { DashboardPage } from "./pages/DashboardPage";
import { EmailPage } from "./pages/EmailPage";
import { FitnessPage } from "./pages/FitnessPage";
import { HabitsPage } from "./pages/HabitsPage";
import { NotificationsPage } from "./pages/NotificationsPage";
import { NutritionPage } from "./pages/NutritionPage";
import { SettingsPage } from "./pages/SettingsPage";
import { TasksPage } from "./pages/TasksPage";

function AppRoutes() {
  const { authStatus, authSession } = useApp();

  if (authStatus.loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-canvas text-sm text-ink-muted">
        Initializing Voxa...
      </div>
    );
  }

  if (authStatus.auth_required && !authSession.authenticated) {
    return <AuthScreen />;
  }

  return (
    <Routes>
      <Route element={<AppShell />}>
        <Route path="/" element={<DashboardPage />} />
        <Route path="/assistant" element={<AssistantPage />} />
        <Route path="/tasks" element={<TasksPage />} />
        <Route path="/calendar" element={<CalendarPage />} />
        <Route path="/habits" element={<HabitsPage />} />
        <Route path="/fitness" element={<FitnessPage />} />
        <Route path="/nutrition" element={<NutritionPage />} />
        <Route path="/email" element={<EmailPage />} />
        <Route path="/notifications" element={<NotificationsPage />} />
        <Route path="/settings" element={<SettingsPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}

export default function App() {
  return (
    <HashRouter>
      <AppProvider>
        <AppRoutes />
      </AppProvider>
    </HashRouter>
  );
}
