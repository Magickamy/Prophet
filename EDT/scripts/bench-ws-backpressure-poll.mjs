const MiB = 1024 * 1024;
function simulate(mode, stallMs, drainBytesPerMs) {
  let buffered = 12 * MiB;
  const low = 4 * MiB;
  let elapsed = 0;
  let polls = 0;
  let interval = 1;
  let previous = buffered;
  while (buffered > low && elapsed < 10000) {
    const delay = mode === "adaptive" ? interval : 1;
    elapsed += delay;
    polls++;
    if (elapsed > stallMs) buffered = Math.max(0, buffered - drainBytesPerMs * delay);
    if (mode === "adaptive") {
      interval = buffered < previous ? 1 : Math.min(2, interval + 1);
      previous = buffered;
    }
  }
  if (buffered > low) throw new Error("simulation failed to drain");
  return { elapsedMs: elapsed, polls };
}
const cases = [
  { name: "no-stall-fast-consumer", stall: 0, rate: 512 * 1024 },
  { name: "short-stall", stall: 8, rate: 512 * 1024 },
  { name: "long-stall", stall: 40, rate: 512 * 1024 },
  { name: "slow-consumer", stall: 20, rate: 128 * 1024 },
];
let totalSavedPolls = 0;
let maxAddedWait = 0;
for (const item of cases) {
  const baseline = simulate("fixed", item.stall, item.rate);
  const candidate = simulate("adaptive", item.stall, item.rate);
  const saved = baseline.polls - candidate.polls;
  const added = candidate.elapsedMs - baseline.elapsedMs;
  totalSavedPolls += saved;
  maxAddedWait = Math.max(maxAddedWait, added);
  console.log(JSON.stringify({ workload: item.name, baseline, candidate, savedPolls: saved, addedWaitMs: added }));
}
if (totalSavedPolls <= 0) throw new Error("adaptive polling did not reduce timer wakeups");
if (maxAddedWait > 1) throw new Error("adaptive polling added more than 1ms wait");
console.log(JSON.stringify({ totalSavedPolls, maxAddedWaitMs: maxAddedWait, result: "PASS" }));
