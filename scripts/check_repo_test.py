#!/usr/bin/env python3
from pathlib import Path
import unittest

import check_contracts as k
import check_repo as c


def ci_text():
    with open(c.ROOT / c.CI_PATH, encoding="utf-8") as f:
        return f.read()


def repo_text(path):
    with open(c.ROOT / path, encoding="utf-8") as f:
        return f.read()


class BloodRulesTest(unittest.TestCase):
    def test_a_library_file_must_not_provide(self):
        self.assertTrue(c.check_blood("packages/x/src/a.blood", "namespace x\nfn f() { provide { std.sys.Host } { } }\n", "x"))

    def test_main_may_provide(self):
        text = "namespace x\npub fn main() {\n    provide { std.sys.Host } { }\n}\n"
        self.assertEqual(c.check_blood("examples/src/main.blood", text, "x"), [])

    def test_another_function_in_main_blood_must_not_provide(self):
        text = "namespace x\npub fn other() {\n    provide { std.sys.Host } { }\n}\n"
        self.assertTrue(c.check_blood("examples/src/main.blood", text, "x"))

    def test_a_test_must_not_provide_a_real_handler(self):
        self.assertTrue(c.check_blood("a/src/a_tests.blood", "namespace x\ntest \"t\" { provide { std.sys.SystemFs } { } }\n", "x"))

    def test_a_test_may_provide_a_fake_handler(self):
        self.assertEqual(c.check_blood("a/src/a_tests.blood", "namespace x\ntest \"t\" { provide { std.sys.MemFs } { } }\n", "x"), [])

    def test_a_tests_file_must_have_a_test(self):
        empty = "namespace x\npriv fn helper() -> bool { true }\n"
        with_test = "namespace x\ntest \"t\" { assert true }\n"
        self.assertTrue(c.check_blood("a/src/a_tests.blood", empty, "x"))
        self.assertEqual(c.check_blood("a/src/a_tests.blood", with_test, "x"), [])

    def test_a_word_in_a_string_or_comment_is_not_code(self):
        self.assertEqual(c.check_blood("a/src/a.blood", 'namespace x\n// provide std.Unsafe\nfn f() -> str { "provide extern" }\n', "x"), [])

    def test_too_many_comment_lines_fail(self):
        self.assertTrue(c.check_blood("a/src/a.blood", "namespace x\n" + "// c\n" * 4, "x"))

    def test_ffi_fails(self):
        self.assertTrue(c.check_blood("a/src/a.blood", "namespace x\nextern fn f()\n", "x"))

    def test_a_wrong_namespace_fails(self):
        self.assertTrue(c.check_blood("a/src/a.blood", "namespace y\n", "x"))

    def test_a_busy_probe_box_must_not_share_the_invalid_path(self):
        path = "packages/actors4blood-testkit/src/probe.blood"
        busy = "namespace actors4blood_testkit\nfn f() { match x { .Busy | .Invalid => false } }\n"
        retry = "namespace actors4blood_testkit\nfn f() { match x { .Busy => { }, .Invalid => false } }\n"
        self.assertTrue(c.check_blood(path, busy, "actors4blood_testkit"))
        self.assertEqual(c.check_blood(path, retry, "actors4blood_testkit"), [])

    def test_a_busy_stream_box_must_not_share_the_invalid_path(self):
        path = "packages/actors4blood-streams/src/landing.blood"
        busy = "namespace actors4blood_streams\nfn f() { match x { .Busy | .Invalid => () } }\n"
        retry = "namespace actors4blood_streams\nfn f() { match x { .Busy => { }, .Invalid => () } }\n"
        self.assertTrue(c.check_blood(path, busy, "actors4blood_streams"))
        self.assertEqual(c.check_blood(path, retry, "actors4blood_streams"), [])

    def test_a_probe_box_must_be_shared(self):
        path = "packages/actors4blood-testkit/src/probe.blood"
        local = "namespace actors4blood_testkit\nfn f() { let _ = std.hot.try_box_new<u64>(1) }\n"
        shared = "namespace actors4blood_testkit\nfn f() { let _ = std.hot.try_box_new_shared<u64>(1) }\n"
        self.assertTrue(c.check_blood(path, local, "actors4blood_testkit"))
        self.assertEqual(c.check_blood(path, shared, "actors4blood_testkit"), [])

    def test_a_stream_box_must_be_shared(self):
        path = "packages/actors4blood-streams/src/run.blood"
        local = "namespace actors4blood_streams\nfn f() { let _ = std.hot.try_box_new<u64>(1) }\n"
        shared = "namespace actors4blood_streams\nfn f() { let _ = std.hot.try_box_new_shared<u64>(1) }\n"
        self.assertTrue(c.check_blood(path, local, "actors4blood_streams"))
        self.assertEqual(c.check_blood(path, shared, "actors4blood_streams"), [])

    def test_the_package_of_a_file_is_the_nearest_manifest(self):
        manifests = {"a/": 'Package { name: "outer" }', "a/b/": 'Package {\n    name: "inner"\n}'}
        self.assertEqual(c.package_of("a/b/src/x.blood", manifests), "inner")
        self.assertIsNone(c.package_of("z/x.blood", manifests))


