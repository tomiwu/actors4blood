#!/usr/bin/env python3
"""Repository checks that the compiler does not make: effects, comments, personal data, CI wiring and pins."""
import re
import subprocess
import sys
from pathlib import Path

import check_contracts

ROOT = Path(__file__).resolve().parent.parent
SECRET_PATTERNS = [
    re.compile(r"github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{32,}"),
    re.compile(r"\bxai-[A-Za-z0-9]{20,}"),
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
]
EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
ALLOWED_EMAIL = re.compile(r"@(?:example\.(?:com|org|invalid)|users\.noreply\.github\.com)$|@localhost$")
HOME_PATH = re.compile(r"/(?:home|Users)/(?!runner/|agent/)[a-z][\w.-]*/")
SECRET_FILE = re.compile(r"(?:^|/)(?:\.env(?:\.(?!example$)[\w.]+)?|webhook\.env)$")

RAW_START = re.compile(r'r(#*)"')
CHAR_LITERAL = re.compile(r"'(?:[^\\'\n]|\\u\{[0-9a-fA-F]+\}|\\.)'")
IDENT_CHAR = re.compile(r"\w")


def scan_blood(text):
    """Blank strings, raw strings, character literals and comments. Return the code and the comment lines (from 0)."""
    code, comment_lines, depths, in_string, i, line = [], set(), [], False, 0, 0
    while i < len(text):
        c = text[i]
        end, blank = i + 1, True
        if in_string:
            if c == "\\" or text.startswith("$$", i):
                end = i + 2
            elif c == '"':
                in_string = False
            elif text.startswith("${", i):
                depths.append(0)
                in_string, end = False, i + 2
        elif text.startswith("//", i):
            comment_lines.add(line)
            end = text.find("\n", i) if "\n" in text[i:] else len(text)
        elif (m := RAW_START.match(text, i)) and not (i and IDENT_CHAR.match(text[i - 1])):
            stop = text.find('"' + m.group(1), m.end())
            end = len(text) if stop < 0 else stop + 1 + len(m.group(1))
        elif c == '"':
            in_string = True
        elif (m := CHAR_LITERAL.match(text, i)):
            end = m.end()
        elif c == "}" and depths and depths[-1] == 0:
            depths.pop()
            in_string = True
        else:
            if depths and c in "{}":
                depths[-1] += 1 if c == "{" else -1
            blank = False
        chunk = text[i:end]
        code.append(re.sub(r"[^\n]", " ", chunk) if blank else chunk)
        line += chunk.count("\n")
        i = end
    return "".join(code), comment_lines


MAX_COMMENT_LINES = 3
COMMENT_LIMITS = {}
TEST_DECL = re.compile(r"^test\s", re.M)
REAL_HANDLER = re.compile(r"\bstd\.sys\.(?:Host|SystemFs)\b")
FOREIGN_CODE = re.compile(r"\bstd\.Unsafe\b|\bextern\b|@export\b|@ptr\b|\ballow_ffi\b")
TRAPPING_CODE = re.compile(r"\bassert\b|\bpanic\b|\btodo\b|\bunimplemented\b|\bunreachable\b|\babort\b|\.unwrap\(")
PROVIDE = re.compile(r"\bprovide\b")
BUSY_AS_INVALID = re.compile(r"\.Busy\s*\|\s*\.Invalid|\.Invalid\s*\|\s*\.Busy")
THREAD_BOX = re.compile(r"std\.hot\.try_box_new<")
TOP_ITEM = re.compile(r"^[^\s}@].*", re.M)
MAIN_FN = re.compile(r"(?:pub\s+)?fn\s+main\b")
NAMESPACE = re.compile(r"^namespace\s+(\w+)\s*$", re.M)
PACKAGE_NAME = re.compile(r'^\s*name:\s*"([a-z][a-z0-9_]*)"', re.M)


