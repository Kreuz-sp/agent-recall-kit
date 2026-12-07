"""Profile-driven retrieval, conservative same-source merging and evidence sufficiency."""
import json
import math
import re
from pathlib import Path
from .graph import alias_matches, tokens
from .profile import DEFAULT as DEFAULT_PROFILE
STOP_WORDS = frozenset(DEFAULT_PROFILE.get("stop_words") or [])


ORIGIN_HINT = (
    r"(?:是怎么|怎么|如何)(?:来|起|取|定下来|定名|得名|命名|认识|开始)的|"
    r"(?:名字|网名|称呼|叫法|昵称).{0,6}(?:怎么来|来历|由来|起源|为什么叫|谁取|谁起)|"
    r"为什么叫|来历|由来|起源"
)


RESOURCE_LOCATION_HINT = (
    r"(?:脚本|工具|配置|文件|目录|入口|文档|手册|模板|路径|备份|索引|自检|服务|命令|启动脚本|知识库|记忆库|项目|仓库)"
    r".{0,10}(?:在哪|在哪里|在哪儿|路径|位置|是哪个|叫什么|怎么找|放哪|存在哪|用哪个)|"
    r"(?:在哪|在哪里|在哪儿|哪个脚本|哪个文件|什么路径|什么位置)"
    r".{0,10}(?:脚本|工具|配置|备份|索引|自检|记忆库|文档|入口)"
)


EXPERIENCE_RECALL_HINT = (
    r"帮我回忆|回忆一下|还记得|记不记得|以前说过|之前提过|上次说过|"
    r"聊过什么|当时发生|说过什么|约过什么|怎么回事"
)


NON_METHOD_HOW_RE = re.compile(
    r"(?:是怎么|怎么|如何)(?:来的|起的|取的|定下来的|定名的|得名的|命名的|认识的|开始的|变成的|变了)|"
    r"(?:是怎么|怎么|如何)(?:来|起|取)(?=的(?:$|[\s？?！!。，,])|$|[\s？?！!。，,呀啊呢吗])|"
    r"怎么样|怎么了|怎么回事|怎么看(?=$|[\s？?！!。，,呢呀啊])|怎么找"
)


BARE_CONTEXT_REF_RE = re.compile(
    r"^(?:欸|诶)?\s*(?:上次|之前|当时|那次|上回)?\s*"
    r"(?:那件|这件|那个|这个|那回|那次|之前的|它|他|她)?(?:事|事情|东西|问题)?(?:的)?(?:呢|怎么样|如何|咋样|然后呢|接着呢)?\s*[？?]*$|"
    r"^(?:后来|现在|最近|目前)?(?:怎么样|进展怎么样|怎么了|还有吗|到了没|到没到|多少钱|多大|什么型号|哪台|哪款|怎么验|要验什么)[？?呢吗呀啊]*$"
)


STRONG_CONTEXT_REF_RE = re.compile(
    r"那件事|那回|上次那件|之前那件|那个呢|这个呢|之前的呢|然后呢|接着呢|"
    r"(?:^|[，,。\s])(?:它|他|她)(?:的|现在|后来|怎么样|怎么了|呢|到了没|多少钱|多大|是哪)"
)


SOFT_CONTEXT_PREF_RE = re.compile(
    r"按.{0,6}(?:上次|之前|以前|原来|旧|成功).{0,6}(?:方法|做法|办法|方案|来|处理|修复|做)"
)


ORIGIN_LOCATOR_HINT = re.compile(r"名字|来处|来历|由来|起源|诞生|起名|name|birth", re.I)


RESOURCE_LOCATOR_HINT = re.compile(r"入口|脚本|地图|位置|路径|entrypoint|script", re.I)


RESOURCE_BODY_PATH_HINT = re.compile(r"[A-Za-z]:\\|\.(?:py|mjs|js|ps1|sh|json|ya?ml)\b")


DIRECT_METHOD_EVIDENCE_RE = re.compile(
    r"怎么做|怎么验|方法|步骤|做法|回读|断言|验证|"
    r"解决(?:办法|步骤|方案)|排查(?:步骤|顺序|清单|方法)"
)


METHOD_LABEL_RE = re.compile(
    r"(?:^\s*[-*•]?\s*)?(?:\*\*)?"
    r"(?:解决|对策|修法|绕法|纪律|处理方式|操作步骤|排查)"
    r"(?:\s*[（(][^）)\n]{0,12}[）)])?"
    r"(?:\*\*)?\s*[：:]\s*(.*)$"
)


UNSOLVED_METHOD_RE = re.compile(
    r"还没解决|尚未解决|暂未解决|未解决|无解|尚无结论|暂无(?:可用)?(?:绕法|解决|办法|方法|步骤|对策|方案)?|"
    r"没有(?:可用)?(?:绕法|解决|办法|方法|步骤|对策)|以后再排查|仍需排查|留待.{0,4}排查|待排查|待查明"
)


ORIGIN_SHELL_RE = re.compile(
    r"(?:是怎么|怎么|如何)(?:来的|起的|取的|定下来的|定名的|得名的|命名的|认识的|开始的)|"
    r"为什么叫|来历|由来|起源|名字|网名|称呼|叫法|昵称|谁取的?|谁起的?|这个|那个|的|是|吗|呢|啊|呀|[？?！!。，,\s]+"
)


RESOURCE_SHELL_RE = re.compile(
    r"启动脚本|脚本|工具|配置|文件|目录|入口|文档|手册|模板|路径|位置|命令|"
    r"在哪里|在哪儿|在哪|哪里|用哪个|哪个|怎么找|怎么启动|放哪|存在哪|是什么|叫什么|的|在|吗|呢|啊|呀|[？?！!。，,\s]+"
)


RESOURCE_GENERIC_TERMS_RE = re.compile(
    r"记忆库|知识库|记忆大脑|工作区|备份|索引|自检|生成|维护|启动|服务|本地|自动|供给|重建|检查|控制|诊断|健康|环境|管理|同步|运维|地图|项目|仓库"
)


COMPLEMENTARY_KINDS = {"entry", "knowledge", "experience"}


SPECIFIC_INTENT_HINT = r"进展|状态|下一步|边界|结论|结果|原因|办法|做法|方案|怎么|如何|是否|有没有|到没到|到了没"


TRAILING_PARTICLE_RE = re.compile(r"(?:[\s？?！!。，、,.~～]+|(?:吗|呢|啊|呀|吧|嘛|么)(?=[\s？?！!。，、,.~～]*$))+$")


MULTI_TOPIC_DOC_HINT = r"补账|长窗交接|日结|窗口总结|汇总"


SECTION_CONFLICT_HEADING_HINT = (
    r"随后|更正|改口|修正|撤回|作废|推翻|回滚|已取消|旧版|新版|"
    r"计划|实测|之前|之后|第二轮|复核|结案"
)


SECTION_DATE_HINT = r"(?:202\d[-/.]\d{1,2}[-/.]\d{1,2})|(?:(?<!\d)\d{1,2}-\d{1,2}(?!\d))"


BODY_POLARITY_PAIRS = [
    (r"已到货|已收到|已签收|已下单|已购买", r"未到货|没到货|尚未到货|尚未下单|未下单|没下单|未购买"),
    (r"已完成|已通过|已实测|已验通|已接入|已上线|已修复|已结案", r"未完成|未通过|未实测|实测未做|尚未验证|尚未实测|未接入|未修复|未做|失败"),
    (r"(?<!不)支持|(?<!不)可用|(?<!不)可行|已开启|已启用|(?<!不)允许", r"不支持|不可用|不可行|已关闭|已禁用|已停用|禁止|不允许"),
]