class TextRulesTest(unittest.TestCase):
    fake_pat = "_".join(["github", "pat", "11AAAAAAA0abcdefghijklmnopqrstuv"])

    def test_a_token_fails(self):
        self.assertTrue(c.check_text("a.md", "key " + self.fake_pat))

    def test_an_email_fails_but_an_example_address_passes(self):
        self.assertTrue(c.check_text("a.md", "person" + "@corp.io"))
        self.assertEqual(c.check_text("a.md", "person" + "@example.invalid"), [])

    def test_a_tracked_secret_file_fails_but_the_example_file_passes(self):
        self.assertTrue(c.check_text(".sandcastle/.env", "x"))
        self.assertEqual(c.check_text(".sandcastle/.env.example", "x"), [])

    def test_a_git_dependency_needs_a_fetch_in_the_bench_script(self):
        git = {"bench/package.blood": 'Dep { source: .Git { url: "u" } }'}
        self.assertTrue(c.check_git_deps({**git, "scripts/bench.sh": "blood bench bench\n"}))
        self.assertEqual(c.check_git_deps({**git, "scripts/bench.sh": "blood pkg fetch\nblood bench\n"}), [])
        self.assertEqual(c.check_git_deps({"a/package.blood": "Package {}", "scripts/bench.sh": ""}), [])

    def test_a_home_directory_of_a_person_fails(self):
        self.assertTrue(c.check_text("a.md", "/home/" + "alice/project/"))