def check_blood(path, text, package):
    """Only `main` provides handlers, a test never provides a real host handler, and a tests file has a test. No FFI. Few comments. Right namespace."""
    code, comment_lines = scan_blood(text)
    is_test = path.endswith("_tests.blood")
    bad_provide = [m for m in PROVIDE.finditer(code)
                   if is_test or not (path.endswith("/main.blood") and MAIN_FN.match((TOP_ITEM.findall(code, 0, m.start()) or [""])[-1]))]
    rules = [
        (FOREIGN_CODE.search(code), "unsafe code and FFI are not allowed"),
        (not is_test and path.startswith("packages/") and TRAPPING_CODE.search(code),
         "library code must not panic or trap (assert, panic, todo, unimplemented, unreachable, abort, unwrap)"),
        (is_test and REAL_HANDLER.search(code), "a test must not provide a real host handler (std.sys.Host, std.sys.SystemFs)"),
        (is_test and not TEST_DECL.search(code), "a tests file must have a test"),
        (not is_test and bad_provide, "only main in main.blood may provide handlers"),
        (len(comment_lines) > COMMENT_LIMITS.get(path, MAX_COMMENT_LINES),
         f"{len(comment_lines)} comment lines, the maximum is {COMMENT_LIMITS.get(path, MAX_COMMENT_LINES)}"),
        (package and NAMESPACE.findall(code)[:1] != [package], f"the namespace must be {package}"),
        (path.endswith("actors4blood-testkit/src/probe.blood") and BUSY_AS_INVALID.search(code),
         "a Busy probe box must retry, not take the Invalid path"),
        ("actors4blood-streams/" in path and not path.endswith("_tests.blood") and BUSY_AS_INVALID.search(code),
         "a Busy stream box must retry, not take the Invalid path"),
        (path.endswith("actors4blood-testkit/src/probe.blood") and THREAD_BOX.search(code),
         "a probe box must be shared, because a worker thread leases it"),
        ("actors4blood-streams/" in path and not path.endswith("_tests.blood") and THREAD_BOX.search(code),
         "a stream box must be shared, because a worker thread leases it"),
    ]
    return [f"{path}: {message}" for failed, message in rules if failed]


def package_of(path, manifests):
    """The package name of the manifest directory that holds the file, or None."""
    dirs = [d for d in manifests if path.startswith(d)]
    return PACKAGE_NAME.search(manifests[max(dirs, key=len)]).group(1) if dirs else None


def check_text(path, text):
    rules = [
        (SECRET_FILE.search(path), "secret file is tracked"),
        (any(p.search(text) for p in SECRET_PATTERNS), "contains a token-shaped value"),
        (any(not ALLOWED_EMAIL.search(m.group(0)) for m in EMAIL.finditer(text)), "contains an email address"),
        (HOME_PATH.search(text), "contains a path in the home directory of a person"),
    ]
    return [f"{path}: {message}" for failed, message in rules if failed]


REQUIRED_DOCS = ["README.md", "LICENSE", "GLOSSARY.md", "CLAUDE.md", "docs/PRD.md", "docs/overview.md", "docs/CODING_STANDARDS.md"]
CI_PATH = ".github/workflows/ci.yml"
# The checks that scripts/precommit.sh runs, in order. CI runs the same commands.
JOBS = ["check", "lint", "test", "build", "crap", "bench", "consumers", "model"]
# The only required check of main. The job gate succeeds only when every CI job succeeded.
REQUIRED = ["gate"]
WORKFLOW_JOBS = ["ci", "test-loop", "crap", "bench", "consumers", "model", "gate"]
SHARED_CI = "uses: tomiwu/actions/.github/workflows/blood-ci.yml@v1"
WORKFLOW_LINES = ["permissions:\n  contents: read\n", "  workflow_dispatch:\n", "  pull_request:\n"]
JOB_STEPS = ["    runs-on: ubuntu-24.04\n", "uses: actions/checkout@v7"]
BLOOD_STEPS = [
    "uses: ./.github/actions/setup-blood\n",
    "run: sudo apt-get update && sudo apt-get install -y clang lld",
    "run: bash scripts/require-clang.sh",
]
JOB_COMMANDS = {
    "crap": ["scripts/verify-crap-tools.sh", "scripts/crap.sh"],
    "bench": ["scripts/bench.sh"],
    "consumers": ["scripts/consumers.sh"],
    "model": ["scripts/install-model-tools.sh", "scripts/model.sh"],
    "test-loop": ["npm --prefix .sandcastle run test:loop", "scripts/secret-log-test.mts"],
}
# The commands of the shared workflow inputs. Each old job keeps its commands.
SHARED_COMMANDS = [
    'check-command: blood check',
    'lint-command: "blood lint && python3 scripts/check_repo.py"',
    'test-command: "blood test && python3 scripts/check_repo_test.py && python3 scripts/bench_compare_test.py && python3 scripts/bench_sh_test.py"',
    "build-command: scripts/build-examples.sh",
    "run-crap: false",
    "bash scripts/require-clang.sh",
]
NO_BLOOD_JOBS = {"model", "test-loop", "gate"}
GATE_RESULT = """[[ "$RESULTS" =~ ^success( success)*$ ]]"""
FORBIDDEN_WORKFLOW = [
    (r"continue-on-error:\s*true", "continue-on-error is not allowed"),
    (r"hashFiles\(", "steps that depend on a file are not allowed"),
    (r"\|\| true", "'|| true' is not allowed"),
    (r"^\s*(?:- )?if:", "conditional steps and jobs are not allowed"),
    (r"\bsecrets\.(?!GITHUB_TOKEN\b)", "only secrets.GITHUB_TOKEN is allowed"),
    (r"macos", "macOS is not tested in CI"),
    (r"matrix", "a matrix changes the check names"),
]


