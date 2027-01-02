#!/usr/bin/env python3
"""Contract checks: docs/contracts.md must list every public signature, and a signature change needs a new ADR."""
import hashlib
import re
from pathlib import Path

PACKAGES = [
    "packages/actors4blood", "packages/actors4blood-testkit", "packages/actors4blood-streams",
    "packages/actors4blood-net", "packages/actors4blood-agents", "packages/actors4blood-derive-reference",
    "packages/actors4blood-persistence", "packages/actors4blood-persistence-sqlite", "bench",
]
SIGNATURE_LOCK = re.compile(r"^Signature set: ([0-9a-f]{64})$", re.M)
ADR = re.compile(r"docs/adr/(\d{4})-[\w-]+\.md")
CONTRACT_ID = re.compile(r"\*\*([A-Z]{3}-\d+)\*\*")
TEST_ID = re.compile(r'^test "contract ([A-Z]{3}-\d+): ', re.M)
TEST_NAME = re.compile(r'^test "([^"]*)"', re.M)
PENDING = re.compile(r"\[pending\]")
STUB_MARKER = re.compile(r"\bNotImplemented\b")
TESTKIT_PENDING_CALLS = [
    "Probe.spawn", "Probe.expect", "Probe.close", "run_until_idle(", "EventLog.take(",
]
PENDING_CALLS = {
    "packages/actors4blood-streams": {
        "STR-2": ["Stream.run"], "STR-3": ["Stream.run"], "STR-8": ["Running.wait"], "STR-9": ["Running.wait"],
        "STR-10": ["Running.cancel"], "STR-11": ["Running.cancel"], "STR-12": ["Running.wait"],
    },
    "packages/actors4blood-derive-reference": {
        "DRV-17": ["Account.snapshot", "Account.restore"],
        "DRV-18": ["Account.encode_event", "Account.decode_event"],
    },
    "packages/actors4blood-persistence": {
        "JRN-1": ["Chain.link"], "JRN-2": ["Chain.verify"], "JRN-3": ["Chain.check", "Chain.verify"], "JRN-4": ["HmacKey.new"],
        "JRN-5": ["RecordLine.encode", "RecordLine.decode"], "JRN-6": ["Digest.parse"], "JRN-7": ["JournalRecord.schema"],
        "JRN-8": ["Chain.verify"], "JRN-9": ["Chain.snapshot", "Chain.check_snapshot"], "JRN-10": ["Chain.link"],
        "PER-2": ["JournalStore.append"], "PER-3": ["JournalStore.read"], "PER-4": ["JournalStore.repair"],
        "PER-5": ["JournalStore.load_snapshot", "JournalStore.save_snapshot"], "PER-6": ["Journal.try_append"],
        "PER-7": ["Journal.try_snapshot", "Journal.try_append"], "PER-8": ["Recovery.run"], "PER-9": ["Persistence.handle"],
        "PER-10": ["Persistence.handle"], "PER-11": ["Persistence.handle"], "PER-12": ["Persistence.handle"],
        "PER-13": ["Persistence.handle", "Journal.try_snapshot"], "PER-15": ["Journal.verify"], "PER-16": ["JournalStore.read"],
        "PER-17": ["Persistence.dead_letter"], "AUD-1": ["AuditEntry.encode"], "AUD-2": ["AuditEntry.decode"],
        "AUD-3": ["Audit.record"], "AUD-4": ["Audit.record"], "AUD-5": ["Audit.run"], "AUD-6": ["AuditEntry.decode"],
        "AUD-7": ["Journal.verify"],
    },
    "packages/actors4blood-persistence-sqlite": {
        "SQL-2": ["JournalStore.append"], "SQL-3": ["JournalStore.append"], "SQL-4": ["JournalStore.repair", "JournalStore.read"],
        "SQL-5": ["JournalStore.load_snapshot", "JournalStore.save_snapshot"], "SQL-6": ["SqliteConfig.check"], "SQL-7": ["SqliteConfig.check"],
    },
    "packages/actors4blood-net": {
        "NET-1": ["Framing.encode"], "NET-2": ["FrameDecoder.feed"], "NET-3": ["FrameDecoder.feed"],
        "NET-4": ["FrameDecoder.feed"], "NET-6": ["Tcp.serve", "Tcp.connect"], "NET-7": ["Tcp.serve"],
        "NET-8": ["Tcp.connect"], "NET-9": ["Tcp.serve"], "NET-10": ["Connection.try_send"],
        "NET-11": ["Tcp.serve"], "NET-12": ["Udp.bind"], "NET-13": ["UdpSocket.try_send_to"],
        "NET-14": ["Udp.bind"],
    },
}
ITEM = re.compile(r"^(?:priv fn |test )", re.M)
PRIV_FN = re.compile(r"^priv fn (\w+)", re.M)
PENDING_TEST = re.compile(r'^test "contract ([A-Z]{3}-\d+):[^"]*\[pending\]"')
PUB_ITEM = re.compile(r"^(?:pub (?:linear |shareable |extern )*(?:fn|struct|enum|trait|service|layer|const|type)\b|impl\b)")
BODY_ITEM = re.compile(r"^(?:pub (?:shareable )?(?:trait|service)\b)")
FENCE = re.compile(r"^```(\w*)\s*$")
SECTION = re.compile(r"^#{2,3} .*`([\w/-]+)`")


