import Link from "next/link";
import { page } from "@/lib/api";

export default function NotFound() {
  return (
    <div className="mx-auto max-w-3xl px-5 sm:px-8 py-16">
      <h1 className="text-2xl font-semibold">This page does not exist</h1>
      <p className="mt-2 text-muted">
        <Link href="/" className="underline">Search for a drug</Link> or browse{" "}
        <Link href={page("/classes/")} className="underline">drug classes</Link>.
      </p>
    </div>
  );
}