BODY_SUBOBJECT_PAIRS = [
    (r"主屏|主显示器", r"副屏|副显示器"),
    (r"旧计划|原计划|原方案|预期", r"实际|实测结果|现役"),
    (r"旧版|初版|老电脑", r"新版|现版|新电脑"),
    (r"本地|局域网|离线", r"云端|公网|在线"),
    (r"Windows", r"Linux|macOS"),
    (r"测试环境|沙箱", r"生产环境|正式环境"),
    (r"白班|白天", r"夜班|中班"),
]


CONDITION_CLAUSE_RE = re.compile(r"(?:仅限|只在|前提是|仅在|如果是|如果|(?<!假)若(?!干)|当[^，。；;\n！？!]+时)[^，。；;\n！？!]*")


VALUE_UNIT_RE = re.compile(r"(?<![:\d.])([+-]?\d+(?:\.\d+)?)\s*(gb|mb|tb|w|hz|px|像素|%|元|块|小时|分钟|秒|个|台|张)(?![a-z0-9])", re.I)


COMPLEMENTARY_GROUP_RE = re.compile(r"<!--\s*complementary-group\s*:\s*([a-z0-9_.-]+)\s*-->", re.I)


COMPLEMENTARY_GROUP_LINE_RE = re.compile(r"^[ ]{0,3}<!--\s*complementary-group\s*:\s*([a-z0-9_.-]+)\s*-->[ \t]*$", re.I)


STRIP_XREF_TAIL_RE = re.compile(r"[，,；;。.\s]*(?:详见上文|详见下文|见上节|见下节|如上所述|同上节|如前所述|见下文|见上文)[。.\s]*$")


STRUCTURAL_HEADINGS = {
    "摘要", "总结", "小结", "概览", "概述", "边界", "当前边界",
    "下一步", "下一步边界", "下一步与当前边界", "交班", "交班一句", "给下一班的一句话",
    "一句话", "说明", "补充", "补充说明", "备注", "附注", "结论", "结论要点", "要点",
}


STRUCTURAL_INDEXED_RE = re.compile(r"^(?:节[一二三四五六七八九十\d]+|第[一二三四五六七八九十\d]+节)$")


HEADING_PREFIX_RE = re.compile(r"^(?:[一二三四五六七八九十]+[、.．]|\d+[、.．)]|（[一二三四五六七八九十\d]+）|\([一二三四五六七八九十\d]+\))\s*")


FENCE_OPEN_RE = re.compile(r"^[ ]{0,3}(`{3,}|~{3,})")


CLAUSE_SPLIT_RE = re.compile(r"[。；;！？!，,\n]+")


def _has(pattern, text):
    return bool(re.search(pattern, text, re.I))


def _classify_context_dependency(norm, text):
    """划分上下文焦点依赖层级，返回 (needs_focus, requires_focus)。

    - requires_focus=True：孤立指代、残缺指代或省主语纯属性追问（如“上次那件事”“那件事呢”“多少钱”），
      有焦点走 focus，缺焦点必须返回 ambiguous/no_context，绝不全文搜索胡乱确认任意旧事；
    - needs_focus=True, requires_focus=False：弱延续偏好（如“按上次成功的方法处理”），
      有焦点优先走 focus，无焦点仍允许以原句搜索候选；
    - 两者皆 False：完整显式新主题，绝不被无关旧焦点劫持。
    """
    q = (text or "").strip()
    if not q:
        return False, False
    if norm.get("focus_only"):
        return True, True
    if norm.get("objects") or norm.get("navigation") or norm.get("origin") or norm.get("resource_location"):
        return False, False
    if BARE_CONTEXT_REF_RE.fullmatch(q) or STRONG_CONTEXT_REF_RE.search(q):
        return True, True
    if norm.get("target") and norm.get("target") != "method":
        stripped = q
        for _, pat, _, _ in norm.get("_target_patterns", []):
            stripped = re.sub(pat, "", stripped, flags=re.I)
        stripped = re.sub(r"[，。？！?!、\s的了呢吗啊呀吧是什么有在要还都就]", "", stripped)
        if len(stripped) <= 2:
            return True, True
    if SOFT_CONTEXT_PREF_RE.search(q):
        return True, False
    return False, False


def _has_context_dependency(norm, text):
    needs_focus, _ = _classify_context_dependency(norm, text)
    return needs_focus


def infer_intent(norm):
    """细分查询意图，避免把起源、资源位置、经历回顾与操作方法混为一谈。"""
    if norm.get("navigation"):
        return "navigation"
    if norm.get("origin"):
        return "origin"
    if norm.get("resource_location"):
        return "resource_location"
    if norm.get("procedure"):
        return "procedure"
    if norm.get("history"):
        return "history"
    if norm.get("experience_recall"):
        return "experience_recall"
    if norm.get("fact"):
        return "current_fact"
    return "evidence_lookup"


def summarize_recall_and_confirmation(status, intent, items, missing, conflicts, stale=False):
    """拆开「召回相关线索（recall）」与「单一确认答案（confirmation）」两层语义。

    - recall：说明是否召回了可供参考的相关记忆材料，不把 non-ok 等同于没有记忆；
    - confirmation：说明这批材料能否支撑单一确认结论，守住冲突/缺项/版本过时底线。
    """
    item_count = len(items or [])
    has_clues = item_count > 0
    sources_fresh = not bool(stale)
    usable_as_clues = has_clues and sources_fresh
    missing_list = list(missing or [])
    has_conflicts = bool(conflicts)

    if stale:
        level = "stale"
    elif status == "ok":
        level = "confirmed"
    elif status == "navigation":
        level = "navigation_index"
    elif status == "ambiguous":
        level = "ambiguous"
    elif status == "insufficient" and has_clues:
        level = "partial"
    else:
        level = "none"

    recall = {
        "has_clues": has_clues,
        "clue_count": item_count,
        "intent": intent,
        "sources_fresh": sources_fresh,
        "usable_as_clues": usable_as_clues,
    }
    confirmation = {
        "level": level,
        "single_answer_ready": status == "ok",
        "needs_more_evidence": missing_list,
        "has_conflicts": has_conflicts,
    }
    return recall, confirmation


def _extract_subject_anchors(text, origin=False, resource_location=False):
    """提取剥离位置/起源壳词后的主题锚点与项目限定词，返回 (subject_anchors, subject_qualifiers)。

    - subject_anchors：剥离壳词后的主题实词（绝不含残留壳字如“里”）；
    - subject_qualifiers：资源位置问句中进一步剥离共享资源类型词后的特定项目限定词
      （如“火星火箭记忆库备份脚本在哪里”→“火星火箭”），防止共享泛词掩盖未知项目绑定。
    """
    shell_re = ORIGIN_SHELL_RE if origin else (RESOURCE_SHELL_RE if resource_location else None)
    if shell_re is None:
        return [], []
    residual = shell_re.sub(" ", text or "").strip()
    if not residual:
        return [], []
    anchors = set(tokens(residual)) - STOP_WORDS
    # 兼容起源问法里的单字核心人物主体（例如“岚”）
    if origin:
        for run in re.findall(r"[\u4e00-\u9fff]+", residual):
            if len(run) == 1 and run not in STOP_WORDS:
                anchors.add(run)

    qualifiers = []
    if resource_location:
        qual_text = RESOURCE_GENERIC_TERMS_RE.sub(" ", residual).strip()
        q_set = set()
        for run in re.findall(r"[\u4e00-\u9fff]{2,}|[a-zA-Z][a-zA-Z0-9_-]{1,}", qual_text):
            if run in STOP_WORDS:
                continue
            q_set.add(run)
            if re.fullmatch(r"[\u4e00-\u9fff]+", run) and len(run) > 2:
                q_set.update(run[i:i + 2] for i in range(len(run) - 1))
        qualifiers = sorted(q_set)
    return sorted(anchors), qualifiers