def job_names(text):
    return re.findall(r"^  (\w[\w-]*):[ \t]*$", text.partition("\njobs:\n")[2], re.M)


def job_text(text, job):
    m = re.search(rf"^  {job}:[ \t]*\n(.*?)(?=^  \w[\w-]*:[ \t]*$|\Z)", text, re.M | re.S)
    return m.group(1) if m else ""


def check_workflow(text):
    errors = [f"{CI_PATH}: job {job} is missing" for job in WORKFLOW_JOBS if job not in job_names(text)]
    errors += [f"{CI_PATH}: job {job} is not expected" for job in job_names(text) if job not in WORKFLOW_JOBS]
    errors += [f"{CI_PATH}: missing {line.strip()!r}" for line in WORKFLOW_LINES if line not in text]
    # Only the gate job may have a condition, and it must be "if: always()".
    rest = text.replace(job_text(text, "gate"), re.sub(r"^    if: always\(\)\n", "", job_text(text, "gate"), flags=re.M))
    errors += [f"{CI_PATH}: {message}" for pattern, message in FORBIDDEN_WORKFLOW if re.search(pattern, rest, re.I | re.M)]
    ci = job_text(text, "ci")
    if SHARED_CI not in ci:
        errors.append(f"{CI_PATH}: job ci must call {SHARED_CI}")
    errors += [f"{CI_PATH}: job ci must have {cmd!r}" for cmd in SHARED_COMMANDS if cmd not in ci]
    for job in job_names(text):
        if job in ("ci", "gate"):
            continue
        body = job_text(text, job)
        steps = JOB_STEPS + ([] if job in NO_BLOOD_JOBS else BLOOD_STEPS)
        errors += [f"{CI_PATH}: job {job} must have {step.strip()!r}" for step in steps if step not in body]
        errors += [f"{CI_PATH}: job {job} must run {cmd!r}" for cmd in JOB_COMMANDS.get(job, []) if cmd not in body]
    gate = job_text(text, "gate")
    if "gate" in job_names(text):
        if not re.search(r"^    if: always\(\)$", gate, re.M):
            errors.append(f"{CI_PATH}: job gate must have 'if: always()', or GitHub skips it when a needed job fails")
        needs = re.search(r"^    needs: \[(.*)\]$", gate, re.M)
        listed = [n.strip() for n in needs.group(1).split(",")] if needs else []
        others = [j for j in job_names(text) if j != "gate"]
        if sorted(listed) != sorted(others):
            errors.append(f"{CI_PATH}: job gate needs {listed}, but the other jobs are {others}")
        if GATE_RESULT not in gate:
            errors.append(f"{CI_PATH}: job gate must fail unless every needed job has the result success")
        if re.search(r"^    name:", gate, re.M):
            errors.append(f"{CI_PATH}: job gate must not set a name, or the check name changes")
    return errors


SPEC_MODULES = ["Mailbox", "AskReply", "Supervision", "Stream", "Journal"]
SPEC_FILE = re.compile(r"specs/(\w+)\.tla")
CFG_FILE = re.compile(r"specs/(\w+)(?:\.\w+)?\.cfg")


