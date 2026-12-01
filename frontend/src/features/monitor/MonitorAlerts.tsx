import { AlertTriangle } from "lucide-react";
import { createContext, useContext, type ReactNode } from "react";
import { Link } from "react-router-dom";

import { useAuth } from "@/auth/AuthProvider";
import { ACTIONS } from "@/auth/types";
import { fetchAlerts } from "@/features/monitor/api";
import type { MonitorAlert } from "@/features/monitor/types";
import { usePolled } from "@/features/monitor/usePolled";
import { cn } from "@/lib/utils";

const AlertsContext = createContext<MonitorAlert[]>([]);

const ALERT_POLL_MS = 60000;

// The problems an administrator should know about right now. Only administrators ask: for anyone
// else nothing is requested and the list stays empty, so reps and managers never see or load it.
export function MonitorAlertsProvider({ children }: { children: ReactNode }) {
  const { can } = useAuth();
  const isAdmin = can(ACTIONS.systemView);
  const { data } = usePolled(fetchAlerts, ALERT_POLL_MS, isAdmin);
  return (
    <AlertsContext.Provider value={isAdmin && data ? data : []}>
      {children}
    </AlertsContext.Provider>
  );
}

export function useMonitorAlerts(): MonitorAlert[] {
  return useContext(AlertsContext);
}

// A red bar across the top of every page, for administrators, while something is wrong.
export function AlertBanner() {
  const alerts = useMonitorAlerts();
  if (alerts.length === 0) return null;
  const red = alerts.some((a) => a.severity === "red");
  return (
    <div
      role="alert"
      className={cn(
        "border-b px-8 py-3 text-sm",
        red
          ? "border-destructive/30 bg-chip-rejected-bg text-chip-rejected-fg"
          : "border-chip-warning-fg/30 bg-chip-warning-bg text-chip-warning-fg",
      )}
    >
      <div className="mx-auto flex max-w-[1760px] items-start gap-3">
        <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
        <div className="flex-1">
          {alerts.map((alert) => (
            <p key={alert.key}>
              <strong>{alert.title}.</strong> {alert.detail}
            </p>
          ))}
        </div>
        <Link to="/monitor" className="shrink-0 font-semibold underline">
          Open Monitor
        </Link>
      </div>
    </div>
  );
}
