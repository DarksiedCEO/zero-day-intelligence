# Five-primitive dispatch inventory

`zero_day.dispatch_inventory.primitive_dispatch_inventory()` reads the installed
source and the exact five-role registry. It hashes each wrapper and controller
source file, checks named AST call sites, and returns `DECLARED` or `UNKNOWN`
for each path. This is a source inventory, not proof that a branch executed.
Every record remains `UNQUALIFIED_LABORATORY`, `UNVERIFIED` activation, and
`HELD` certification.

| Primitive | Wrapper path | Legacy controller | Source preparation | Source completion | Phased controller |
| --- | --- | --- | --- | --- | --- |
| Scout | Isolated worker | In process | Isolated worker | Unknown | Isolated worker |
| Synthesizer | Isolated worker | Isolated worker | Isolated worker | Unknown | Isolated worker |
| Experimenter | In process | In process | Unknown | Unknown | Unknown |
| Adversary | Isolated worker | Isolated worker | Unknown | Isolated worker | Isolated worker |
| Arbiter | In process | In process | Unknown | In process | In process |

`Unknown` includes controller sites for which this closed inventory makes no
claim. It does not imply that a primitive is absent from all indirect paths.
An unreachable call can still appear as `DECLARED`: a bounded Red Team probe
replaced the operative Adversary sandbox call and inserted the same call under
`if False`; the static inventory still saw it. Therefore `DECLARED` is never
an executable dispatch result or a qualification signal.
The source tests remove one isolated launch and one controller call; each
affected path becomes `UNKNOWN`. Missing source also becomes `UNKNOWN`, and a
missing or changed five-role registry raises instead of returning a partial
inventory. A separate runtime exercise and individual specialist qualification
are still needed to establish actual dispatchability. No 26-role activation is
claimed.
