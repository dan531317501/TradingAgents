import { Outlet } from "react-router-dom";
import { IconSidebar } from "./IconSidebar";

export function AppShell() {
  return (
    <div className="h-screen flex bg-[var(--color-bg-primary)]">
      <IconSidebar />
      <main className="flex-1 flex overflow-hidden">
        <Outlet />
      </main>
    </div>
  );
}
