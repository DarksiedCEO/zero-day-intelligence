# Private staging reviewer transport at `634aaf8`

At commit `634aaf8fe167346a2b4d2115b0f7132e06f6859b`, tree
`622cf0837846875f5c069734d3de02dc216cbf53`, four source-bound public
synthetic transport canaries completed: fixtures A and B on Python 3.12.14
and 3.14.4. Each published an operator record with nine passing native
startup controls, eight passing task-scope controls, one fixed worker task,
zero model calls and `reviewer_activation: UNVERIFIED`. The staged inputs were
read-only under fresh `/private/tmp` roots. The operator removed those roots
after each attempt. No AEGIS specialist was activated.

The packet also retains the immediately preceding fail-closed attempt at
`0ae86f6`, in which the worktree's input directory changed to mode `0o700`
before the scope probe. No task ran on that attempt. The raw reservation,
receipt and operator records for the four completed attempts and the prior
failure record are in `raw.zip`. `manifest.json` binds their exact bytes.

```sh
.venv/bin/python assurance/reviewer-staging-634/verify.py
.venv/bin/python assurance/reviewer-staging-634/negative.py
```

The negative control first requires an untouched copied packet to pass, then
rejects altered manifest and archive bytes. These are same-team deterministic
transport observations. Protected calibration answer custody, qualified Crew
and Red Team dispatch, independent reviewer identity and certification remain
**HELD**.