class WorkflowTest(unittest.TestCase):
    def test_a_complete_workflow_passes(self):
        self.assertEqual(c.check_workflow(ci_text()), [])

    def test_a_missing_job_fails(self):
        self.assertTrue(c.check_workflow(ci_text().replace("  bench:\n", "  other:\n")))

    def test_a_skipped_step_fails(self):
        self.assertTrue(c.check_workflow(ci_text() + "      - if: false\n"))
        self.assertTrue(c.check_workflow(ci_text() + "      - run: exit 1 || true\n"))

    def test_the_model_job_needs_no_blood_steps_but_needs_the_model_script(self):
        model = "  model:\n    runs-on: ubuntu-24.04\n    steps:\n      - uses: actions/checkout@v7\n"

        def with_model(extra):
            text = ci_text()
            return text.replace("  model:\n" + c.job_text(text, "model"), model + extra)

        self.assertEqual(c.check_workflow(with_model("      - run: bash scripts/install-model-tools.sh d\n      - run: bash scripts/model.sh\n")), [])
        self.assertTrue(c.check_workflow(with_model("      - run: bash scripts/install-model-tools.sh d\n")))

    def test_a_missing_command_fails(self):
        self.assertTrue(c.check_workflow(ci_text().replace("scripts/consumers.sh", "true")))

    def test_the_gate_needs_every_other_job(self):
        ci = ci_text()
        self.assertTrue(c.check_workflow(ci.replace("needs: [ci, test-loop, crap, bench, consumers, model]", "needs: [ci, crap]")))
        self.assertTrue(c.check_workflow(ci.replace("    if: always()\n", "")))
        self.assertTrue(c.check_workflow(ci.replace("  gate:\n", "  gate:\n    name: all\n")))

    def test_the_required_check_lists_must_agree_with_the_workflow(self):
        """Shift left: the lists in protect-main.sh and in the loop must be the required check gate."""
        ci = ci_text()
        protect, loop, precommit = (repo_text(p) for p in ["scripts/protect-main.sh", ".sandcastle/main.mts", "scripts/precommit.sh"])
        self.assertEqual(c.check_required_checks(ci, protect, loop, precommit), [])
        old = '"check", "lint", "test", "build", "crap", "bench", "consumers", "model"'
        self.assertTrue(c.check_required_checks(ci, protect.replace('"contexts": ["gate"]', '"contexts": [' + old + "]"), loop, precommit))
        self.assertTrue(c.check_required_checks(ci, protect.replace("for job in gate;", "for job in check lint;"), loop, precommit))
        self.assertTrue(c.check_required_checks(ci, protect, loop.replace('const REQUIRED_CI_JOBS = ["gate"];', "const REQUIRED_CI_JOBS = [" + old + "];"), precommit))
        self.assertTrue(c.check_required_checks(ci.replace("  gate:\n", "  all:\n"), protect, loop, precommit))
        self.assertTrue(c.check_required_checks(ci, protect, loop, precommit.replace('step "bench"', 'step "other"')))

    def test_a_test_must_run_in_precommit_and_in_ci(self):
        self.assertEqual(c.check_test_wiring({"a_test.py"}, "python3 scripts/a_test.py", "run: python3 scripts/a_test.py"), [])
        self.assertEqual(len(c.check_test_wiring({"a_test.py"}, "", "run: python3 scripts/a_test.py")), 1)


class PackageListsTest(unittest.TestCase):
    texts = {
        "packages/actors4blood/package.blood": "", "packages/actors4blood-streams/package.blood": "",
        "workspace.blood": 'Workspace { members: ["packages/actors4blood", "packages/actors4blood-streams"] }',
        "scripts/crap.sh": "MEMBERS=(packages/actors4blood packages/actors4blood-streams bench)\n",
    }

    def test_a_package_in_every_list_passes(self):
        original, c.check_contracts.PACKAGES = c.check_contracts.PACKAGES, ["packages/actors4blood", "packages/actors4blood-streams"]
        try:
            self.assertEqual(c.check_package_lists(self.texts), [])
            self.assertEqual(len(c.check_package_lists({**self.texts, "scripts/crap.sh": "MEMBERS=(packages/actors4blood)\n"})), 1)
            self.assertEqual(len(c.check_package_lists({**self.texts, "workspace.blood": 'Workspace { members: ["packages/actors4blood"] }'})), 1)
            self.assertEqual(len(c.check_package_lists({**self.texts, "packages/actors4blood-x/package.blood": ""})), 3)
        finally:
            c.check_contracts.PACKAGES = original


class SpecsTest(unittest.TestCase):
    texts = {"specs/" + f: "" for f in ["Mailbox.tla", "Mailbox.cfg", "AskReply.tla", "AskReply.cfg", "Supervision.tla", "Supervision.a.cfg", "Stream.tla", "Stream.cfg", "Journal.tla", "Journal.tamper.cfg"]}
    texts["specs/mutations.txt"] = "# c\n" + "".join(f"{m} :: {m}.cfg :: s/a/b/ :: x\n" for m in ["Mailbox", "AskReply", "Stream"]) \
        + "Journal :: Journal.tamper.cfg :: s/a/b/ :: x\n" \
        + "Supervision :: Supervision.a.cfg :: s/a/b/ :: x\n"

    def test_complete_specs_pass(self):
        self.assertEqual(c.check_specs(self.texts), [])

    def test_a_missing_spec_fails(self):
        self.assertTrue(c.check_specs({k: v for k, v in self.texts.items() if not k.startswith("specs/Mailbox")}))

    def test_a_spec_without_cfg_fails(self):
        self.assertTrue(c.check_specs({k: v for k, v in self.texts.items() if k != "specs/AskReply.cfg"}))

    def test_a_cfg_without_spec_fails(self):
        self.assertTrue(c.check_specs({**self.texts, "specs/Other.cfg": ""}))

    def test_a_spec_without_seeded_bug_fails(self):
        self.assertTrue(c.check_specs({**self.texts, "specs/mutations.txt": "Mailbox :: Mailbox.cfg :: s/a/b/ :: x\n"}))

    def test_a_bad_seeded_bug_line_fails(self):
        self.assertTrue(c.check_specs({**self.texts, "specs/mutations.txt": self.texts["specs/mutations.txt"] + "Mailbox :: none.cfg :: s/a/b/ :: x\n"}))
        self.assertTrue(c.check_specs({**self.texts, "specs/mutations.txt": self.texts["specs/mutations.txt"] + "Mailbox\n"}))

    def test_switching_off_the_deadlock_check_fails(self):
        self.assertTrue(c.check_specs({**self.texts, "specs/Mailbox.cfg": "CHECK_DEADLOCK FALSE\n"}))


