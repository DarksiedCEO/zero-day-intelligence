# Reviewer input-mode drift at `b8bf003`

Four public deterministic transport attempts ran at commit
`b8bf003269925fe4074ae9a4c07a44c6dd75acb0`, tree
`7256c17c87bcc5da130ef2fb8eba42051ac512c9`. Python 3.12 succeeded
once and failed once; Python 3.14 failed once and succeeded once. Both failures
recorded `mode=0o700` at the read-only input-directory check. The initial
Python 3.14 failure occurred before the scope probe. The serial Python 3.12
failure occurred after a successful scope-probe return but before accepting
its control record or launching the task. Neither published operator success.
Both successes recorded one task, zero model calls and held qualification.

A separate bounded local probe created a directory under this worktree,
changed it to `0o500` and observed `0o700` 0.2 seconds later in the same
process. A comparison under `/private/tmp` stayed at `0o500` for two seconds.
This indicates a workspace-specific permission change; the actor has not been
identified. The capsule correctly fails closed. The strict directory check
has not been relaxed or automatically retried.

`raw.zip` retains the ten reservation, receipt, operator and failure records.
The manifest binds their bytes. Recheck with:

```sh
python3 assurance/reviewer-mode-b8/verify.py
```

This is same-team engineering evidence. It does not establish independent
reviewer isolation, specialist activation or certification.
