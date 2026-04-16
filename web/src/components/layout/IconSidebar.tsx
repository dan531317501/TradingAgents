import { LayoutDashboard, PlusCircle, History, Settings } from "lucide-react";
import { NavLink } from "react-router-dom";
import { cn } from "@/lib/utils";

const navItems = [
  { to: "/", icon: LayoutDashboard, label: "Dashboard" },
  { to: "/new", icon: PlusCircle, label: "New Analysis" },
  { to: "/history", icon: History, label: "History" },
  { to: "/settings", icon: Settings, label: "Settings" },
];

export function IconSidebar() {
  return (
    <nav className="w-14 shrink-0 bg-[#010409] border-r border-[var(--color-border)] flex flex-col items-center py-3 gap-2">
      <div className="w-8 h-8 rounded-lg bg-[var(--color-accent-blue)] flex items-center justify-center text-white font-bold text-sm mb-4">
        T
      </div>
      {navItems.map((item) => (
        <NavLink
          key={item.to}
          to={item.to}
          title={item.label}
          className={({ isActive }) =>
            cn(
              "w-10 h-10 rounded-lg flex items-center justify-center transition-colors",
              isActive
                ? "bg-[var(--color-bg-tertiary)] text-[var(--color-text-primary)]"
                : "text-[var(--color-text-muted)] hover:text-[var(--color-text-secondary)] hover:bg-[var(--color-bg-secondary)]",
            )
          }
        >
          <item.icon size={20} />
        </NavLink>
      ))}
    </nav>
  );
}
