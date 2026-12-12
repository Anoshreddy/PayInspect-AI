import type { Metadata } from "next";
import "./styles.css";
import "./brand-tokens.css";
import "./refinement.css";
import { Inter, JetBrains_Mono, Manrope } from "next/font/google";

const manrope = Manrope({ subsets: ["latin"], weight: ["600", "700", "800"], variable: "--font-manrope", display: "swap" });
const inter = Inter({ subsets: ["latin"], variable: "--font-inter", display: "swap" });
const mono = JetBrains_Mono({ subsets: ["latin"], variable: "--font-jetbrains", display: "swap" });

export const metadata: Metadata = {
  title: "PayInspect AI — Payment Reliability Testing",
  description: "AI-powered payment reliability testing. Detect payment failures before your customers do.",
  icons: { icon: [{ url: "/icon.svg", type: "image/svg+xml" }, "/favicon.ico"], apple: "/app-icon-192.png" },
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en"><body className={`${manrope.variable} ${inter.variable} ${mono.variable}`}>{children}</body></html>;
}
