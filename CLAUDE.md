# actors4blood

actors4blood is an actor library for the Blood programming language. It is a public MIT workspace of small packages.

- Read `docs/PRD.md`, `docs/overview.md` and `docs/CODING_STANDARDS.md` before you change code.
- Run `bash scripts/precommit.sh` before each commit.
- Blood is pre-alpha. Use `blood guide <topic>` of the installed Blood 0.0.30 to check syntax and standard library functions.
- Blood has no formatter.
- Write all text in English, ASD-STE100 Simplified Technical English.
- When you fix an agent error, add a check that catches the same class of error as early as possible.
- Coding rules are in `docs/CODING_STANDARDS.md`. In short: functional code, few comments, few lines, only `main` provides real handlers, choices as enums and structs.
- Messages move. Do not copy a message or a buffer unless the design needs a copy.