def check_specs(texts):
    """Each spec has a cfg and a seeded bug that TLC must reject. Deadlock checking stays on."""
    specs = {m.group(1) for f in texts if (m := SPEC_FILE.fullmatch(f))}
    cfgs = {f: m.group(1) for f in texts if (m := CFG_FILE.fullmatch(f))}
    lines = [line for line in texts.get("specs/mutations.txt", "").splitlines() if line.strip() and not line.startswith("#")]
    bugs = [line.split(" :: ") for line in lines]
    rules = [f"specs/{m}.tla: is missing" for m in SPEC_MODULES if m not in specs]
    rules += [f"specs/{m}.tla: has no cfg" for m in sorted(specs - set(cfgs.values()))]
    rules += [f"{f}: has no spec" for f, m in cfgs.items() if m not in specs]
    rules += [f"{f}: deadlock checking must stay on" for f in cfgs if re.search(r"CHECK_DEADLOCK\s+FALSE", texts[f])]
    cfg_names = {Path(f).name for f in cfgs}
    rules += [f"specs/mutations.txt: bad line {line!r}" for line, bug in zip(lines, bugs)
              if len(bug) != 4 or bug[1] not in cfg_names]
    rules += [f"specs/{m}.tla: has no seeded bug in specs/mutations.txt"
              for m in sorted(specs) if m not in {bug[0] for bug in bugs}]
    return rules


def check_readme(text):
    """README must name every CI job, so a new job is not left out of the public check list."""
    return [f"README.md: missing job `{job}`" for job in JOBS if f"`{job}`" not in text]


def check_glossary(text):
    """A term has one row."""
    terms = re.findall(r"^\| ([^|]+) \|", text, re.M)
    return [f"GLOSSARY.md: the term {t!r} has more than one row" for t in sorted({t for t in terms if terms.count(t) > 1})]


PROTECT_CONTEXTS = re.compile(r'"contexts":\s*\[(.*?)\]', re.S)
PROTECT_JOBS = re.compile(r"^for job in ([\w -]+); do$", re.M)
LOOP_JOBS = re.compile(r"^const REQUIRED_CI_JOBS = \[(.*?)\];", re.M | re.S)
PRECOMMIT_STEP = re.compile(r'^step "(\w+)"$', re.M)


def quoted(match):
    return re.findall(r'"([^"]+)"', match.group(1)) if match else None


def check_required_checks(ci_text, protect_text, loop_text, precommit_text):
    """protect-main.sh and the loop must require only the gate job, and precommit must run every check."""
    names = job_names(ci_text)
    errors = [] if "gate" in names else [f"{CI_PATH}: job gate is missing, so there is no required check"]
    protect_jobs = PROTECT_JOBS.search(protect_text)
    found = {
        "scripts/protect-main.sh contexts": quoted(PROTECT_CONTEXTS.search(protect_text)),
        "scripts/protect-main.sh job check": protect_jobs.group(1).split() if protect_jobs else None,
        ".sandcastle/main.mts REQUIRED_CI_JOBS": quoted(LOOP_JOBS.search(loop_text)),
    }
    errors += [f"{name}: {have} is not the required check {REQUIRED} of the workflow" for name, have in found.items() if have != REQUIRED]
    steps = PRECOMMIT_STEP.findall(precommit_text)
    if steps != JOBS:
        errors.append(f"scripts/precommit.sh steps: {steps} are not the checks {JOBS}")
    return errors


def check_test_wiring(names, precommit_text, ci_text):
    """Each Python or Node test in scripts/ must run in scripts/precommit.sh and in CI."""
    return [f"{path}: does not run scripts/{name}" for name in sorted(names)
            for path, text in (("scripts/precommit.sh", precommit_text), (CI_PATH, ci_text)) if f"scripts/{name}" not in text]


PIN_PATTERNS = {
    "workspace.blood": re.compile(r'^\s*toolchain:\s*"([^"]*)"', re.M),
    "scripts/consumers.sh": re.compile(r'^\s*toolchain:\s*"([^"]*)"', re.M),
    ".github/actions/setup-blood/action.yml": re.compile(r"setup-blood@v(\S+)"),
    ".sandcastle/Containerfile": re.compile(r"^ARG BLOOD_VERSION=(\S+)", re.M),
}


def check_version_pins(texts):
    """The workspace, the consumers, the setup action and the container must pin the same Blood version."""
    found = {path: sorted(set(pattern.findall(texts.get(path, "")))) for path, pattern in PIN_PATTERNS.items()}
    errors = [f"{path}: no Blood version pin" for path, pins in found.items() if not pins]
    pins = {pin for values in found.values() for pin in values}
    return errors + ([f"Blood version pins differ: {found}"] if len(pins) > 1 else [])


