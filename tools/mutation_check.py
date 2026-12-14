"""Builder planted-defect checks; assertions/explicit pytest.fail alone kill mutants."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import cast


@dataclass(frozen=True)
class Mutation:
    name: str
    path: str
    old: str
    new: str
    test: str


MUTATIONS: tuple[Mutation, ...] = (
    Mutation(
        "policy-default-allow",
        "policy.py",
        "if capability not in principal.capabilities:",
        "if False:",
        "test_policy.py::test_empty_capabilities_deny_every_operation",
    ),
    Mutation(
        "policy-scope-ignored",
        "policy.py",
        (
            "if principal.tenant_id != mission.tenant_id "
            "or principal.mission_id != mission.mission_id:"
        ),
        "if False:",
        "test_policy.py::test_cross_tenant_and_cross_mission_authority_is_denied",
    ),
    Mutation(
        "policy-expiry-ignored",
        "policy.py",
        "if instant_microseconds(principal.expires_at) <= instant_microseconds(now):",
        "if False:",
        "test_policy.py::test_session_expiry_is_exclusive",
    ),
    Mutation(
        "ledger-digest-ignored",
        "ledger.py",
        "if _digest(tenant, mission, header[0], event) != event.sha256:",
        "if False:",
        "test_ledger.py::test_corrupt_payload_or_truncated_chain_fails_on_reopen",
    ),
    Mutation(
        "ledger-budget-ignored",
        "ledger.py",
        "elif len(events) + len(pending) >= header[1]:",
        "elif False:",
        "test_ledger.py::test_budget_atomic_under_concurrency",
    ),
    Mutation(
        "evaluation-chronology-ignored",
        "evaluation.py",
        "if instant_microseconds(item.resolved_at) <= instant_microseconds(cutoff):",
        "if False:",
        "test_evaluation.py::test_holdout_outcomes_resolved_by_cutoff_are_rejected",
    ),
    Mutation(
        "evaluation-empty-fake-success",
        "evaluation.py",
        'raise EvaluationError("cannot score an empty sample")',
        "return None",
        "test_evaluation.py::test_empty_sample_is_not_a_passing_score",
    ),
    Mutation(
        "worker-outcome-fields-accepted",
        "cognitive_worker.py",
        "if not isinstance(item, Mapping) or set(item) != _OBSERVATION_FIELDS:",
        "if not isinstance(item, Mapping):",
        "test_primitives.py::test_worker_refuses_outcome_labels_and_extra_authority_fields",
    ),
    Mutation(
        "arbiter-improvement-unheld",
        "primitives.py",
        "outcome=Outcome.HELD,",
        "outcome=Outcome.NO_DISCOVERY,",
        "test_primitives.py::test_arbiter_holds_improved_candidate_without_certifying",
    ),
    Mutation(
        "arbiter-negative-control-ignored",
        "primitives.py",
        "if best.summary.brier_improvement <= 0:",
        "if False:",
        "test_primitives.py::test_negative_control_produces_no_discovery",
    ),
    Mutation(
        "startup-proof-ignored",
        "isolated_synthesis.py",
        "if not report.passed:",
        "if False:",
        "test_controller.py::test_failed_startup_proof_blocks_cognitive_dispatch",
    ),
    Mutation(
        "execution-reservation-omitted",
        "controller.py",
        "                self.ledger.reserve_execution(\n"
        '                    mission.tenant_id, mission.mission_id, "synthesized", '
        "Stage.SYNTHESIZED\n"
        "                )\n",
        "",
        "test_controller.py::test_abandoned_execution_does_not_relaunch",
    ),
    Mutation(
        "controller-unavailable-fake-result",
        "controller.py",
        'return failure(Outcome.HELD, "sandbox_unavailable")',
        'return failure(Outcome.NO_DISCOVERY, "sandbox_unavailable")',
        "test_controller.py::test_sandbox_unavailable_never_falls_back",
    ),
)


ORIGINAL_MUTATION_NAMES = frozenset(item.name for item in MUTATIONS)

# Keep the original catalog byte-for-byte for historical calibration lineage.
# Rebase only applied source anchors when implementation names or equivalent
# guards change; preserve the original catalog for calibration lineage.
_CURRENT_SOURCE_ANCHORS = {
    "policy-expiry-ignored": "if instant_microseconds(principal.expires_at) <= now_instant:",
    "evaluation-chronology-ignored":
        "if instant_microseconds(item.resolved_at) <= cutoff_instant:",
    "worker-outcome-fields-accepted":
        "if not isinstance(item, Mapping) or set(item) != OBSERVATION_FIELDS:",
}


def current_mutation(mutation: Mutation) -> Mutation:
    anchor = _CURRENT_SOURCE_ANCHORS.get(mutation.name)
    return replace(mutation, old=anchor) if anchor is not None else mutation


MUTATIONS += (
    Mutation(
        "explicit-process-info-deny-removed",
        "isolation.py",
        '                "(deny process-info*)",\n',
        "",
        "test_isolation.py::test_parent_process_arguments_cannot_reveal_synthetic_environment",
    ),
    Mutation(
        "utc-offset-ignored",
        "temporal.py",
        "return local - offset // timedelta(microseconds=1)",
        "return local",
        "test_final_fix_wave.py::test_expiry_compares_fold_instants",
    ),
)



MUTATIONS += (
    Mutation(
        "reservation-durable-confirmation-omitted",
        "ledger.py",
        '            self._written(\n'
        '                db.execute(\n'
        '                    "INSERT INTO pending VALUES (?,?,?,?)", '
        '(tenant, mission, event_id, stage.value)\n'
        '                )\n'
        '            )\n',
        '            db.execute(\n'
        '                "INSERT INTO pending VALUES (?,?,?,?)", '
        '(tenant, mission, event_id, stage.value)\n'
        '            )\n'
        '            return\n',
        "test_persistence_ack.py::test_sqlite_suppressed_reservation_is_not_acknowledged",
    ),
    Mutation(
        "event-persistence-confirmation-omitted",
        "ledger.py",
        '        self._written(\n'
        '            db.execute(\n'
        '                "UPDATE missions SET last_seq=?,last_hash=? '
        'WHERE tenant=? AND mission=?",\n'
        '                (event.sequence, digest, tenant, mission),\n'
        '            )\n'
        '        )\n',
        '        self._written(\n'
        '            db.execute(\n'
        '                "UPDATE missions SET last_seq=?,last_hash=? '
        'WHERE tenant=? AND mission=?",\n'
        '                (event.sequence, digest, tenant, mission),\n'
        '            )\n'
        '        )\n'
        '        return event\n',
        "test_persistence_ack.py::test_sqlite_append_cannot_acknowledge_trigger_widened_budget",
    ),
)


MUTATIONS += (
    Mutation(
        "phase-cutoff-utc-canonicalization-omitted",
        "phased_controller.py",
        '        fields["cutoff"] = _utc(mission.cutoff)\n',
        '        fields["cutoff"] = mission.cutoff\n',
        "test_phased_controller.py::test_new_request_normalizes_equivalent_instants_without_changing_legacy_models",
    ),
)


# Public synthetic importer admission; original roster entries remain unchanged.
MUTATIONS += (
    Mutation(
        "source-import-probability-bounds-after-float",
        "source_import.py",
        "                or number < 0\n                or number > 1\n",
        "                or float(number) < 0\n                or float(number) > 1\n",
        "test_source_import.py::test_exact_probability_domain_before_rounding",
    ),
    Mutation(
        "source-import-flat-guard-omitted",
        "source_import.py",
        "    _flat_document(source)\n",
        "",
        "test_source_import.py::test_nested_containers_denied_before_decoder",
    ),
    Mutation(
        "source-import-expected-sha-ignored",
        "source_import.py",
        "    if type(expected_sha256) is not str or expected_sha256 != digest:\n",
        "    if type(expected_sha256) is not str:\n",
        "test_source_import.py::test_hash_mismatch",
    ),
    Mutation(
        "source-import-duplicate-key-guard-omitted",
        "source_import.py",
        "            object_pairs_hook=_pairs,\n",
        "",
        "test_source_import.py::test_more_hostile_documents",
    ),
)


# Durable Observation protocol: Python ACK types and whole-byte source binding.
MUTATIONS += (
    Mutation(
        'observation-binding-actual-ack-python-revalidation-omitted',
        'source_import.py',
        '            checked = BoundObservationReceipt.model_validate(\n'
        '                result.model_dump(mode="python", warnings="error")\n'
        '            )\n',
        '            checked = result\n',
        'test_observation_binding.py::test_bound_adapter_revalidates_actual_ack_python_types',
    ),
    Mutation(
        'observation-binding-complete-source-span-omitted',
        'evidence.py',
        '        if record.supporting_spans != (span,):\n'
        '            raise EvidenceDenied("exact complete source span required")\n',
        '',
        'test_observation_binding.py::test_binding_denies_valid_partial_source_span',
    ),
)


# Source-gated forecast admission: exact schema and database-bound reference.
MUTATIONS += (
    Mutation(
        'source-gate-overlong-schema-admitted',
        'postgres.py',
        'r"genesis_[a-z0-9_]{1,55}"',
        'r"genesis_[a-z0-9_]{1,56}"',
        'test_lab_schema_scope.py::test_invalid_schema_precedes_all_owner_io',
    ),
    Mutation(
        'source-gate-binding-reference-database-omitted',
        'source_gate.py',
        '            "scope": scope.model_dump(mode="json"),\n',
        '            "scope": scope.model_dump(mode="json", exclude={"database"}),\n',
        'test_source_gate.py::test_requests_for_sibling_databases_have_distinct_scope_and_hashes',
    ),
)


MUTATIONS += (
    Mutation(
        "durable-admission-capacity-reservation-omitted",
        "durable_source_gate.py",
        "self._rows(db, tenant, reserve_bytes=receipt_bytes)",
        "self._rows(db, tenant)",
        "test_durable_source_gate.py::test_submit_reserves_exact_receipt_before_body_fetch_or_forecast_write",
    ),
    Mutation(
        "durable-admission-canonical-receipt-check-omitted",
        "durable_source_gate.py",
        "        if _encode(receipt) != (encoded, digest):\n"
        "            raise ValueError\n",
        "",
        "test_durable_source_gate.py::test_strict_stored_shape_and_scope",
    ),
)


# Intrinsic source envelopes and the post-reservation pre-startup deadline.
MUTATIONS += (
    Mutation(
        "intrinsic-current-admission-head-inconsistent-accepted",
        "durable_source_gate.py",
        "        if self.current_head_seq < original.evidence_head_seq or (\n"
        "            self.current_head_seq == original.evidence_head_seq\n"
        "            and self.current_head_sha256 != original.evidence_head_sha256\n"
        "        ):\n",
        "        if False:\n",
        "test_durable_source_gate.py::test_current_envelope_rejects_a_head_inconsistent_with_its_original_anchor",
    ),
    Mutation(
        "intrinsic-durable-admission-minimum-source-events-ignored",
        "durable_source_gate.py",
        "        or receipt.evidence_head_seq < 4 * len(receipt.manifest.refs)\n",
        "        or False\n",
        "test_durable_source_gate.py::test_durable_envelope_denies_impossible_bound_source_event_count",
    ),
    Mutation(
        "intrinsic-guarded-score-clipped-loss-bound-ignored",
        "source_evaluation.py",
        "    if any(\n"
        "        item.summary.log_loss > _MAX_GUARDED_LOG_LOSS\n"
        "        or item.summary.baseline_log_loss > _MAX_GUARDED_LOG_LOSS\n"
        "        for item in candidates\n"
        "    ):\n",
        "    if False:\n",
        "test_source_evaluation.py::test_guarded_receipt_denies_loss_outside_canonical_clipping_range",
    ),
    Mutation(
        "source-preparation-post-reservation-cutoff-ignored",
        "source_controller.py",
        "            if now > mission.cutoff:\n"
        '                raise PhaseDenied("source synthesis deadline expired before startup")\n',
        "",
        "test_source_controller.py::test_cutoff_crossed_while_charging_prevents_startup",
    ),
)


MUTATIONS += (
    Mutation(
        "process-spawn-denial-proof-inverted",
        "isolation.py",
        (
            '                    result.returncode != 0\n'
            '                    and result.stdout.strip() == "READABLE True"'
        ),
        (
            '                    result.returncode == 0\n'
            '                    and result.stdout.strip() == "READABLE True"'
        ),
        "test_isolation.py::test_startup_proof_includes_parent_environment_denial",
    ),
)


MUTATIONS += (
    Mutation(
        "sports-quote-after-forecast-accepted",
        "sports.py",
        "instant_microseconds(case.quote_at) > forecast",
        "False",
        "test_sports.py::test_sports_forecast_rejects_temporal_leakage_and_case_identity",
    ),
    Mutation(
        "sports-event-before-cutoff-accepted",
        "sports.py",
        "or instant_microseconds(case.event_start) <= cutoff",
        "or False",
        "test_sports.py::test_sports_forecast_rejects_temporal_leakage_and_case_identity",
    ),
    Mutation(
        "sports-changed-frozen-baseline-accepted",
        "sports.py",
        "or forecast.model_dump_json() != expected.model_dump_json()",
        "or False",
        "test_sports.py::test_later_results_refuse_wrong_time_or_frozen_identity",
    ),
    Mutation(
        "sports-result-before-event-accepted",
        "sports.py",
        "instant_microseconds(r.resolved_at) <= instant_microseconds(c.event_start)",
        "False",
        "test_sports.py::test_later_results_refuse_wrong_time_or_frozen_identity",
    ),
    Mutation(
        "sports-result-after-controller-time-accepted",
        "sports.py",
        "or instant_microseconds(r.resolved_at) > current",
        "or False",
        "test_sports.py::test_later_results_refuse_wrong_time_or_frozen_identity",
    ),
)


MUTATIONS += (
    Mutation(
        "sports-source-duplicate-key-accepted",
        "sports.py",
        "if key in value:",
        "if False:",
        "test_sports.py::test_source_byte_parser_rejects_untrusted_or_oversized_content",
    ),
    Mutation(
        "sports-source-outcome-label-accepted",
        "sports.py",
        "or set(parsed) != fields",
        "or False",
        "test_sports.py::test_source_byte_parser_rejects_untrusted_or_oversized_content",
    ),
    Mutation(
        "sports-source-real-marker-accepted",
        "sports.py",
        'or parsed["synthetic"] is not True',
        "or False",
        "test_sports.py::test_source_byte_parser_rejects_untrusted_or_oversized_content",
    ),
    Mutation(
        "sports-source-byte-hash-forged",
        "sports.py",
        '"source_sha256": hashlib.sha256(raw).hexdigest(),',
        '"source_sha256": "0" * 64,',
        "test_sports.py::test_source_byte_parser_binds_exact_public_synthetic_bytes",
    ),
    Mutation(
        "sports-source-oversize-accepted",
        "sports.py",
        "not 1 <= len(raw) <= MAX_SPORTS_SOURCE_BYTES",
        "False",
        "test_sports.py::test_source_byte_parser_rejects_oversized_valid_document",
    ),
)


MUTATIONS += (
    Mutation(
        "evaluation-declared-sample-limit-ignored",
        "evaluation.py",
        "if sample_size > MAX_EVALUATION_CASES:",
        "if False:",
        "test_evaluation.py::test_oversized_sample_is_rejected_before_reading_entries",
    ),
    Mutation(
        "evaluation-underreported-sample-limit-ignored",
        "evaluation.py",
        "if len(snapshot) >= MAX_EVALUATION_CASES:",
        "if False:",
        "test_evaluation.py::test_underreported_sequence_cannot_exceed_limit",
    ),
)


MUTATIONS += (
    Mutation(
        "queue-scalar-preflight-omitted",
        "job_queue.py",
        (
            "        elif type(item) is str:\n"
            "            remaining -= len(item)\n"
            "            if remaining < 0:\n"
            '                raise ValueError("payload exceeds 64 KiB")'
        ),
        "        elif type(item) is str:\n            pass",
        "test_job_queue_contracts.py::test_payload_rejects_obvious_overlimit_inputs_before_encoder",
    ),
    Mutation(
        "queue-incremental-output-cap-omitted",
        "job_queue.py",
        "if encoded_bytes > MAX_JOB_JSON_BYTES:",
        "if False:",
        "test_job_queue_contracts.py::test_payload_keeps_canonical_bytes_at_exact_limit",
    ),
)


MUTATIONS += (
    Mutation(
        "sqlite-ledger-partial-schema-accepted",
        "ledger.py",
        "if present and len(present) != 3:",
        "if False:",
        "test_ledger.py::test_counterfeit_sqlite_ledger_fails_closed[partial]",
    ),
    Mutation(
        "sqlite-ledger-shape-comparison-omitted",
        "ledger.py",
        "if _sqlite_shape(db, len(expected[0]) + 1) != expected:",
        "if False:",
        "test_ledger.py::test_reopen_rejects_changed_sqlite_schema_without_repair[column]",
    ),
)


MUTATIONS += (
    Mutation(
        "memory-evidence-record-cap-omitted",
        "evidence.py",
        "if len(self.__records) >= self.__max_records:",
        "if False:",
        "test_evidence.py::test_record_budget_includes_derived_records_and_preserves_existing_rows",
    ),
    Mutation(
        "memory-evidence-source-byte-cap-omitted",
        "evidence.py",
        "if new_source and len(source) > self.__max_source_bytes - self.__source_bytes:",
        "if False:",
        "test_evidence.py::test_raw_source_budget_counts_distinct_tenant_sources_without_partial_insert",
    ),
    Mutation(
        "memory-evidence-span-quote-cap-omitted",
        "evidence.py",
        "if quote_bytes > self.__max_span_quote_bytes - self.__span_quote_bytes:",
        "if False:",
        "test_evidence.py::test_span_quote_budget_rejects_transition_without_partial_update",
    ),
    Mutation(
        "memory-evidence-binding-quote-cap-omitted",
        "evidence.py",
        "if len(raw) > self.__max_span_quote_bytes - self.__span_quote_bytes:",
        "if False:",
        "test_evidence.py::test_binding_quote_budget_counts_receipt_without_partial_insert",
    ),
    Mutation(
        "memory-evidence-raw-lock-omitted",
        "evidence.py",
        "with self.__lock:\n"
        "            return self._add_raw_locked("
        "record_id, tenant_id, source, authority=authority)",
        "return self._add_raw_locked(record_id, tenant_id, source, authority=authority)",
        "test_evidence.py::test_concurrent_raw_writes_cannot_both_pass_one_record_budget",
    ),
)


# Explicit controller expiry. These mutations target policy checks rather than
# the contract parser, and each has a dedicated behavioral assertion.
MUTATIONS += (
    Mutation(
        "evidence-expiry-before-deadline-admitted",
        "evidence.py",
        '        if not expired:\n            raise EvidenceDenied("source has not expired")\n',
        '        if False:\n            raise EvidenceDenied("source has not expired")\n',
        "test_evidence.py::test_expiry_before_boundary_and_generic_stale_transition_are_denied",
    ),
    Mutation(
        "evidence-expiry-version-ignored",
        "evidence.py",
        '        if record.version != checked.expected_version:\n',
        '        if False:\n',
        "test_evidence.py::test_expiry_decision_revalidates_forged_copy_and_record_version",
    ),
    Mutation(
        "evidence-stale-parent-admitted",
        "evidence.py",
        '                EvidenceState.STALE,\n',
        '',
        "test_evidence.py::test_expiry_exact_boundary_contests_descendants_and_blocks_reuse",
    ),
)


# Local claim overlap must remain a current, exact lexical signal. Each mutant
# is killed by an existing behavioral assertion, not an exception at import.
MUTATIONS += (
    Mutation(
        "claim-overlap-current-validity-bypassed",
        "local_claim_overlap.py",
        "and checked.state is EvidenceState.SOURCE_REPORTED\n"
        "            and checked.version == reference.record_version",
        "and True\n"
        "            and True",
        "test_local_claim_overlap.py::test_stale_and_retracted_sources_are_excluded_on_current_read",
    ),
    Mutation(
        "claim-overlap-record-version-ignored",
        "local_claim_overlap.py",
        "and checked.version == reference.record_version",
        "and True",
        "test_local_claim_overlap.py::test_cross_tenant_or_forged_reference_is_denied",
    ),
    Mutation(
        "claim-overlap-nonmatching-text-admitted",
        "local_claim_overlap.py",
        "if quote != normalized:",
        "if False:",
        "test_local_claim_overlap.py::test_known_duplicate_reports_only_exact_lexical_overlap",
    ),
)


MUTATIONS += (
    Mutation(
        "crossref-own-source-recheck-omitted",
        "observation_crossref.py",
        "self._check_ref(self._reader, self._tenant, manifest_ref)",
        "None",
        "test_observation_crossref.py::test_stale_source_and_cross_tenant_corpus_denied_or_excluded",
    ),
    Mutation(
        "sports-series-prior-resolution-ignored",
        "sports_series.py",
        "and prior_latest_resolution >= forecast_at",
        "and False",
        "test_sports_series.py::test_leakage_reused_case_and_out_of_order_rounds_denied",
    ),
    Mutation(
        "sports-series-receipt-score-count-ignored",
        "sports_series.py",
        "len(self.evaluated) != self.round_count - 1",
        "False",
        "test_sports_series.py::test_serialized_receipt_rejects_round_count_and_score_identity_mismatch",
    ),
)


MUTATIONS += (
    Mutation(
        "advertising-equal-exposure-resolution-admitted",
        "advertising_lab.py",
        "<= instant_microseconds(case.exposure_at)",
        "< instant_microseconds(case.exposure_at)",
        "test_advertising_lab.py::test_resolution_rejects_early_or_future_response",
    ),
    Mutation(
        "advertising-receipt-score-recomputation-omitted",
        "advertising_lab.py",
        "score_frozen(self.forecast, self.outcomes) != self.score",
        "False",
        "test_advertising_lab.py::test_receipt_relabeling_is_rejected",
    ),
)


MUTATIONS += (
    Mutation(
        "cross-domain-late-source-admitted",
        "cross_domain_lab.py",
        "or latest_source >= target_forecast_at",
        "or False",
        "test_cross_domain_lab.py::test_source_label_at_target_forecast_is_denied",
    ),
    Mutation(
        "cross-domain-selected-offset-relabelled",
        "cross_domain_lab.py",
        "or self.selected_offset != offset",
        "or False",
        "test_cross_domain_lab.py::test_mutated_source_target_or_plan_is_rejected",
    ),
)


MUTATIONS += (
    Mutation(
        "sports-series-receipt-score-replay-omitted",
        "sports_series.py",
        "self.evaluated != expected_scores",
        "False",
        "test_sports_series.py::test_serialized_receipt_recomputes_score_and_history_from_rounds",
    ),
    Mutation(
        "integrated-transfer-digest-unchecked",
        "integrated_lab.py",
        "or self.transfer_sha256 != plan_digest(self.transfer)",
        "or False",
        "test_integrated_lab.py::test_serialized_plan_rejects_relabelled_transfer_digest",
    ),
)


MUTATIONS += (
    Mutation(
        "domain-owner-duplicate-binding-accepted",
        "evidence.py",
        "                key in self.__domain_bindings\n",
        "                False\n",
        "test_domain_case_binding.py::test_owner_reparses_exact_bytes_and_checks_current",
    ),
)


MUTATIONS += (
    Mutation(
        "synth-copied-worker-hash-ignored",
        "isolated_synthesis.py",
        "!= checked.definition.artifact_sha256",
        "!= hashlib.sha256(isolated_worker.read_bytes()).hexdigest()",
        "test_isolated_synthesis.py::test_source_dispatch_preflight_denies_before_worker_launch",
    ),
    Mutation(
        "synth-final-cutoff-recheck-ignored",
        "isolated_synthesis.py",
        "if instant_microseconds(now) >= instant_microseconds(mission.cutoff):",
        "if False:",
        "test_isolated_synthesis.py::test_source_dispatch_rechecks_clock_after_registry_and_hash",
    ),
    Mutation(
        "evaluator-invalid-field-detail-exposed",
        "evaluation.py",
        'raise EvaluationError("invalid evaluation case") from None',
        'raise EvaluationError("invalid evaluation case: " + str(record.probability)) from None',
        "test_evaluation.py::test_unchecked_invalid_field_does_not_disclose_value",
    ),
    Mutation(
        "evaluator-hostile-forecast-timezone-unfrozen",
        "evaluation.py",
        "forecast_at = _freeze_case_instant(record.forecast_at)",
        "forecast_at = record.forecast_at",
        "test_evaluation.py::test_unchecked_case_timezone_fault_does_not_disclose_detail_or_score",
    ),
)


MUTATIONS += (
    Mutation(
        "scout-copied-worker-hash-ignored",
        "isolated_scout.py",
        "            if hashlib.sha256(copied_worker.read_bytes()).hexdigest() "
        "!= expected_worker_sha256:\n"
        "                raise SpecialistPreflightDenied("
        "\"copied Scout worker differs from source mission\")",
        "            if False:\n"
        "                raise SpecialistPreflightDenied("
        "\"copied Scout worker differs from source mission\")",
        "test_isolated_scout.py::test_failed_startup_and_changed_copy_never_launch",
    ),
    Mutation(
        "scout-ordered-output-check-ignored",
        "isolated_scout.py",
        'if not isinstance(items, list) or items != request["observations"]:',
        "if not isinstance(items, list):",
        "test_isolated_scout.py::test_untrusted_scout_output_cannot_change_ordered_sample[reordered]",
    ),
)


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def apply_patch(path: Path, old: str, new: str) -> None:
    original = path.read_text()
    if original.count(old) != 1:
        raise ValueError("mutation target must occur exactly once")
    path.write_text(original.replace(old, new, 1))


def classify(returncode: int, junit: Path) -> str:
    """No collection, setup, runtime exception, skip or empty run is a kill."""
    try:
        root = ET.parse(junit).getroot()  # noqa: S314 -- local pytest-produced XML
    except (OSError, ET.ParseError):
        return "INCONCLUSIVE"
    cases = list(root.iter("testcase"))
    if not cases or list(root.iter("error")) or list(root.iter("skipped")):
        return "INCONCLUSIVE"
    failures = list(root.iter("failure"))
    if returncode == 0 and not failures:
        return "SURVIVED"
    if returncode != 1 or not failures:
        return "INCONCLUSIVE"
    try:
        classes = json.loads(junit.with_suffix(".classes.json").read_text())
    except (OSError, ValueError):
        return "INCONCLUSIVE"
    if not isinstance(classes, list) or len(classes) != len(failures):
        return "INCONCLUSIVE"
    if any(item not in {"builtins.AssertionError", "pytest.fail"} for item in classes):
        return "INCONCLUSIVE"
    return "KILLED"


def run_tests(
    interpreter: Path,
    snapshot: Path,
    test: str,
    evidence: Path,
    timeout: float,
    *,
    working_directory: Path | None = None,
    postgres_config: Path | None = None,
) -> dict[str, object]:
    evidence.mkdir(parents=True)
    junit = evidence / "junit.xml"
    plugin = evidence / "mutation_exception_plugin.py"
    plugin.write_text(
        "import json\nimport pytest\nclasses = []\n"
        "@pytest.hookimpl(hookwrapper=True)\n"
        "def pytest_runtest_makereport(item, call):\n"
        "    outcome = yield\n    report = outcome.get_result()\n"
        "    if report.failed and call.excinfo is not None:\n"
        "        kind = call.excinfo.type\n"
        "        classes.append('pytest.fail' if kind is pytest.fail.Exception else\n"
        "            kind.__module__ + '.' + kind.__qualname__)\n"
        "def pytest_sessionfinish(session, exitstatus):\n"
        f"    with open({str(junit.with_suffix('.classes.json'))!r}, 'w') as stream:\n"
        "        json.dump(classes, stream)\n"
    )
    command = [
        str(interpreter),
        "-I",
        "-B",
        "-c",
        "import sys; sys.path.insert(0, sys.argv.pop(1)); import pytest; "
        "raise SystemExit(pytest.main(sys.argv[1:]))",
        str(evidence.resolve()),
        "-q",
        "-p",
        "mutation_exception_plugin",
        "-c",
        str(snapshot / "pyproject.toml"),
        str((snapshot / "tests" / test).absolute()) if working_directory else f"tests/{test}",
        f"--junitxml={junit}",
    ]
    env = {
        "PATH": "/usr/bin:/bin",
        "HOME": str(snapshot),
        "TMPDIR": tempfile.gettempdir(),
        "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "LANG": "C.UTF-8",
    }
    if postgres_config is not None:
        command.append(f"--genesis-pg-config={postgres_config.resolve()}")
    code: int | None
    try:
        result = subprocess.run(  # noqa: S603 -- fixed interpreter, argv only
            command,
            cwd=working_directory or snapshot,
            env=env,
            capture_output=True,
            timeout=timeout,
        )
        code, stdout, stderr = result.returncode, result.stdout, result.stderr
    except subprocess.TimeoutExpired as exc:
        code, stdout, stderr = None, exc.stdout or b"", exc.stderr or b""
    (evidence / "stdout.log").write_bytes(stdout)
    (evidence / "stderr.log").write_bytes(stderr)
    state = classify(code, junit) if code is not None else "INCONCLUSIVE"
    return {
        "command": command,
        "cwd": str(working_directory or snapshot),
        "returncode": code,
        "classification": state,
        "stdout_sha256": digest(evidence / "stdout.log"),
        "stderr_sha256": digest(evidence / "stderr.log"),
        "junit_sha256": digest(junit) if junit.exists() else None,
        "exception_classes_sha256": digest(junit.with_suffix(".classes.json"))
        if junit.with_suffix(".classes.json").exists()
        else None,
        "exception_plugin_sha256": digest(plugin),
    }


def copy_snapshot(source: Path, target: Path) -> None:
    """Copy only the code/test surfaces used by this harness, never the venv."""
    for directory in ("src", "tests"):
        shutil.copytree(
            source / directory,
            target / directory,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".hypothesis"),
        )
    shutil.copyfile(source / "pyproject.toml", target / "pyproject.toml")


def pinned_subject(source: Path, hashes: dict[str, str]) -> list[str]:
    """Bind every copied input to HEAD; unchanged dirty files are not a pin."""
    def git(*arguments: str) -> bytes:
        return subprocess.run(  # noqa: S603 -- fixed git executable and argument vectors
            ["/usr/bin/git", *arguments], cwd=source, capture_output=True, check=True
        ).stdout

    identity = git("rev-parse", "HEAD", "HEAD^{tree}").decode().splitlines()
    dirty = git(
        "status", "--porcelain", "--untracked-files=all", "--",
        "src", "tests", "tools", "integration", "pyproject.toml", "uv.lock",
    )
    if dirty:
        raise ValueError("mutation subject has uncommitted inputs; commit before pinned execution")
    for name, expected in hashes.items():
        if hashlib.sha256(git("show", f"HEAD:{name}")).hexdigest() != expected:
            raise ValueError("mutation input does not match the pinned Git tree")
    return identity


def source_files(source: Path) -> list[Path]:
    """Inventory Python inputs plus trusted native tools and their headers."""
    return sorted(
        [
            *source.joinpath("src").rglob("*.py"),
            *source.joinpath("tests").rglob("*.py"),
            *source.joinpath("tools").rglob("*.py"),
            *source.joinpath("tools").rglob("*.c"),
            *source.joinpath("tools").rglob("*.h"),
            *source.joinpath("integration").rglob("*.py"),
            source / "uv.lock",
            source / "pyproject.toml",
        ]
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--timeout", type=float, default=30)
    args = parser.parse_args(argv)
    source = Path(__file__).resolve().parents[1]
    interpreter = source / ".venv/bin/python"
    if not interpreter.is_file() or not 0 < args.timeout <= 120:
        parser.error("trusted .venv interpreter and timeout in (0,120] are required")
    output = args.output.absolute()
    output.mkdir(parents=True, exist_ok=False)
    files = source_files(source)
    before = {str(path.relative_to(source)): digest(path) for path in files}
    try:
        pinned_identity = pinned_subject(source, before)
    except (ValueError, subprocess.CalledProcessError) as exc:
        (output / "report.json").write_text(json.dumps({
            "state": "INCONCLUSIVE", "source_binding": "UNBOUND",
            "source_hashes": before, "error": type(exc).__name__ + ": " + str(exc),
            "results": [], "killed": 0, "total": len(MUTATIONS),
        }, indent=2) + "\n")
        return 1
    results: list[dict[str, object]] = []
    for catalog_mutation in MUTATIONS:
        mutation = current_mutation(catalog_mutation)
        record: dict[str, object] = {"mutation": asdict(mutation), "state": "INCONCLUSIVE"}
        if mutation is not catalog_mutation:
            record["catalog_mutation"] = asdict(catalog_mutation)
        patch_bytes = json.dumps(asdict(mutation), sort_keys=True).encode()
        record["patch_sha256"] = hashlib.sha256(patch_bytes).hexdigest()
        results.append(record)
        location = output / mutation.name
        location.mkdir()
        with tempfile.TemporaryDirectory(prefix="genesis-mutation-") as temporary:
            snapshot = Path(temporary) / "subject"
            copy_snapshot(source, snapshot)
            record["test_sha256"] = digest(snapshot / "tests" / mutation.test.split("::")[0])
            baseline = run_tests(
                interpreter, snapshot, mutation.test, location / "baseline", args.timeout
            )
            record["baseline"] = baseline
            if baseline["classification"] != "SURVIVED":
                record["reason"] = "baseline did not execute cleanly; mutant not run"
            else:
                target = snapshot / "src/zero_day" / mutation.path
                record["source_before_sha256"] = digest(target)
                try:
                    apply_patch(target, mutation.old, mutation.new)
                except ValueError as exc:
                    record["reason"] = str(exc)
                else:
                    record["source_after_sha256"] = digest(target)
                    changed = run_tests(
                        interpreter, snapshot, mutation.test, location / "mutant", args.timeout
                    )
                    record["mutant"] = changed
                    record["state"] = changed["classification"]
        print(f"{mutation.name}: {record['state']}", flush=True)
    after = {str(path.relative_to(source)): digest(path) for path in files}
    try:
        bound = pinned_subject(source, before) == pinned_identity
    except (ValueError, subprocess.CalledProcessError):
        bound = False
    git_identity = dict(zip(("commit", "tree"), pinned_identity, strict=True))
    report = {
        "git_base_identity": git_identity,
        "source_binding": "PINNED_CLEAN" if bound else "INVALIDATED",
        "tool_sha256": digest(Path(__file__)),
        "interpreter": str(interpreter),
        "interpreter_binary_sha256": digest(interpreter.resolve()),
        "source_hashes": before,
        "source_unchanged": before == after,
        "results": results,
        "original_mutations": {
            "killed": sum(
                item["state"] == "KILLED"
                for item in results
                if cast(dict[str, str], item["mutation"])["name"] in ORIGINAL_MUTATION_NAMES
            ),
            "total": len(ORIGINAL_MUTATION_NAMES),
        },
        "killed": sum(item["state"] == "KILLED" for item in results),
        "total": len(results),
    }
    (output / "report.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    passed = bound and before == after and all(item["state"] == "KILLED" for item in results)
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
