import json
import pytest
classes = []
@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    if report.failed and call.excinfo is not None:
        kind = call.excinfo.type
        classes.append('pytest.fail' if kind is pytest.fail.Exception else
            kind.__module__ + '.' + kind.__qualname__)
def pytest_sessionfinish(session, exitstatus):
    with open('/Users/runner/work/zero-day-intelligence/zero-day-intelligence/artifacts/mutations/reservation-durable-confirmation-omitted/baseline/junit.classes.json', 'w') as stream:
        json.dump(classes, stream)
