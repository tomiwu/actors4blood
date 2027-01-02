// Loop policy helpers (2026-11-13, review of the Lydia Hallie talk, approved by tomiwu).
// Pure functions, plus one atomic status-file writer. Same file in every Sandcastle loop:
// e1003-firmware, automations, e1003-calendar and the project-blueprint template.
// Self-test: `npx tsx .sandcastle/loop-policy-test.mts`.
import { spawnSync } from "node:child_process";
import { realpathSync, renameSync, writeFileSync } from "node:fs";
import { join, resolve } from "node:path";

export type Effort = "low" | "medium" | "high" | "xhigh" | "max";
export type Phase =
  | "implementer"
  | "xtensa-fixer"
  | "reviewer"
  | "fixer"
  | "fixer-format";

// ---------- 1. Limit-reset-aware wall-clock wait ----------

// The Claude subscription limit is shared by all Claude models (Opus, Sonnet, Fable).
// Text of a Claude limit: "You've hit your 5-hour limit · resets 6:30pm (UTC)".
export const CLAUDE_LIMIT =
  /hit your (?:[\w-]+ )?limit|usage limit|limit reached|rate limit|out of (?:extra )?usage/i;

export const isClaudeLabel = (label: string) => /^Claude Code\b/.test(label);

// Offset (ms) of an IANA time zone at a UTC instant. Unknown zone: undefined.
function zoneOffsetMs(utcMs: number, zone: string): number | undefined {
  let parts: Intl.DateTimeFormatPart[];
  try {
    parts = new Intl.DateTimeFormat("en-US", {
      timeZone: zone,
      hourCycle: "h23",
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
    }).formatToParts(new Date(utcMs));
  } catch {
    return undefined;
  }
  const n = (t: string) => Number(parts.find((p) => p.type === t)?.value);
  return (
    Date.UTC(
      n("year"),
      n("month") - 1,
      n("day"),
      n("hour"),
      n("minute"),
      n("second"),
    ) -
    Math.floor(utcMs / 1000) * 1000
  );
}

// The next instant after nowMs when the wall clock in `zone` shows hour:minute.
function nextWallTime(
  nowMs: number,
  hour: number,
  minute: number,
  zone: string,
): number | undefined {
  const off = zoneOffsetMs(nowMs, zone);
  if (off === undefined) return undefined;
  const local = new Date(nowMs + off);
  let guess =
    Date.UTC(
      local.getUTCFullYear(),
      local.getUTCMonth(),
      local.getUTCDate(),
      hour,
      minute,
    ) - off;
  const off2 = zoneOffsetMs(guess, zone);
  if (off2 !== undefined && off2 !== off) guess += off - off2;
  // A reset time in the past (more than 1 min ago) means the same time tomorrow.
  return guess < nowMs - 60_000 ? guess + 24 * 3600_000 : guess;
}

// Parse the reset time from a limit message. Returns epoch ms, or undefined.
// Formats: "resets 6:30pm (UTC)", "resets 18:30 (Europe/Warsaw)", "resets 7pm", "resets in 2 hours".
export function parseResetAt(text: string, nowMs: number): number | undefined {
  const rel = text.match(/resets? in (\d+) ?(minute|min|hour|hr|day)s?\b/i);
  if (rel) {
    const unit = rel[2].toLowerCase();
    const ms = unit.startsWith("m")
      ? 60_000
      : unit.startsWith("d")
        ? 86_400_000
        : 3_600_000;
    return nowMs + Number(rel[1]) * ms;
  }
  const abs = text.match(
    /resets?(?: at)? (\d{1,2})(?::(\d{2}))?(?: ?(am|pm))?(?: \(([A-Za-z_]+(?:\/[A-Za-z_]+)*)\))?/i,
  );
  if (!abs) return undefined;
  let hour = Number(abs[1]);
  const minute = Number(abs[2] ?? "0");
  const ampm = abs[3]?.toLowerCase();
  if (!abs[2] && !ampm) return undefined;
  if (ampm === "pm" && hour < 12) hour += 12;
  if (ampm === "am" && hour === 12) hour = 0;
  if (hour > 23 || minute > 59) return undefined;
  return nextWallTime(nowMs, hour, minute, abs[4] ?? "UTC");
}

