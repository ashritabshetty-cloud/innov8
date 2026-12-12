import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import type { UserSettings } from "@/types/greensched";

const SETTINGS_KEY = "greensched_user_settings_v1";

export const DEFAULT_SETTINGS: UserSettings = {
  operatorName: "Grid Operations Lead",
  organization: "GreenSched India Cloud",
  timezone: "IST",
  dataSourceMode: "auto",
  defaultHorizonHours: 48,
  autoRefreshSeconds: 30,
  optimizationObjective: "balanced",
  defaultFlexible: true,
  defaultPriority: "medium",
  defaultMaxLatencyMs: 45,
  preferredZones: ["IN-SO", "IN-NE", "IN-WE"],
  cleanThresholdGco2: 360,
  moderateThresholdGco2: 500,
  alertThresholdGco2: 660,
  emailAlerts: true,
  slaGuardAlerts: true,
};

interface AppContextValue {
  settings: UserSettings;
  updateSettings: (patch: Partial<UserSettings>) => void;
  resetSettings: () => void;
}

const AppContext = createContext<AppContextValue | null>(null);

export function AppProvider({ children }: { children: ReactNode }) {
  const [settings, setSettings] = useState<UserSettings>(() => {
    try {
      const raw = localStorage.getItem(SETTINGS_KEY);
      if (raw) return { ...DEFAULT_SETTINGS, ...JSON.parse(raw) };
    } catch {
      // ignore storage errors
    }
    return DEFAULT_SETTINGS;
  });

  useEffect(() => {
    try {
      localStorage.setItem(SETTINGS_KEY, JSON.stringify(settings));
    } catch {
      // ignore
    }
  }, [settings]);

  const updateSettings = (patch: Partial<UserSettings>) => {
    setSettings((prev) => ({ ...prev, ...patch }));
  };

  const resetSettings = () => {
    setSettings(DEFAULT_SETTINGS);
  };

  return (
    <AppContext.Provider
      value={{
        settings,
        updateSettings,
        resetSettings,
      }}
    >
      {children}
    </AppContext.Provider>
  );
}

export function useAppContext(): AppContextValue {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error("useAppContext must be used inside AppProvider");
  return ctx;
}