def cut_body(text):
    """Cut a header at the body brace. A brace that follows `needs` or `fails` belongs to the header."""
    depth = 0
    for i, c in enumerate(text):
        if c == "{" and not depth and not re.search(r"\b(?:needs|fails)\s*$", text[:i]):
            return text[:i]
        depth += (c == "{") - (c == "}")
    return text


def normalize(text):
    return re.sub(r"\s+", " ", re.sub(r"\(\s+", "(", re.sub(r",\s*\)", ")", text))).strip().removesuffix(";").strip()


def strip_priv_fields(text):
    """Remove each `priv` field and its type. Nested commas in the type stay inside the field."""
    out, i = [], 0
    while True:
        m = re.search(r"\bpriv\s+\w+\s*:", text[i:])
        if not m:
            return "".join(out) + text[i:]
        out.append(text[i:i + m.start()])
        j, depth = i + m.end(), 0
        while j < len(text):
            if text.startswith("->", j):
                j += 2
                continue
            c = text[j]
            if c in "<({[":
                depth += 1
            elif c == "}" and depth == 0:
                break
            elif c in ">)}]" and depth:
                depth -= 1
            elif c == "," and depth == 0:
                break
            j += 1
        i = j


def type_definition(text):
    """A struct or enum with its public fields or variants. The stub marker NotImplemented and priv fields are not part of the contract."""
    return normalize(re.sub(r"\bNotImplemented\b", " ", strip_priv_fields(text).replace(",", " ")))


def span_at(lines, start, opener, closer):
    """The text from a line until the brackets of one kind balance."""
    text, end = lines[start], start
    while text.count(opener) > text.count(closer) and end + 1 < len(lines):
        end += 1
        text += "\n" + lines[end]
    return text, end


def signatures(text):
    """The public signatures of one source text: pub items, impl headers and the operations of traits and services."""
    lines, found, i, owner = text.splitlines(), [], 0, None
    while i < len(lines):
        line = lines[i]
        if PUB_ITEM.match(line):
            if re.match(r"pub (?:linear )?(?:struct|enum)\b", line):
                definition, i = span_at(lines, i, "{", "}")
                found.append(type_definition(definition))
            else:
                header, i = span_at(lines, i, "(", ")")
                found.append(normalize(cut_body(header)))
            owner = found[-1] if BODY_ITEM.match(line) and "}" not in line else None
        elif owner and re.match(r"^\s+fn\s", line):
            found.append(owner + " :: " + normalize(cut_body(span_at(lines, i, "(", ")")[0])))
        elif line.startswith("}"):
            owner = None
        i += 1
    return found


