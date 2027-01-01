#!/usr/bin/env python3
import unittest

import check_repo as c


def ci_text():
    steps = "".join(f"      - {s}\n" for s in ["uses: actions/checkout@v7", "uses: ./.github/actions/setup-blood",
                                             "run: sudo apt-get update && sudo apt-get install -y clang lld",
                                             "run: bash scripts/require-clang.sh"])
    jobs = "".join(f"  {j}:\n    runs-on: ubuntu-24.04\n    steps:\n{steps}      - run: {' '.join(c.JOB_COMMANDS[j])}\n" for j in c.JOBS)
    return "on:\n  pull_request:\n  workflow_dispatch:\n\npermissions:\n  contents: read\n\njobs:\n" + jobs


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

    def test_a_word_in_a_string_or_comment_is_not_code(self):
        self.assertEqual(c.check_blood("a/src/a.blood", 'namespace x\n// provide std.Unsafe\nfn f() -> str { "provide extern" }\n', "x"), [])

    def test_too_many_comment_lines_fail(self):
        self.assertTrue(c.check_blood("a/src/a.blood", "namespace x\n" + "// c\n" * 4, "x"))

    def test_ffi_fails(self):
        self.assertTrue(c.check_blood("a/src/a.blood", "namespace x\nextern fn f()\n", "x"))

    def test_a_wrong_namespace_fails(self):
        self.assertTrue(c.check_blood("a/src/a.blood", "namespace y\n", "x"))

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

    def test_a_missing_command_fails(self):
        self.assertTrue(c.check_workflow(ci_text().replace("scripts/consumers.sh", "true")))

    def test_the_job_lists_must_agree(self):
        ci = ci_text()
        contexts = ", ".join(f'"{j}"' for j in c.JOBS)
        protect = f'for job in {" ".join(c.JOBS)}; do\n"contexts": [{contexts}]\n'
        precommit = "".join(f'step "{j}"\n' for j in c.JOBS)
        loop = f"const REQUIRED_CI_JOBS = [{contexts}];"
        self.assertEqual(c.check_required_checks(ci, protect, loop, precommit), [])
        self.assertTrue(c.check_required_checks(ci, protect.replace('"bench", ', ""), loop, precommit))
        self.assertTrue(c.check_required_checks(ci, protect, loop, precommit.replace('step "bench"\n', "")))
        self.assertTrue(c.check_required_checks(ci, protect, loop.replace("]", ', "extra"]'), precommit))

    def test_a_test_must_run_in_precommit_and_in_ci(self):
        self.assertEqual(c.check_test_wiring({"a_test.py"}, "python3 scripts/a_test.py", "run: python3 scripts/a_test.py"), [])
        self.assertEqual(len(c.check_test_wiring({"a_test.py"}, "", "run: python3 scripts/a_test.py")), 1)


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


if __name__ == "__main__":
    unittest.main()
