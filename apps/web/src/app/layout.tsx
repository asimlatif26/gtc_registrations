import type { Metadata } from "next";
import { Archivo, Noto_Sans } from "next/font/google";
import { Suspense } from "react";
import { SiteHeader } from "@/components/site";
import "./globals.css";

const display = Archivo({
  subsets: ["latin"],
  axes: ["wdth"],
  variable: "--font-display-face",
  display: "swap",
});
const body = Noto_Sans({
  subsets: ["latin"],
  variable: "--font-body",
  display: "swap",
});

export const metadata: Metadata = {
  title: "Greening the Capital Conference 2027",
  description:
    "Botanical Sciences and Allied Disciplines. 19–21 January 2027, Gandhara Citizen Club, F-9 Park, Islamabad. Registration and card verification.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      className={`h-full antialiased ${display.variable} ${body.variable}`}
    >
      <body className="flex min-h-full flex-col">
        <Suspense fallback={null}>
          <SiteHeader />
        </Suspense>
        {children}
      </body>
    </html>
  );
}
