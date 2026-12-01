"""Prepare singular source patches only; executes no tests or subject code."""
from pathlib import Path
import json,hashlib,ast,subprocess
P=Path(__file__).resolve().parent;R=P.parents[1];rows=[]
def add(name,path,old,new,test,native=False):
 text=(R/path).read_text();assert text.count(old)==1,(name,text.count(old));ast.parse(text.replace(old,new,1));rows.append({'name':name,'path':path,'old':old,'new':new,'test':test,'native':native,'prepared_source_sha256':hashlib.sha256(text.encode()).hexdigest(),'designated_test_sha256':hashlib.sha256((R/'tests'/test.split('::')[0]).read_bytes()).hexdigest()})
t='tools/reviewer_transport.py';c='tools/reviewer_capsule.py';o='tools/run_reviewer_capsule.py'
add('reply-fresh-attempt-ignored',t,'reply.attempt_id != task.attempt_id','False','test_reviewer_transport.py::test_reply_contradictions_never_become_transport_success[fresh-attempt]')
add('reply-task-digest-ignored',t,'or reply.task_sha256 != digest(task_wire)','or False','test_reviewer_transport.py::test_reply_contradictions_never_become_transport_success[task-digest]')
add('reply-file-observation-ignored',t,'or reply.files != task.files','or False','test_reviewer_transport.py::test_reply_contradictions_never_become_transport_success[digest]')
add('reply-response-digest-ignored',t,'if reply.response_sha256 != digest(DOMAIN + preimage):','if False:','test_reviewer_transport.py::test_reply_contradictions_never_become_transport_success[response-digest]')
add('reply-canonical-shape-ignored',t,'if stdout != canonical(reply.model_dump(mode="json")) + "\\n":','if False:','test_reviewer_transport.py::test_ambiguous_or_unbounded_json_is_not_an_observation[noncanonical]')
add('reference-file-hash-ignored',t,'or digest(body) != sha256','or False','test_reviewer_transport.py::test_changed_reference_bytes_are_not_a_public_reference[definition]')
add('worker-echoes-expected-files','tools/reviewer_transport_worker.py','"name": name, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()','"name": name, "bytes": task["files"][len(files)]["bytes"], "sha256": task["files"][len(files)]["sha256"]','test_reviewer_transport.py::test_reader_opens_bytes_instead_of_echoing_expected_hashes')
add('capsule-startup-completeness-bypassed',c,'def _startup(report: IsolationReport, canaries: tuple[Path, Path]) -> dict[str, Any]:\n','def _startup(report: IsolationReport, canaries: tuple[Path, Path]) -> dict[str, Any]:\n    return {"backend": report.backend, "checks": []}\n','test_reviewer_capsule.py::test_one_true_startup_check_is_not_complete_isolation',True)
add('capsule-post-return-integrity-ignored',c,'            _require(_snapshot_inputs(inputs, files) == original, "inputs changed after return")\n','','test_reviewer_capsule.py::test_post_return_input_change_cannot_publish_transport_success',True)
add('capsule-receipt-readback-skipped',c,'        _read_checked(pending, wire)\n','','test_reviewer_capsule.py::test_silent_receipt_write_corruption_is_detected_before_publication',True)
add('capsule-exclusive-publication-bypassed',c,'        publish_exclusively(pending, output / "receipt.json")','        pending.replace(output / "receipt.json")','test_reviewer_capsule.py::test_terminal_collision_preserves_existing_bytes_and_reports_failure',True)
add('mandatory-readback-byte-check-disabled',c,'    _require(body == expected, "operator file readback mismatch")','    _require(True, "operator file readback mismatch")','test_reviewer_capsule_cli.py::test_receipt_corruption_cannot_produce_source_bound_success')
add('capsule-existing-attempt-adopted',c,'    output.mkdir(mode=0o700, exist_ok=False)','    output.mkdir(mode=0o700, exist_ok=True)','test_reviewer_capsule.py::test_existing_or_incomplete_attempt_is_preserved_without_dispatch')
add('operator-post-source-check-disabled',o,'        if after != before:','        if False:','test_reviewer_capsule_cli.py::test_changed_post_source_keeps_transport_but_no_operator_success')
add('operator-final-receipt-identity-disabled',o,'        if _read_checked(output / "receipt.json", body) != receipt_identity:','        if False:','test_reviewer_capsule_cli.py::test_receipt_changed_during_postflight_cannot_publish_operator[None]')
add('operator-pending-readback-skipped',o,'        _read_checked(pending, encoded)\n','','test_reviewer_capsule_cli.py::test_operator_write_corruption_is_detected')
add('operator-exclusive-publication-bypassed',o,'        publish_exclusively(pending, output / "operator.json")','        pending.replace(output / "operator.json")','test_reviewer_capsule_cli.py::test_operator_publication_collision_preserves_record')
add('operator-existing-output-precheck-skipped',o,'    if output.exists() or output.is_symlink():','    if False:','test_reviewer_capsule_cli.py::test_existing_output_is_not_adopted_or_modified')
(P/'catalog.json').write_text(json.dumps({'version':1,'state':'PREPARATION_ONLY_NOT_EXECUTED','mutations':rows},indent=2)+'\n');print('validated',len(rows),'unique singular syntactically valid patches; NOtests executed')
