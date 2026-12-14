import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import { AuthProvider } from "@/lib/auth";
import { ClinicalNavbar } from "@/components/ClinicalNavbar";
import "./globals.css";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "Emergency Triage Management System",
  description:
    "Clinical priority queue, real-time telemetry, and role-based emergency operations.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className="dark">
      <body
        className={`${geistSans.variable} ${geistMono.variable} min-h-screen bg-[#090d16] text-[#f8fafc] antialiased`}
      >
        <AuthProvider>
          <ClinicalNavbar />
          {children}
        </AuthProvider>
      </body>
    </html>
  );
}