def normalize(text, profile=DEFAULT_PROFILE):
    words_extra = []
    objects = []
    for oid, pattern, words in profile.objects():
        if _has(pattern, text):
            objects.append(oid)
            words_extra.extend(words)
    origin = _has(ORIGIN_HINT, text)
    resource_location = _has(RESOURCE_LOCATION_HINT, text)
    method_text = NON_METHOD_HOW_RE.sub("", text)
    targets = [t[0] for t in profile.targets() if _has(t[1], method_text if t[0] == "method" else text)
               and not (t[0] == "method" and (origin or resource_location))]
    device_cfg = profile.get("device") or {}
    device = None
    if device_cfg.get("secondary") and _has(device_cfg["secondary"], text):
        device = "secondary"
    elif device_cfg.get("main") and _has(device_cfg["main"], text):
        device = "main"
    hints = profile.get("hints") or {}
    stop_words = set(profile.get("stop_words") or [])
    norm = {
        "origin": origin,
        "resource_location": resource_location,
        "experience_recall": _has(EXPERIENCE_RECALL_HINT, text),
        "_target_patterns": profile.targets(),
        "objects": objects,
        "target": targets[0] if targets else None,
        "targets": targets,
        "device": device,
        "history": _has(hints.get("history", r"$^"), text),
        "procedure": _has(hints.get("procedure", r"$^"), method_text) and not origin and not resource_location,
        "fact": _has(hints.get("fact", r"$^"), text),
        "navigation": _has(hints.get("navigation", r"$^"), text),
        "focus_only": bool(re.search(hints.get("focus_only", r"$^"), text.strip())),
        "words": set(w for w in tokens(text + " " + " ".join(words_extra))
                      if w not in stop_words and not any(s in w for s in stop_words)),
        "verbatim": re.sub(r"\s+", "", text).lower(),
    }

    norm["subject_anchors"], norm["subject_qualifiers"] = _extract_subject_anchors(text, origin, resource_location)
    norm["needs_focus"], norm["requires_focus"] = _classify_context_dependency(norm, text)
    return norm


def route(norm, has_focus=False):
    """唯一的分支处：先目录 → 再对象 → 再依赖上下文的焦点 → 再缺焦点的强指代 → 否则全文搜索。"""
    if norm["navigation"]:
        return "navigation"
    if norm["objects"]:
        return "object"
    if has_focus and norm.get("needs_focus", True):
        return "focus"
    if norm["focus_only"] or norm.get("requires_focus"):
        return "ambiguous"
    return "search"


def score_unit(unit, norm, df=None, total=1, profile=DEFAULT_PROFILE):
    match = norm["words"] & tokens(unit["search_text"])
    if not match:
        return 0.0, []
    scoring = profile.scoring()
    locator = unit.get("locator") or ""

    def rarity(w):
        d = (df or {}).get(w, 1)
        return min(1 + math.log(max(total, 2) / max(d, 1)), 1.6)

    base = sum(min(len(w), 4) * rarity(w) for w in match) / math.sqrt(1 + len(unit["search_text"]) / 600)
    bonus = 1.0
    # 目标字段属于同一对象才加权（locator_pattern 由 profile 给）
    if norm["target"]:
        pattern = profile.target_locator(norm["target"])
        if pattern and re.search(pattern, locator):
            bonus *= scoring.get("target_bonus", 2.2)
    # 领域字段加权（例如"实测"优先于"计划"），由 profile 声明
    for rule in scoring.get("locator_bonuses") or []:
        if rule.get("when_target") and norm.get("target") != rule["when_target"]:
            continue
        if re.search(rule["pattern"], locator):
            bonus *= rule.get("factor", 1.0)
    if norm.get("device") and locator and ("/" + norm["device"] + "/") in locator:
        bonus *= scoring.get("device_bonus", 1.8)
    if norm.get("focus") and any(w in (unit["search_text"] or "") for w in norm["focus"]):
        bonus *= scoring.get("focus_bonus", 2.2)
    kind_bonus = scoring.get("kind_bonus") or {}
    bonus *= float(kind_bonus.get(unit["kind"], 1.0))
    heading = " ".join(unit.get("heading_path") or []) + " " + locator
    if norm.get("origin") and ORIGIN_LOCATOR_HINT.search(heading):
        bonus *= 1.45
    if norm.get("resource_location"):
        if RESOURCE_LOCATOR_HINT.search(heading): bonus *= 1.35
        if RESOURCE_BODY_PATH_HINT.search(unit.get("body") or ""): bonus *= 1.15
    # 方法类：正文真的覆盖问句关键词、并且可验证，才更像"对症"的那一节
    if norm["procedure"]:
        body_hits = len(norm["words"] & tokens(unit["body"] or ""))
        bonus *= 1 + scoring.get("procedure_body_bonus", 0.18) * body_hits
        if scoring.get("procedure_verifiable_pattern") and \
                re.search(scoring["procedure_verifiable_pattern"], unit["body"] or ""):
            bonus *= scoring.get("procedure_verifiable_bonus", 1.4)
    # 评测回显：正文里逐字重复了问句/描述检索行为本身，降权（不排除）
    text_norm = re.sub(r"\s+", "", unit["body"] or "").lower()
    if norm["verbatim"] and len(norm["verbatim"]) >= scoring.get("verbatim_min_chars", 6) \
            and norm["verbatim"] in text_norm:
        bonus *= scoring.get("verbatim_penalty", 0.4)
    echo = (profile.get("hints") or {}).get("echo")
    if echo and re.search(echo, unit["body"] or ""):
        bonus *= scoring.get("echo_penalty", 0.6)
    return base * bonus, match


def rank(units, norm, profile=DEFAULT_PROFILE):
    usable = [u for u in units if u["kind"] != "source_metadata"]
    df = {}
    for u in usable:
        for w in (norm["words"] & tokens(u["search_text"])):
            df[w] = df.get(w, 0) + 1
    total = len(usable)
    ranked = []
    for unit in usable:
        value, match = score_unit(unit, norm, df, total, profile)
        if value > 0:
            ranked.append((value, unit, match))
    ranked.sort(key=lambda x: -x[0])
    return ranked


def has_specific_intent(norm, text):
    """方案 B 必要条件：先剥离尾部标点与孤立语气助词，再判断是否带实际询问意图。"""
    if (norm.get("target") or norm.get("procedure") or norm.get("history")
            or norm.get("fact") or norm.get("origin")
            or norm.get("resource_location") or norm.get("experience_recall")):
        return True
    cleaned = (text or "").strip()
    while True:
        nxt = TRAILING_PARTICLE_RE.sub("", cleaned).strip()
        if nxt == cleaned:
            break
        cleaned = nxt
    if not cleaned:
        return False
    return bool(re.search(SPECIFIC_INTENT_HINT, cleaned))


