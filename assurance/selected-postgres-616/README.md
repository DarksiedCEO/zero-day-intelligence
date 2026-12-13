# Local source-bound selected PostgreSQL builder packet

Source commit `616b763d9eb33fc025e90aa73debd0e3dc54d762`, tree
`5bd4d548acc002e90f8f6994b7453b107b2e4e53`. Source-bound profile
version 9 includes the explicit mission ledger and queue PostgreSQL selectors.
Python 3.12 and 3.14 each passed 485 selected tests with zero failures, errors
or skips against owned local PostgreSQL servers. Raw JUnit, stdout, stderr and
supervisor receipts are retained with SHA-256 inventory. `verify.py` checks
retained bytes, exact Git source/tree, installed-wheel source identity, 19
selectors and JUnit accounting. `negative.py` checks three altered-packet
controls. Same-team builder evidence only; independent assurance and
certification remain HELD. No GitHub CI result is included.