def doc_signatures(doc):
    """The signatures of each package section of contracts.md, from the fenced `blood` blocks."""
    result, package, fence_kind, block = {p: [] for p in PACKAGES}, None, None, []
    for line in doc.splitlines():
        fence = FENCE.match(line)
        if fence and fence_kind is None:
            fence_kind, block = fence.group(1) or "text", []
        elif fence:
            result.setdefault(package, []).extend(signatures("\n".join(block)) if fence_kind == "blood" else [])
            fence_kind = None
        elif fence_kind is not None:
            block.append(line)
        elif (m := SECTION.match(line)) and m.group(1) in PACKAGES:
            package = m.group(1)
    return result


def doc_ids(doc):
    result, package = {p: set() for p in PACKAGES}, None
    for line in doc.splitlines():
        if (m := SECTION.match(line)) and m.group(1) in PACKAGES:
            package = m.group(1)
        if package:
            result[package] |= set(CONTRACT_ID.findall(line))
    return result


def source_files(texts, package):
    return {p: t for p, t in texts.items() if p.startswith(package + "/src/") and p.endswith(".blood")}


def source_signatures(texts, package):
    return [s for p, t in source_files(texts, package).items() if not p.endswith("_tests.blood") for s in signatures(t)]


def signature_set_hash(texts):
    lines = sorted(f"{p}: {s}" for p in PACKAGES for s in source_signatures(texts, p))
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()


def latest_lock(texts):
    """The signature-set hash in the newest ADR that has one, and the ADR path."""
    adrs = sorted((p for p in texts if ADR.fullmatch(p) and SIGNATURE_LOCK.search(texts[p])), key=lambda p: ADR.fullmatch(p).group(1))
    return (SIGNATURE_LOCK.search(texts[adrs[-1]]).group(1), adrs[-1]) if adrs else (None, None)


def check_signatures(texts):
    doc = doc_signatures(texts.get("docs/contracts.md", ""))
    errors = []
    for package in PACKAGES:
        have, want = set(source_signatures(texts, package)), set(doc[package])
        errors += [f"docs/contracts.md: {package}: the public item is not documented: {s}" for s in sorted(have - want)]
        errors += [f"docs/contracts.md: {package}: the documented item is not in the source: {s}" for s in sorted(want - have)]
    return errors


def check_adr(texts):
    """A public signature change needs a new ADR that records the new signature-set hash."""
    current, (locked, path) = signature_set_hash(texts), latest_lock(texts)
    if locked is None:
        return ["docs/adr: no ADR records a 'Signature set: <sha256>' line"]
    return [] if locked == current else [
        f"{path}: signature set {locked} is not the current set {current}. "
        "A public signature changed. Write a new ADR in docs/adr/ with the line 'Signature set: " + current + "'"]


def check_tests(texts):
    errors = []
    for package, ids in doc_ids(texts.get("docs/contracts.md", "")).items():
        files = {p: t for p, t in source_files(texts, package).items() if p.endswith("_contract_tests.blood")}
        named = [i for t in files.values() for i in TEST_ID.findall(t)]
        errors += [f"{package}: no *_contract_tests.blood file"] if not files else []
        errors += [f"{package}: contract {i} has no contract test" for i in sorted(ids - set(named))]
        errors += [f"{package}: contract test {i} names no contract of docs/contracts.md" for i in sorted(set(named) - ids)]
        errors += [f"{package}: contract test {i} is defined twice" for i in sorted({i for i in named if named.count(i) > 1})]
        errors += [f"{p}: test name must start with 'contract <ID>: ': {n}" for p, t in files.items()
                   for n in TEST_NAME.findall(t) if not re.match(r"contract [A-Z]{3}-\d+: ", n)]
        errors += pending_api_errors(package, files)
        errors += pending_stub_errors(package, files)
    return errors


