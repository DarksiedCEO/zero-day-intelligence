import sys
from pathlib import Path
import pytest
sys.path.insert(0, str(Path.cwd() / 'tools'))
from reviewer_transport import bind_inputs, make_task, verify_reply


def test_child_nesting_failure_is_a_controlled_value_denial():
    root = Path.cwd() / 'assurance/reviewer-reference-7085b69'
    bound = bind_inputs('public-a', definition=(root/'definition.md').read_bytes(),
                        finder_contract=(root/'finder-contract.md').read_bytes(),
                        guardrails=(root/'guardrails.md').read_bytes())
    task = make_task('a'*32, 'public-a', bound, 'b'*64)
    with pytest.raises(ValueError):
        verify_reply(task, '['*1500 + '0' + ']'*1500 + '\n')