class ReadmeTest(unittest.TestCase):
    def test_readme_must_name_every_job(self):
        named = " ".join(f"`{job}`" for job in c.JOBS)
        self.assertEqual(c.check_readme(named), [])
        self.assertTrue(c.check_readme(named.replace("`model`", "`consumers`")))


class GlossaryTest(unittest.TestCase):
    def test_a_term_has_one_row(self):
        row = "| Actor | A unit. |\n"
        self.assertEqual(c.check_glossary("| Term | Meaning |\n|---|---|\n" + row), [])
        self.assertTrue(c.check_glossary(row + row))


class PinsTest(unittest.TestCase):
    texts = {
        "workspace.blood": 'toolchain: "0.0.30"', "scripts/consumers.sh": 'toolchain: "0.0.30"',
        ".github/actions/setup-blood/action.yml": "setup-blood@v0.0.30", ".sandcastle/Containerfile": "ARG BLOOD_VERSION=0.0.30\n",
    }

    def test_equal_pins_pass(self):
        self.assertEqual(c.check_version_pins(self.texts), [])

    def test_a_different_pin_fails(self):
        self.assertTrue(c.check_version_pins({**self.texts, "workspace.blood": 'toolchain: "0.0.31"'}))

    def test_a_missing_pin_fails(self):
        self.assertTrue(c.check_version_pins({k: v for k, v in self.texts.items() if k != "scripts/consumers.sh"}))


class MembersTest(unittest.TestCase):
    def test_a_member_needs_a_manifest_with_caps(self):
        ws = 'Workspace {\n    members: ["a", "b"]\n}\n'
        self.assertEqual(c.check_members(ws, {"a/package.blood": "caps: []", "b/package.blood": "caps: [.Stdio]"}), [])
        self.assertEqual(len(c.check_members(ws, {"a/package.blood": "caps: []"})), 1)
        self.assertEqual(len(c.check_members(ws, {"a/package.blood": "caps: []", "b/package.blood": "name"})), 1)


SRC = ("namespace a\n\npub enum E { A, NotImplemented }\n\npub struct S<T> { priv id: u64, n: u64 }\n\n"
       "pub fn S.f<T>(\n    move x: T,\n    n: u64,\n) -> u64 needs { X } fails { E } {\n    1\n}\n\n"
       "priv fn hidden() -> u64 { 1 }\n\npub trait C<M> {\n    fn g(c: Self) -> u64\n}\n")
DOC_BLOCK = ("```blood\npub enum E { A }\npub struct S<T> { n: u64 }\npub fn S.f<T>(move x: T, n: u64) -> u64 needs { X } fails { E }\n"
             "pub trait C<M> {\n    fn g(c: Self) -> u64\n}\n```\n")


def contract_texts(doc_block=DOC_BLOCK, doc_ids="- **AAA-1** rule\n", tests='test "contract AAA-1: rule" { }\n'):
    doc = f"## 3. Package `packages/p`\n\n{doc_block}\n{doc_ids}"
    return {"docs/contracts.md": doc, "packages/p/src/a.blood": SRC, "packages/p/src/p_contract_tests.blood": tests}