def _leading_indent_columns(line):
    """按 CommonMark 4 列制表位计算行首空白列宽（支持空格与 Tab 混合缩进）。"""
    cols = 0
    for ch in line:
        if ch == " ":
            cols += 1
        elif ch == "\t":
            cols += 4 - (cols % 4)
        else:
            break
    return cols


def _is_indented_code_line(line):
    return bool(line.strip()) and _leading_indent_columns(line) >= 4


def _is_ascii_alpha(ch):
    return ch.isascii() and ch.isalpha()


def _split_protected_spans(text):
    """按词法切分围栏代码、缩进代码、行内代码与完整引号家族字面量，返回 [(kind, chunk)]。

    kind 为 'lit'（逐字保护，不做任何空白/标点/注释/互指清理）或 'prose'（普通叙述）。
    遇到未闭合围栏、未闭合反引号或未闭合引号时返回 None（无法可靠划分，调用方保守跳过）。
    """
    lines = text.splitlines(keepends=True)
    # 1) 块级切分：围栏代码块（``` / ~~~）与 Markdown 缩进代码块（空行或段首后的 >=4 空格 / 制表符行）
    blocks = []
    prose_buf = []
    fence_char = None
    fence_len = 0
    fence_buf = []
    idx = 0
    n_lines = len(lines)
    prev_blank = True
    while idx < n_lines:
        ln = lines[idx]
        if fence_char is not None:
            close_m = re.match(rf"^[ ]{{0,3}}{re.escape(fence_char)}{{{fence_len},}}[ \t]*\r?\n?$", ln)
            if close_m:
                # 仅剥离闭合围栏行外的尾换行并归入后续 prose，保留真实行边界（围栏内部所有换行、缩进、# 注释原样保留）
                nl_m = re.search(r"\r?\n$", ln)
                fence_buf.append(ln[:nl_m.start()] if nl_m else ln)
                blocks.append(("lit", "".join(fence_buf)))
                fence_char = None
                fence_len = 0
                fence_buf = []
                if nl_m:
                    prose_buf.append(nl_m.group(0))
                prev_blank = True
                idx += 1
                continue
            fence_buf.append(ln)
            idx += 1
            continue

        # 围栏代码开启
        m = FENCE_OPEN_RE.match(ln)
        if m:
            if prose_buf:
                blocks.append(("prose", "".join(prose_buf)))
                prose_buf = []
            fence_char = m.group(1)[0]
            fence_len = len(m.group(1))
            fence_buf = [ln]
            prev_blank = False
            idx += 1
            continue

        # 缩进代码块（段首或空行后，按列宽 >= 4 的空格/Tab 混合缩进非空行；连同中间夹杂的空行一并逐字保护）
        if prev_blank and _is_indented_code_line(ln):
            if prose_buf:
                blocks.append(("prose", "".join(prose_buf)))
                prose_buf = []
            ind_buf = []
            while idx < n_lines:
                cur = lines[idx]
                if cur.strip():
                    if _is_indented_code_line(cur):
                        ind_buf.append(cur)
                        idx += 1
                        continue
                    break
                # 仅当后面还有缩进行时，中间空行才归入缩进代码块
                look = idx + 1
                while look < n_lines and not lines[look].strip():
                    look += 1
                if look < n_lines and _is_indented_code_line(lines[look]):
                    ind_buf.append(cur)
                    idx += 1
                    continue
                break
            if ind_buf:
                last = ind_buf[-1]
                nl_m = re.search(r"\r?\n$", last)
                if nl_m:
                    ind_buf[-1] = last[:nl_m.start()]
                    blocks.append(("lit", "".join(ind_buf)))
                    prose_buf.append(nl_m.group(0))
                else:
                    blocks.append(("lit", "".join(ind_buf)))
            prev_blank = True
            continue

        prose_buf.append(ln)
        prev_blank = not ln.strip()
        idx += 1

    if fence_char is not None:
        return None  # 未闭合围栏代码：无法可靠划分
    if prose_buf:
        blocks.append(("prose", "".join(prose_buf)))

    # 2) 行内切分：反引号代码与完整引号家族（ASCII 双/单引号、弯双/弯单引号、直角引号、双直角引号、书名号等）
    spans = []
    quote_pairs = {
        '"': '"',
        "“": "”",
        "‘": "’",
        "「": "」",
        "『": "』",
        "《": "》",
        "‹": "›",
        "«": "»",
    }
    unmatched_closers = {"”", "’", "」", "』", "》", "›", "»"}
    for kind, chunk in blocks:
        if kind == "lit":
            spans.append(("lit", chunk))
            continue
        i = 0
        n = len(chunk)
        buf = []

        def flush_prose():
            if buf:
                spans.append(("prose", "".join(buf)))
                buf.clear()

        while i < n:
            ch = chunk[i]
            # 行内代码：精确匹配等长反引号串
            if ch == "`":
                j = i
                while j < n and chunk[j] == "`":
                    j += 1
                ticks = j - i
                k = j
                closed = -1
                while k < n:
                    if chunk[k] == "`":
                        k2 = k
                        while k2 < n and chunk[k2] == "`":
                            k2 += 1
                        if k2 - k == ticks:
                            closed = k2
                            break
                        k = k2
                    else:
                        k += 1
                if closed == -1:
                    return None  # 未闭合反引号：无法可靠划分
                flush_prose()
                spans.append(("lit", chunk[i:closed]))
                i = closed
                continue

            # ASCII 单引号：仅当左右均为 ASCII 字母（如 don't / it's）时才视为英文撇号，紧贴中文/数字/标点均视为引号
            is_single_quote = (
                ch == "'"
                and not (i > 0 and _is_ascii_alpha(chunk[i - 1]) and i + 1 < n and _is_ascii_alpha(chunk[i + 1]))
            )
            if ch in quote_pairs or is_single_quote:
                closer = "'" if is_single_quote else quote_pairs[ch]
                k = i + 1
                closed = -1
                while k < n:
                    if chunk[k] == "\n":
                        break
                    if ch in ('"', "'") and chunk[k] == "\\" and k + 1 < n:
                        k += 2
                        continue
                    if chunk[k] == closer:
                        # 避免把引号内部英文缩写里的撇号（如 'don't'）当闭合引号
                        if closer == "'" and k > i + 1 and _is_ascii_alpha(chunk[k - 1]) and k + 1 < n and _is_ascii_alpha(chunk[k + 1]):
                            k += 1
                            continue
                        closed = k + 1
                        break
                    k += 1
                if closed == -1:
                    return None  # 未闭合引号：无法可靠划分
                flush_prose()
                spans.append(("lit", chunk[i:closed]))
                i = closed
                continue

            # 孤立的闭合弯引号/角引号（除英文排版撇号如 don’t 外）：视为无法可靠划分，保守跳过
            if ch in unmatched_closers:
                if ch == "’" and i > 0 and _is_ascii_alpha(chunk[i - 1]) and i + 1 < n and _is_ascii_alpha(chunk[i + 1]):
                    buf.append(ch)
                    i += 1
                    continue
                return None

            buf.append(ch)
            i += 1
        flush_prose()
    return spans


def _strip_leading_heading(body):
    """仅剥离本单元首行自带的 Markdown 标题行及紧随空行，绝不触碰正文内以 # 开头的行。"""
    lines = (body or "").splitlines(keepends=True)
    if lines and re.match(r"^#{1,6}\s+", lines[0]):
        lines = lines[1:]
    while lines and not lines[0].strip():
        lines = lines[1:]
    return "".join(lines)


