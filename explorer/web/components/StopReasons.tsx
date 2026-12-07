import { pct, REASONS, type StopProfile } from "@/lib/api";

/** Why reviewers stopped: one bar per reason, as a share of reviews that stopped (multi-label). */
export function StopReasons({ stop, minStops = 20 }: { stop: StopProfile; minStops?: number }) {
  const rows = Object.keys(REASONS)
    .map((r) => ({ r, n: stop[`n_${r}`] ?? 0, share: stop[`share_${r}`] ?? 0 }))
    .filter((x) => x.n > 0)
    .sort((a, b) => b.n - a.n);
  if (stop.stopped < minStops)
    return (
      <p className="text-[14px] text-muted">
        Only {stop.stopped} reviews say they stopped: too few to break down by reason.
      </p>
    );
  return (
    <table className="w-full text-[14px]">
      <caption className="sr-only">Reasons given for stopping, share of reviews that stopped</caption>
      <tbody>
        {rows.map(({ r, n, share }) => (
          <tr key={r}>
            <th scope="row" className="text-left font-normal py-1 pr-3 w-[42%] whitespace-nowrap">
              {REASONS[r]}
            </th>
            <td className="py-1">
              <div className="flex items-center gap-2">
                <div className="flex-1 h-3">
                  <div
                    className="h-3 bg-reviews rounded-r-[4px]"
                    style={{ width: `${Math.max(share * 100, 0.8)}%`, maxWidth: "100%" }}
                  />
                </div>
                <span className="w-11 text-right">{pct(share)}</span>
                <span className="w-10 text-right text-muted text-[12.5px]">{n}</span>
              </div>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
