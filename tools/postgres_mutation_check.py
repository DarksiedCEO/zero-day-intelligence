"""Real owned PostgreSQL mutation lane; setup errors are never kills."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import tempfile
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

from mutation_check import Mutation, apply_patch, copy_snapshot, digest, pinned_subject, run_tests
from postgres_lab import owned_postgres, validate_server_binaries

MUTATIONS: tuple[Mutation, ...] = (
    Mutation(
        "pg-marker-lab-id-ignored",
        "postgres.py",
        'or value.get("lab_id") != self.lab_id',
        "or False",
        "../integration/postgres/test_ledger.py::test_wrong_lab_identity_rejected",
    ),
    Mutation(
        "pg-marker-row-check-omitted",
        "postgres.py",
        'if rows != [("zero-day-lab", 1)]:',
        "if False:",
        "../integration/postgres/test_ledger.py::"
        "test_reopen_rejects_counterfeit_shared_marker_without_repair[duplicate_row]",
    ),
    Mutation(
        "queue-current-token-ignored",
        "job_queue.py",
        "AND token=%s AND attempts=%s",
        "AND %s::text IS NOT NULL AND attempts=%s",
        "../integration/postgres/test_queue.py::test_concurrent_duplicate_enqueue_and_ack_identity",
    ),
    Mutation(
        "queue-current-worker-ignored",
        "job_queue.py",
        "AND worker_id=%s AND token=%s",
        "AND %s::text IS NOT NULL AND token=%s",
        "../integration/postgres/test_queue.py::test_concurrent_duplicate_enqueue_and_ack_identity",
    ),
    Mutation(
        "queue-retry-attempt-cap-ignored",
        "job_queue.py",
        "AND status IN ('FAILED','HELD') AND attempts<max_attempts RETURNING @columns",
        "AND status IN ('FAILED','HELD') RETURNING @columns",
        "../integration/postgres/test_queue.py::test_expired_is_held_then_explicit_retry_and_stale_ack_rejected",
    ),
    Mutation(
        "queue-expiry-automatic-redelivery",
        "job_queue.py",
        "UPDATE {} SET status='HELD',token=NULL,worker_id=NULL,",
        "UPDATE {} SET status='QUEUED',token=NULL,worker_id=NULL,",
        "../integration/postgres/test_queue.py::test_expired_is_held_then_explicit_retry_and_stale_ack_rejected",
    ),
    Mutation(
        "evidence-controller-authority-ignored",
        "postgres_evidence.py",
        "if type(authority) is not EvidenceAuthority or authority is not self.__authority:",
        "if False:",
        "../integration/postgres/test_evidence.py::test_wrong_authority_and_semantic_promotion_do_not_change_state",
    ),
    Mutation(
        "evidence-operation-digest-ignored",
        "postgres_evidence.py",
        "or digest != _event_digest(tenant, seq, encoded, result, previous)",
        "or False",
        "../integration/postgres/test_evidence.py::test_consistent_operation_and_result_corruption_requires_digest_check",
    ),
    Mutation(
        "evidence-append-event-cap-ignored",
        "postgres_evidence.py",
        "if seq >= MAX_EVENTS:",
        "if False:",
        "../integration/postgres/test_evidence.py::test_replay_and_append_enforce_event_and_byte_limits",
    ),
    Mutation(
        "forecast-submission-authority-ignored",
        "postgres_forecast_book.py",
        "if type(authority) is not SubmissionAuthority or authority is not self.__submission:",
        "if False:",
        "../integration/postgres/test_forecast_book.py::test_wrong_capabilities_and_scope_leave_book_unchanged",
    ),
    Mutation(
        "forecast-immutable-submission-ignored",
        "postgres_forecast_book.py",
        "if existing[1] != digest or self._encoded(existing[0]) != encoded:",
        "if False:",
        "../integration/postgres/test_forecast_book.py::test_concurrent_contradictory_freeze_has_one_winner",
    ),
    Mutation(
        "forecast-immutable-resolution-ignored",
        "postgres_forecast_book.py",
        "if current_digest != digest or self._encoded(current) != encoded:",
        "if False:",
        "../integration/postgres/test_forecast_book.py::test_identical_retry_is_idempotent_but_changes_conflict",
    ),
    Mutation(
        "forecast-submission-cutoff-ignored",
        "forecast_book.py",
        "<= instant_microseconds(frozen.cutoff)\n",
        "<= _instant(now)\n",
        "../integration/postgres/test_forecast_book.py::test_temporal_gates_apply_even_to_idempotent_retries",
    ),
    Mutation(
        "forecast-resolution-binding-ignored",
        "forecast_book.py",
        "or resolved.forecast_sha256 != forecast_digest(forecast)",
        "or False",
        "../integration/postgres/test_forecast_book.py::test_resolution_requires_exact_complete_chronological_sample",
    ),
    Mutation(
        "forecast-submission-write-confirmation-omitted",
        "postgres_forecast_book.py",
        '                if written.rowcount != 1:\n'
        '                    raise ForecastBookDenied("forecast submission was not confirmed")\n',
        "                return digest\n",
        "../integration/postgres/test_forecast_book.py::test_trigger_suppressed_write_cannot_report_acknowledgement[submit]",
    ),
    Mutation(
        "forecast-resolution-write-confirmation-omitted",
        "postgres_forecast_book.py",
        '                if written.rowcount != 1:\n'
        '                    raise ForecastBookDenied("forecast resolution was not confirmed")\n',
        "                return digest\n",
        "../integration/postgres/test_forecast_book.py::test_trigger_suppressed_write_cannot_report_acknowledgement[resolve]",
    ),
    Mutation(
        "evidence-head-confirmation-omitted",
        "postgres_evidence.py",
        '                if head_written.rowcount != 1:\n'
        '                    raise EvidenceDenied("evidence journal head was not confirmed")\n',
        "                return record\n",
        "../integration/postgres/test_persistence_ack.py::test_pg_suppressed_evidence_write_does_not_acknowledge_record[evidence_heads]",
    ),
    Mutation(
        "queue-retained-row-confirmation-omitted",
        "job_queue.py",
        '    def _confirmed(self, db: Any, expected: tuple[object, ...]) -> Job:\n',
        '    def _confirmed(self, db: Any, expected: tuple[object, ...]) -> Job:\n'
        '        return _job(expected)\n',
        "../integration/postgres/test_persistence_ack.py::test_pg_deleted_claim_cannot_return_execution_lease[False]",
    ),
    Mutation(
        "queue-recovery-confirmation-omitted",
        "job_queue.py",
        '        if written.rowcount != target_count:\n'
        '            raise QueueConflict("queue recovery was not confirmed")\n',
        "        return int(target_count)\n",
        "../integration/postgres/test_persistence_ack.py::test_pg_suppressed_recovery_does_not_report_empty_expired_work",
    ),
    Mutation(
        "queue-compound-recovery-confirmation-omitted",
        "job_queue.py",
        "            self._confirm_recovery(db, tenant, mission)\n",
        "",
        "../integration/postgres/test_persistence_ack.py::test_pg_claim_reconfirms_recovery_after_later_claim_writes[metadata]",
    ),
)


MUTATIONS += (
    Mutation(
        "phase-scout-budget-admission-omitted",
        "phased_controller.py",
        '        self.ledger.ensure_capacity(\n'
        '            request.mission.tenant_id, request.mission.mission_id, "scouted"\n'
        '        )\n',
        "",
        "../integration/postgres/test_phased_controller.py::test_scout_budget_admits_before_pure_computation",
    ),
    Mutation(
        "phase-synthesis-reservation-omitted",
        "phased_controller.py",
        '                    self.ledger.reserve_execution(\n'
        '                        tenant, identity, "synthesized", Stage.SYNTHESIZED\n'
        '                    )\n',
        "                    pass\n",
        "../integration/postgres/test_phased_controller.py::test_synthesis_has_durable_charge_before_dispatch",
    ),
    Mutation(
        "phase-freeze-fresh-grant-omitted",
        "phased_controller.py",
        '                    now = self._authorize('
        'grants, request, Capability.EXPERIMENT, clock)\n',
        "                    now = clock.now()\n",
        "../integration/postgres/test_phased_controller.py::test_expiry_during_synthesis_requires_fresh_phase_grant",
    ),
    Mutation(
        "phase-terminal-replay-skips-resolution-admission",
        "phased_controller.py",
        '        # This admission MUST precede cached terminal replay: a changed\n'
        '        # resolution cannot borrow a prior result\'s successful disposition.\n',
        '        cached = self._history(preparation)\n'
        '        if cached and cached[-1].stage in {Stage.HELD, Stage.NO_DISCOVERY}:\n'
        '            return self._packet(\n'
        '                preparation, definition, Outcome.HELD, "unvalidated_cached_result"\n'
        '            )\n',
        "../integration/postgres/test_phased_controller.py::test_terminal_replay_validates_supplied_resolution_first[outcome]",
    ),
    Mutation(
        "phase-book-role-binding-omitted",
        "phased_controller.py",
        '        book.validate_authorities(\n'
        '            submission_authority=submission_authority,\n'
        '            resolution_authority=resolution_authority,\n'
        '            scoring_authority=scoring_authority,\n'
        '        )\n',
        "",
        "../integration/postgres/test_phased_controller.py::test_constructor_rejects_wrong_book_role_before_any_io[submission]",
    ),
    Mutation(
        "phase-challenge-budget-admission-omitted",
        "phased_controller.py",
        '        self.ledger.ensure_capacity(tenant, identity, "challenged")\n',
        "",
        "../integration/postgres/test_phased_controller.py::test_stage_budget_admits_before_pure_computation[4-adversary]",
    ),
)


MUTATIONS += (
    Mutation(
        "phase-future-observation-entry-admission-omitted",
        "phased_controller.py",
        "        self._available(request, clock.now())\n",
        "",
        "../integration/postgres/test_phased_controller.py::test_future_observations_reject_before_any_new_work",
    ),
    Mutation(
        "phase-completion-reruns-scout",
        "phased_controller.py",
        "        self._validate_prefix(preparation, definition)\n",
        "        self._validate_prefix(preparation, definition)\n"
        "        scout(preparation.observations, preparation.mission)\n",
        "../integration/postgres/test_phased_controller.py::test_prepare_and_complete_replays_never_run_scout",
    ),
    Mutation(
        "phase-empty-late-admission-omitted",
        "phased_controller.py",
        "            if saved is None and clock.now() > request.mission.cutoff:\n",
        "            if False:\n",
        "../integration/postgres/test_phased_controller.py::test_empty_late_prepare_has_no_stages_or_scout[16]",
    ),
    Mutation(
        "phase-restored-experiment-binding-omitted",
        "phased_controller.py",
        "        self._validate_saved_experiment(request, expected)\n",
        "",
        "../integration/postgres/test_phased_controller.py::test_restored_book_cannot_commit_outcomes_that_conflict_with_saved_experiment",
    ),
    Mutation(
        "phase-post-reservation-authority-omitted",
        "phased_controller.py",
        "                    try:\n"
        "                        now = self._authorize("
        "grants, request, Capability.SYNTHESIZE, clock)\n"
        "                        self._available(request, now)\n",
        "                    try:\n"
        "                        now = clock.now()\n"
        "                        self._available(request, now)\n",
        "../integration/postgres/test_phased_controller.py::test_synthesize_reauthorizes_after_reservation_before_dispatch",
    ),
    Mutation(
        "phase-post-resolution-authority-omitted",
        "phased_controller.py",
        "        self._authorize(grants, preparation, Capability.EXPERIMENT, clock)\n",
        "",
        "../integration/postgres/test_phased_controller.py::test_experiment_reauthorizes_after_resolution_before_scoring",
    ),
    Mutation(
        "phase-early-terminal-return-bypasses-request-binding",
        "phased_controller.py",
        "        saved = self._saved_synthesis(preparation)\n",
        "        cached = self._history(preparation)\n"
        "        if cached and cached[-1].stage in {Stage.HELD, Stage.NO_DISCOVERY}:\n"
        "            cached_receipt = self.book.score(tenant, identity, authority=self.scoring)\n"
        "            cached_results = tuple(\n"
        "                CandidateResult(hypothesis_id=s.candidate_id, summary=s.summary)\n"
        "                for s in cached_receipt.scores\n"
        "            )\n"
        "            cached_challenges = adversary(cached_results, synthetic=True)\n"
        "            cached_disposition = arbitrate(cached_results, cached_challenges)\n"
        "            return self._packet(\n"
        "                preparation, definition, cached_disposition.outcome,\n"
        "                cached_disposition.reason, receipt=cached_receipt,\n"
        "                results=cached_results, concerns=cached_challenges.concerns,\n"
        "            )\n"
        "        saved = self._saved_synthesis(preparation)\n",
        "../integration/postgres/test_phased_controller.py::test_terminal_replay_validates_supplied_resolution_first[outcome]",
    ),
)


# Importer acknowledgments require native owner commits; no setup error is a kill.
MUTATIONS += (
    Mutation(
        "source-import-authority-admission-omitted",
        "source_import.py",
        "        self._ledger.validate_authority(authority)\n",
        "",
        "../integration/postgres/test_source_import.py::test_authority_precedes_clock_and_io",
    ),
    Mutation(
        "source-import-raw-ack-omitted",
        "source_import.py",
        "            _validate_ack(raw, record_id, tenant_id, expected_sha256, "
        "EvidenceState.RAW, 1)\n",
        "",
        "../integration/postgres/test_source_import.py::test_intermediate_bad_ack_stops_at_actual_committed_prefix",
    ),
    Mutation(
        "source-import-provenance-ack-omitted",
        "source_import.py",
        '            _validate_ack(\n'
        '                resolved,\n'
        '                record_id,\n'
        '                tenant_id,\n'
        '                expected_sha256,\n'
        '                EvidenceState.PROVENANCE_RESOLVED,\n'
        '                2,\n'
        '            )\n',
        "",
        "../integration/postgres/test_source_import.py::test_intermediate_bad_ack_stops_at_actual_committed_prefix",
    ),
    Mutation(
        "source-import-final-ack-omitted",
        "source_import.py",
        '            _validate_ack(\n'
        '                final,\n'
        '                record_id,\n'
        '                tenant_id,\n'
        '                expected_sha256,\n'
        '                EvidenceState.SOURCE_REPORTED,\n'
        '                3,\n'
        '                (span,),\n'
        '            )\n',
        "",
        "../integration/postgres/test_source_import.py::test_mismatched_final_acknowledgment_returns_no_receipt",
    ),
)


# Native Observation protocol: semantic prefix and durable result confirmation.
MUTATIONS += (
    Mutation(
        'observation-binding-adjacent-fresh-prefix-omitted',
        'postgres_evidence.py',
        '            if isinstance(operation, _BindObservation) and tuple(recent) != (\n',
        '            if False and tuple(recent) != (\n',
        '../integration/postgres/test_observation_binding.py::test_self_consistent_interleaved_prefix_denies_semantic_binding',
    ),
    Mutation(
        'observation-binding-durable-result-confirmation-omitted',
        'postgres_evidence.py',
        '                    if bound.model_dump_json() != original.model_dump_json():\n'
        '                        raise EvidenceDenied("binding was not confirmed by replay")\n',
        '',
        '../integration/postgres/test_observation_binding.py::test_inconsistent_persisted_binding_is_rolled_back',
    ),
)


# Native source-gate security: current evidence and final canonical freshness.
MUTATIONS += (
    Mutation(
        'source-gate-current-record-status-ignored',
        'evidence.py',
        '                record.state is not EvidenceState.SOURCE_REPORTED\n'
        '                or record.version != expected.record_version\n'
        '                or checked.model_dump_json() != expected.model_dump_json()\n',
        '                checked.model_dump_json() != expected.model_dump_json()\n',
        '../integration/postgres/test_source_gate.py::test_real_transactions_order_retraction_and_freeze[retraction]',
    ),
    Mutation(
        'source-gate-final-canonical-fresh-check-ignored',
        'postgres_forecast_book.py',
        '                    if require_fresh:\n',
        '                    if False and require_fresh:\n',
        '../integration/postgres/test_source_gate.py::test_final_actual_insert_before_canonical_lookup_cannot_receive_guarded_receipt',
    ),
)


MUTATIONS += (
    Mutation(
        "durable-admission-update-coverage-ignored",
        "durable_source_gate.py",
        "cardinality(t.tgattr::smallint[])=0,",
        "TRUE,",
        "../integration/postgres/test_durable_source_gate.py::"
        "test_reopen_checks_guard_coverage_and_exact_primary_index[guard_columns]",
    ),
    Mutation(
        "durable-admission-index-shape-ignored",
        "durable_source_gate.py",
        "if template_shape != _shape(db, relation):",
        "if template_shape[:2] != _shape(db, relation)[:2]:",
        "../integration/postgres/test_durable_source_gate.py::"
        "test_reopen_checks_guard_coverage_and_exact_primary_index[extra_unique_index]",
    ),
    Mutation(
        "durable-admission-final-evidence-check-omitted",
        "durable_source_gate.py",
        "        rows, byte_count = self._evidence._verified_rows(db, tenant)\n"
        "        if not rows or (len(rows), rows[-1][4], byte_count)"
        " != (seq, head, total):\n"
        '            raise SourceGateDenied("evidence changed during admission")\n',
        "",
        "../integration/postgres/test_durable_source_gate.py::"
        "test_no_receipt_or_forecast_survives_write_side_effect[late_source]",
    ),
)


MUTATIONS += (
    Mutation(
        "preparation-dispatch-preclaim-authorization-omitted",
        "preparation_dispatch.py",
        "        _authorize(expected, principals, now)\n",
        "",
        "../integration/postgres/test_preparation_dispatch.py::"
        "test_missing_grant_is_denied_before_queue_claim",
    ),
    Mutation(
        "preparation-dispatch-durable-receipt-comparison-omitted",
        "preparation_dispatch.py",
        "                prepared != historical\n",
        "                False\n",
        "../integration/postgres/test_preparation_dispatch.py::"
        "test_durable_confirmation_mismatch_leaves_attempt_unacknowledged",
    ),
    Mutation(
        "preparation-dispatch-ack-result-comparison-omitted",
        "preparation_dispatch.py",
        "                or completed.result_json != canonical(result)\n",
        "                or False\n",
        "../integration/postgres/test_preparation_dispatch.py::"
        "test_faulty_ack_response_cannot_be_reported_as_dispatch_success",
    ),
)


MUTATIONS += (
    Mutation(
        "queue-filtered-claim-job-id-ignored",
        "job_queue.py",
        "AND job_id=%s AND status='QUEUED' AND attempts<max_attempts ",
        "AND %s::text IS NOT NULL AND status='QUEUED' AND attempts<max_attempts ",
        "../integration/postgres/test_queue.py::"
        "test_filtered_claim_does_not_charge_another_queued_job",
    ),
    Mutation(
        "completion-dispatch-request-hmac-ignored",
        "completion_dispatch.py",
        'or not hmac.compare_digest(value["request_hmac_sha256"], wanted["request_hmac_sha256"])',
        "or False",
        "../integration/postgres/test_completion_dispatch.py::"
        "test_missing_binding_key_holds_before_source_completion",
    ),
    Mutation(
        "completion-dispatch-preclaim-authorization-omitted",
        "completion_dispatch.py",
        "        _authorize(expected, principals, now)\n",
        "",
        "../integration/postgres/test_completion_dispatch.py::"
        "test_missing_grant_does_not_claim_job",
    ),
    Mutation(
        "completion-dispatch-durable-packet-comparison-omitted",
        "completion_dispatch.py",
        "                completed != historical\n",
        "                False\n",
        "../integration/postgres/test_completion_dispatch.py::"
        "test_corrupt_historical_completion_cannot_be_acknowledged",
    ),
)


MUTATIONS += (
    Mutation(
        "queue-inspect-tenant-scope-ignored",
        "job_queue.py",
        '                    "WHERE tenant=%s AND mission=%s AND job_id=%s"\n'
        "                ),\n"
        "                (tenant, mission, job_id),\n",
        '                    "WHERE %s::text IS NOT NULL AND mission=%s AND job_id=%s"\n'
        "                ),\n"
        "                (tenant, mission, job_id),\n",
        "../integration/postgres/test_queue.py::test_inspect_is_nonmutating_bounded_snapshot",
    ),
    Mutation(
        "queue-inspect-queued-state-validation-omitted",
        "job_queue.py",
        "            job.status is JobStatus.QUEUED\n            and (\n",
        "            False\n            and (\n",
        "../integration/postgres/test_queue.py::test_inspect_rejects_inconsistent_stored_status",
    ),
)


MUTATIONS += (
    Mutation(
        "reconciliation-completion-hmac-mismatch-accepted",
        "dispatch_reconciliation.py",
        "        except ValueError:\n            payload_matches = False\n",
        "        except ValueError:\n            payload_matches = True\n",
        "../integration/postgres/test_dispatch_reconciliation.py::"
        "test_completion_snapshot_requires_external_key_and_original_history",
    ),
    Mutation(
        "reconciliation-queue-success-shortcuts-durable-proof",
        "dispatch_reconciliation.py",
        "        and payload_matches is True\n"
        "        and durable_confirmed\n"
        "        and result_matches is True\n",
        "        and True\n",
        "../integration/postgres/test_dispatch_reconciliation.py::"
        "test_queue_success_alone_does_not_confirm_source_completion",
    ),
)


MUTATIONS += (
    Mutation(
        "evidence-table-grant-check-omitted",
        "postgres_evidence.py",
        "AND NOT c.relhasrules AND c.relacl IS NULL",
        "AND NOT c.relhasrules",
        "../integration/postgres/test_evidence.py::"
        "test_reopen_rejects_counterfeit_evidence_relations_without_repair[table_grant-evidence_journal]",
    ),
    Mutation(
        "evidence-column-grant-check-omitted",
        "postgres_evidence.py",
        "attidentity,attgenerated,attisdropped,attacl IS NULL",
        "attidentity,attgenerated,attisdropped,TRUE",
        "../integration/postgres/test_evidence.py::"
        "test_reopen_rejects_counterfeit_evidence_relations_without_repair[grant-evidence_journal]",
    ),
    Mutation(
        "evidence-table-shape-comparison-omitted",
        "postgres_evidence.py",
        "if _evidence_shape(db, row[0]) != template_shape:",
        "if False:",
        "../integration/postgres/test_evidence.py::"
        "test_reopen_rejects_counterfeit_evidence_relations_without_repair[column-evidence_journal]",
    ),
    Mutation(
        "evidence-trigger-check-omitted",
        "postgres_evidence.py",
        "AND NOT EXISTS(SELECT 1 FROM pg_trigger WHERE tgrelid=c.oid)",
        "AND TRUE",
        "../integration/postgres/test_evidence.py::"
        "test_reopen_rejects_counterfeit_evidence_relations_without_repair[trigger-evidence_journal]",
    ),
)


MUTATIONS += (
    Mutation(
        "forecast-table-grant-check-omitted",
        "postgres_forecast_book.py",
        "AND NOT c.relhasrules AND c.relacl IS NULL",
        "AND NOT c.relhasrules",
        "../integration/postgres/test_forecast_book.py::"
        "test_reopen_rejects_counterfeit_forecast_relation_without_repair[table_grant]",
    ),
    Mutation(
        "forecast-column-grant-check-omitted",
        "postgres_forecast_book.py",
        "attidentity,attgenerated,attisdropped,attacl IS NULL",
        "attidentity,attgenerated,attisdropped,TRUE",
        "../integration/postgres/test_forecast_book.py::"
        "test_reopen_rejects_counterfeit_forecast_relation_without_repair[column_grant]",
    ),
    Mutation(
        "forecast-table-shape-comparison-omitted",
        "postgres_forecast_book.py",
        "if _forecast_shape(db, row[0]) != shape:",
        "if False:",
        "../integration/postgres/test_forecast_book.py::"
        "test_reopen_rejects_counterfeit_forecast_relation_without_repair[column]",
    ),
    Mutation(
        "forecast-trigger-check-omitted",
        "postgres_forecast_book.py",
        "if triggers and (len(triggers) != 2 or set(triggers) != expected):",
        "if False:",
        "../integration/postgres/test_forecast_book.py::"
        "test_reopen_after_admission_fk_still_rejects_extra_forecast_trigger",
    ),
)


MUTATIONS += (
    Mutation(
        "ledger-table-grant-check-omitted",
        "postgres.py",
        "AND NOT c.relhasrules AND c.relacl IS NULL",
        "AND NOT c.relhasrules",
        "../integration/postgres/test_ledger.py::"
        "test_reopen_rejects_ledger_relation_drift_without_repair[table_grant-missions]",
    ),
    Mutation(
        "ledger-column-grant-check-omitted",
        "postgres.py",
        "THEN left(pg_get_expr(adbin,adrelid),8193) END,\n"
        "               attidentity,attgenerated,attisdropped,attacl IS NULL",
        "THEN left(pg_get_expr(adbin,adrelid),8193) END,\n"
        "               attidentity,attgenerated,attisdropped,TRUE",
        "../integration/postgres/test_ledger.py::"
        "test_reopen_rejects_ledger_relation_drift_without_repair[column_grant-missions]",
    ),
    Mutation(
        "ledger-table-shape-comparison-omitted",
        "postgres.py",
        "if actual_shape != template_shape:",
        "if False:",
        "../integration/postgres/test_ledger.py::"
        "test_reopen_rejects_ledger_relation_drift_without_repair[column-missions]",
    ),
    Mutation(
        "ledger-trigger-check-omitted",
        "postgres.py",
        "AND (NOT t.tgisinternal OR t.tgenabled!='O')",
        "AND FALSE",
        "../integration/postgres/test_ledger.py::"
        "test_reopen_rejects_ledger_relation_drift_without_repair[trigger-missions]",
    ),
)


MUTATIONS += (
    Mutation(
        "marker-schema-owner-check-omitted",
        "postgres.py",
        "AND nspowner=current_user::regrole AND nspacl IS NULL",
        "AND nspacl IS NULL",
        "../integration/postgres/test_ledger.py::"
        "test_reopen_rejects_counterfeit_shared_marker_without_repair[schema_owner]",
    ),
    Mutation(
        "marker-table-grant-check-omitted",
        "postgres.py",
        "AND c.relacl IS NULL AND NOT c.relrowsecurity",
        "AND NOT c.relrowsecurity",
        "../integration/postgres/test_ledger.py::"
        "test_reopen_rejects_counterfeit_shared_marker_without_repair[table_grant]",
    ),
    Mutation(
        "marker-column-grant-check-omitted",
        "postgres.py",
        "atthasdef,attidentity,attgenerated,attisdropped,attacl IS NULL",
        "atthasdef,attidentity,attgenerated,attisdropped,TRUE",
        "../integration/postgres/test_ledger.py::"
        "test_reopen_rejects_counterfeit_shared_marker_without_repair[column_grant]",
    ),
    Mutation(
        "marker-shape-comparison-omitted",
        "postgres.py",
        "or _marker_columns(db, marker[0]) != template_columns",
        "or False",
        "../integration/postgres/test_ledger.py::"
        "test_reopen_rejects_counterfeit_shared_marker_without_repair[extra_column]",
    ),
    Mutation(
        "queue-table-grant-check-omitted",
        "job_queue.py",
        "AND NOT c.relhasrules AND c.relacl IS NULL",
        "AND NOT c.relhasrules",
        "../integration/postgres/test_queue.py::"
        "test_reopen_rejects_counterfeit_queue_table_without_repair[acl]",
    ),
    Mutation(
        "queue-column-grant-check-omitted",
        "job_queue.py",
        "a.attidentity,a.attgenerated,a.attisdropped,a.attacl IS NULL",
        "a.attidentity,a.attgenerated,a.attisdropped,TRUE",
        "../integration/postgres/test_queue.py::"
        "test_reopen_rejects_counterfeit_queue_table_without_repair[column_acl]",
    ),
    Mutation(
        "queue-shape-comparison-omitted",
        "job_queue.py",
        "if _queue_shape(db, row[0]) != template_shape:",
        "if False:",
        "../integration/postgres/test_queue.py::"
        "test_reopen_rejects_counterfeit_queue_table_without_repair[extra_check]",
    ),
)


MUTATIONS += (
    Mutation(
        "evidence-expiry-replay-before-deadline-admitted",
        "evidence.py",
        "        if not expired:\n",
        "        if False:\n",
        "../integration/postgres/test_evidence.py::test_replay_rejects_expiry_decision_before_deadline_even_with_recomputed_hash",
    ),
    Mutation(
        "evidence-expiry-replay-uses-current-clock",
        "postgres_evidence.py",
        "                    decided_at=operation.decided_at,\n",
        "                    decided_at=self.__clock() if self.__clock is not None "
        "else operation.decided_at,\n",
        "../integration/postgres/test_evidence.py::test_trusted_expiry_persists_and_replays_without_replay_clock",
    ),
    Mutation(
        "evidence-expiry-replay-ignores-decision-time",
        "postgres_evidence.py",
        "                    decided_at=operation.decided_at,\n",
        "                    decided_at=operation.expires_at,\n",
        "../integration/postgres/test_evidence.py::test_replay_rejects_expiry_decision_before_deadline_even_with_recomputed_hash",
    ),
)


MUTATIONS += (
    Mutation(
        "domain-import-authority-admission-omitted",
        "source_import.py",
        "        owner.validate_authority(authority)\n",
        "",
        "../integration/postgres/test_domain_case_binding.py::"
        "test_wrong_authority_and_invalid_clock_stop_before_storage",
    ),
    Mutation(
        "domain-binding-durable-result-confirmation-omitted",
        "postgres_evidence.py",
        "                    if bound_domain.model_dump_json() != "
        "original_domain.model_dump_json():\n",
        "                    if False:\n",
        "../integration/postgres/test_domain_case_binding.py::"
        "test_corrupted_persisted_binding_rolls_back_and_holds",
    ),
)


MUTATIONS += (
    Mutation(
        "domain-binding-adjacent-fresh-prefix-omitted",
        "postgres_evidence.py",
        "            if isinstance(operation, _BindDomainCase) and tuple(recent) != (\n",
        "            if False and tuple(recent) != (\n",
        "../integration/postgres/test_domain_case_binding.py::"
        "test_self_consistent_interleaved_prefix_denies_domain_binding",
    ),
    Mutation(
        "domain-plan-controller-permission-omitted",
        "durable_domain_gate.py",
        "            authorize(self._principal, self._mission, Capability.EXPERIMENT, now)\n",
        "",
        "../integration/postgres/test_durable_domain_gate.py::"
        "test_missing_controller_experiment_permission_denies_plan",
    ),
    Mutation(
        "durable-domain-snapshot-authority-omitted",
        "durable_domain_manifest.py",
        "        owner.validate_authority(authority)\n",
        "",
        "../integration/postgres/test_durable_domain_manifest.py::"
        "test_wrong_authority_denied_before_connection",
    ),
    Mutation(
        "grant-current-principal-comparison-omitted",
        "postgres_mission_grant.py",
        'canonical(checked_principal.model_dump(mode="json"))\n'
        '                != canonical(grant.principal.model_dump(mode="json"))',
        "False",
        "../integration/postgres/test_postgres_mission_grant.py::"
        "test_wrong_roles_scope_and_capability_fail_closed",
    ),
    Mutation(
        "grant-revocation-digest-check-omitted",
        "postgres_mission_grant.py",
        "            if _revocation_digest(row[1], revoked) != row[3]:\n",
        "            if False:\n",
        "../integration/postgres/test_postgres_mission_grant.py::"
        "test_revocation_single_field_tampering_cannot_reactivate",
    ),
    Mutation(
        "domain-plan-full-grant-mission-comparison-omitted",
        "durable_domain_gate.py",
        'if canonical(grant.mission.model_dump(mode="json")) != canonical(\n',
        'if False and canonical(grant.mission.model_dump(mode="json")) != canonical(\n',
        "../integration/postgres/test_durable_domain_gate.py::"
        "test_grant_must_share_exact_owner_config_and_full_mission",
    ),
    Mutation(
        "domain-plan-postforecast-grant-admitted",
        "durable_domain_gate.py",
        "                if instant_microseconds(grant.issued_at) > "
        "instant_microseconds(frozen.forecast_at):\n",
        "                if False:\n",
        "../integration/postgres/test_durable_domain_gate.py::"
        "test_postforecast_issued_grant_cannot_qualify_historical_plan",
    ),
)


MUTATIONS += (
    Mutation(
        "domain-admission-table-shape-comparison-omitted",
        "postgres_domain_admission.py",
        "            or _owned_shape(db, row[0]) != shape\n",
        "            or False\n",
        "../integration/postgres/test_postgres_domain_admission.py::"
        "test_extra_column_rejected_on_reopen",
    ),
    Mutation(
        "domain-admission-empty-body-admitted",
        "postgres_domain_admission.py",
        '    "CHECK(octet_length(body) BETWEEN 1 AND 131072), "\n',
        '    "CHECK(octet_length(body) BETWEEN 0 AND 131072), "\n',
        "../integration/postgres/test_postgres_domain_admission.py::"
        "test_owned_table_reopens_and_rejects_malformed_sql_rows",
    ),
)


MUTATIONS += (
    Mutation(
        "domain-admission-write-identity-ignored",
        "postgres_domain_admission.py",
        "or authority is not self.__write_authority",
        "or False",
        "../integration/postgres/test_durable_domain_admission.py::"
        "test_wrong_admission_authority_denied_before_forecast_write",
    ),
    Mutation(
        "domain-admission-final-cutoff-ignored",
        "durable_domain_admission.py",
        "validate_freeze(plan.forecast, now=final_now)\n"
        "            return receipt, admission_digest",
        "validate_freeze(plan.forecast, now=write_now)\n"
        "            return receipt, admission_digest",
        "../integration/postgres/test_durable_domain_admission.py::"
        "test_cutoff_passed_before_commit_rolls_back_both_rows",
    ),
)


MUTATIONS += (
    Mutation(
        "advertising-current-source-recheck-omitted",
        "durable_advertising_admission.py",
        "            current = owner.verify_current_domain_binding(\n"
        "                sample.tenant_id, binding, authority=self._evidence_authority\n"
        "            )\n",
        "            current = owner.historical_domain_binding(\n"
        "                binding.record_id, sample.tenant_id,\n"
        "                authority=self._evidence_authority,\n"
        "            )\n",
        "../integration/postgres/test_durable_advertising_admission.py::"
        "test_advertising_submission_rejects_retraction_and_swapped_source",
    ),
    Mutation(
        "advertising-duplicate-resolution-admitted",
        "durable_advertising_admission.py",
        "                digest = self._book._resolve(\n"
        "                    outcomes, authority=self._resolution_authority, now=now,\n"
        "                    connection=db, require_fresh=True,\n"
        "                )\n",
        "                digest = self._book._resolve(\n"
        "                    outcomes, authority=self._resolution_authority, now=now,\n"
        "                    connection=db, require_fresh=False,\n"
        "                )\n",
        "../integration/postgres/test_durable_advertising_admission.py::"
        "test_advertising_forecast_and_outcome_are_owner_guarded_and_held",
    ),
    Mutation(
        "advertising-final-forecast-confirmation-omitted",
        "durable_advertising_admission.py",
        "                self._book._confirm_fresh(db, frozen, "
        "self._book._encoded(frozen), digest)\n",
        "                pass\n",
        "../integration/postgres/test_durable_advertising_admission.py::"
        "test_advertising_final_readback_failure_rolls_back_forecast",
    ),
)


MUTATIONS += (
    Mutation(
        "sports-resolution-current-manifest-omitted",
        "durable_sports_resolution.py",
        "                manifest = verify_current_sports_manifest(\n"
        "                    plan.snapshot.manifest, owner, authority=self._evidence_authority\n"
        "                )\n",
        "                manifest = plan.snapshot.manifest\n",
        "../integration/postgres/test_durable_sports_resolution.py::"
        "test_sports_resolution_denies_retracted_source_and_wrong_admission",
    ),
    Mutation(
        "sports-resolution-duplicate-outcome-admitted",
        "durable_sports_resolution.py",
        "                digest = self._book._resolve(\n"
        "                    outcomes, authority=self._resolution_authority, now=now,\n"
        "                    connection=db, require_fresh=True,\n"
        "                )\n",
        "                digest = self._book._resolve(\n"
        "                    outcomes, authority=self._resolution_authority, now=now,\n"
        "                    connection=db, require_fresh=False,\n"
        "                )\n",
        "../integration/postgres/test_durable_sports_resolution.py::"
        "test_sports_resolution_binds_admission_and_owner_rows",
    ),
)


MUTATIONS += (
    Mutation(
        "advertising-admission-table-shape-check-omitted",
        "postgres_advertising_admission.py",
        "            or _owned_shape(db, row[0]) != shape\n",
        "            or False\n",
        "../integration/postgres/test_durable_advertising_admission.py::"
        "test_admission_table_shape_tamper_denies_resolution",
    ),
    Mutation(
        "advertising-admission-readback-omitted",
        "durable_advertising_admission.py",
        "                if self._admissions._load_locked(\n"
        "                    db, checked_sample.tenant_id, checked_sample.mission_id\n"
        "                ) != (admission, admission.sha256()):\n"
        "                    raise AdvertisingAdmissionDenied("
        "\"advertising admission readback differs\")\n",
        "                if False:\n"
        "                    raise AdvertisingAdmissionDenied("
        "\"advertising admission readback differs\")\n",
        "../integration/postgres/test_durable_advertising_admission.py::"
        "test_admission_insertion_failure_rolls_back_forecast[suppressed]",
    ),
    Mutation(
        "advertising-admission-historical-binding-omitted",
        "durable_advertising_admission.py",
        "                if historical != (expected_admission, expected_admission.sha256()):\n",
        "                if False:\n",
        "../integration/postgres/test_durable_advertising_admission.py::"
        "test_rehashed_historical_admission_row_cannot_replace_submission",
    ),
)


MUTATIONS += (
    Mutation(
        "scout-post-run-cutoff-ignored",
        "source_controller.py",
        "if now >= mission.cutoff or any(o.observed_at > now for o in observations):\n"
        '                    raise PhaseDenied('
        '"source observations unavailable after Scout dispatch")',
        "if False:\n"
        '                    raise PhaseDenied('
        '"source observations unavailable after Scout dispatch")',
        "../integration/postgres/test_source_controller.py::"
        "test_cutoff_crossed_during_scout_does_not_append_stage_or_launch_synthesis",
    ),
    Mutation(
        "scout-source-lock-released-before-stage",
        "source_controller.py",
        "                    current = gate._gate._observations(memory, request.manifest, t)\n"
        "                    if current != observations or "
        "scout_worker_sha256() != scout_sha256:\n",
        "                    current = gate._gate._observations(memory, request.manifest, t)\n"
        "                    db.commit()\n"
        "                    if current != observations or "
        "scout_worker_sha256() != scout_sha256:\n",
        "../integration/postgres/test_source_controller.py::"
        "test_retraction_serializes_with_final_source_check_and_scout_stage",
    ),
)


MUTATIONS += (
    Mutation(
        "phase-post-scout-cutoff-ignored",
        "phased_controller.py",
        "        if now > request.mission.cutoff:\n"
        "            return False\n"
        "        self._stage(\n",
        "        if False:\n"
        "            return False\n"
        "        self._stage(\n",
        "../integration/postgres/test_phased_controller.py::"
        "test_cutoff_crossing_during_scout_does_not_commit_scouted",
    ),
    Mutation(
        "phase-post-synthesis-stage-before-cutoff",
        "phased_controller.py",
        "                    saved = _SavedSynthesis("
        "hypotheses=hypotheses, forecast_at=clock.now())\n"
        "                    if saved.forecast_at > _utc(request.mission.cutoff):\n",
        "                    saved = _SavedSynthesis("
        "hypotheses=hypotheses, forecast_at=clock.now())\n"
        "                    self._stage(request, Stage.SYNTHESIZED, "
        "saved.model_dump(mode=\"json\"))\n"
        "                    if saved.forecast_at > _utc(request.mission.cutoff):\n",
        "../integration/postgres/test_phased_controller.py::"
        "test_cutoff_during_synthesis_cannot_backdate_freeze",
    ),
)


MUTATIONS += (
    Mutation(
        "phase-isolated-scout-dispatch-bypassed",
        "phased_controller.py",
        "            selected = IsolatedScout(self.sandbox).select(\n"
        "                request.mission,\n"
        "                request.observations,\n"
        "                dispatch=(grants[Capability.OBSERVE], clock.now),\n"
        "                expected_worker_sha256=scout_sha256,\n"
        "            )\n",
        "            selected = request.observations\n",
        "../integration/postgres/test_phased_controller.py::"
        "test_phased_scout_uses_bound_isolated_metadata_adapter",
    ),
    Mutation(
        "phase-scout-worker-change-before-stage-ignored",
        "phased_controller.py",
        "        if worker_current != scout_sha256:\n"
        "            raise _ScoutPreflightRejected\n",
        "        if False:\n"
        "            raise _ScoutPreflightRejected\n",
        "../integration/postgres/test_phased_controller.py::"
        "test_changed_scout_worker_after_dispatch_never_commits_stage",
    ),
)


_CURRENT_SOURCE_ANCHORS = {
    "forecast-trigger-check-omitted":
        "if len(triggers) != len(expected) or set(triggers) != expected:",
}

_CURRENT_SOURCE_REPLACEMENTS = {
    # The historical fault was an illicit Scout call during completion. The
    # implementation now has only the isolated adapter, and completion has no
    # OBSERVE grant; use the available grant to make the forbidden call attempt
    # observable without turning the mutant into an undefined-name error.
    "phase-completion-reruns-scout": (
        "        self._validate_prefix(preparation, definition)\n",
        "        self._validate_prefix(preparation, definition)\n"
        "        IsolatedScout(self.sandbox).select(\n"
        "            preparation.mission, preparation.observations,\n"
        "            dispatch=(grants[Capability.EXPERIMENT], clock.now),\n"
        "            expected_worker_sha256=scout_worker_sha256(),\n"
        "        )\n",
    ),
    "phase-post-scout-cutoff-ignored": (
        "        if now >= request.mission.cutoff:\n"
        "            return False\n"
        "        try:\n"
        "            worker_current = scout_worker_sha256()\n",
        "        if False:\n"
        "            return False\n"
        "        try:\n"
        "            worker_current = scout_worker_sha256()\n",
    ),
}


def current_mutation(mutation: Mutation) -> Mutation:
    """Rebase an applied anchor while retaining the calibrated catalog bytes."""
    replacement = _CURRENT_SOURCE_REPLACEMENTS.get(mutation.name)
    if replacement is not None:
        return replace(mutation, old=replacement[0], new=replacement[1])
    anchor = _CURRENT_SOURCE_ANCHORS.get(mutation.name)
    return replace(mutation, old=anchor) if anchor is not None else mutation


def snapshot(source: Path, target: Path) -> None:
    copy_snapshot(source, target)
    for directory in ("integration", "tools"):
        shutil.copytree(
            source / directory,
            target / directory,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )


def source_files(source: Path) -> list[Path]:
    """Inventory Python inputs plus trusted native tools and their headers."""
    return sorted(
        [p for folder in ("src", "tests", "tools", "integration")
         for p in (source / folder).rglob("*.py")]
        + list((source / "tools").rglob("*.c"))
        + list((source / "tools").rglob("*.h"))
    ) + [source / "pyproject.toml", source / "uv.lock"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--timeout", type=float, default=60)
    args = parser.parse_args(argv)
    source = Path(__file__).resolve().parents[1]
    output = args.output.resolve()
    if not output.is_relative_to((source / "artifacts").resolve()):
        parser.error("output must remain under worktree artifacts")
    if not 0 < args.timeout <= 120:
        parser.error("timeout must be in (0,120]")
    output.mkdir(parents=True, exist_ok=False)
    interpreter = source / ".venv/bin/python"
    files = source_files(source)
    before = {str(p.relative_to(source)): digest(p) for p in files}
    report: dict[str, Any] = {
        "state": "INCONCLUSIVE",
        "source_binding": "UNBOUND",
        "source_hashes": before,
        "results": [],
        "interpreter": str(interpreter),
        "interpreter_binary_sha256": digest(interpreter.resolve()),
    }
    try:
        report["git_identity"] = pinned_subject(source, before)
        report["source_binding"] = "PINNED_AT_START"
        pg_bin = validate_server_binaries(source / "artifacts/postgres-lab/install/bin")
        report["server_manifest"] = json.loads((pg_bin.parent.parent / "manifest.json").read_text())
        with owned_postgres(pg_bin, artifact_root=output / "server") as config:
            report["server_run"] = str(config.owned_root)
            config_path = config.owned_root / "connection.json"
            for mutation in MUTATIONS:
                applied = current_mutation(mutation)
                record: dict[str, Any] = {
                    "mutation": asdict(mutation),
                    "applied_mutation": asdict(applied),
                    "state": "INCONCLUSIVE",
                    "patch_sha256": hashlib.sha256(
                        json.dumps(asdict(applied), sort_keys=True).encode()
                    ).hexdigest(),
                }
                report["results"].append(record)
                location = output / mutation.name
                with tempfile.TemporaryDirectory(prefix="genesis-pg-mutation-") as temporary:
                    subject = Path(temporary) / "subject"
                    snapshot(source, subject)
                    record["test_sha256"] = digest(subject / "tests" / mutation.test.split("::")[0])
                    record["baseline"] = run_tests(
                        interpreter,
                        subject,
                        mutation.test,
                        location / "baseline",
                        args.timeout,
                        working_directory=source,
                        postgres_config=config_path,
                    )
                    if record["baseline"]["classification"] == "SURVIVED":
                        target = subject / "src/zero_day" / mutation.path
                        record["source_before_sha256"] = digest(target)
                        apply_patch(target, applied.old, applied.new)
                        record["source_after_sha256"] = digest(target)
                        record["mutant"] = run_tests(
                            interpreter,
                            subject,
                            mutation.test,
                            location / "mutant",
                            args.timeout,
                            working_directory=source,
                            postgres_config=config_path,
                        )
                        record["state"] = record["mutant"]["classification"]
                print(f"{mutation.name}: {record['state']}", flush=True)
        report["lifecycle"] = json.loads((config.owned_root / "lifecycle.json").read_text())
        if pinned_subject(source, before) != report["git_identity"]:
            raise ValueError("Git subject changed during mutation execution")
        report["source_binding"] = "PINNED_CLEAN"
    except Exception as exc:
        report["error"] = {
            "class": type(exc).__module__ + "." + type(exc).__qualname__,
            "message": str(exc),
        }
    after = {str(p.relative_to(source)): digest(p) for p in files}
    report["source_unchanged"] = before == after
    report["killed"] = sum(r["state"] == "KILLED" for r in report["results"])
    report["total"] = len(MUTATIONS)
    passed = (
        report["killed"] == len(MUTATIONS)
        and before == after
        and report["source_binding"] == "PINNED_CLEAN"
        and report.get("lifecycle", {}).get("stopped") is True
    )
    report["state"] = "PASSED" if passed else "INCONCLUSIVE"
    (output / "report.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
