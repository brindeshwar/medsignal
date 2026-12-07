import { Suspense } from "react";
import { ClassView } from "./ClassView";

export const metadata = { title: "Drug class | MedSignal" };

export default function ClassPage() {
  return (
    <Suspense fallback={<p className="mx-auto max-w-6xl px-5 sm:px-8 py-10 text-muted">Loading</p>}>
      <ClassView />
    </Suspense>
  );
}