def _strip_standalone_group_lines(prose_text):
    """仅移除普通叙述区内独占一行的合法组声明行。"""
    kept = []
    for ln in prose_text.splitlines(keepends=True):
        if COMPLEMENTARY_GROUP_LINE_RE.fullmatch(ln.rstrip("\r\n")):
            continue
        kept.append(ln)
    return "".join(kept)


def _normalize_prose_segment(seg, strip_tail=False):
    s = _strip_standalone_group_lines(seg)
    s = re.sub(r"\s+", " ", s)
    if strip_tail:
        s = STRIP_XREF_TAIL_RE.sub("", s.rstrip()).rstrip()
        if s.endswith("。"):
            s = s[:-1].rstrip()
    # 仅在两侧均为非数字字符时，将半角逗号/分号与全角逗号/分号做格式折合（不动千位分隔符等）
    s = re.sub(r"(?<!\d),(?!\d)", "，", s)
    s = re.sub(r"(?<!\d);(?!\d)", "；", s)
    # 去掉中文全角标点旁多余的排版空格（保留英文/数字/符号间空格）
    s = re.sub(r"\s*([，；：、])\s*", r"\1", s)
    return s


def _normalize_conclusion_body(body):
    """保守格式规范化：先保护围栏代码、行内代码及引用字面量，再仅对普通叙述做排版折合。

    返回不可变 token 元组 tuple[(kind, text), ...]；无法可靠划分时返回 None（调用方跳过格式合并）。
    """
    content = _strip_leading_heading(body)
    if not content.strip():
        return None

    spans = _split_protected_spans(content)
    if spans is None:
        return None

    # 判断末尾是否以普通叙述结束（仅此时允许剥离句末互指尾句与末尾中文句号）
    last_non_empty_idx = -1
    for idx in range(len(spans) - 1, -1, -1):
        k, txt = spans[idx]
        if k == "lit" or _strip_standalone_group_lines(txt).strip():
            last_non_empty_idx = idx
            break
    if last_non_empty_idx == -1:
        return None

    out = []
    for idx, (kind, chunk) in enumerate(spans):
        if kind == "lit":
            out.append(("lit", chunk))
        else:
            norm_s = _normalize_prose_segment(chunk, strip_tail=(idx == last_non_empty_idx))
            if not norm_s or (not norm_s.strip() and (idx == 0 or idx == last_non_empty_idx)):
                continue
            if out and out[-1][0] == "prose":
                merged_p = _normalize_prose_segment(out[-1][1] + norm_s, strip_tail=(idx == last_non_empty_idx))
                out[-1] = ("prose", merged_p)
            else:
                out.append(("prose", norm_s))

    # 仅清理整段最前与最后的空白（绝不碰字面量片段）
    while out and out[0][0] == "prose":
        trimmed = out[0][1].lstrip()
        if trimmed:
            out[0] = ("prose", trimmed)
            break
        out.pop(0)
    while out and out[-1][0] == "prose":
        trimmed = out[-1][1].rstrip()
        if trimmed:
            out[-1] = ("prose", trimmed)
            break
        out.pop()
    return tuple(out) if out else None


def _is_structural_heading(unit):
    """判断叶小节标题是否为已核实的纯结构性标题（不含业务决策/子对象/条件）。"""
    hp = unit.get("heading_path") or []
    if len(hp) < 2:
        return False
    # 若存在多层嵌套子标题，仅核对所有子层均不含非结构业务词
    for raw in hp[1:]:
        clean = HEADING_PREFIX_RE.sub("", (raw or "").strip()).strip()
        if clean not in STRUCTURAL_HEADINGS and not STRUCTURAL_INDEXED_RE.fullmatch(clean):
            return False
    return True


def _explicit_group_id(body):
    """按统一词法边界提取普通叙述区内的独立组声明行；无法可靠切分时返回 None。"""
    content = _strip_leading_heading(body)
    if not content.strip():
        return None
    spans = _split_protected_spans(content)
    if spans is None:
        return None
    # 将所有受保护字面量折叠为非空占位字符，确保仅识别真正独占一整行的叙述区声明，
    # 绝不把围栏代码、行内代码、引号字符串或行内混排文本里的同名标记当成作者声明。
    masked = "".join("X" if kind == "lit" else chunk for kind, chunk in spans)
    groups = set()
    for ln in masked.splitlines():
        m = COMPLEMENTARY_GROUP_LINE_RE.fullmatch(ln)
        if m:
            groups.add(m.group(1).lower())
    return next(iter(groups)) if len(groups) == 1 else None


def _prose_for_safety(unit):
    """取剥离标题行与独立组声明行后的正文用于冲突安全网核验。"""
    content = _strip_leading_heading(unit.get("body") or "")
    return _strip_standalone_group_lines(content)


def _split_clauses(text):
    return [c.strip() for c in CLAUSE_SPLIT_RE.split(text or "") if c.strip()]


def _has_heading_semantic_conflict(units, norm):
    """核验小节标题本身是否承载相反极性或子对象分裂（两条通道共享，显式同组也不能覆盖相反标题决定）。"""
    headings = [" / ".join((u.get("heading_path") or [])[1:]).strip() for u in units]
    if len(set(headings)) <= 1:
        return False
    for pos_pat, neg_pat in BODY_POLARITY_PAIRS:
        has_p = any(re.search(pos_pat, h) and not re.search(neg_pat, h) for h in headings)
        has_n = any(re.search(neg_pat, h) and not re.search(pos_pat, h) for h in headings)
        if has_p and has_n:
            return True
    for left_pat, right_pat in BODY_SUBOBJECT_PAIRS:
        if norm.get("device") and ("主屏" in left_pat):
            continue
        has_l = any(re.search(left_pat, h, re.I) and not re.search(right_pat, h, re.I) for h in headings)
        has_r = any(re.search(right_pat, h, re.I) and not re.search(left_pat, h, re.I) for h in headings)
        if has_l and has_r:
            return True
    return False


def _has_body_polarity_conflict(units):
    bodies = [_prose_for_safety(u) for u in units]
    for pos_pat, neg_pat in BODY_POLARITY_PAIRS:
        # 1) 整段单边对立（一节仅正态、另一节仅负态）
        pos_only = [i for i, b in enumerate(bodies) if re.search(pos_pat, b) and not re.search(neg_pat, b)]
        neg_only = [i for i, b in enumerate(bodies) if re.search(neg_pat, b) and not re.search(pos_pat, b)]
        if pos_only and neg_only:
            return True

        # 2) 分句级绑定核验：
        #    · 若任一分句内部同时出现正负词（未分句的复杂正反关联），无法可靠机械绑定，保守判冲突；
        #    · 若一节内既有正态分句又有负态分句，先剔除同节正负分句的共有主语词，再核对跨节正负对象是否冲突或不一致。
        pos_objs_per_unit = []
        neg_objs_per_unit = []
        mixed_present = False
        for b in bodies:
            p_set, n_set = set(), set()
            for clause in _split_clauses(b):
                has_p = bool(re.search(pos_pat, clause))
                has_n = bool(re.search(neg_pat, clause))
                if has_p and has_n:
                    return True  # 同分句正反混写且正文不同：无法可靠绑定动作对象，保守拒绝
                if has_p:
                    cleaned = re.sub(pos_pat, "", clause)
                    p_set.update(t for t in tokens(cleaned) if t not in STOP_WORDS and len(t) >= 2)
                elif has_n:
                    cleaned = re.sub(neg_pat, "", clause)
                    n_set.update(t for t in tokens(cleaned) if t not in STOP_WORDS and len(t) >= 2)
            if p_set and n_set:
                mixed_present = True
                shared_subject = p_set & n_set
                p_obj = p_set - shared_subject
                n_obj = n_set - shared_subject
            else:
                p_obj, n_obj = p_set, n_set
            pos_objs_per_unit.append(p_obj)
            neg_objs_per_unit.append(n_obj)
        for i in range(len(bodies)):
            for j in range(len(bodies)):
                if i != j and (pos_objs_per_unit[i] & neg_objs_per_unit[j]):
                    return True
        if mixed_present and (
            len({frozenset(s) for s in pos_objs_per_unit}) > 1
            or len({frozenset(s) for s in neg_objs_per_unit}) > 1
        ):
            return True
    return False


