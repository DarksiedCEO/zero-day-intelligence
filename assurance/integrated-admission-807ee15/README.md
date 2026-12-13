# Two-admission synthetic builder evidence

Source commit `807ee151ea8b0c389b272718830a1215d0dc1de2`, tree
`d33893898af3e3272ec65e83d09c0fc5af554c21`, branch
`codex/genesis-implementation`. Base for this slice:
`a18a8ff645bda072baf1c7d11e71129fcece045f`. This record is a later
evidence commit; all execution claims below bind to the earlier clean source
commit. No GitHub, provider, paid call or deployment occurred.

| Local run | Exit / result | Artifact SHA-256 |
| --- | --- | --- |
| Python 3.12 installed-wheel unit profile v17 | 0; 1,834 passed, 0 failures/errors/skips | `3037c71d1360394507212579c127335591ef8b901b678b09bb2ea2ededd3d357` |
| Python 3.14 installed-wheel unit profile v17 | 0; 1,834 passed, 0 failures/errors/skips | `23a64b3d580dbd983d894c2d7abeb2796b605ef2198ae3e43aa1f126040461c4` |
| Python 3.12 selected PostgreSQL profile v17 | 0; 587 passed, 0 failures/errors/skips | `c00556f82d50c2b38bacb45222dcf0e8e5112f4a3ad203fd6f3b10ca1f61845d` |
| Python 3.14 selected PostgreSQL profile v17 | 0; 587 passed, 0 failures/errors/skips | `281626bb1f54135ae2b4ea37683cada2955f8811f7c408d90074b45c6de32406` |
| General planted-defect campaign | 0; 70/70 caught | `d72e1f37739784302ca16952b4501040e55aebf735ab3b3e1bdeb55238051e10` |
| Owned PostgreSQL planted-defect campaign | 0; 90/90 caught | `26f21a36a27b70a62a75ebdfaa0e1c485b26610fb3aade07ad3985fd8acab493` |
| Local readiness checker | 0; `LOCAL_BUILDER_EVIDENCE_CONSISTENT`, qualification `HELD` | `3a637d5983e6b54d5ec2341f4f917d26c37dcc35397bb415fda2c50cdcdfc97a` |

The first readiness command returned exit 1 with `HELD` because it was given
summary JSON files instead of the required artifact directories. The corrected
command returned exit 0. No failing readiness artifact was published.

The opt-in `--integrated-v2-output` command returned exit 0 and
`PASS_BUILDER_ONLY`. Its owned PostgreSQL lifecycle recorded `stopped=true`
before publication. The packet SHA-256 is
`ff7d795a9658f1970721a16b1fddcc22570b94c1c168a57380bb49115f893c45`.
The separate structural verifier returned exit 0,
`VERIFIED_SAME_TEAM_STRUCTURE`, with two distinct admission digests:
`3b97745e6658f813f9b72317484b36dd8c54b76d96aad1731ebe26b71b0dd2ac`
and `a1ca05c851cd73775addfe21c4c72979accb06efdd3b18bd02eee27a380ad3fa`.
It recomputed the typed integrated plan and result. A separately hashed packet
with a changed top-level database identity (SHA-256
`28330531c83abe1a80130336a9fe1feac0f7ac1b3fba1db10fcb3c710e957237`)
returned exit 2 and `PacketDenied`. The v1 deterministic packet was not
changed.

From the repository root, the complete local Git bundle is
`../engineering-evidence/zero-day-local-807ee15.bundle`, SHA-256
`9b984030af2f5680cfb443524645f0231861a609bb362130af954ba279886e5f`.
`git bundle verify` passed. It restored into a separate clean checkout with
the exact commit and tree above; `git fsck --full` exited 0. This is local
recovery proof, not independent examination.

The two sports admission checks occur at their respective pre-cutoff local
clock times. They are historical by the later advertising transfer. Synthetic
outcome labels and source rights have no external custody, and the issuer and
clock remain local assertions. The AEGIS Red Team role attempted during this
window returned `INSUFFICIENT_EVIDENCE` before testing because its required
Crew contract path was missing. Full isolated AEGIS Crew dispatch, protected
holdouts, independent reviewer/signer, real licensed data, live provider and
hosted CI remain held. Production remains `NOT_CERTIFIED`.
