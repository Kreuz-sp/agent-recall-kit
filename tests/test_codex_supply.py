"""Opt-in adapter tests use a temporary profile and mock transport only."""
import json

import pytest

from she_memory.tools import codex_supply as supply


@pytest.fixture
def config(workspace, tmp_path):
    path = tmp_path / 'supply.json'
    path.write_text(json.dumps({'enabled': True, 'brain_config': str(workspace['config']),
        'runtime_root': str(tmp_path / 'events'), 'service_url': 'http://127.0.0.1:18791',
        'allowed_roots': [str(tmp_path)], 'timeout_ms': 1100, 'max_items': 3, 'max_chars': 1800}), encoding='utf-8')
    return supply.load_config(path)


@pytest.mark.parametrize('prompt,kind', [
    ('滴灌阀型号', 'query'), ('岚的名字是怎么来的', 'query'), ('备份脚本在哪里', 'query'),
    ('按上次成功的方法处理', 'query'), ('继续按上次的方法修复', 'query'),
    ('嗯', 'skip'), ('继续', 'skip'), ('不要查记忆，滴灌阀型号', 'skip'),
    ('请解释这段日志：`上次滴灌阀验收失败`', 'skip'), ('那件事呢', 'ambiguous'),
])
def test_profile_objects_and_trigger_boundaries(config, prompt, kind):
    assert supply.decide(prompt, [], config)['kind'] == kind


def test_one_user_message_is_supplied_once(config, tmp_path):
    calls = []
    def query(cfg, payload, timeout):
        calls.append(payload)
        return {'status': 'ok', 'items': [{'memory_id': 'synthetic', 'source_version': 'v1',
                 'text': '滴灌阀型号为DV-12。', 'citation': {'path': '01_site.yaml', 'lines': [1, 2]}}]}
    event = {'hook_event_name': 'UserPromptSubmit', 'cwd': str(tmp_path),
             'session_id': 'synthetic-session', 'turn_id': 'turn-one', 'prompt': '滴灌阀型号'}
    emitted = []
    assert supply.supply(event, config, query, emit=emitted.append)
    assert supply.supply(event, config, query, emit=emitted.append) is None
    assert len(calls) == len(emitted) == 1
    event['turn_id'] = 'turn-two'
    supply.supply(event, config, query, emit=emitted.append)
    assert len(calls) == 2


def test_changed_source_never_injects_stale_body(config):
    result = {'status': 'insufficient', 'missing': ['source_changed'],
              'items': [{'memory_id': 'old', 'source_version': 'old', 'text': 'STALE_BODY',
                         'citation': {'path': 'entries/old.md', 'lines': [1, 2]}}]}
    output, meta = supply.render_with_meta(result, config)
    body = output['hookSpecificOutput']['additionalContext']
    assert 'STALE_BODY' not in body and 'source_changed' in body
    assert meta['source_changed'] and len(body) <= config['max_chars']
