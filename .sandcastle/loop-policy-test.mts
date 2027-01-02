// Unit tests for loop-policy.mts. No network, no git. Run: npx tsx .sandcastle/loop-policy-test.mts
import { mkdtempSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import {
  agentBeforePhase,
  effortFor,
  isFormatOnlyFailure,
  limitWait,
  nextAgentAfterStall,
  parseResetAt,
  phaseOfName,
  sleepUntil,
  writeStatus,
} from "./loop-policy.mts";

let fails = 0;
const check = (name: string, ok: boolean, detail = "") => {
  if (ok) console.log(`ok   ${name}`);
  else {
    console.log(`FAIL ${name}${detail ? `: ${detail}` : ""}`);
    fails++;
  }
};
const iso = (ms: number | undefined) =>
  ms === undefined ? "undefined" : new Date(ms).toISOString();

// 2026-11-13 09:32 UTC (10:32 CET).
const now = Date.UTC(2026, 10, 13, 9, 32);
const msg = "You've hit your 5-hour limit · resets 1:30pm (UTC)";
check(
  "reset: 1:30pm (UTC) today",
  iso(parseResetAt(msg, now)) === "2026-11-13T13:30:00.000Z",
  iso(parseResetAt(msg, now)),
);
check(
  "reset: 3:30am (UTC) is tomorrow",
  iso(parseResetAt("resets 3:30am (UTC)", now)) === "2026-11-14T03:30:00.000Z",
  iso(parseResetAt("resets 3:30am (UTC)", now)),
);
check(
  "reset: 18:50 Europe/Warsaw (CET, UTC+1)",
  iso(parseResetAt("resets 18:50 (Europe/Warsaw)", now)) ===
    "2026-11-13T17:50:00.000Z",
  iso(parseResetAt("resets 18:50 (Europe/Warsaw)", now)),
);
check(
  "reset: 7pm without a zone is UTC",
  iso(parseResetAt("limit · resets 7pm", now)) === "2026-11-13T19:00:00.000Z",
);
check(
  "reset: 12am is midnight",
  iso(parseResetAt("resets 12am (UTC)", now)) === "2026-11-14T00:00:00.000Z",
);
check(
  "reset: relative 'resets in 2 hours'",
  parseResetAt("It resets in 2 hours.", now) === now + 7_200_000,
);
check(
  "reset: relative 'resets in 1 day'",
  parseResetAt("It resets in 1 day.", now) === now + 86_400_000,
);
check(
  "reset: no time -> undefined",
  parseResetAt("rate limit, try later", now) === undefined,
);
check(
  "reset: a bare number is not a time",
  parseResetAt("the counter resets 3 times", now) === undefined,
);
check(
  "reset: unknown zone -> undefined",
  parseResetAt("resets 6:30pm (Mars/Olympus)", now) === undefined,
);

const w = limitWait(msg, now, 30);
check(
  "wait: until reset + 2 min",
  iso(w.untilMs) === "2026-11-13T13:32:00.000Z",
  iso(w.untilMs),
);
check(
  "wait: no reset -> fixed pause",
  limitWait("overloaded", now, 30).untilMs === now + 30 * 60_000,
);
check(
  "wait: capped at 6 h",
  limitWait("It resets in 3 days.", now, 30).untilMs === now + 6 * 3_600_000,
);

const chain = [
  "Claude Code (claude-opus-5-5)",
  "Claude Code (claude-sonnet-5-5)",
  "Cursor CLI (claude-opus-5-6-high)",
  "Cursor CLI (gpt-6.3-astra-high)",
];
check(
  "chain: Claude limit on Opus skips Sonnet",
  nextAgentAfterStall(chain, 0, msg) === 2,
);
check(
  "chain: other Opus error -> Sonnet",
  nextAgentAfterStall(chain, 0, "model not found") === 1,
);
check(
  "chain: first Cursor fallback stall -> second Cursor fallback",
  nextAgentAfterStall(chain, 2, "usage limit") === 3,
);
check("chain: last agent -> -1", nextAgentAfterStall(chain, 3, "x") === -1);
check(
  "chain: Claude-only chain + limit -> -1 (pause)",
  nextAgentAfterStall(["Claude Code (claude-fable-5-2)"], 0, msg) === -1,
);
check(
  "back to Claude after the reset",
  agentBeforePhase(chain, 2, now - 1, now) === 0,
);
check(
  "stay on Cursor fallback before the reset",
  agentBeforePhase(chain, 2, now + 60_000, now) === 2,
);
check(
  "stay on Claude when no limit is known",
  agentBeforePhase(chain, 1, undefined, now) === 1,
);

const fmtLog =
  "== fmt\nDiff in /home/agent/crates/ui/src/lib.rs at line 4:\n-fn a(){}\n+fn a() {}\n";
const clippyLog =
  "error: this `if` has identical blocks\n  = help: for further information visit https://rust-lang.github.io/rust-clippy/master/index.html#if_same_then_else\n  = note: `-D clippy::if-same-then-else` implied by `-D warnings`";
const testLog =
  "test widgets::clothes ... FAILED\ntest result: FAILED. 1 passed; 1 failed";
check("format-only: rustfmt diff", isFormatOnlyFailure(fmtLog));
check("format-only: clippy lint", isFormatOnlyFailure(clippyLog));
check(
  "format-only: failed test is not format-only",
  !isFormatOnlyFailure(`${fmtLog}${testLog}`),
);
check(
  "format-only: compile error is not format-only",
  !isFormatOnlyFailure(
    "error[E0004]: non-exhaustive patterns: `DrawPart::Chrome` not covered",
  ),
);
check("effort: implementer high", effortFor("implementer", {}) === "high");
check("effort: format fixer low", effortFor("fixer-format", {}) === "low");
check(
  "effort: env override",
  effortFor("reviewer", { EFFORT_REVIEWER: "xhigh" }) === "xhigh",
);
check(
  "effort: bad env value ignored",
  effortFor("fixer", { EFFORT_FIXER: "turbo" }) === "medium",
);
check(
  "phase: fixer with fmt log -> fixer-format",
  phaseOfName("fixer-1", fmtLog) === "fixer-format",
);
check(
  "phase: fixer with test log -> fixer",
  phaseOfName("fixer-2", testLog) === "fixer",
);

const dir = mkdtempSync(join(tmpdir(), "loop-policy-"));
const f = join(dir, "status.json");
writeStatus(f, {
  phase: "implementer",
  model: "claude-opus-5-5",
  agent: "Claude Code (claude-opus-5-5)",
  issue: 236,
  startedAt: "x",
  lastOutputAt: null,
  pid: 1,
});
const s = JSON.parse(readFileSync(f, "utf8"));
check(
  "status: JSON with phase, model, issue, startedAt, lastOutputAt",
  s.phase === "implementer" &&
    s.model === "claude-opus-5-5" &&
    s.issue === 236 &&
    "lastOutputAt" in s &&
    typeof s.updatedAt === "string",
);

{
  const {
    availableCursorModels,
    cached,
    cursorReviewCandidates,
    isDisallowedCursorModel,
    parseCursorModels,
    reviewAgent,
    runReviewModels,
  } = await import("./loop-policy.mts");
  const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);
  const throws = (fn: () => unknown) => {
    try {
      fn();
      return false;
    } catch {
      return true;
    }
  };
  const esc = String.fromCharCode(27);
  const lines = [
    "Available models",
    "",
    "auto - Auto (default)",
    "grok-4.7-high - Grok 4.7 High",
    esc + "[32mgpt-6-luna-medium - GPT-6 Luna Medium" + esc + "[0m",
    "",
    "Tip: use --model grok-5-high to switch.",
  ];
  const listed = parseCursorModels(lines.join(String.fromCharCode(13, 10)));
  check(
    "review models: parse only model id lines",
    same([...listed], ["auto", "grok-4.7-high", "gpt-6-luna-medium"]),
    JSON.stringify([...listed]),
  );
  check("review agent: default claude", reviewAgent({}) === "claude");
  check("review agent: cursor", reviewAgent({ REVIEW_AGENT: "cursor" }) === "cursor");
  check("review agent: unknown value fails", throws(() => reviewAgent({ REVIEW_AGENT: "other" })));

  const candidates = cursorReviewCandidates({ REVIEW_AGENT: "cursor" });
  check(
    "review models: default order",
    same(candidates, ["grok-5-high", "grok-4.7-high"]),
  );
  const current = availableCursorModels(candidates, listed);
  check(
    "review models: skip unknown id",
    same(current.models, ["grok-4.7-high"]) &&
      same(current.skipped, ["grok-5-high"]),
  );
  const future = availableCursorModels(
    candidates,
    parseCursorModels([...lines, "grok-5-high - Grok 5 High"].join(String.fromCharCode(10))),
  );
  check("review models: use Grok 5 when it appears", future.models[0] === "grok-5-high");
  check(
    "review models: custom list trims spaces and removes duplicates",
    same(
      cursorReviewCandidates({
        REVIEW_AGENT: "cursor",
        REVIEW_CURSOR_MODELS: " gpt-6-luna-medium, ,grok-4.7-high,gpt-6-luna-medium ",
      }),
      ["gpt-6-luna-medium", "grok-4.7-high"],
    ),
  );
  check(
    "review models: no available model fails",
    throws(() => availableCursorModels(["grok-5-high"], listed)),
  );
  check(
    "review models: Grok is not allowed outside Cursor review mode",
    throws(() => cursorReviewCandidates({ REVIEW_AGENT: "claude", REVIEW_CURSOR_MODELS: "grok-4.7-high" })) &&
      throws(() => cursorReviewCandidates({ REVIEW_CURSOR_MODELS: "grok-5-high" })),
  );
  check(
    "review models: Grok remains prohibited for the implementer",
    ["grok-5-high", "grok-4.7-high", "cursor-grok-4.6-high"].every(isDisallowedCursorModel),
  );
  for (const bad of ["composer-2.5", "grok-4.7-high-fast", "gpt-6-luna-medium-fast", "grok-5-fast-high", "grok-composer", "", " , "])
    check(
      "review models: reject " + JSON.stringify(bad),
      throws(() => cursorReviewCandidates({ REVIEW_AGENT: "cursor", REVIEW_CURSOR_MODELS: bad })),
    );

  let loads = 0;
  const load = cached(() => ++loads);
  check("review models: cache per run", load() === 1 && load() === 1 && loads === 1);

  const tried: string[] = [];
  const fallback = await runReviewModels<string>(
    ["grok-5-high", "grok-4.7-high", "gpt-6-luna-medium"],
    async (model) => {
      tried.push(model);
      return model === "gpt-6-luna-medium"
        ? { ok: true, value: "reviewed" }
        : { ok: false, failure: "failed" };
    },
    () => {},
  );
  check(
    "review fallback: failure moves through the list",
    fallback.ok && fallback.value === "reviewed" &&
      same(tried, ["grok-5-high", "grok-4.7-high", "gpt-6-luna-medium"]),
  );
  let successCalls = 0;
  const success = await runReviewModels<string>(
    current.models,
    async (model) => {
      successCalls++;
      return { ok: true, value: model };
    },
    () => {},
  );
  check(
    "review fallback: first available model succeeds",
    success.ok && success.value === "grok-4.7-high" && successCalls === 1,
  );
  const exhausted = await runReviewModels<string>(
    current.models,
    async (model) => ({ ok: false, failure: "failed " + model }),
    () => {},
  );
  check(
    "review fallback: all failures return an error",
    !exhausted.ok && exhausted.failure === "failed grok-4.7-high",
  );

  const start = readFileSync(join(import.meta.dirname, "..", "scripts", "start-loop.sh"), "utf8");
  check(
    "start script: Cursor review defaults",
    start.includes("export REVIEW_AGENT=") &&
      start.includes("cursor}") &&
      start.includes("grok-5-high,grok-4.7-high}"),
  );
  const prompt = readFileSync(join(import.meta.dirname, "review-prompt.md"), "utf8");
  check(
    "review prompt: acceptance criteria and coding standards",
    prompt.includes("**Acceptance criteria first.**") &&
      prompt.includes("**Style.** Read " + String.fromCharCode(96) + "docs/CODING_STANDARDS.md" + String.fromCharCode(96)),
  );
  const main = readFileSync(join(import.meta.dirname, "main.mts"), "utf8");
  const defaults = main.split("const CURSOR_DEFAULT_MODELS = [")[1]?.split("];")[0] ?? "";
  const defaultModels = defaults.split('"').filter((_, i) => i % 2 === 1);
  check(
    "main: default fallback order",
    same(defaultModels, ["claude-opus-5-6-high", "gpt-6.3-astra-high"]),
    JSON.stringify(defaultModels),
  );
  check(
    "start script: default fallback order",
    start.includes(":-claude-opus-5-6-high,gpt-6.3-astra-high}"),
  );
  check(
    "default fallback models are allowed",
    defaultModels.length > 0 && defaultModels.every((m) => !isDisallowedCursorModel(m)),
  );
  for (const bad of ["composer-1", "composer-2.5", "composer-3", "Composer-4", "cursor-composer", "claude-opus-5-6-high-fast", "gpt-6.3-astra-high-fast"])
    check("fallback models: reject " + bad, isDisallowedCursorModel(bad));
  check(
    "main: branch protection starts after CI issue #2",
    main.includes("if (issueIsOpen(2)) return;") && !main.includes("if (issueIsOpen(1)) return;"),
  );
  check(
    "main: implementer models remain restricted",
    main.includes("CURSOR_MODELS.some(isDisallowedCursorModel)") &&
      main.includes("isDisallowedCursorModel(CURSOR_REVIEW_DEFAULT)"),
  );
}

