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

export const viewport: Viewport = { themeColor: "#080d17", width: "device-width", initialScale: 1 };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="pl" className="h-full antialiased">
      <body className="flex min-h-full flex-col md:pl-56">
        <Nav />
        {children}
        <SW />
      </body>
    </html>
  );
}
