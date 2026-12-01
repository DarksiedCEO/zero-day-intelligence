"""Prepare budget patches against a fixed clean checkout; execute no subject test."""
from pathlib import Path
import ast,json,hashlib
P=Path(__file__).resolve().parent;R=P.parents[1]/'artifacts/mission-budget-execution-2cf726f/checkout';target='tools/mission_budget_lab.py';text=(R/target).read_text();rows=[]
def add(name,old,new,node):
 if text.count(old)!=1:raise ValueError((name,text.count(old)))
 ast.parse(text.replace(old,new,1));test='test_mission_budget_lab.py::'+node;testbytes=(R/'tests/test_mission_budget_lab.py').read_bytes();fn=node.split('[')[0]
 if not any(isinstance(n,ast.FunctionDef) and n.name==fn for n in ast.parse(testbytes).body):raise ValueError('missing designated function')
 rows.append({'name':name,'path':target,'old':old,'new':new,'test':test,'native':False,'prepared_source_sha256':hashlib.sha256(text.encode()).hexdigest(),'designated_test_sha256':hashlib.sha256(testbytes).hexdigest()})
add('retained-role-identity-ignored','self._grants.get(role) is not grant','False','test_authority_identity_scope_and_expiry_are_checked_before_io')
add('expired-grant-admitted','or instant_microseconds(now) >= instant_microseconds(checked.expires_at)','or False','test_claim_commit_confirmed_after_grant_expiry_cannot_simulate')
add('available-cap-ignored','or request.maximum_micro_usd > balance.available','or False','test_reserve_replay_full_operation_identity_and_balance')
add('reservation-key-identity-ignored','if previous is not None and previous.request != request:','if False:','test_reserve_replay_full_operation_identity_and_balance')
add('claim-replay-counts-fresh','            if previous.state != "RESERVED":\n                return False\n','            if False:\n                return False\n','test_claim_settle_and_reopen_preserve_original_record_and_time')
add('claimed-hold-released-unsent','            if previous.state != "RESERVED":\n                raise BudgetConflict("claimed reservation cannot be released as unsent")','            if False:\n                raise BudgetConflict("claimed reservation cannot be released as unsent")','test_claim_settle_and_reopen_preserve_original_record_and_time')
add('settlement-overcharge-admitted','if cost.actual_micro_usd > request.maximum_micro_usd:','if False:','test_claim_settle_and_reopen_preserve_original_record_and_time')
add('durable-decision-prefix-ignored','if rows[:len(expected)] != expected:','if False:','test_same_clock_competing_commit_cannot_confirm_another_owners_claim')
add('decision-nonce-derived-from-command','                write_id = secrets.token_hex(32)','                write_id = __import__("hashlib").sha256(str(command).encode()).hexdigest()','test_same_clock_competing_commit_cannot_confirm_another_owners_claim')
add('store-generation-ignored','if generation is not None and actual != generation:','if False:','test_same_clock_competing_commit_cannot_confirm_another_owners_claim')
add('claim-counter-before-confirmation','        with self._committed_view(grant, role, generation) as confirmed:\n','        if command.kind == "claim":\n            with self._lock:\n                self._dispatches += 1\n        with self._committed_view(grant, role, generation) as confirmed:\n','test_lost_postcommit_readback_remains_held_without_dispatch')
add('clock-callback-inside-counter-lock','                self._authorize(grant, role)\n                with self._lock:\n                    self._dispatches += 1','                with self._lock:\n                    self._authorize(grant, role)\n                    self._dispatches += 1','test_clock_can_observe_public_counter_without_deadlocking_claim')
add('missing-cap-silently-defaulted','        balance = self.balance()','        if self.config is None:\n            self.config = Configuration(self.scope, "micro", 500_000, at)\n        balance = self.balance()','test_default_deny_and_immutable_cap')
add('tier-ceiling-ignored','if self.cap > CEILINGS[self.tier]:','if False:','test_tier_requires_explicit_cap_at_or_below_ceiling[micro-500000]')
(P/'catalog.json').write_text(json.dumps({'version':1,'prepared_pin':'2cf726f16d3fdfd261cf382f48f720b6496fb1a2','prepared_tree':'23e149c6854f37ab9f0bb75ee88e0ed0fb2cca6f','mutations':rows},indent=2)+'\n');print(len(rows),'singular patched syntax+test function checks passed; no subject tests executed')