{
  const policy: Record<string, any> = await import("./loop-policy.mts");
  const source = readFileSync(join(import.meta.dirname, "main.mts"), "utf8");
  type Run = { log?: string; error?: string; commits?: number };
  const detect = (agent: string, run: Run): string => {
    if (typeof policy.classifyAgentRun === "function")
      return policy.classifyAgentRun(agent, run).kind;
    // Old implementation, for the regression run without the fix.
    const literals = source.match(/const STALL =\s*\/(.+)\/i;/);
    if (!literals) throw new Error("Cannot find the old stall detection.");
    const old = new RegExp(literals[1], "i");
    const isCursor = agent.startsWith("Cursor CLI");
    if (run.error !== undefined) {
      const failure = run.error + " " + (run.log ?? "").slice(-600);
      return isCursor || old.test(failure) ? "stall" : "error";
    }
    if (run.commits || !old.test(run.log ?? "")) return "none";
    return "stall";
  };
  const claude = "Claude Code (claude-sonnet-5-5)";
  const sample = "I could not implement issue #3, and I made no commit. The repo is unchanged. I also could not post this as an issue comment, because `gh` is not logged in here (no `gh auth login` or `GH_TOKEN`). The host needs to relay it.\nI am not emitting `<promise>COMPLETE</promise>`, because the issue is not done.\nAgent stopped\nRun complete: agent finished after 1 iteration(s).";
  const exact = "stall text in the agent log: romise>`, because the issue is not done.";
  for (const [label, text] of [["issue #3 prose", sample], ["exact log sample", exact]]) {
    const got = detect(claude, { log: text });
    check("stall regression: " + label + " is not a stall", got === "none", "classified as " + got);
  }
  const proseMention = "The library reports a rate limit, a usage limit, quota errors and an overloaded queue.";
  check("stall regression: prose with limit words is not a stall", detect(claude, { log: proseMention }) === "none");

  check(
    "stall regression: Claude error about code is not hidden by agent prose",
    detect(claude, { error: "AgentError: claude-code exited with code 1:\nType check failed", log: sample }) === "error",
  );
  const claudeError = "You've hit your 5-hour limit · resets 9pm (UTC)";
  check("limit: Claude thrown error", detect(claude, { error: "(FiberFailure) AgentError: claude-code exited with code 1:\n" + claudeError }) === "claude-limit");
  check("limit: Claude log line", detect(claude, { log: claudeError + "\nAgent stopped" }) === "claude-limit");

  for (const model of ["claude-opus-5-6-high", "gpt-6.3-astra-high", "grok-4.7-high"]) {
    const cursor = "Cursor CLI (" + model + ")";
    const text = "(FiberFailure) AgentError: cursor exited with code 1:\nActionRequiredError: " + model + " is not included in your weekly usage Buy credits or switch to a Grok model to continue.";
    check("limit: Cursor thrown error " + model, detect(cursor, { error: text }) === "cursor-limit");
    check("limit: Cursor log line " + model, detect(cursor, { log: text.split("\n")[1] }) === "cursor-limit");
  }
  check(
    "limit: Cursor usage text from a Claude agent is not a Claude limit",
    detect(claude, { error: "ActionRequiredError: The model is not included in your weekly usage" }) === "cursor-limit",
  );

  const startScript = readFileSync(join(import.meta.dirname, "..", "scripts", "start-loop.sh"), "utf8");
  check(
    "fallback: default off, one variable enables it",
    startScript.includes('export CURSOR_FALLBACK="${CURSOR_FALLBACK:-0}"') &&
      source.includes('process.env.CURSOR_FALLBACK !== "1"'),
  );
  check(
    "fallback: disabled models remain in the configuration",
    startScript.includes(":-claude-opus-5-6-high,gpt-6.3-astra-high}") &&
      source.includes('"claude-opus-5-6-high"') &&
      source.includes('"gpt-6.3-astra-high"'),
  );
  check(
    "fallback: reviewer stays Cursor CLI with Grok",
    startScript.includes('export REVIEW_AGENT="${REVIEW_AGENT:-cursor}"') &&
      startScript.includes(":-grok-5-high,grok-4.7-high}"),
  );
  check(
    "stall: main uses the classifier for implementer and reviewer",
    !source.includes("STALL.test(") && (source.match(/classifyAgentRun\(/g) ?? []).length >= 4,
  );
  check(
    "limit: Cursor usage limit does not increase the pause count",
    source.includes('kind === "cursor-limit"') && source.includes("Cursor usage limit"),
  );
}

{
  const policy: Record<string, any> = await import("./loop-policy.mts");
  const source = readFileSync(join(import.meta.dirname, "main.mts"), "utf8");
  const transient = (text: string): boolean =>
    typeof policy.isTransientNetworkError === "function" && policy.isTransientNetworkError(text);
  const exact =
    "Loop crashed: Error: git fetch origin failed: fatal: unable to access 'https://github.com/tomiwu/actors4blood.git/': Error in the HTTP2 framing layer";
  check("retry: HTTP2 framing error of issue #11 is transient", transient(exact));
  for (const text of [
    "fatal: unable to access 'https://github.com/tomiwu/actors4blood.git/': Error in the HTTP2 framing layer",
    "Recv failure: Connection reset by peer",
    "Operation timed out",
    "fatal: Could not resolve host: github.com",
    "HTTP 502: Bad Gateway (https://api.github.com/graphql)",
    "error: RPC failed; HTTP 503",
    "fatal: unable to access 'https://github.com/tomiwu/actors4blood.git/': Failed to connect",
    "fatal: unable to access 'https://github.com/tomiwu/actors4blood.git/': The requested URL returned error: 500",
    "HTTP 502",
  ])
    check("retry: transient: " + text, transient(text));
  for (const text of [
    "HTTP 401: Bad credentials",
    "HTTP 403: Resource not accessible by personal access token",
    "fatal: unable to access 'https://github.com/tomiwu/actors4blood.git/': The requested URL returned error: 403",
    "fatal: unable to access 'https://github.com/tomiwu/actors4blood.git/': The requested URL returned error: 401",
    "fatal: unable to access 'https://github.com/tomiwu/actors4blood.git/': The requested URL returned error: 404",
    "fatal: Authentication failed for 'https://github.com/tomiwu/actors4blood.git/'",
    "X Pull request #31 is not mergeable: the merge commit cannot be cleanly created.",
    "CONFLICT (content): Merge conflict in README.md",
    " ! [rejected] branch -> branch (non-fast-forward)",
    "remote: Repository not found.",
  ])
    check("retry: permanent: " + text, !transient(text));

  if (typeof policy.retrySync === "function" && typeof policy.isRetryableCommand === "function") {
    const delays: number[] = [];
    let calls = 0;
    const result = policy.retrySync(
      () => { calls++; return { status: 1, stderr: exact }; },
      (r: { status: number; stderr: string }) => r.status === 0 ? undefined : r.stderr,
      (ms: number) => delays.push(ms),
    );
    check("retry: five tries, then return the last failure", calls === 5 && result.status === 1);
    check(
      "retry: exponential backoff from 10 s to at most 3 min",
      delays.length === 4 && delays[0] === 10000 && delays.every((d, i) => d <= 180000 && (i === 0 || d > delays[i - 1])),
      delays.join(","),
    );
    let okCalls = 0;
    const ok = policy.retrySync(
      () => ({ status: ++okCalls < 3 ? 1 : 0, stderr: exact }),
      (r: { status: number; stderr: string }) => r.status === 0 ? undefined : r.stderr,
      () => {},
    );
    check("retry: stop after success", ok.status === 0 && okCalls === 3);
    let authCalls = 0;
    policy.retrySync(
      () => { authCalls++; return { status: 1, stderr: "HTTP 401: Bad credentials" }; },
      (r: { status: number; stderr: string }) => r.stderr,
      () => {},
    );
    check("retry: authentication error runs one time", authCalls === 1);
    for (const c of ["fetch", "push", "ls-remote", "pull"])
      check("retry: git " + c, policy.isRetryableCommand("git", ["-C", "/tmp/x", c, "origin"]));
    check("retry: gh", policy.isRetryableCommand("gh", ["pr", "list"]));
    check("retry: local git merge does not retry", !policy.isRetryableCommand("git", ["merge", "origin/main"]));
  } else check("retry: retry runner exists", false);

  const imports = source.match(/import\s*\{([^}]*)\}\s*from\s*"node:child_process";/g) ?? [];
  const direct = imports.some((i) => /(?<![\w])(?:spawnSync|execFileSync|execSync|execFile)\s*(?:,|\})/.test(
    i.replace(/from.*/, "").replace("import", "")
  ));
  check("retry: main has no unwrapped child process import", imports.length > 0 && !direct, imports.join(" "));
  const rawUses = (source.match(/\b(?:nativeSpawnSync|nativeExecFileSync)\b/g) ?? []).length;
  check(
    "retry: each network command uses a common wrapper",
    (source.match(/retrySync\(/g) ?? []).length === 2 && rawUses === 5,
    "raw uses: " + rawUses,
  );

  type B = { name: string; sha: string; location: "local" | "remote"; ahead: number };
  const b = (n: string, location: "local" | "remote", ahead: number, sha = n): B =>
    ({ name: "sandcastle/issue-" + n, sha, location, ahead });
  const choose = (issue: number, list: B[]) =>
    typeof policy.chooseResumeBranch === "function" ? policy.chooseResumeBranch(issue, list, () => false) : undefined;
  const list = [
    b("11-1798858557468", "local", 2),
    b("11-1798867677573", "local", 0),
    b("11-1798850000000", "remote", 3),
    b("110-1798999999999", "remote", 4),
    b("1-1798999999999", "local", 4),
  ];
  check("resume: skip a newer branch without commits", choose(11, list)?.name === "sandcastle/issue-11-1798858557468");
  const withRemote = [...list, b("11-1798860000000", "remote", 1)];
  check("resume: choose the newest branch with commits", choose(11, withRemote)?.name === "sandcastle/issue-11-1798860000000");
  check("resume: no branch with commits", choose(11, [b("11-1798867677573", "local", 0)]) === undefined);
  const same = [
    b("11-1798858557468", "local", 0, "old"),
    b("11-1798858557468", "remote", 2, "new"),
  ];
  check("resume: use the remote copy when only it has commits", choose(11, same)?.sha === "new");
  check(
    "resume: main resumes a branch before it creates a new branch",
    /const resumed = existing \? undefined : findResumeBranch\(issue\.number\)/.test(source) &&
      source.includes("resumed?.name"),
  );
}

