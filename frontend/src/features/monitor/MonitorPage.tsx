import { PageHeader } from "@/components/PageHeader";
import { Tabs, type TabItem } from "@/components/Tabs";
import { ConsoleTab } from "@/features/monitor/ConsoleTab";
import { ErrorsTab } from "@/features/monitor/ErrorsTab";
import { JobsTab } from "@/features/monitor/JobsTab";
import { OverviewTab } from "@/features/monitor/OverviewTab";
import { usePersistentState } from "@/lib/usePersistentState";

type TabId = "overview" | "jobs" | "errors" | "console";

const TABS: TabItem<TabId>[] = [
  { id: "overview", label: "Overview" },
  { id: "jobs", label: "Jobs" },
  { id: "errors", label: "Errors" },
  { id: "console", label: "Console" },
];

// For administrators: is the system working, what is it doing, what went wrong, and the logs.
export function MonitorPage() {
  const [tab, setTab] = usePersistentState<TabId>("monitor.tab", "overview");
  const active = TABS.some((t) => t.id === tab) ? tab : "overview";
  return (
    <div>
      <PageHeader
        title="Monitor"
        description="Whether the API and the background worker are running, what they are doing, and what went wrong. Only administrators see this."
      />
      <Tabs
        tabs={TABS}
        active={active}
        onChange={setTab}
        label="Monitor views"
      />
      {active === "overview" && <OverviewTab />}
      {active === "jobs" && <JobsTab />}
      {active === "errors" && <ErrorsTab />}
      {active === "console" && <ConsoleTab />}
    </div>
  );
}
