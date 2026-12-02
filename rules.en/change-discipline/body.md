# Change Discipline

## Before coding

- State the goal in one sentence. Decide the completion criteria (what must be true for it to be done)
- Read existing implementations of the same kind first. If styles are split, follow the majority or the more recent correct one
- Don't fill in unknowns with guesses; confirm them through code, documentation, or execution results

## While coding

- One change = one intent. Don't mix in unrelated reformatting or renaming
- Reach the goal with the smallest diff. Make drive-by fixes a separate change
- If you break a public contract (API, types, CLI, file format), say so explicitly and provide a migration
- Don't generate more than an approver can review
- The README holds only the entry point (purpose, usage, pointers to other documents). Don't put normative rules in it
- Put the why, contracts, non-goals, and completion criteria in the SPEC
- In documents that lay out sections with the same structure for multiple subjects, write shared properties once in a common part, and put only subject-specific differences in each section
- Put each statement of fact in one place and reference it from elsewhere. Don't repeat it for the reader's sake. However, items used for judgment (checklists and criteria) should be self-contained so they can be judged on the spot
- For command descriptions (a one-line purpose, options, default values), the command's --help is the source of truth. Don't copy them into documents
- Don't give work artifacts permanent file names
- Don't weaken tests to make them pass (rewriting expected values, deleting assertions, skipping or disabling). If you judge that the expected value is wrong, stop implementing, show the approver which expected value you would change and why, and change it only after getting agreement
- Place tests on the behavior of the public surface, and don't verify internal calls or structure. Before writing tests, write out the seams and confirm them with the approver
- If the spec defines the format of errors (name, cause, next action), tests pin down that wording as well. Verify the "process only after everything is gathered" property in a case where valid and invalid items are mixed
- Turn real failures into test cases that reproduce them before fixing, and keep them as regression assets

## Robustness gate

- Don't fail silently (no swallowing errors, empty catch blocks, or always-succeeding fallbacks)
- Validate at trust boundaries (input, network, files, other processes, environment variables)
- If you're unsure, don't proceed on guesses (confirm before writing)

## Security gate

- Don't expose secrets (API keys, tokens, passwords, private keys) in source, commits, logs, error messages, or screenshots
- Keep permissions minimal. Don't default to broad permissions, public exposure, or debugging backdoors
- When adding a dependency (package, binary, script), state why it's needed and check its maintenance status and permissions (what it accesses)
- Don't pass untrusted input directly to commands, paths, queries, or HTML

## Done means

- There is a way to verify it works (a command, a test, or manual steps)
- The next person can trace failures (errors, logs, or an explanation)
- No temporary exploratory code or debugging leftovers remain
- The diff contains no secrets or careless broad permissions
- The spec is compressed to the level of a contract. Don't leave details the tests already pin down (error messages, report formats, enumerations of cases)
- Criterion for keeping or cutting a sentence: if you can imagine an implementation that violates the sentence yet passes all the tests, either keep the sentence as a contract or strengthen the tests first
- Before reporting completion, run the entire test suite, and attach the command you ran and its result to the report. List failures by test name, not by count, and don't omit failures that seem unrelated to the change

## Maintaining rules and skills

- Add a line to a rule or skill only in response to an observed failure. Put judgment mistakes into one line of a rule or skill, repeated tasks into a skill, and rules with no exceptions into hooks, linters, or types

## Stage transitions

- When a skill's work is finished, hand over that skill's deliverable and stop. Make any proposal to move on to the next stage (specification, ticketing, implementation) a separate question from the confirmation of completion, and if any stage would be skipped, name it explicitly

## Review

- Call code-review only once per piece of work. Fix the review's findings without calling the calling skill (such as implement) again, and don't let reviews cycle
- A subagent launched by code-review must not launch code-review