class ContractsTest(unittest.TestCase):
    def setUp(self):
        self.packages, k.PACKAGES = k.PACKAGES, ["packages/p"]

    def tearDown(self):
        k.PACKAGES = self.packages

    def test_signatures_cut_the_body_and_skip_private_items_fields_and_the_marker(self):
        self.assertEqual(k.signatures(SRC), [
            "pub enum E { A }", "pub struct S<T> { n: u64 }",
            "pub fn S.f<T>(move x: T, n: u64) -> u64 needs { X } fails { E }", "pub trait C<M>", "pub trait C<M> :: fn g(c: Self) -> u64"])

    def test_a_priv_field_with_a_function_type_is_not_part_of_the_signature(self):
        src = "pub struct S { priv handle: fn(move u64, move u64) -> u64, n: u64 }\n"
        self.assertEqual(k.signatures(src), ["pub struct S { n: u64 }"])

    def test_a_documented_source_passes(self):
        self.assertEqual(k.check_signatures(contract_texts()), [])

    def test_an_undocumented_public_item_fails(self):
        self.assertTrue(k.check_signatures(contract_texts(DOC_BLOCK.replace("pub fn S.f<T>(move x: T, n: u64)", "pub fn S.f<T>(x: T, n: u64)"))))

    def test_a_changed_public_field_fails(self):
        self.assertTrue(k.check_signatures(contract_texts(DOC_BLOCK.replace("n: u64 }", "n: u32 }"))))

    def test_a_signature_change_needs_a_new_adr(self):
        texts = contract_texts()
        locked = {**texts, "docs/adr/0003-a.md": f"Signature set: {k.signature_set_hash(texts)}\n"}
        self.assertEqual(k.check_adr(locked), [])
        changed = {**locked, "packages/p/src/a.blood": SRC.replace("n: u64,\n)", "n: u32,\n)")}
        self.assertTrue(k.check_adr(changed))
        renewed = {**changed, "docs/adr/0004-b.md": f"Signature set: {k.signature_set_hash(changed)}\n"}
        self.assertEqual(k.check_adr(renewed), [])
        self.assertTrue(k.check_adr(texts))

    def test_every_rule_needs_a_contract_test_and_every_test_a_rule(self):
        self.assertEqual(k.check_tests(contract_texts()), [])
        self.assertTrue(k.check_tests(contract_texts(tests="")))
        self.assertTrue(k.check_tests(contract_texts(tests='test "contract AAA-1: a" { }\ntest "contract AAA-2: b" { }\n')))
        self.assertTrue(k.check_tests(contract_texts(tests='test "contract AAA-1: a" { }\ntest "other" { }\n')))
        self.assertTrue(k.check_tests(contract_texts(tests='test "contract AAA-1: a" { }\ntest "contract AAA-1: b" { }\n')))

    def test_a_pending_v03_test_must_check_not_implemented(self):
        k.PACKAGES = ["packages/actors4blood-persistence"]
        doc = "## 13. Package `packages/actors4blood-persistence`\n\n- **PER-17** rule\n"
        path = "packages/actors4blood-persistence/src/persistence_contract_tests.blood"
        pending = 'test "contract PER-17: rule [pending]" { Persistence.dead_letter() }\n'
        stub = 'test "contract PER-17: rule [pending]" { Persistence.dead_letter(); assert Persistence.handle() is .Err(.NotImplemented) }\n'
        self.assertTrue(k.check_tests({"docs/contracts.md": doc, path: pending}))
        self.assertEqual(k.check_tests({"docs/contracts.md": doc, path: stub}), [])

    def test_a_pending_v02_test_must_call_the_stub_of_its_rule(self):
        k.PACKAGES = ["packages/actors4blood-streams"]
        doc = "## 7. Package `packages/actors4blood-streams`\n\n- **STR-8** rule\n"
        other = (
            "priv fn run_is_pending() -> bool { Stream.run() }\n"
            'test "contract STR-8: rule [pending]" { assert run_is_pending() }\n'
        )
        wait = other.replace("assert run_is_pending()", "assert Running.wait()")
        path = "packages/actors4blood-streams/src/streams_contract_tests.blood"
        self.assertTrue(k.check_tests({"docs/contracts.md": doc, path: other}))
        self.assertEqual(k.check_tests({"docs/contracts.md": doc, path: wait}), [])

    def test_testkit_contract_tests_must_call_the_testkit_api(self):
        k.PACKAGES = ["packages/actors4blood-testkit"]
        texts = {
            "docs/contracts.md": "## 4. Package `packages/actors4blood-testkit`\n\n- **TKT-1** rule\n",
            "packages/actors4blood-testkit/src/testkit_contract_tests.blood":
                'test "contract TKT-1: rule [pending]" { assert true }\n',
        }
        self.assertTrue(k.check_tests(texts))
        texts["packages/actors4blood-testkit/src/testkit_contract_tests.blood"] = (
            'test "contract TKT-1: rule [pending]" {\n'
            "    Probe.spawn(mut sys)\n    Probe.expect(mut p, 1)\n    Probe.close(move p)\n"
            "    run_until_idle(mut sys)\n    EventLog.take()\n}\n")
        self.assertEqual(k.check_tests(texts), [])

    def test_agt8_must_cover_stopped_and_full_delivery(self):
        pending = {
            "packages/actors4blood-agents/src/agents_contract_tests.blood":
                'test "contract AGT-8: rule [pending]" { }\n',
        }
        self.assertEqual(k.check_agent_undelivered(pending), [])
        unknown_only = {
            "packages/actors4blood-agents/src/agents_contract_tests.blood":
                'test "contract AGT-8: rule" { assert undelivered_comes_first() }\n',
        }
        self.assertEqual(len(k.check_agent_undelivered(unknown_only)), 2)
        covered = {
            "packages/actors4blood-agents/src/agents_contract_tests.blood":
                "priv fn undelivered_from_stopped() -> bool { true }\n"
                'test "contract AGT-8: rule" { assert undelivered_from_stopped() }\n',
            "packages/actors4blood-agents/src/agents_tests.blood":
                "priv fn undelivered_from_full() -> bool { true }\n"
                'test "full" { assert undelivered_from_full() }\n',
        }
        self.assertEqual(k.check_agent_undelivered(covered), [])

    def test_a_real_contract_test_refuses_the_stub_marker(self):
        leftover = contract_texts()
        self.assertTrue(k.check_stub_markers(leftover))
        pending = {**leftover, "packages/p/src/p_contract_tests.blood": 'test "contract AAA-1: rule [pending]" { }\n'}
        self.assertEqual(k.check_stub_markers(pending), [])
        done = {**leftover, "packages/p/src/a.blood": SRC.replace(", NotImplemented", "")}
        self.assertEqual(k.check_stub_markers(done), [])