def chunks(text):
    starts = [m.start() for m in ITEM.finditer(text)] + [len(text)]
    return [text[a:b] for a, b in zip(starts, starts[1:])]


def expanded(text, block):
    """The test text plus each priv helper that the test, or a helper, names."""
    fns = {m.group(1): chunk for chunk in chunks(text) if (m := PRIV_FN.match(chunk))}
    seen, out, changed = set(), block, True
    while changed:
        changed = False
        for name, body in fns.items():
            if name not in seen and re.search(rf"\b{name}\b", out):
                seen.add(name)
                out += body
                changed = True
    return out


def pending_api_errors(package, files):
    """A pending test must call the stub of its rule. A check of another stub is not a test of this rule."""
    text = "\n".join(files.values())
    if package == "packages/actors4blood-testkit":
        return [f"{package}: contract tests must call {name.rstrip('(')}"
                for name in TESTKIT_PENDING_CALLS if name not in text]
    calls = PENDING_CALLS.get(package, {})
    errors = []
    for chunk in chunks(text):
        m = PENDING_TEST.match(chunk)
        if not m:
            continue
        body = expanded(text, chunk)
        errors += [f"{package}: pending contract {m.group(1)} must call {name}"
                   for name in calls.get(m.group(1), []) if name not in body]
    return errors


V03_PACKAGES = {"packages/actors4blood-persistence", "packages/actors4blood-persistence-sqlite"}


def pending_stub_errors(package, files):
    """A pending v0.3 test checks that the stub still returns NotImplemented."""
    if package not in V03_PACKAGES:
        return []
    text = "\n".join(files.values())
    return [f"{package}: pending contract {m.group(1)} must check NotImplemented"
            for chunk in chunks(text) if (m := PENDING_TEST.match(chunk)) and "NotImplemented" not in expanded(text, chunk)]


def check_stub_markers(texts):
    """When a package has no pending contract test, its library source must not keep NotImplemented."""
    errors = []
    for package in PACKAGES:
        files = source_files(texts, package)
        tests = "\n".join(t for p, t in files.items() if p.endswith("_contract_tests.blood"))
        if PENDING.search(tests):
            continue
        errors += [f"{p}: NotImplemented stays after the contract tests of {package} are real"
                   for p, t in files.items() if not p.endswith("_tests.blood") and STUB_MARKER.search(t)]
    return errors


def check_agent_undelivered(texts):
    """AGT-8 must test a send to a stopped agent and a send to a full mailbox, not only an unknown name."""
    files = source_files(texts, "packages/actors4blood-agents")
    tests = "\n".join(t for p, t in files.items() if p.endswith("_tests.blood"))
    if not tests or PENDING.search(tests):
        return []
    errors = []
    if "undelivered_from_stopped" not in tests:
        errors.append("packages/actors4blood-agents: AGT-8 must test a send to a stopped agent")
    if "undelivered_from_full" not in tests:
        errors.append("packages/actors4blood-agents: AGT-8 must test a send to a full mailbox")
    return errors


FIXTURES = {"scripts/fixtures/reuse_message.blood": "use_after_move", "scripts/fixtures/move_message_once.blood": None}


def check_fixtures(texts):
    """DRV-10: the compile-failure fixture and its control must exist, and the consumers script must run them and name the error."""
    script = texts.get("scripts/consumers.sh", "")
    doc = texts.get("docs/contracts.md", "")
    errors = [f"{path}: is missing" for path in FIXTURES if path not in texts]
    errors += [f"scripts/consumers.sh: does not run {path}" for path in FIXTURES if Path(path).name not in script]
    errors += [f"scripts/consumers.sh: does not check the error {code}" for code in FIXTURES.values() if code and code not in script]
    errors += ["docs/contracts.md: DRV-10 must name the compiler error use_after_move"
               for code in FIXTURES.values() if code and code not in doc]
    errors += ["docs/contracts.md: DRV-10 names moved_value, but Blood reports use_after_move"] if "moved_value" in doc else []
    reuse = texts.get("scripts/fixtures/reuse_message.blood", "")
    errors += ["scripts/fixtures/reuse_message.blood: must move the same message into dispatch twice"] if reuse.count("dispatch") < 2 else []
    once = texts.get("scripts/fixtures/move_message_once.blood", "")
    errors += ["scripts/fixtures/move_message_once.blood: must move the message into dispatch once"] if once.count("dispatch") != 1 else []
    return errors


