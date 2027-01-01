// Deterministic test: a sample log with a fake PAT must come out of the loop log filter without the PAT.
// The control run uses `cat` as filter (redaction off). It must leak the PAT, so the check can fail.
// Run from the repository root: .sandcastle/node_modules/.bin/tsx scripts/secret-log-test.mts
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";

const fakePat = ["github", "pat", "11AAAAAAA0", "abcdefghijklmnopqrstuvwxyz0123456789ABCD"].join("_");
const sampleLog = ["remote: using token " + fakePat, "plain line without a secret", ""].join("\n");
const redactor = [".sandcastle/node_modules/.bin/tsx", ".sandcastle/redact-stream.mts"];

const run = (filter: string[]): string => {
  const r = spawnSync(filter[0], filter.slice(1), { input: sampleLog, encoding: "utf8", env: { PATH: process.env.PATH } });
  assert.equal(r.status, 0, r.stderr);
  return r.stdout;
};
const leaks = (filter: string[]): boolean => run(filter).includes(fakePat);

// SECRET_LOG_FILTER replaces the filter. The command splits at spaces and runs without a shell.
const filter = process.env.SECRET_LOG_FILTER?.split(" ") ?? redactor;
assert.equal(leaks(["cat"]), true, "the control filter must leak the fake PAT");
assert.equal(leaks(filter), false, "the fake PAT is still in the log after the filter");
assert.ok(run(filter).includes("plain line without a secret"));
console.log("secret-log-test: ok");