{
  // Start the real main module in dry-run mode with fake commands and fake credentials.
  const { spawnSync: startupSpawn } = await import("node:child_process");
  const { writeFileSync: startupWrite, mkdirSync: startupMkdir, chmodSync: startupChmod, rmSync: startupRm } = await import("node:fs");
  const dir = mkdtempSync(join(tmpdir(), "loop-startup-"));
  const nl = String.fromCharCode(10);
  try {
    startupMkdir(join(dir, ".sandcastle"));
    startupMkdir(join(dir, "bin"));
    startupWrite(join(dir, ".sandcastle", "checks.json"), readFileSync(join(import.meta.dirname, "checks.json")));
    startupWrite(join(dir, ".sandcastle", ".env"), "CURSOR_API_KEY=fake-test-value" + nl);
    const fake: Record<string, string[]> = {
      agent: ["#!/bin/sh", "echo 'grok-4.7-high - Grok 4.7'", ""],
      gh: ["#!/bin/sh", "echo '[]'", ""],
      git: ["#!/bin/sh", "exit 0", ""],
    };
    for (const [name, content] of Object.entries(fake)) {
      const path = join(dir, "bin", name);
      startupWrite(path, content.join(nl));
      startupChmod(path, 0o755);
    }
    const r = startupSpawn(join(import.meta.dirname, "node_modules", ".bin", "tsx"), [join(import.meta.dirname, "run.mts")], {
      cwd: dir,
      encoding: "utf8",
      timeout: 30000,
      env: {
        PATH: join(dir, "bin") + ":" + (process.env.PATH ?? ""),
        HOME: dir,
        DRY_RUN: "1",
        REVIEW_AGENT: "cursor",
        REVIEW_CURSOR_MODELS: "grok-4.7-high",
        CURSOR_FALLBACK: "0",
        STATUS_FILE: join(dir, "status.json"),
      },
    });
    const output = (r.stdout ?? "") + (r.stderr ?? "");
    check(
      "startup: dry run starts with the retry wrappers",
      r.status === 0 && output.includes("Agent chain:") && !output.includes("ReferenceError"),
      "exit " + r.status + ": " + output.slice(0, 1500),
    );
  } finally {
    startupRm(dir, { recursive: true, force: true });
  }
}

