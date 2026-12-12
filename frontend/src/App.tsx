import { lazy, Suspense } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { Layout } from "@/components/Layout";
import { AppProvider } from "@/lib/settingsStore";
import { ThemeProvider } from "@/lib/theme";

const AnalyticsPage = lazy(() => import("@/pages/AnalyticsPage").then((module) => ({ default: module.AnalyticsPage })));
const DashboardPage = lazy(() => import("@/pages/DashboardPage").then((module) => ({ default: module.DashboardPage })));
const DemoModePage = lazy(() => import("@/pages/DemoModePage").then((module) => ({ default: module.DemoModePage })));
const DigitalTwinPage = lazy(() => import("@/pages/DigitalTwinPage").then((module) => ({ default: module.DigitalTwinPage })));
const LandingPage = lazy(() => import("@/pages/LandingPage").then((module) => ({ default: module.LandingPage })));
const MapPage = lazy(() => import("@/pages/MapPage").then((module) => ({ default: module.MapPage })));
const PredictionsPage = lazy(() => import("@/pages/PredictionsPage").then((module) => ({ default: module.PredictionsPage })));
const SchedulerPage = lazy(() => import("@/pages/SchedulerPage").then((module) => ({ default: module.SchedulerPage })));
const SettingsPage = lazy(() => import("@/pages/SettingsPage").then((module) => ({ default: module.SettingsPage })));
const WorkloadsPage = lazy(() => import("@/pages/WorkloadsPage").then((module) => ({ default: module.WorkloadsPage })));

export default function App() {
  return (
    <AppProvider>
      <ThemeProvider>
      <BrowserRouter basename={import.meta.env.BASE_URL}>
        <Suspense fallback={<div className="min-h-screen bg-[#04070d] p-8 text-sm text-slate-400">Loading GreenSched AI…</div>}>
          <Routes>
            <Route path="/" element={<LandingPage />} />
            <Route element={<Layout />}>
              <Route path="/dashboard" element={<DashboardPage />} />
              <Route path="/demo" element={<DemoModePage />} />
              <Route path="/workloads" element={<WorkloadsPage />} />
              <Route path="/map" element={<MapPage />} />
              <Route path="/predictions" element={<PredictionsPage />} />
              <Route path="/scheduler" element={<SchedulerPage />} />
              <Route path="/digital-twin" element={<DigitalTwinPage />} />
              <Route path="/analytics" element={<AnalyticsPage />} />
              <Route path="/settings" element={<SettingsPage />} />
            </Route>
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </Suspense>
      </BrowserRouter>
      </ThemeProvider>
    </AppProvider>
  );
}
