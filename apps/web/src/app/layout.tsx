import type { Metadata } from "next";
import ClickSpark from "@/components/ClickSpark";
import { MotionProvider } from "@/components/MotionProvider";
import "./globals.css";

export const metadata: Metadata = {
  title: "Sentinel — AI Reliability, Cost Intelligence & Model Optimization",
  description:
    "The production guardian for AI-powered applications. Monitor health, control token spend, optimize models, and investigate incidents with crisp telemetry.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-[#F8FAF7] font-sans text-[#211C1D] antialiased">
        <MotionProvider>
          <ClickSpark
            sparkColor={["#211C1D", "#D9A800", "#0F8E62", "#CA4468"]}
            shape="line"
            sparkCount={8}
            sparkSize={12}
            sparkRadius={28}
            duration={440}
            className="min-h-screen"
          >
            {children}
          </ClickSpark>
        </MotionProvider>
      </body>
    </html>
  );
}