def _has_body_subobject_split(units, norm):
    bodies = [_prose_for_safety(u) for u in units]
    for left_pat, right_pat in BODY_SUBOBJECT_PAIRS:
        if norm.get("device") and ("主屏" in left_pat):
            continue
        left_only = [i for i, b in enumerate(bodies) if re.search(left_pat, b, re.I) and not re.search(right_pat, b, re.I)]
        right_only = [i for i, b in enumerate(bodies) if re.search(right_pat, b, re.I) and not re.search(left_pat, b, re.I)]
        if left_only and right_only:
            return True
        both = [i for i, b in enumerate(bodies) if re.search(left_pat, b, re.I) and re.search(right_pat, b, re.I)]
        if len(both) >= 2:
            for side_pat in (left_pat, right_pat):
                bound = []
                for idx in both:
                    side_clauses = tuple(
                        re.sub(r"\s+", " ", c).strip()
                        for c in _split_clauses(bodies[idx])
                        if re.search(side_pat, c, re.I)
                    )
                    bound.append(side_clauses)
                if len(set(bound)) > 1:
                    return True
    return False


def _has_condition_split(units):
    clauses_per_unit = []
    for u in units:
        body = _prose_for_safety(u)
        found = frozenset(
            re.sub(r"\s+", "", m.group(0)).strip()
            for m in CONDITION_CLAUSE_RE.finditer(body)
        )
        clauses_per_unit.append(found)
    if not any(clauses_per_unit):
        return False
    # 完整分句级条件集合必须一致，绝不截断长条件也不以单一共同前提抵消其余差异
    return len(set(clauses_per_unit)) > 1


def _has_value_conflict(units):
    bodies = [_prose_for_safety(u) for u in units]
    by_unit = []
    bindings_by_unit = []
    same_clause_multi_dim = set()
    for b in bodies:
        vals = {}
        bindings = {}
        for clause in _split_clauses(b):
            found = VALUE_UNIT_RE.findall(clause)
            clause_dims = {}
            for num, unit_name in found:
                dim = unit_name.lower()
                vals.setdefault(dim, set()).add(num)
                clause_dims.setdefault(dim, set()).add(num)
                ctx = re.sub(VALUE_UNIT_RE, "", clause)
                ctx_key = re.sub(r"\s+", "", ctx)
                bindings.setdefault((dim, num), set()).add(ctx_key)
            for dim, nums in clause_dims.items():
                if len(nums) >= 2:
                    same_clause_multi_dim.add(dim)
        by_unit.append(vals)
        bindings_by_unit.append(bindings)
    for i in range(len(by_unit)):
        for j in range(i + 1, len(by_unit)):
            shared_dims = set(by_unit[i]) & set(by_unit[j])
            for dim in shared_dims:
                a, b_set = by_unit[i][dim], by_unit[j][dim]
                # 1) 同量纲数值集合不同即判冲突
                if a != b_set:
                    return True
                # 2) 单分句内出现多个同量纲数值且两节正文不同时，无法可靠机械绑定属性，保守判冲突
                if dim in same_clause_multi_dim:
                    return True
                # 3) 跨分句多值集合相同但绑定属性上下文不同即判冲突
                if len(a) >= 2:
                    for num in a:
                        if bindings_by_unit[i].get((dim, num)) != bindings_by_unit[j].get((dim, num)):
                            return True
    return False


def has_evidence_conflict(units, norm):
    """对正文不完全一致的一组证据执行安全网核验，返回冲突原因码或 None。"""
    if _has_body_polarity_conflict(units):
        return "body_polarity_conflict"
    if _has_body_subobject_split(units, norm):
        return "body_subobject_split"
    if _has_condition_split(units):
        return "body_condition_split"
    if _has_value_conflict(units):
        return "body_value_conflict"
    return None


def _extract_polarity_side(text, pos_pat, neg_pat):
    """提取单条文本在某极性对上的断言：(has_pos, has_neg, same_clause_mixed, pos_objs, neg_objs)。"""
    p_set, n_set = set(), set()
    same_clause_mixed = False
    for clause in _split_clauses(text):
        has_p = bool(re.search(pos_pat, clause))
        has_n = bool(re.search(neg_pat, clause))
        if has_p and has_n:
            same_clause_mixed = True
        elif has_p:
            cleaned = re.sub(pos_pat, "", clause)
            p_set.update(t for t in tokens(cleaned) if t not in STOP_WORDS and len(t) >= 2)
        elif has_n:
            cleaned = re.sub(neg_pat, "", clause)
            n_set.update(t for t in tokens(cleaned) if t not in STOP_WORDS and len(t) >= 2)
    has_pos = same_clause_mixed or bool(re.search(pos_pat, text))
    has_neg = same_clause_mixed or bool(re.search(neg_pat, text))
    if p_set and n_set:
        shared = p_set & n_set
        p_obj, n_obj = p_set - shared, n_set - shared
    else:
        p_obj, n_obj = p_set, n_set
    return has_pos, has_neg, same_clause_mixed, p_obj, n_obj


