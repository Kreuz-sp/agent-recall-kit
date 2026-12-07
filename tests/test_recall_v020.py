"""Portable regression cases: synthetic sources, no author-specific library."""
import copy
import json

import pytest

from conftest import brain, write
from she_memory.profile import DEFAULT
from she_memory.query_pipeline import classify, normalize


@pytest.mark.parametrize('question,intent', [
    ('岚的名字是怎么来的', 'origin'), ('这个名字有什么来历', 'origin'),
    ('备份脚本在哪里', 'resource_location'), ('索引配置在哪儿', 'resource_location'),
    ('怎么取消任务', 'procedure'), ('如何启动服务', 'procedure'),
])
def test_intent_does_not_confuse_origin_location_and_steps(question, intent):
    from she_memory.query_pipeline import infer_intent
    assert infer_intent(normalize(question)) == intent


@pytest.mark.parametrize('question', ['那件事呢', '上次那件事', '多少钱', '那个呢'])
def test_incomplete_reference_cannot_confirm_arbitrary_history(workspace, question):
    b = brain(workspace['config']); b.refresh()
    q = b.query(question)
    assert q['status'] == 'ambiguous'
    assert q['confirmation']['single_answer_ready'] is False
    assert 'no_context' in q['missing']


def test_fresh_unrelated_question_ignores_old_focus(workspace):
    b = brain(workspace['config']); b.refresh()
    q = b.query('火星上的咖啡机', context={'focus_terms': ['滴灌阀']})
    assert q['status'] == 'no_match'
    assert b.traces[q['query_id']]['focus_ignored'] is True


def test_unbuilt_graph_has_layers_and_trace(workspace):
    b = brain(workspace['config'])
    q = b.query('备份脚本在哪里')
    assert q['status'] == 'unavailable'
    assert not q['recall']['usable_as_clues']
    assert not q['confirmation']['single_answer_ready']
    assert b.traces[q['query_id']]['reason'] == 'graph_not_built'


def test_origin_and_resource_are_actual_source_evidence(workspace):
    write(workspace['library'] / 'entries/name.md', '# 岚的名字来历\n\n岚的名字来自山间的风，是朋友在春天取的。\n')
    write(workspace['library'] / 'knowledge/entrypoints.md', '# 备份脚本入口\n\n备份脚本位置为 tools/archive.py，用它备份资料。\n')
    b = brain(workspace['config']); b.refresh()
    for question, token, intent in [('岚的名字是怎么来的', '山间的风', 'origin'),
                                   ('备份脚本在哪里', 'tools/archive.py', 'resource_location')]:
        q = b.query(question)
        assert q['intent'] == intent
        assert 'method_steps' not in q['missing']
        assert any(token in u['text'] for u in q['items'])
        assert q['recall']['usable_as_clues']


def test_unknown_project_does_not_borrow_a_generic_path(workspace):
    write(workspace['library'] / 'knowledge/scripts.md', '# 备份脚本\n\n资料备份脚本在 tools/archive.py。\n')
    b = brain(workspace['config']); b.refresh()
    q = b.query('月球火箭项目备份脚本在哪里')
    assert not q['confirmation']['single_answer_ready']


def test_only_refresh_advances_refresh_metadata(workspace):
    b = brain(workspace['config']); b.refresh()
    before = b.health()
    assert before['version'] == '0.2.0'
    assert before['last_refresh_revision'] == before['revision']
    uid = b.store.read()['units'][0]['id']
    b.edit('pin', {'unit_id': uid}, before['revision'], 'pin-refresh-metadata')
    after = b.health()
    assert after['revision'] > before['revision']
    assert after['last_refresh_revision'] == before['last_refresh_revision']
    assert after['last_refreshed_at'] == before['last_refreshed_at']
    b.refresh()
    assert b.health()['last_refresh_revision'] > after['last_refresh_revision']


def unit(identity, body, path='entries/maintenance.md'):
    return {'id': identity, 'path': path, 'kind': 'entry', 'heading_path': ['维护报告', '说明'],
            'body': body, 'search_text': body, 'locator': 'md:维护报告/说明'}


def decide_pair(a, b, limit=3):
    norm = normalize('维护的结论是什么')
    norm['fact'] = True
    return classify([(10, a, ['维护']), (10, b, ['维护'])], norm,
                    df={'维护': 1}, total=2, allow_common=True,
                    text='维护的结论是什么', max_items=limit, return_meta=True)


def test_identical_same_source_conclusions_can_merge_but_keep_sources():
    a, b = unit('a', '维护已完成。'), unit('b', '维护已完成。')
    status, chosen, rivals, meta = decide_pair(a, b)
    assert status == 'ok' and meta['merged']
    assert {u['id'] for u in chosen} == {'a', 'b'} and not rivals


@pytest.mark.parametrize('left,right', [
    ('命令是 `a  b`。', '命令是 `a b`。'),
    ('输出是 “ready  now”。', '输出是 “ready now”。'),
    ('```text\na  b\n```', '```text\na b\n```'),
    ('值为 `a,b`。', '值为 `a;b`。'),
    ('    a  b\n', '    a b\n'),
])
def test_literal_spacing_and_punctuation_never_disappear_in_merge(left, right):
    status, _, _, _ = decide_pair(unit('a', left), unit('b', right))
    assert status == 'ambiguous'


def test_cross_document_and_budget_conflicts_stay_ambiguous():
    a, b = unit('a', '维护已完成。'), unit('b', '维护已完成。', 'entries/other.md')
    assert decide_pair(a, b)[0] == 'ambiguous'
    b['path'] = a['path']
    assert decide_pair(a, b, limit=1)[0] == 'ambiguous'


def test_full_rival_set_is_checked_before_display_truncation():
    rows = [(10, unit(str(i), '维护已完成。'), ['维护']) for i in range(6)]
    status, _, _, meta = classify(rows, normalize('维护现在什么状态'), df={'维护': 1}, total=6,
                                 allow_common=True, text='维护现在什么状态', max_items=5, return_meta=True)
    assert status == 'ambiguous' and meta['skip_reason'] == 'exceeds_max_items'


@pytest.mark.parametrize('body', ['**解决**：还没解决', '**绕法**：暂无可用绕法', '**排查**：待排查'])
def test_unsolved_placeholders_do_not_confirm_methods(body):
    from she_memory.query_pipeline import needs_more_evidence
    from she_memory.profile import Profile, STARTER
    p = copy.deepcopy(STARTER)
    p['evidence'] = {'marks': {'has_method': '解决|绕法|排查'},
                     'rules': [{'code': 'method_steps', 'when_target': 'method', 'require': ['has_method']}]}
    norm = normalize('上次故障怎么解决'); norm['target'] = 'method'; norm['history'] = False
    u = unit('x', body)
    assert 'method_steps' in needs_more_evidence(norm, u, Profile(p), units=[u])


def test_non_thread_sources_can_supply_the_real_method():
    from she_memory.query_pipeline import needs_more_evidence
    from she_memory.profile import Profile, STARTER
    p = copy.deepcopy(STARTER)
    p['evidence'] = {'marks': {'has_method': '步骤|方法'},
                     'rules': [{'code': 'method_steps', 'when_target': 'method', 'require': ['has_method']}]}
    norm = normalize('怎么处理故障'); norm['target'] = 'method'; norm['history'] = False
    first, second = unit('a', '故障仍在排查。'), unit('b', '方法：先断电，再更换保险丝。')
    assert needs_more_evidence(norm, first, Profile(p), units=[first, second]) == []
    second['kind'] = 'thread_row'
    assert 'method_steps' in needs_more_evidence(norm, first, Profile(p), units=[second])
