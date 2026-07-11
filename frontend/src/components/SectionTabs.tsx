import { ReactNode, useEffect, useMemo, useState } from "react";
import { Box, Tab, Tabs } from "@mui/material";
import { useSearchParams } from "react-router-dom";

interface TabPanelProps {
  children?: ReactNode;
  index: number;
  value: number;
}

function TabPanel({ children, value, index }: TabPanelProps) {
  if (value !== index) return null;
  return <Box sx={{ pt: 2 }}>{children}</Box>;
}

export interface SectionTab {
  id?: string;
  label: string;
  content: ReactNode;
}

interface SectionTabsProps {
  tabs: SectionTab[];
  /** Sync active tab to `?tab=<id>` in the URL (off by default — not in Flet). */
  syncUrl?: boolean;
  /** Controlled active tab id (e.g. jump from Chart → Owe & Owed). */
  activeTabId?: string;
  onTabChange?: (tabId: string) => void;
}

export default function SectionTabs({ tabs, syncUrl = false, activeTabId, onTabChange }: SectionTabsProps) {
  const [params, setParams] = useSearchParams();
  const tabIds = useMemo(
    () => tabs.map((t) => t.id ?? t.label.toLowerCase().replace(/\s+/g, "-")),
    [tabs],
  );
  const urlTab = params.get("tab");
  const urlIndex = urlTab ? tabIds.indexOf(urlTab) : -1;
  const [tab, setTab] = useState(urlIndex >= 0 ? urlIndex : 0);

  useEffect(() => {
    if (!activeTabId) return;
    const idx = tabIds.indexOf(activeTabId);
    if (idx >= 0 && idx !== tab) setTab(idx);
  }, [activeTabId, tab, tabIds]);

  useEffect(() => {
    if (!syncUrl) return;
    if (urlIndex >= 0 && urlIndex !== tab) setTab(urlIndex);
  }, [urlIndex, syncUrl, tab]);

  const changeTab = (index: number) => {
    setTab(index);
    onTabChange?.(tabIds[index]);
    if (syncUrl) {
      const next = new URLSearchParams(params);
      next.set("tab", tabIds[index]);
      setParams(next, { replace: true });
    }
  };

  return (
    <Box>
      <Tabs value={tab} onChange={(_, v) => changeTab(v)} variant="scrollable">
        {tabs.map((t) => (
          <Tab key={t.id ?? t.label} label={t.label} />
        ))}
      </Tabs>
      {tabs.map((t, i) => (
        <TabPanel key={t.id ?? t.label} value={tab} index={i}>
          {t.content}
        </TabPanel>
      ))}
    </Box>
  );
}