REFUSALS = {
    "scripts/fixtures/refuse_not_service.blood": "Actor expects a service",
    "scripts/fixtures/refuse_no_state.blood": "has no state parameter",
    "scripts/fixtures/refuse_state_types.blood": "has a state type that differs",
    "scripts/fixtures/refuse_same_variant.blood": "give the same variant",
    "scripts/fixtures/refuse_name_collision.blood": "collides with service operation",
}
CONTROL = "scripts/fixtures/accept_service.blood"


def check_refusals(texts):
    """DRV-6: each refusal has a fixture and a control, and the consumers script runs each fixture and names the reason."""
    script = texts.get("scripts/consumers.sh", "")
    errors = [f"{path}: is missing" for path in [CONTROL, *REFUSALS] if path not in texts]
    errors += [f"scripts/consumers.sh: does not run {path}" for path in [CONTROL, *REFUSALS] if Path(path).stem not in script]
    errors += [f"scripts/consumers.sh: does not check the reason '{reason}' of {Path(path).stem}"
               for path, reason in REFUSALS.items() if reason not in script]
    errors += [f"{path}: is a fixture that scripts/consumers.sh does not run"
               for path in texts if path.startswith("scripts/fixtures/") and Path(path).stem not in script]
    return errors


DERIVER_OUTPUTS = re.compile(r"@deriver[^(]*[(][^\[]*?outputs\s*:\s*\[(.*?)\]", re.S)
CLIENT_OUTPUT = re.compile(r'"fn (?:[^"]*[.])?(?:tell_|try_tell_|ask_)[^"]*"')


def check_derive_clients(texts):
    """DRV-11 and DRV-13 (ADR 0022): derivers make no clients, and a finished DRV-13 test gets a real Reply."""
    errors = []
    for path, text in texts.items():
        if not path.endswith(".blood"):
            continue
        for m in DERIVER_OUTPUTS.finditer(text):
            for c in CLIENT_OUTPUT.finditer(m.group(1)):
                errors.append(f"{path}: deriver output {c.group(0)} is a typed client. Consumers write clients by hand (DRV-11, ADR 0022)")
    pkg = "packages/actors4blood-derive-reference"
    files = {p: t for p, t in source_files(texts, pkg).items() if p.endswith("_contract_tests.blood")}
    for path, text in files.items():
        for chunk in chunks(text):
            name = TEST_NAME.match(chunk)
            if not name or not name.group(1).startswith("contract DRV-13: ") or PENDING.search(name.group(1)):
                continue
            body = expanded(text, chunk)
            if not re.search(r"Ref[.]ask[^A-Za-z0-9_]", body) or "HoldsReply" not in body:
                errors.append(f"{path}: contract DRV-13 must get a Reply through Ref.ask and check HoldsReply")
    return errors


def check(texts):
    if "docs/contracts.md" not in texts:
        return ["docs/contracts.md: is missing"]
    return (check_signatures(texts) + check_adr(texts) + check_tests(texts)
            + check_stub_markers(texts) + check_agent_undelivered(texts) + check_fixtures(texts)
            + check_refusals(texts) + check_derive_clients(texts))


if __name__ == "__main__":
    import sys
    from check_repo import ROOT, read, tracked_files
    found = read(tracked_files())
    if "--print" in sys.argv:
        print("\n".join(f"{p}: {s}" for p in PACKAGES for s in source_signatures(found, p)))
        print("Signature set:", signature_set_hash(found))
    else:
        problems = check(found)
        print("\n".join(problems), file=sys.stderr)
        sys.exit(1 if problems else 0)
