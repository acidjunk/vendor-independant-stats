import type { Metadata } from "next";
import Link from "next/link";
import { AppLogo } from "@/components/AppLogo";
import { LangToggle } from "@/components/LangToggle";
import { SideNav } from "@/components/SideNav";
import { THEME_SCRIPT, ThemeToggle } from "@/components/ThemeToggle";
import { getT } from "@/lib/lang";
import "./globals.css";

export const metadata: Metadata = {
  title: "Wireless stats",
  description: "Prototype: vendor specific wireless stats in one vendor independent layer (ThingsDB)",
};

const iconLocations = (
  <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden fill="none" stroke="currentColor" strokeWidth="1.4">
    <path d="M8 15s5-4.6 5-8.5A5 5 0 0 0 3 6.5C3 10.4 8 15 8 15Z" /><circle cx="8" cy="6.5" r="1.8" />
  </svg>
);
const iconCustomers = (
  <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden fill="none" stroke="currentColor" strokeWidth="1.4">
    <path d="M2 14V4.5L8 2l6 2.5V14M5.5 14v-3h5v3M5 6.5h1M10 6.5h1M5 9h1M10 9h1" />
  </svg>
);
const iconVendor = (
  <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round">
    <path d="M5 3 1.5 8 5 13M11 3l3.5 5L11 13M9.5 2.5l-3 11" />
  </svg>
);

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  const { lang, t } = await getT();
  return (
    <html lang={lang} suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />
      </head>
      <body>
        <header className="top">
          <Link href="/locations" className="logo" aria-label={t("appName")}><AppLogo /></Link>
          <span className="app-name">{t("appName")}</span>
          <span className="app-sub">{t("prototype")}</span>
          <span className="spacer" />
          <LangToggle lang={lang} />
          <ThemeToggle labels={{ LIGHT: t("lightMode"), DARK: t("darkMode"), AUTO: t("autoMode") }} />
        </header>
        <div className="shell">
          <SideNav title={t("menu")} foot="Workflow Orchestrator · wireless" items={[
            { href: "/customers", match: "/customers", label: t("menuCustomers"), icon: iconCustomers },
            { href: "/locations", match: "/locations", label: t("menuLocations"), icon: iconLocations },
            { href: "/vendor/aruba_central", match: "/vendor", label: t("menuVendor"), icon: iconVendor },
          ]} />
          <main>{children}</main>
        </div>
      </body>
    </html>
  );
}