{
  const { spawn: crashSpawn } = await import("node:child_process");
  const { createServer } = await import("node:http");
  const { mkdirSync: crashMkdir, rmSync: crashRm } = await import("node:fs");
  const dir = mkdtempSync(join(tmpdir(), "loop-startup-crash-"));
  const events: { event?: string; authorization?: string }[] = [];
  const server = createServer((req, res) => {
    let body = "";
    req.on("data", (c) => { body += c; });
    req.on("end", () => {
      try { events.push({ event: JSON.parse(body).event, authorization: req.headers.authorization }); } catch {}
      res.end("ok");
    });
  });
  try {
    await new Promise<void>((resolve) => server.listen(0, "127.0.0.1", resolve));
    const address = server.address();
    if (!address || typeof address === "string") throw new Error("No test server address.");
    crashMkdir(join(dir, ".sandcastle"));
    crashMkdir(join(dir, "bin"));
    // No checks.json: the real entry point fails during startup.
    const start = readFileSync(join(import.meta.dirname, "..", "scripts", "start-loop.sh"), "utf8");
    const entry = start.match(/tsx" \.sandcastle\/(run|main)\.mts/)?.[1] ?? "main";
    const child = crashSpawn(join(import.meta.dirname, "node_modules", ".bin", "tsx"), [join(import.meta.dirname, entry + ".mts")], {
      cwd: dir,
      env: {
        PATH: join(dir, "bin") + ":" + (process.env.PATH ?? ""),
        HOME: dir,
        DRY_RUN: "1",
        STATUS_FILE: join(dir, "status.json"),
        LOOP_WEBHOOK_URL: "http://127.0.0.1:" + address.port + "/event",
        LOOP_WEBHOOK_KEY: "fake-webhook-value",
      },
      stdio: ["ignore", "pipe", "pipe"],
    });
    let output = "";
    child.stdout.on("data", (c) => { output += c; });
    child.stderr.on("data", (c) => { output += c; });
    const timer = setTimeout(() => child.kill("SIGKILL"), 30000);
    const code = await new Promise<number | null>((resolve) => {
      child.on("error", () => resolve(null));
      child.on("close", (c) => resolve(c));
    });
    clearTimeout(timer);
    check(
      "startup: crash sends one loop_crashed event",
      code !== 0 && code !== null && events.length === 1 && events[0].event === "loop_crashed" && events[0].authorization === "Bearer fake-webhook-value",
      "exit " + code + ", events " + JSON.stringify(events.map((e) => e.event)) + ": " + output.slice(0, 800),
    );
  } finally {
    server.closeAllConnections();
    server.close();
    crashRm(dir, { recursive: true, force: true });
  }
}

{
  const { stripTypeScriptTypes } = await import("node:module");
  const source = readFileSync(join(import.meta.dirname, "main.mts"), "utf8");
  const extract = (name: string): string => {
    const re = new RegExp("(?:async )?function " + name + "\\(");
    const m = re.exec(source);
    if (!m) return "";
    const end = source.indexOf("\n}\n", m.index);
    return source.slice(m.index, end + 3);
  };
  const policy: Record<string, any> = await import("./loop-policy.mts");
  const required = ["check", "lint", "test", "build", "crap", "bench", "consumers", "model"];
  const url = "https://github.com/tomiwu/actors4blood/pull/32";

  const scenario = (jobs: { name: string; status: string; conclusion: string | null }[], inWaiting: boolean, mergeState = "BLOCKED") => {
    const waiting = new Set<number>(inWaiting ? [11] : []);
    const failed = new Set<number>();
    let updates = 0;
    const deps: Record<string, any> = {
      ...policy,
      waiting,
      failed,
      BASE_BRANCH: "main",
      AUTO_MERGE: true,
      REQUIRED_CI_JOBS: required,
      console: { log() {} },
      sh: () => JSON.stringify([{ url, headRefName: "sandcastle/issue-11-1798867677573" }]),
      spawnSync: () => { updates++; return { status: 0, stdout: "", stderr: "" }; },
      prIsMerged: () => false,
      prHeadSha: () => "current-head",
      jobsAt: () => jobs,
      prMergeState: () => mergeState,
      ciState: () => "pending",
      finishGreenPr: () => "waiting",
    };
    const code = ["failedRequiredJobsAt", "refreshWaitingPrs"].map(extract).join("\n");
    const names = Object.keys(deps);
    const run = new Function(...names, stripTypeScriptTypes(code) + "\nreturn refreshWaitingPrs;")(...names.map((n) => deps[n]));
    run();
    return { waiting: waiting.has(11), updates };
  };
  const failedBench = [
    { name: "bench", status: "completed", conclusion: "failure" },
    { name: "crap", status: "in_progress", conclusion: null },
  ];
  const before = scenario(failedBench, true);
  check("failed PR: waiting PR with a failed required check goes to the fixer", !before.waiting);
  const behind = scenario(failedBench, false, "BEHIND");
  check(
    "failed PR: behind PR with a failed required check does not enter the waiting set",
    !behind.waiting && behind.updates === 0,
    JSON.stringify(behind),
  );
  const pending = scenario([{ name: "bench", status: "in_progress", conclusion: null }], true);
  check("failed PR: pending PR stays in the waiting set", pending.waiting);
  const optional = scenario([{ name: "optional", status: "completed", conclusion: "failure" }], true);
  check("failed PR: failure of a non-required job does not release the PR", optional.waiting);

  // Run the actual fixer loop with fake CI and fake agents.
  const fix = async (initialFailures: number) => {
    let fixes = 0;
    const deps: Record<string, any> = {
      ...policy,
      PROJECT: "actors4blood",
      MAX_FIX_ATTEMPTS: 3,
      BASE_BRANCH: "main",
      console: { log() {} },
      refreshPr: async () => true,
      waitCi: async () => fixes >= initialFailures,
      ciBlockerAnnotation: () => undefined,
      giveUp: async () => {},
      sh: () => "",
      spawnSync: () => ({ status: 0 }),
      sandcastle: { createSandbox: async () => ({ close: async () => {} }) },
      podman: () => ({}),
      process: { env: {} },
      hooks: {},
      runPhase: async () => { fixes++; },
      redact: (s: string) => s,
      failedCiLog: () => "",
      ciFixCount: () => 0,
      saveCiFixCount: () => {},
    };
    const names = Object.keys(deps);
    const run = new Function(...names, stripTypeScriptTypes(extract("waitCiWithFixes")) + "\nreturn waitCiWithFixes;")(...names.map((n) => deps[n]));
    const ok = await run(url, "sandcastle/issue-11-1798867677573", 11);
    return { ok, fixes };
  };
  const exhausted = await fix(10);
  check("failed PR: fixer stops after three tries", !exhausted.ok && exhausted.fixes === 3, JSON.stringify(exhausted));

  const waitingPolicy = source.includes("i.labels.some((l) => l.name === \"loop-failed\")");
  check("failed PR: loop-failed label keeps the issue stopped after a restart", waitingPolicy);
  check(
    "failed PR: CI wait also checks failed required jobs on the current head",
    extract("waitCi").includes("failedRequiredJobsAt("),
  );
}

const t0 = Date.now();
await sleepUntil(t0 + 120, 20);
check("sleepUntil: wall-clock deadline reached", Date.now() - t0 >= 120);
await sleepUntil(t0 - 1000);
check("sleepUntil: past deadline returns at once", Date.now() - t0 < 1000);

// Stale worktree of a resumed branch.
{
  const { mkdtempSync, mkdirSync, writeFileSync: write, symlinkSync, existsSync, rmSync } = await import("node:fs");
  const { tmpdir } = await import("node:os");
  const { join } = await import("node:path");
  const { spawnSync } = await import("node:child_process");
  const { releaseStaleBranchWorktrees } = await import("./loop-policy.mts");
  const root = mkdtempSync(join(tmpdir(), "stale-wt-"));
  const repo = join(root, "repo");
  const store = join(root, "podman-worktrees");
  const git = (cwd: string, args: string[]) => {
    const r = spawnSync("git", ["-C", cwd, ...args], { encoding: "utf8" });
    if (r.status !== 0) throw new Error(args.join(" ") + ": " + r.stderr);
    return r.stdout;
  };
  mkdirSync(repo);
  mkdirSync(store);
  git(repo, ["init", "-q", "-b", "main"]);
  git(repo, ["config", "user.name", "loop test"]);
  git(repo, ["config", "user.email", "loop-test@localhost"]);
  write(join(repo, "a.txt"), "a\n");
  git(repo, ["add", "a.txt"]);
  git(repo, ["commit", "-q", "-m", "init"]);
  mkdirSync(join(repo, ".sandcastle"));
  symlinkSync(store, join(repo, ".sandcastle", "worktrees"));
  const branch = "sandcastle/issue-39-1";
  const stale = join(store, "sandcastle-issue-39-1");
  git(repo, ["worktree", "add", "-q", "-b", branch, stale]);
  const listed = () => git(repo, ["worktree", "list", "--porcelain"]);
  check("stale worktree: the branch is checked out before the resume", listed().includes(stale));

  const clean = releaseStaleBranchWorktrees(repo, branch);
  check("stale worktree: a clean stale worktree is removed", clean.removed.length === 1 && !existsSync(stale), JSON.stringify(clean));
  check("stale worktree: the branch is free after the removal", !listed().includes("branch refs/heads/" + branch));
  const next = join(store, "sandcastle-issue-39-1-next");
  const again = spawnSync("git", ["-C", repo, "worktree", "add", next, branch], { encoding: "utf8" });
  check("stale worktree: git can check out the branch again", again.status === 0, again.stderr);
  git(repo, ["worktree", "remove", next]);

  git(repo, ["worktree", "add", "-q", stale, branch]);
  write(join(stale, "dirty.txt"), "not committed\n");
  let refused = "";
  try {
    releaseStaleBranchWorktrees(repo, branch);
  } catch (e) {
    refused = String(e);
  }
  check("stale worktree: a worktree with uncommitted changes is not removed", refused.includes("uncommitted changes") && existsSync(join(stale, "dirty.txt")), refused);
  rmSync(join(stale, "dirty.txt"));
  git(repo, ["worktree", "remove", stale]);

  const outside = join(root, "outside");
  git(repo, ["worktree", "add", "-q", outside, branch]);
  const kept = releaseStaleBranchWorktrees(repo, branch);
  check("stale worktree: a worktree outside .sandcastle/worktrees is kept", kept.removed.length === 0 && existsSync(outside) && kept.kept.length === 1, JSON.stringify(kept));
  git(repo, ["worktree", "remove", outside]);

  const mainSrc = readFileSync(new URL("./main.mts", import.meta.url), "utf8");
  const call = mainSrc.indexOf("releaseStaleBranchWorktrees(");
  const sandbox = mainSrc.indexOf("sandcastle.createSandbox(", call === -1 ? 0 : call);
  check("stale worktree: main releases the stale worktree before it creates the sandbox", call !== -1 && sandbox !== -1 && call < sandbox);
  check("comment: the merge policy names the required check gate", mainSrc.includes("required check `gate`") && !mainSrc.includes("all 8 required checks"));
  rmSync(root, { recursive: true, force: true });
}

if (fails) {
  console.log(`\n${fails} loop-policy test(s) failed.`);
  process.exit(1);
}
console.log("\nAll loop-policy tests passed.");
