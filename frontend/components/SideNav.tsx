"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

export function SideNav({ items, title, foot }: { items: { href: string; match: string; label: string; icon: React.ReactNode }[]; title: string; foot: string }) {
  const path = usePathname();
  return (
    <aside className="side">
      <div className="side-title">{title}</div>
      <nav>
        {items.map((i) => {
          const active = path.startsWith(i.match) || (i.match === "/locations" && /^\/(buildings|aps|uxis|sensors)\//.test(path));
          return (
            <Link key={i.href} href={i.href} className={active ? "active" : ""} aria-current={active ? "page" : undefined}>
              {i.icon}
              {i.label}
            </Link>
          );
        })}
      </nav>
      <div className="side-foot">{foot}</div>
    </aside>
  );
}
