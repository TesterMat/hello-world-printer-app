import type { Metadata, Viewport } from "next";
import "./globals.css";
import { Nav } from "@/components/ui";
import { SW } from "@/components/sw";

const base = process.env.NEXT_PUBLIC_BASE_PATH || "";

export const metadata: Metadata = {
  title: "Rational Investor",
  description: "Osobiste centrum decyzji inwestycyjnych: fakty, kalendarz, wycena, alerty.",
  manifest: `${base}/manifest.webmanifest`,
  icons: { icon: `${base}/icon.svg`, apple: `${base}/icon.svg` },
  appleWebApp: { capable: true, title: "Rational Investor", statusBarStyle: "black-translucent" },
};

export const viewport: Viewport = { themeColor: "#0a0a0a", width: "device-width", initialScale: 1 };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="pl" className="h-full antialiased">
      <body className="flex min-h-full flex-col">
        <div className="mx-auto hidden w-full max-w-3xl items-center gap-2 px-3 pt-4 md:flex">
          <span className="text-lg font-bold">🧠 Rational Investor</span>
        </div>
        <div className="hidden md:block"><Nav /></div>
        {children}
        <div className="md:hidden"><Nav /></div>
        <SW />
      </body>
    </html>
  );
}
