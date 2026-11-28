// SPDX-License-Identifier: AGPL-3.0-or-later
import type { Metadata } from "next";
// Tiro Devanagari Hindi (headings, drafts) and Mukta (text), both in Latin and
// Devanagari, bundled so the desktop app needs no network. SIL Open Font License.
import "@fontsource/tiro-devanagari-hindi/400.css";
import "@fontsource/tiro-devanagari-hindi/400-italic.css";
import "@fontsource/mukta/400.css";
import "@fontsource/mukta/500.css";
import "@fontsource/mukta/600.css";
import "./globals.css";

export const metadata: Metadata = {
  title: "JyotishNet workbench",
  description: "Vedic astrology workbench: charts, vargas, dashas and birth-time rectification.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
