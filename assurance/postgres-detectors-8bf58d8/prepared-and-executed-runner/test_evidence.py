"""Pure stdlib synthetic evidence controls. Never import a PostgreSQL harness."""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from xml.sax.saxutils import quoteattr

ROOT=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('prepared_runner',ROOT/'run.py')
runner=importlib.util.module_from_spec(spec);spec.loader.exec_module(runner)
PLAN=json.loads((ROOT/'plan.json').read_text())


def evidence(directory,mutation,*,wrong_case=False,wrong_module=False,unrelated=False,multi=False,kind='failure',wrong_class=False,baseline=False):
    name=mutation['test'].split('::')[1]
    classname=mutation['test'].split('::')[0].removeprefix('../').removesuffix('.py').replace('/','.')
    expected={'queue-expiry-automatic-redelivery':('builtins.AssertionError','AssertionError: expired jobs must become HELD without transient automatic redelivery'),
              'evidence-append-event-cap-ignored':('pytest.fail','Failed: event cap must deny before applying the new operation')}[mutation['name']]
    if wrong_case:name='unrelated_test'
    if wrong_module:classname='unrelated.module'
    diagnostic='AssertionError: unrelated failure' if unrelated else expected[1]
    issue='' if baseline else '<'+kind+' message='+quoteattr(diagnostic)+'/>'
    cases=f'<testcase classname={quoteattr(classname)} name={quoteattr(name)}>{issue}</testcase>'
    if multi:cases+=f'<testcase classname={quoteattr(classname)} name="extra"/>'
    count=2 if multi else 1
    fields={'tests':count,'failures':int(not baseline and kind=='failure'),'errors':int(not baseline and kind=='error'),'skipped':int(not baseline and kind=='skipped')}
    attrs=' '.join(k+'='+quoteattr(str(v)) for k,v in fields.items())
    path=directory/'junit.xml';path.write_text('<testsuites><testsuite '+attrs+'>'+cases+'</testsuite></testsuites>')
    classes=[] if baseline else ['zero_day.job_queue.QueueConflict' if wrong_class else expected[0]]
    path.with_suffix('.classes.json').write_text(json.dumps(classes))
    result={'returncode':0 if baseline else 1,'classification':'SURVIVED' if baseline else 'KILLED'}
    return path,result


class BindingControls(unittest.TestCase):
    def test_healthy_baseline_and_intended_mutants(self):
        for mutation in PLAN['mutations']:
            with self.subTest(mutation=mutation['name']),tempfile.TemporaryDirectory(dir=ROOT) as temporary:
                path,result=evidence(Path(temporary),mutation,baseline=True)
                runner.validate_phase(mutation,path,result,baseline=True)
                path,result=evidence(Path(temporary),mutation)
                record={'state':'INCONCLUSIVE','mutant':result}
                runner.accept_mutant(record,mutation,path)
                self.assertEqual(record['state'],'KILLED')
                self.assertEqual(record['canonical_classification'],'KILLED')

    def test_rejected_evidence_never_inflates_accepted_count(self):
        changes=[{'wrong_case':True},{'wrong_module':True},{'unrelated':True},{'multi':True},{'wrong_class':True},
                 {'kind':'error'},{'kind':'skipped'}]
        for mutation in PLAN['mutations']:
            for change in changes:
                with self.subTest(mutation=mutation['name'],change=change),tempfile.TemporaryDirectory(dir=ROOT) as temporary:
                    path,result=evidence(Path(temporary),mutation,**change)
                    record={'state':'INCONCLUSIVE','mutant':result}
                    with self.assertRaises(ValueError):runner.accept_mutant(record,mutation,path)
                    self.assertEqual(record['state'],'INCONCLUSIVE')
                    self.assertEqual(record['canonical_classification'],'KILLED')
                    self.assertEqual(sum(r['state']=='KILLED' for r in [record]),0)

    def test_no_database_harness_imported(self):
        import sys
        self.assertNotIn('postgres_lab',sys.modules)
        self.assertNotIn('postgres_mutation_check',sys.modules)

    def test_clean_baseline_wrong_identity_or_case_count_refused(self):
        for mutation in PLAN['mutations']:
            for change in [{'wrong_case':True},{'wrong_module':True},{'multi':True}]:
                with self.subTest(mutation=mutation['name'],change=change),tempfile.TemporaryDirectory(dir=ROOT) as temporary:
                    path,result=evidence(Path(temporary),mutation,baseline=True,**change)
                    with self.assertRaises(ValueError):runner.validate_phase(mutation,path,result,baseline=True)


if __name__=='__main__':unittest.main(verbosity=2)
