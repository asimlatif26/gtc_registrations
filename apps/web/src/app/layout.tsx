import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Greening the Capital Conference 2027",
  description: "Registration and card verification, 19–21 January 2027, Islamabad",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className="h-full antialiased">
      <body className="min-h-full flex flex-col">{children}</body>
    </html>
  );
}