export interface LimitWait {
  untilMs: number;
  reason: string;
}

// How long to wait after a Claude limit: until the parsed reset plus a margin, capped.
// No parsed reset: the fixed pause. Always a wall-clock deadline (a box pause does not freeze it).
export function limitWait(
  text: string,
  nowMs: number,
  pauseMinutes: number,
  maxHours = 6,
  marginMinutes = 2,
): LimitWait {
  const reset = parseResetAt(text, nowMs);
  if (reset === undefined)
    return {
      untilMs: nowMs + pauseMinutes * 60_000,
      reason: `no reset time in the message, fixed pause ${pauseMinutes} min`,
    };
  const until = Math.min(
    Math.max(reset, nowMs) + marginMinutes * 60_000,
    nowMs + maxHours * 3600_000,
  );
  return {
    untilMs: until,
    reason: `limit resets ${new Date(reset).toISOString()}`,
  };
}

// Next agent after a stall. A Claude limit skips the other Claude agents (same shared limit).
// Returns -1 when no agent is left (the caller pauses).
export function nextAgentAfterStall(
  labels: string[],
  index: number,
  failureText: string,
): number {
  if (isClaudeLabel(labels[index]) && CLAUDE_LIMIT.test(failureText)) {
    for (let i = index + 1; i < labels.length; i++)
      if (!isClaudeLabel(labels[i])) return i;
    return -1;
  }
  return index + 1 < labels.length ? index + 1 : -1;
}

// Before a phase: go back to the first agent (Claude) when its limit has reset.
export function agentBeforePhase(
  labels: string[],
  index: number,
  claudeResetAtMs: number | undefined,
  nowMs: number,
): number {
  if (claudeResetAtMs === undefined || isClaudeLabel(labels[index]))
    return index;
  return nowMs >= claudeResetAtMs ? 0 : index;
}

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));
// Wall-clock sleep: poll Date.now(), so a suspended box does not extend the wait.
export async function sleepUntil(
  deadlineMs: number,
  pollMs = 5_000,
): Promise<void> {
  for (;;) {
    const left = deadlineMs - Date.now();
    if (left <= 0) return;
    await sleep(Math.min(pollMs, left));
  }
}

// ---------- 9. Effort for each phase ----------

// A check log with only format or clippy failures (no failed test, no compile error).
export function isFormatOnlyFailure(log: string): boolean {
  const formatOrLint =
    /^Diff in |rustfmt|prettier|biome format|clippy::|eslint|^warning: /m.test(
      log,
    );
  const hard =
    /test result: FAILED|panicked at|error\[E\d{4}\]|\bFAILED\b|AssertionError|failures?:|coverage .*(below|less)|CRAP/i.test(
      log,
    );
  return formatOrLint && !hard;
}

const EFFORTS = new Set(["low", "medium", "high", "xhigh", "max"]);
// Effort per phase. Env overrides: EFFORT_IMPLEMENTER, EFFORT_REVIEWER, EFFORT_FIXER, EFFORT_FIXER_FORMAT.
export function effortFor(
  phase: Phase,
  env: Record<string, string | undefined> = process.env,
): Effort {
  const defaults: Record<Phase, Effort> = {
    implementer: "high",
    "xtensa-fixer": "medium",
    reviewer: "high",
    fixer: "medium",
    "fixer-format": "low",
  };
  const key = `EFFORT_${phase.toUpperCase().replace(/-/g, "_")}`;
  const v = env[key];
  return v && EFFORTS.has(v) ? (v as Effort) : defaults[phase];
}

export const phaseOfName = (name: string, checkLog = ""): Phase =>
  name === "implementer"
    ? "implementer"
    : name === "reviewer"
      ? "reviewer"
      : name.startsWith("xtensa-fixer")
        ? "xtensa-fixer"
        : isFormatOnlyFailure(checkLog)
          ? "fixer-format"
          : "fixer";