def has_incremental_evidence_conflict(base_units, candidate_unit, norm):
    """增量兼容性核验：不重审已核实的 base_units，仅核验 candidate_unit 实际提出的断言是否与 base_units 冲突。

    核心原则：新增可选材料未提及某维度（极性/数值/子对象/条件）时，不视为否定原有断言。
    """
    cand_text = _prose_for_safety(candidate_unit)
    base_texts = [_prose_for_safety(u) for u in base_units]

    # 1) 极性增量核验：仅当 candidate 实际表达了正态或负态时检查
    for pos_pat, neg_pat in BODY_POLARITY_PAIRS:
        c_pos, c_neg, c_mixed, c_pobj, c_nobj = _extract_polarity_side(cand_text, pos_pat, neg_pat)
        if not c_pos and not c_neg:
            continue
        if c_mixed:
            return "body_polarity_conflict"
        for bt in base_texts:
            b_pos, b_neg, b_mixed, b_pobj, b_nobj = _extract_polarity_side(bt, pos_pat, neg_pat)
            if not b_pos and not b_neg:
                continue
            if b_mixed:
                return "body_polarity_conflict"
            if c_pos and not c_neg and b_neg and not b_pos:
                return "body_polarity_conflict"
            if c_neg and not c_pos and b_pos and not b_neg:
                return "body_polarity_conflict"
            if (c_pobj & b_nobj) or (c_nobj & b_pobj):
                return "body_polarity_conflict"

    # 2) 子对象增量核验：仅当 candidate 实际提及某互斥子对象对时检查
    for left_pat, right_pat in BODY_SUBOBJECT_PAIRS:
        if norm.get("device") and ("主屏" in left_pat):
            continue
        c_l = bool(re.search(left_pat, cand_text, re.I))
        c_r = bool(re.search(right_pat, cand_text, re.I))
        if not c_l and not c_r:
            continue
        for bt in base_texts:
            b_l = bool(re.search(left_pat, bt, re.I))
            b_r = bool(re.search(right_pat, bt, re.I))
            if (c_l and not c_r and b_r and not b_l) or (c_r and not c_l and b_l and not b_r):
                return "body_subobject_split"
            for side_pat, c_has, b_has in ((left_pat, c_l, b_l), (right_pat, c_r, b_r)):
                if c_has and b_has:
                    c_clauses = tuple(re.sub(r"\s+", " ", c).strip() for c in _split_clauses(cand_text) if re.search(side_pat, c, re.I))
                    b_clauses = tuple(re.sub(r"\s+", " ", c).strip() for c in _split_clauses(bt) if re.search(side_pat, c, re.I))
                    if c_clauses != b_clauses:
                        return "body_subobject_split"

    # 3) 条件增量核验：仅当 candidate 实际提出了显式条件限定时检查（缺失条件不是否定原条件）
    cand_conds = frozenset(re.sub(r"\s+", "", m.group(0)).strip() for m in CONDITION_CLAUSE_RE.finditer(cand_text))
    if cand_conds:
        for bt in base_texts:
            base_conds = frozenset(re.sub(r"\s+", "", m.group(0)).strip() for m in CONDITION_CLAUSE_RE.finditer(bt))
            if cand_conds != base_conds:
                return "body_condition_split"

    # 4) 数值增量核验：仅当 candidate 实际提出了带量纲数值时检查
    cand_vals = {}
    cand_bindings = {}
    cand_multi_clause_dims = set()
    for clause in _split_clauses(cand_text):
        found = VALUE_UNIT_RE.findall(clause)
        c_dims = {}
        for num, unit_name in found:
            dim = unit_name.lower()
            cand_vals.setdefault(dim, set()).add(num)
            c_dims.setdefault(dim, set()).add(num)
            ctx_key = re.sub(r"\s+", "", re.sub(VALUE_UNIT_RE, "", clause))
            cand_bindings.setdefault((dim, num), set()).add(ctx_key)
        for dim, nums in c_dims.items():
            if len(nums) >= 2:
                cand_multi_clause_dims.add(dim)
    if cand_vals:
        for bt in base_texts:
            b_vals = {}
            b_bindings = {}
            b_multi_clause_dims = set()
            for clause in _split_clauses(bt):
                found = VALUE_UNIT_RE.findall(clause)
                b_dims = {}
                for num, unit_name in found:
                    dim = unit_name.lower()
                    b_vals.setdefault(dim, set()).add(num)
                    b_dims.setdefault(dim, set()).add(num)
                    ctx_key = re.sub(r"\s+", "", re.sub(VALUE_UNIT_RE, "", clause))
                    b_bindings.setdefault((dim, num), set()).add(ctx_key)
                for dim, nums in b_dims.items():
                    if len(nums) >= 2:
                        b_multi_clause_dims.add(dim)
            for dim in set(cand_vals) & set(b_vals):
                if not cand_vals[dim].issubset(b_vals[dim]):
                    return "body_value_conflict"
                if dim in cand_multi_clause_dims or dim in b_multi_clause_dims:
                    return "body_value_conflict"
                if len(b_vals[dim]) >= 2:
                    for num in cand_vals[dim]:
                        if cand_bindings.get((dim, num)) != b_bindings.get((dim, num)):
                            return "body_value_conflict"
    return None


def _positive_compatibility_basis(units):
    """窄范围可核实的正向兼容依据，返回 (basis, fail_reason, bodies_identical)：

    前置标题边界（两条通道共享）：不同小节标题必须全部属于已核实纯结构标题白名单，
    禁止用显式同组声明绕过承载决策/参数/条件/子对象的非结构标题。
    """
    sub_paths = [tuple((u.get("heading_path") or [])[1:]) for u in units]
    if len(set(sub_paths)) > 1 and not all(_is_structural_heading(u) for u in units):
        return None, "non_structural_section_heading", False

    normalized = [_normalize_conclusion_body(u.get("body") or "") for u in units]
    bodies_identical = all(normalized) and len(set(normalized)) == 1

    groups = [_explicit_group_id(u.get("body") or "") for u in units]
    if all(groups) and len(set(groups)) == 1:
        return "explicit_complementary_group", None, bodies_identical

    if bodies_identical:
        return "normalized_identical_body", None, True

    return None, "no_positive_compatibility", False


def evaluate_complementary_merge(unit, all_rivals, norm, text, max_items):
    """对截断前的完整竞争集合做收窄判定，返回 (ok, basis_or_skip_reason)。"""
    needed = [unit] + [r[1] for r in all_rivals]
    if not has_specific_intent(norm, text):
        return False, "no_specific_intent"
    if any(u.get("kind") not in COMPLEMENTARY_KINDS for u in needed):
        return False, "unsupported_kind"
    paths = {u.get("path") for u in needed}
    if len(paths) != 1:
        return False, "cross_document_rivals"
    doc_path = next(iter(paths)) or ""
    top_headings = {(u.get("heading_path") or [""])[0] for u in needed}
    if len(top_headings) != 1 or not next(iter(top_headings)):
        return False, "distinct_top_headings"
    top_heading = next(iter(top_headings))
    if re.search(MULTI_TOPIC_DOC_HINT, doc_path) or re.search(MULTI_TOPIC_DOC_HINT, top_heading):
        return False, "multi_topic_document"
    for u in needed:
        sub_heading = " / ".join((u.get("heading_path") or [])[1:])
        if re.search(SECTION_CONFLICT_HEADING_HINT, sub_heading) or re.search(SECTION_DATE_HINT, sub_heading):
            return False, "conflicting_section_heading"
    # 标题本身承载相反决策/子对象时，两条通道一律拦截（显式同组也不得覆盖相反标题决定）
    if _has_heading_semantic_conflict(needed, norm):
        return False, "conflicting_section_heading"

    basis, fail_reason, bodies_identical = _positive_compatibility_basis(needed)
    # 仅当正文不完全一致时，执行跨节正文冲突安全网（逐字一致正文无跨节正文矛盾，避免共有主语/同多值误拒）
    if not bodies_identical:
        conflict = has_evidence_conflict(needed, norm)
        if conflict:
            return False, conflict
    if not basis:
        return False, fail_reason
    limit = max(1, min(5, max_items))
    if len(needed) > limit:
        return False, "exceeds_max_items"
    return True, basis


