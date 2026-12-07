import type { Metadata } from "next";
import Link from "next/link";
import { page } from "@/lib/api";
import "@fontsource-variable/public-sans";
import "@fontsource-variable/literata";
import "./globals.css";

export const metadata: Metadata = {
  title: "MedSignal: what patients say about their drugs, next to FDA reports",
  description:
    "Side effects and reasons for stopping, extracted from 249,449 patient drug reviews and compared with FDA FAERS reports and drug labels. Research prototype, not medical advice.",
};

const nav = [
  { href: "/", label: "Find a drug" },
  { href: page("/classes/"), label: "Drug classes" },
  { href: page("/method/"), label: "How it works" },
];

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className="antialiased">
      <body className="min-h-dvh flex flex-col">
        <a
          href="#main"
          className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 bg-surface px-3 py-2"
        >
          Skip to content
        </a>
        <header className="border-b border-rule">
          <div className="mx-auto max-w-6xl px-5 sm:px-8 h-14 flex items-center gap-5 sm:gap-8">
            <Link href="/" className="font-semibold tracking-tight text-[17px]">
              MedSignal
            </Link>
            <nav aria-label="Main" className="flex gap-4 sm:gap-5 text-[14px] sm:text-[15px] text-muted whitespace-nowrap">
              {nav.map((n, i) => (
                <Link key={n.href} href={n.href} className={`hover:text-ink ${i === 0 ? "hidden sm:inline" : ""}`}>
                  {n.label}
                </Link>
              ))}
            </nav>
          </div>
        </header>
        <main id="main" className="flex-1">
          {children}
        </main>
        <footer className="border-t border-rule mt-20">
          <div className="mx-auto max-w-6xl px-5 sm:px-8 py-8 grid gap-4 md:grid-cols-[2fr_1fr] text-[13px] leading-relaxed text-muted">
            <p className="max-w-[68ch]">
              <strong className="text-ink font-semibold">Research prototype, not medical advice.</strong>{" "}
              Numbers describe what people wrote in online drug reviews and what was reported to FDA
              FAERS. Neither shows that a drug causes an effect. Do not change or stop a medicine
              without talking to a clinician.
            </p>
            <p>
              <a className="underline hover:text-ink" href="https://github.com/brindeshwar/medsignal">
                Source code and methods
              </a>
              <br />
              <a
                className="underline hover:text-ink"
                href="https://huggingface.co/brindeshwar/medsignal-ade-span-bioclinical-modernbert"
              >
                Side-effect tagger model
              </a>
            </p>
          </div>
        </footer>
      </body>
    </html>
  );
}