// ---------- Status file (replaces the one-line model file, which stays for old scripts) ----------

export interface LoopStatus {
  phase: string;
  model: string;
  agent: string;
  issue: number | null;
  startedAt: string;
  lastOutputAt: string | null;
  pid: number;
  last_progress_at?: string;
  updatedAt?: string;
  note?: string;
}

// Atomic write (temp file + rename), mode 600. A failed write never stops the loop.
export function writeStatus(file: string, status: LoopStatus): void {
  try {
    const tmp = `${file}.tmp-${process.pid}`;
    writeFileSync(
      tmp,
      `${JSON.stringify({ ...status, last_progress_at: status.last_progress_at ?? status.lastOutputAt ?? new Date().toISOString(), updatedAt: new Date().toISOString() }, null, 2)}\n`,
      { mode: 0o600 },
    );
    renameSync(tmp, file);
  } catch (e) {
    console.log(
      `Cannot write the status file ${file}: ${`${e}`.slice(0, 200)}`,
    );
  }
}

export const modelOfLabel = (label: string) =>
  label.match(/\(([^)]+)\)/)?.[1] ?? label;

// ---------- Reviewer selection ----------
// Owner rule 2027-01-01 for actors4blood: Claude writes the code. The Cursor CLI with a Grok model
// checks the style and reviews the code. Grok models are allowed only for this reviewer.
export const DEFAULT_REVIEW_CURSOR_MODELS = "grok-5-high,grok-4.7-high";

type Env = Record<string, string | undefined>;

export const isDisallowedCursorModel = (m: string) =>
  /composer|^grok-|cursor-grok|fast/i.test(m);

export function reviewAgent(env: Env = process.env): "claude" | "cursor" {
  const value = env.REVIEW_AGENT ?? "claude";
  if (value !== "claude" && value !== "cursor")
    throw new Error(`REVIEW_AGENT must be claude or cursor, not: ${value}`);
  return value;
}

export function cursorReviewCandidates(env: Env = process.env): string[] {
  const agent = reviewAgent(env);
  const models = [
    ...new Set(
      (env.REVIEW_CURSOR_MODELS ?? DEFAULT_REVIEW_CURSOR_MODELS)
        .split(",")
        .map((m) => m.trim())
        .filter(Boolean),
    ),
  ];
  const allowed = (m: string) =>
    !isDisallowedCursorModel(m) ||
    (agent === "cursor" &&
      /^grok-[a-z0-9]/.test(m) &&
      !/composer|fast/.test(m));
  if (!models.length || !models.every(allowed))
    throw new Error(
      `REVIEW_CURSOR_MODELS must contain allowed ids (no Composer model of any version, no -fast; Grok only when REVIEW_AGENT=cursor): ${models.join(",")}`,
    );
  return models;
}