def classify(ranked, norm, df=None, total=1, graph_ok=None, allow_common=False,
             text="", max_items=None, return_meta=False, profile=DEFAULT_PROFILE):
    """定型只看本次证据：够就 ok，接近就 ambiguous，缺目标字段就 insufficient，没有就 no_match。"""
    def finish(status, chosen, rivals, meta=None):
        return (status, chosen, rivals, meta) if return_meta else (status, chosen, rivals)

    if not ranked:
        return finish("no_match", [], [])
    best, unit, match = ranked[0]
    # 起源/资源位置类问句若自带实质主题，首项必须命中实质主题锚点，防止仅靠“脚本在哪/名字怎么来”胡猜无关条目
    subject_anchors = norm.get("subject_anchors") or []
    if subject_anchors:
        st = (unit.get("search_text") or "").lower()
        if not any(a.lower() in st for a in subject_anchors):
            return finish("no_match", [], [])
    # 证据要「具体」：至少有一个足够稀有的词命中，否则视为范围外
    specific = (allow_common or unit["id"] in (graph_ok or set())
                or any((df or {}).get(w, total) <= max(5, int(total * 0.02)) for w in match))
    if not specific:
        return finish("no_match", [], [])
    if best < profile.scoring().get("min_score", 3.0):
        return finish("no_match", [], [])
    # 同源/互补决策必须覆盖截断前的完整竞争集合；仅展示阶段才截取最多 4 项
    all_rivals = [r for r in ranked[1:] if r[0] >= best * profile.scoring().get("tie_ratio", 0.98)]
    chosen = [unit]
    merge_meta = None
    # 焦点只放宽「具体性」，不清空 rivals：焦点是入口，不是消歧结论
    if all_rivals and not (best >= all_rivals[0][0] * profile.scoring().get("lead_ratio", 1.15)):
        if max_items is not None:
            merged, detail = evaluate_complementary_merge(unit, all_rivals, norm, text, max_items)
            if merged:
                chosen = [unit] + [r[1] for r in all_rivals]
                merge_meta = {
                    "merged": True,
                    "basis": detail,
                    "required_count": len(chosen),
                    "units": [{"memory_id": u["id"], "path": u["path"], "locator": u["locator"]} for u in chosen],
                }
            else:
                merge_meta = {
                    "merged": False,
                    "skip_reason": detail,
                    "required_count": 1 + len(all_rivals),
                    "max_items": max(1, min(5, max_items)),
                }
                return finish("ambiguous", [unit], [r[1] for r in all_rivals[:4]], merge_meta)
        else:
            return finish("ambiguous", [unit], [r[1] for r in all_rivals[:4]])
    # 目标字段没命中的，算证据不足（而不是 ok）；即使互补合并也照旧核验
    if norm["target"]:
        pat = profile.target_locator(norm["target"])
        if pat and not any(re.search(pat, u.get("locator") or "") for u in chosen):
            return finish("insufficient", chosen, [], merge_meta)
    return finish("ok", chosen, [], merge_meta)


def build_adjacency(edges):
    adj = {}
    for edge in edges:
        if edge.get("lifecycle") != "active":
            continue
        adj.setdefault(edge["from"], []).append((edge["to"], edge["id"]))
        adj.setdefault(edge["to"], []).append((edge["from"], edge["id"]))
    return adj


def graph_paths(adjacency, seeds, max_hops=2, fanout=400):
    """从种子节点做有界 BFS，返回 {node_id: (node_ids, edge_ids)} 的最短路径。"""
    seen = {}
    frontier = []
    for seed in seeds:
        if seed in adjacency or any(seed == s for s in seeds):
            seen[seed] = ([seed], [])
            frontier.append(seed)
    hops = 0
    expanded = 0
    while frontier and hops < max_hops and expanded < fanout:
        nxt = []
        for node in frontier:
            for other, edge_id in adjacency.get(node, []):
                if other in seen:
                    continue
                nodes, edges = seen[node]
                seen[other] = (nodes + [other], edges + [edge_id])
                nxt.append(other)
                expanded += 1
                if expanded >= fanout:
                    break
            if expanded >= fanout:
                break
        frontier = nxt
        hops += 1
    return seen, expanded


def _has_real_method_content(body):
    """核验正文是否真正包含可操作解法/步骤，绝不把“**解决**：还没解决/暂无绕法”当成已确认方法。"""
    lines = (body or "").splitlines()
    for idx, raw_line in enumerate(lines):
        line = raw_line.strip()
        if not line:
            continue
        # 1) 结构化解法标签：必须核验其后内容（同行或紧随列表/代码块/正文）存在非未决占位的实质解法
        m = METHOD_LABEL_RE.match(line)
        if m:
            tail = m.group(1).strip()
            if tail:
                if not UNSOLVED_METHOD_RE.search(tail):
                    return True
                continue
            # 同行标签后为空（如“**解决**：\n- 用 -Encoding UTF8...”）：向后检查紧随的非空内容段
            for nxt_raw in lines[idx + 1:]:
                nxt = nxt_raw.strip()
                if not nxt:
                    continue
                if re.match(r"^#{1,6}\s+", nxt) or METHOD_LABEL_RE.match(nxt):
                    break
                if not UNSOLVED_METHOD_RE.search(nxt):
                    return True
                break
            continue
        # 2) 非标签普通正文：直接方法/验证证据且该行不是“暂无可用方法/未解决”类否定占位
        if DIRECT_METHOD_EVIDENCE_RE.search(line) and not UNSOLVED_METHOD_RE.search(line):
            return True
    return False


def cover_evidence(unit, profile=DEFAULT_PROFILE):
    """按 profile 里的标记正则，算这个单元正文"命中"了哪些证据标记。"""
    body = unit.get("body") or ""
    marks = {}
    for name, pattern in ((profile.get("evidence") or {}).get("marks") or {}).items():
        marks[name] = bool(re.search(pattern, body))
    if "has_method" in marks:
        marks["has_method"] = marks["has_method"] and _has_real_method_content(body)
    return marks


def needs_more_evidence(norm, unit, profile=DEFAULT_PROFILE, units=None):
    """按 profile 的声明式规则判断缺什么证据；空列表表示够。"""
    rules = (profile.get("evidence") or {}).get("rules") or []
    marks = cover_evidence(unit, profile)
    pool = [u for u in (units if units is not None else [unit]) if u and u.get("kind") != "thread_row"]
    marks["has_method"] = any(cover_evidence(u, profile).get("has_method", False) for u in pool)
    missing = []
    for rule in rules:
        if rule.get("code") == "method_steps" and (norm.get("origin") or norm.get("resource_location")):
            continue
        if rule.get("when_target") and norm.get("target") != rule["when_target"]:
            continue
        if rule.get("when_object") and rule["when_object"] not in (norm.get("objects") or []):
            continue
        if rule.get("unless_history") and norm.get("history"):
            continue
        if rule.get("if_marks") and not all(marks.get(m) for m in rule["if_marks"]):
            continue
        if not all(marks.get(m) for m in rule.get("require") or []):
            missing.append(rule.get("code") or "evidence_missing")
    qualifiers = norm.get("subject_qualifiers") or []
    if norm.get("resource_location") and qualifiers and not any(
            any(q.lower() in (u.get("search_text") or u.get("body") or "").lower() for q in qualifiers) for u in pool):
        missing.append("subject_not_bound")
    return missing


def load_roles(path):
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return [], {}
    entities = {e["id"]: e for e in doc.get("entities") or []}
    return doc.get("rules") or [], entities


def registered_units(units, rules, wanted_ids):
    """返回命中登记小节、且该小节声明属于 wanted_ids 的单元。"""
    if not rules or not wanted_ids:
        return set()
    hits = set()
    for unit in units:
        heading = " / ".join(unit.get("heading_path") or [])
        for rule in rules:
            if rule.get("path") != unit["path"]:
                continue
            want = rule.get("heading_contains")
            if want and want not in heading and want not in (unit.get("body") or "")[:80]:
                continue
            if set(rule.get("anchors") or []) & wanted_ids:
                hits.add(unit["id"])
    return hits