def check_members(workspace_text, manifests):
    """Each workspace member has a package.blood with caps, and the members are those of the PRD."""
    members = re.findall(r'"([^"]+)"', workspace_text.partition("members:")[2].partition("]")[0])
    errors = [f"workspace.blood: member {m} has no package.blood" for m in members if f"{m}/package.blood" not in manifests]
    return errors + [f"{m}/package.blood: caps are missing" for m in members
                     if m + "/package.blood" in manifests and not re.search(r"^\s*caps:", manifests[m + "/package.blood"], re.M)]


CRAP_MEMBERS = re.compile(r"^MEMBERS=\((.*?)\)", re.M)


def check_package_lists(texts):
    """Each package folder must be in the workspace, in the contract check and in the CRAP gate, so a new package is not skipped."""
    packages = sorted(f[: -len("/package.blood")] for f in texts if re.fullmatch(r"packages/[\w-]+/package\.blood", f))
    lists = {
        "workspace.blood": re.findall(r'"([^"]+)"', texts.get("workspace.blood", "").partition("members:")[2].partition("]")[0]),
        "scripts/check_contracts.py PACKAGES": check_contracts.PACKAGES,
        "scripts/crap.sh MEMBERS": (CRAP_MEMBERS.search(texts.get("scripts/crap.sh", "")) or [None, ""])[1].split(),
    }
    return [f"{name}: does not list {p}" for name, listed in lists.items() for p in packages if p not in listed]


def check_git_deps(texts):
    """A package with a Git dependency needs `blood pkg fetch` in the bench script, or a clean checkout has no receipt."""
    has_git = any(f.endswith("package.blood") and ".Git" in t for f, t in texts.items())
    script = texts.get("scripts/bench.sh", "")
    return ["scripts/bench.sh: must run `blood pkg fetch` because a package has a Git dependency"] if has_git and "blood pkg fetch" not in script else []


def tracked_files():
    out = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                         cwd=ROOT, check=True, stdout=subprocess.PIPE).stdout
    return sorted(f for f in (r.decode() for r in out.split(b"\0")) if f and (ROOT / f).is_file() and not (ROOT / f).is_symlink())


def read(files):
    texts = {}
    for f in files:
        try:
            texts[f] = (ROOT / f).read_text(encoding="utf-8")
        except UnicodeDecodeError:
            pass
    return texts


def main():
    files = tracked_files()
    texts = read(files)
    manifests = {f[: -len("package.blood")]: t for f, t in texts.items() if f.endswith("package.blood")}
    errors = [e for f, t in texts.items() for e in check_text(f, t)]
    errors += [e for f, t in texts.items() if f.endswith(".blood") and f != "workspace.blood" and not f.endswith("package.blood")
               for e in check_blood(f, t, package_of(f, manifests))]
    if "workspace.blood" in texts:
        errors += check_members(texts["workspace.blood"], {d.rstrip("/") + "/package.blood": t for d, t in manifests.items()})
    errors += [f"{f}: is missing" for f in REQUIRED_DOCS if not texts.get(f, "").strip()]
    errors += check_readme(texts.get("README.md", ""))
    errors += check_glossary(texts.get("GLOSSARY.md", ""))
    errors += check_version_pins(texts)
    errors += check_contracts.check(texts)
    errors += check_specs(texts)
    errors += check_git_deps(texts)
    errors += check_package_lists(texts)
    needed = [CI_PATH, "scripts/protect-main.sh", ".sandcastle/main.mts", "scripts/precommit.sh"]
    errors += [f"{f}: is missing" for f in needed if f not in texts]
    if all(f in texts for f in needed):
        errors += check_workflow(texts[CI_PATH])
        errors += check_required_checks(texts[CI_PATH], texts["scripts/protect-main.sh"], texts[".sandcastle/main.mts"], texts["scripts/precommit.sh"])
        tests = {Path(f).name for f in files if re.fullmatch(r"scripts/[\w-]+_test\.py|scripts/[\w-]+-test\.mts", f)}
        errors += check_test_wiring(tests, texts["scripts/precommit.sh"], texts[CI_PATH])
    for e in errors:
        print(e, file=sys.stderr)
    print("repository checks: " + ("FAIL" if errors else "ok"))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