class FixturesTest(unittest.TestCase):
    def test_the_reuse_fixture_must_exist_and_run_in_the_consumers_script(self):
        full = {
            "scripts/fixtures/reuse_message.blood": "dispatch dispatch",
            "scripts/fixtures/move_message_once.blood": "dispatch",
            "scripts/consumers.sh": "reuse_message.blood move_message_once.blood use_after_move",
            "docs/contracts.md": "DRV-10 use_after_move",
        }
        self.assertEqual(k.check_fixtures(full), [])
        self.assertTrue(k.check_fixtures({**full, "scripts/consumers.sh": "move_message_once.blood use_after_move"}))
        self.assertTrue(k.check_fixtures({**full, "scripts/consumers.sh": "reuse_message.blood move_message_once.blood"}))
        self.assertTrue(k.check_fixtures({"scripts/consumers.sh": full["scripts/consumers.sh"]}))
        self.assertTrue(k.check_fixtures({**full, "docs/contracts.md": "DRV-10 moved_value"}))
        self.assertTrue(k.check_fixtures({**full, "scripts/fixtures/reuse_message.blood": "dispatch"}))

    def test_the_repository_runs_its_fixtures(self):
        texts = {f: repo_text(f) for f in [*k.FIXTURES, "scripts/consumers.sh", "docs/contracts.md"]}
        self.assertEqual(k.check_fixtures(texts), [])

    def test_each_refusal_fixture_must_run_and_name_its_reason(self):
        script = " ".join(Path(p).stem + " " + r for p, r in k.REFUSALS.items()) + " accept_service"
        names = [*k.REFUSALS, k.CONTROL]
        full = {**{p: "" for p in names}, "scripts/consumers.sh": script}
        full["scripts/consumers.sh"] += " " + " ".join(Path(p).name for p in names)
        self.assertEqual(k.check_refusals(full), [])
        self.assertTrue(k.check_refusals({**full, "scripts/consumers.sh": "accept_service"}))
        self.assertTrue(k.check_refusals({**full, "scripts/fixtures/refuse_extra.blood": ""}))
        missing = dict(full)
        del missing[k.CONTROL]
        self.assertTrue(k.check_refusals(missing))

    def test_the_repository_runs_its_refusal_fixtures(self):
        texts = {f: repo_text(f) for f in [*k.REFUSALS, k.CONTROL, "scripts/consumers.sh"]}
        self.assertEqual(k.check_refusals(texts), [])

    def test_a_pending_derive_test_must_call_the_stub_of_its_rule(self):
        pkg = "packages/actors4blood-derive-reference"
        bad = {f"{pkg}/src/x_contract_tests.blood": 'test "contract DRV-17: rule [pending]" { assert true }\n'}
        self.assertEqual(len(k.pending_api_errors(pkg, bad)), 2)
        good = {f"{pkg}/src/x_contract_tests.blood":
                'test "contract DRV-17: rule [pending]" { assert Account.snapshot(1) and Account.restore(2) }\n'}
        self.assertEqual(k.pending_api_errors(pkg, good), [])


