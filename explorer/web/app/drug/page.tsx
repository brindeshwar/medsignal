import { Suspense } from "react";
import { DrugView } from "./DrugView";

export const metadata = { title: "Drug evidence | MedSignal" };

export default function DrugPage() {
  return (
    <Suspense fallback={<p className="mx-auto max-w-6xl px-5 sm:px-8 py-10 text-muted">Loading</p>}>
      <DrugView />
    </Suspense>
  );
}