export function parseCursorModels(output: string): Set<string> {
  const clean = output.replace(/\x1b\[[0-9;?]*[ -/]*[@-~]/g, "");
  const ids = new Set<string>();
  for (const line of clean.split(/\r?\n/)) {
    const m = line.match(/^\s*([A-Za-z0-9][A-Za-z0-9._-]*)\s+-\s+\S/);
    if (m) ids.add(m[1]);
  }
  return ids;
}

export function availableCursorModels(
  candidates: string[],
  available: Set<string>,
): { models: string[]; skipped: string[] } {
  const models = candidates.filter((m) => available.has(m));
  const skipped = candidates.filter((m) => !available.has(m));
  if (!models.length)
    throw new Error(
      `No model from REVIEW_CURSOR_MODELS is available in agent --list-models: ${candidates.join(",")}`,
    );
  return { models, skipped };
}

export function cached<T>(load: () => T): () => T {
  let entry: { value: T } | undefined;
  return () => {
    entry ??= { value: load() };
    return entry.value;
  };
}

export async function runReviewModels<T>(
  models: string[],
  attempt: (model: string) => Promise<{ ok: true; value: T } | { ok: false; failure: string; kind?: RunKind }>,
  onFailure: (model: string, failure: string, next: string | undefined) => void,
): Promise<{ ok: true; value: T } | { ok: false; failure: string; kind?: RunKind }> {
  let failure = "No review model is available.";
  let kind: RunKind | undefined;
  for (let i = 0; i < models.length; i++) {
    const result = await attempt(models[i]);
    if (result.ok) return result;
    failure = result.failure;
    kind = result.kind;
    onFailure(models[i], failure, models[i + 1]);
  }
  return { ok: false, failure, kind };
}

// ---------- Classify only real limit and error lines ----------
export type RunKind = "none" | "error" | "stall" | "claude-limit" | "cursor-limit";
export interface RunClassification {
  kind: RunKind;
  line: string;
}

const ERROR_PREFIX =
  /^(?:\(\w+\)\s*|(?:AgentError|ActionRequiredError|Error|API Error(?:\s*\d{3})?|\[?ERROR\]?|RateLimitError|UsageLimitError)(?:\s*:\s*|\s+)|(?:cursor|claude-code) exited with code \d+:?\s*)/i;
const CURSOR_USAGE =
  /not included in your (?:weekly )?usage|(?:weekly|daily|monthly) usage (?:limit )?(?:is )?(?:used up|reached|exceeded)|ActionRequiredError\b.*(?:usage|limit|credits)/i;
const LIMIT_MESSAGE =
  /^(?:you(?:'|’)ve hit your (?:[\w-]+ )?limit|you have (?:hit|reached) your (?:[\w-]+ )?limit|(?:claude(?: ai)? |cursor )?usage limit\b|(?:rate limit|limit reached|quota exceeded|quota limit)\b|credit balance is too low\b|out of (?:extra )?usage\b|not logged in\b|please run \/login\b|invalid api key\b|authentication required\b|authentication_error\b|overloaded(?:_error)?\b|model not found\b|invalid model\b|unknown model\b)/i;
const ERROR_DETAILS =
  /usage limit|rate[ -]?limit|limit reached|hit your (?:[\w-]+ )?limit|quota (?:exceeded|reached|exhausted)|credit balance|overloaded|not logged in|authentication required|invalid api key|model not found|invalid model|unknown model|\b(?:401|429|529)\b/i;

function lineKind(raw: string, agent: string): RunClassification | undefined {
  let line = raw.trim();
  if (!line || line.startsWith("at ")) return undefined;
  let tagged = false;
  for (;;) {
    const m = line.match(ERROR_PREFIX);
    if (!m) break;
    tagged = true;
    line = line.slice(m[0].length).trimStart();
    if (!line) break;
  }
  const action = /^(?:\(\w+\)\s*)*ActionRequiredError\b/i.test(raw.trim());
  if (action && CURSOR_USAGE.test(raw))
    return { kind: "cursor-limit", line: raw.trim() };
  if (/^[\w .()-]+ is not included in your (?:weekly )?usage\b/i.test(line))
    return { kind: "cursor-limit", line: raw.trim() };
  if (tagged && CURSOR_USAGE.test(raw))
    return { kind: "cursor-limit", line: raw.trim() };
  if (LIMIT_MESSAGE.test(line) || action || (tagged && ERROR_DETAILS.test(line))) {
    const isLimit =
      CURSOR_USAGE.test(line) ||
      /limit|quota|credit balance|out of (?:extra )?usage|\b429\b/i.test(line);
    if (isLimit)
      return {
        kind: isClaudeLabel(agent) ? "claude-limit" : "cursor-limit",
        line: raw.trim(),
      };
    return { kind: "stall", line: raw.trim() };
  }
  return undefined;
}

// Use the thrown error or exit text first. From a normal agent log, use only lines that are
// themselves an error or a limit message. Normal agent prose is never a stall.
export function classifyAgentRun(
  agent: string,
  run: { log?: string; error?: string; commits?: number },
): RunClassification {
  const thrown = run.error !== undefined;
  if (!thrown && run.commits) return { kind: "none", line: "" };
  const scan = (text: string): RunClassification | undefined => {
    for (const line of text.split(/\r?\n/)) {
      if (/^\s+at\s/.test(line)) continue;
      const found = lineKind(line, agent);
      if (found) return found;
    }
    return undefined;
  };
  if (thrown) {
    const fromError = scan(run.error ?? "");
    if (fromError) return fromError;
  }
  const fromLog = scan(run.log ?? "");
  if (fromLog) return fromLog;
  return { kind: thrown ? "error" : "none", line: "" };
}

// ---------- Retry transient git and GitHub network errors ----------
const PERMANENT_NETWORK_ERROR = /HTTP(?:\/[\d.]+)?[\s:]+(?:401|403|404)\b|returned error:\s*(?:401|403|404)\b|bad credentials|authentication failed|could not read (?:username|password)|permission denied|permission to .* denied|resource not accessible|repository not found|access denied|write access to repository not granted|merge conflict|\bCONFLICT \(|not mergeable|merge commit cannot be cleanly created|\[rejected\]|\[remote rejected\]|non-fast-forward|protected branch|head branch was modified/i;
const TRANSIENT_NETWORK_ERROR = /HTTP2? framing layer|HTTP\/2 stream|connection reset|ECONNRESET|ECONNREFUSED|ECONNABORTED|ETIMEDOUT|EAI_AGAIN|EPIPE|timed out|\btimeout\b|could not resolve host|temporary failure in name resolution|unable to access|(?:HTTP(?:\/[\d.]+)?[\s:]+|returned error:\s*|status(?: code)?:?\s*)5\d\d\b|internal server error|bad gateway|service unavailable|gateway time-?out|temporarily unavailable|\bEOF\b|broken pipe|remote end hung up unexpectedly|failed to connect|network is unreachable|connection refused|TLS handshake|unexpected disconnect/i;

export function isTransientNetworkError(text: string): boolean {
  // The previous retry code also retried rate limits. GitHub can report these as HTTP 403.
  if (/HTTP 429|\brate limit(?:ed| exceeded)?\b/i.test(text) && !/bad credentials/i.test(text))
    return true;
  if (PERMANENT_NETWORK_ERROR.test(text)) return false;
  return TRANSIENT_NETWORK_ERROR.test(text);
}

export function isRetryableCommand(cmd: string, args: readonly string[]): boolean {
  if (cmd === "gh") return true;
  // The branch protection script only reads GitHub data and applies the same settings.
  if (cmd === "bash" && args.length === 1 && args[0] === "scripts/protect-main.sh") return true;
  if (cmd !== "git") return false;
  for (let i = 0; i < args.length; i++) {
    const a = args[i];
    if (["-C", "-c", "--git-dir", "--work-tree"].includes(a)) {
      i++;
      continue;
    }
    if (a.startsWith("-")) continue;
    return ["fetch", "push", "ls-remote", "pull"].includes(a);
  }
  return false;
}

export const NETWORK_TRIES = 5;
export function retryDelayMs(retry: number): number {
  return Math.min(10_000 * 3 ** retry, 180_000);
}

export function retrySync<T>(
  run: () => T,
  errorOf: (result: T) => string | undefined,
  wait: (ms: number, error: string) => void,
): T {
  for (let attempt = 1; ; attempt++) {
    const result = run();
    const error = errorOf(result);
    if (error === undefined || attempt >= NETWORK_TRIES || !isTransientNetworkError(error))
      return result;
    wait(retryDelayMs(attempt - 1), error);
  }
}

// ---------- Resume work of an issue when no PR is open ----------
export interface BranchCandidate {
  name: string;
  sha: string;
  location: "local" | "remote";
  ahead: number;
}

export function issueBranchTime(issue: number, name: string): number | undefined {
  const prefix = "sandcastle/issue-" + issue + "-";
  if (!name.startsWith(prefix)) return undefined;
  const rest = name.slice(prefix.length);
  return /^\d+$/.test(rest) ? Number(rest) : undefined;
}

export function chooseResumeBranch(
  issue: number,
  branches: BranchCandidate[],
  isAncestor: (ancestor: string, descendant: string) => boolean,
): BranchCandidate | undefined {
  const sorted = branches
    .filter((b) => b.ahead > 0 && issueBranchTime(issue, b.name) !== undefined)
    .sort((a, b) => issueBranchTime(issue, b.name)! - issueBranchTime(issue, a.name)!);
  const newest = sorted[0];
  if (!newest) return undefined;
  const same = sorted.filter((b) => b.name === newest.name);
  const local = same.find((b) => b.location === "local");
  const remote = same.find((b) => b.location === "remote");
  if (local && remote)
    return local.sha !== remote.sha && isAncestor(local.sha, remote.sha) ? remote : local;
  return local ?? remote;
}
export function failedRequiredJobs(
  jobs: { name: string; status: string; conclusion: string | null }[],
  required: readonly string[],
): string[] {
  const bad = new Set(["failure", "timed_out", "cancelled", "action_required", "startup_failure"]);
  return [
    ...new Set(
      jobs
        .filter((j) => required.includes(j.name) && j.status === "completed" && bad.has(j.conclusion ?? ""))
        .map((j) => j.name),
    ),
  ];
}

// Stale worktree of a resumed branch (crash of 2027-01-02 13:20).
// Sandcastle creates the worktree under <repo>/.sandcastle/worktrees. In this project that
// directory is a symlink, so Sandcastle does not see the old worktree as its own and stops
// with WorktreeError: "Branch ... is already checked out in worktree at ...".
// Before the sandbox starts, remove a worktree that holds the branch when it is under the
// managed worktrees directory and it is clean. Refuse when it has uncommitted changes.
export type StaleWorktreeResult = { removed: string[]; kept: string[] };

function gitOut(repoDir: string, args: string[]): string {
  const r = spawnSync("git", ["-C", repoDir, ...args], { encoding: "utf8" });
  if (r.status !== 0) throw new Error("git " + args.join(" ") + " failed: " + (r.stderr || r.stdout || ""));
  return r.stdout;
}

function realOrSelf(p: string): string {
  try {
    return realpathSync(p);
  } catch {
    return resolve(p);
  }
}

export function worktreesHoldingBranch(porcelain: string, branch: string): string[] {
  const want = "branch refs/heads/" + branch;
  const found: string[] = [];
  for (const block of porcelain.split("\n\n")) {
    const lines = block.split("\n").map((l) => l.trim()).filter(Boolean);
    const path = lines.find((l) => l.startsWith("worktree "))?.slice("worktree ".length);
    if (path && lines.includes(want)) found.push(path);
  }
  return found;
}

export function releaseStaleBranchWorktrees(repoDir: string, branch: string): StaleWorktreeResult {
  const managed = realOrSelf(join(repoDir, ".sandcastle", "worktrees"));
  const top = realOrSelf(repoDir);
  const holders = worktreesHoldingBranch(gitOut(repoDir, ["worktree", "list", "--porcelain"]), branch);
  const removed: string[] = [];
  const kept: string[] = [];
  for (const holder of holders) {
    const real = realOrSelf(holder);
    if (real === top) {
      kept.push(holder);
      continue;
    }
    const inside = real === managed || real.startsWith(managed.endsWith("/") ? managed : managed + "/");
    if (!inside) {
      kept.push(holder);
      continue;
    }
    const dirty = gitOut(holder, ["status", "--porcelain", "--untracked-files=all"]).trim();
    if (dirty) {
      throw new Error(
        "Refusing to remove the stale worktree " + holder + " of branch " + branch +
          " because it has uncommitted changes. Commit or move them, then start the loop again.",
      );
    }
    gitOut(repoDir, ["worktree", "remove", holder]);
    removed.push(holder);
  }
  return { removed, kept };
}