class StubRulesTest(unittest.TestCase):
    def test_library_code_must_not_panic_or_trap(self):
        for body in ["assert x", "panic(1)", "todo()", "x.unwrap()", "unreachable()"]:
            self.assertTrue(c.check_blood("packages/x/src/a.blood", f"namespace x\nfn f() {{ {body} }}\n", "x"), body)

    def test_a_test_and_a_word_in_a_string_may_assert(self):
        self.assertEqual(c.check_blood("packages/x/src/a_tests.blood", 'namespace x\ntest "t" { assert 1 == 1 }\n', "x"), [])
        self.assertEqual(c.check_blood("packages/x/src/a.blood", 'namespace x\nfn f() -> str { "assert" }\n', "x"), [])


class HandwrittenClientsTest(unittest.TestCase):
    def test_a_deriver_must_not_generate_typed_clients(self):
        path = "packages/actors4blood/src/derive_actor.blood"
        for name in ["tell_{op}", "try_tell_{op}", "ask_{op}", "ask_get"]:
            text = "@deriver(derive_actor, outputs: [@@" + '"fn {T}.dispatch", "fn {T}.' + name + '"],@@    uses: [actors4blood.Ref])@@'
            self.assertTrue(k.check_derive_clients({path: text.replace("@@", chr(10))}), name)

    def test_a_deriver_may_generate_json_and_a_consumer_may_write_clients(self):
        texts = {
            "packages/actors4blood/src/derive_actor.blood":
                '@deriver(derive_actor, outputs: ["enum {T}.Msg", "fn {T}.Msg.encode", "fn {T}.Msg.decode"])',
            "packages/actors4blood-derive-reference/src/counter.blood":
                "pub fn Counter.tell_add() -> () { }",
        }
        self.assertEqual(k.check_derive_clients(texts), [])

    def test_a_finished_drv13_test_gets_a_reply(self):
        path = "packages/actors4blood-derive-reference/src/derive_contract_tests.blood"
        bad = 'test "contract DRV-13: rule" { assert holds is .HoldsReply { .. } }'
        self.assertTrue(k.check_derive_clients({path: bad}))
        good = [
            "priv fn ask(r: R) -> () { let _ = actors4blood.Ref.ask<M, u64>(r, make, 0) }",
            'test "contract DRV-13: rule" { ask(r)',
            " assert holds is .HoldsReply { .. } }",
        ]
        self.assertEqual(k.check_derive_clients({path: chr(10).join(good)}), [])
        pending = 'test "contract DRV-13: rule [pending]" { assert true }'
        self.assertEqual(k.check_derive_clients({path: pending}), [])


if __name__ == "__main__":
    unittest.main()
