import { Tabs } from "expo-router";
import { isTabVisible } from "../../src/lib/roles";
import { useSession } from "../../src/providers/session";

export default function TabsLayout() {
  const role = useSession().profile?.role;
  return (
    <Tabs>
      <Tabs.Screen name="market" options={{ title: "Market", href: isTabVisible(role, "market") ? undefined : null }} />
      <Tabs.Screen name="jobs" options={{ title: "Jobs" }} />
      <Tabs.Screen name="skills" options={{ title: "Skills", href: isTabVisible(role, "skills") ? undefined : null }} />
      <Tabs.Screen name="resume" options={{ title: "Resume", href: isTabVisible(role, "resume") ? undefined : null }} />
      <Tabs.Screen name="applications" options={{ title: "Applications", href: isTabVisible(role, "applications") ? undefined : null }} />
      <Tabs.Screen name="agent" options={{ title: "Agent", href: isTabVisible(role, "agent") ? undefined : null }} />
      <Tabs.Screen name="alerts" options={{ title: "Alerts", href: isTabVisible(role, "alerts") ? undefined : null }} />
      <Tabs.Screen name="search" options={{ title: "Search", href: isTabVisible(role, "search") ? undefined : null }} />
      <Tabs.Screen name="profile" options={{ title: "Profile" }} />
    </Tabs>
  );
}
