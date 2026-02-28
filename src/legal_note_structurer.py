#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""Utilities for structuring transcript text into legal knowledge notes."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import re
from typing import Dict, Iterable, List, Sequence, Tuple
from urllib.parse import quote_plus


@dataclass(frozen=True)
class StatuteItem:
    law: str
    article: str
    point: str


DOMAIN_KEYWORDS: Dict[str, Sequence[str]] = {
    "行政法": (
        "行政",
        "行政处罚",
        "行政许可",
        "行政复议",
        "行政诉讼",
        "行政强制",
        "政府",
        "机关",
        "执法",
    ),
    "刑法": (
        "犯罪",
        "刑事",
        "侦查",
        "起诉",
        "判刑",
        "量刑",
        "故意",
        "过失",
        "正当防卫",
        "紧急避险",
        "盗窃",
        "诈骗",
        "受贿",
    ),
    "民法": (
        "民事",
        "合同",
        "侵权",
        "违约",
        "赔偿",
        "婚姻",
        "继承",
        "物权",
        "债务",
        "担保",
        "人格权",
    ),
    "诉讼法": (
        "证据",
        "举证",
        "证明责任",
        "管辖",
        "审理",
        "诉讼",
        "程序",
        "再审",
        "执行",
    ),
    "法理": (
        "原则",
        "法益",
        "合法性",
        "比例原则",
        "信赖利益",
        "法律解释",
        "规范",
        "法理",
    ),
}

SUBTOPIC_HINTS: Sequence[Tuple[str, Sequence[str]]] = (
    ("行政处罚合法性", ("行政处罚", "罚款", "没收", "警告", "听证")),
    ("行政许可与审查", ("行政许可", "审批", "许可条件")),
    ("行政复议与行政诉讼", ("行政复议", "行政诉讼", "受案范围", "起诉期限")),
    ("合同成立与履行", ("合同", "要约", "承诺", "履行", "解除", "违约")),
    ("侵权责任认定", ("侵权", "过错", "损害", "因果关系", "赔偿")),
    ("婚姻家事争议", ("离婚", "抚养", "共同财产", "继承", "遗嘱")),
    ("犯罪构成与责任", ("犯罪构成", "主观方面", "客观方面", "故意", "过失")),
    ("刑事抗辩事由", ("正当防卫", "紧急避险", "免责", "从宽")),
    ("财产犯罪（盗窃/诈骗）", ("盗窃", "窃取", "诈骗", "财物", "退赃")),
    ("证据与证明责任", ("证据", "举证", "证明标准", "证明责任")),
)

SECTION_KEYWORDS: Dict[str, Sequence[str]] = {
    "构成要件": (
        "构成要件",
        "成立条件",
        "主体",
        "客体",
        "主观",
        "客观",
        "要件",
    ),
    "程序步骤": (
        "程序",
        "步骤",
        "流程",
        "立案",
        "调查",
        "审查",
        "告知",
        "听证",
        "决定",
        "送达",
        "起诉",
        "审理",
        "执行",
    ),
    "例外情形": (
        "例外",
        "除外",
        "不适用",
        "但",
        "但是",
        "免责",
        "减轻",
        "从轻",
        "免除",
        "紧急避险",
        "正当防卫",
    ),
    "争议焦点": (
        "争议焦点",
        "争议",
        "焦点",
        "分歧",
        "是否",
        "能否",
        "应否",
        "合法性",
        "有效性",
    ),
}

STOP_WORDS = {
    "我们",
    "你们",
    "他们",
    "这个",
    "那个",
    "进行",
    "相关",
    "问题",
    "情况",
    "需要",
    "可以",
    "如果",
    "对于",
    "根据",
    "以及",
}

COMMON_KEYWORD_WHITELIST = {
    "行政处罚",
    "行政许可",
    "行政复议",
    "行政诉讼",
    "正当防卫",
    "紧急避险",
    "合同解除",
    "违约责任",
    "侵权责任",
    "证明责任",
    "受案范围",
    "起诉期限",
    "故意",
    "过失",
    "诈骗",
    "盗窃",
    "离婚",
    "抚养权",
}

QUERY_HINTS: Sequence[str] = (
    "？",
    "?",
    "请问",
    "怎么",
    "如何",
    "为何",
    "为什么",
    "是否",
    "能否",
    "可否",
    "怎么办",
    "是什么",
    "有哪些",
    "多少",
)

INPUT_HINTS: Sequence[str] = (
    "本案",
    "案情",
    "争议焦点",
    "应当",
    "根据",
    "结论",
    "要点",
    "笔记",
    "总结",
    "分析",
)

STATUTE_RULES: Sequence[Tuple[str, Sequence[str], Sequence[StatuteItem]]] = (
    (
        "行政法",
        ("行政处罚", "罚款", "听证", "告知"),
        (
            StatuteItem("《中华人民共和国行政处罚法》", "第44条", "作出行政处罚决定前应告知拟处罚内容及依据。"),
            StatuteItem("《中华人民共和国行政处罚法》", "第45条", "保障当事人陈述和申辩权。"),
            StatuteItem("《中华人民共和国行政处罚法》", "第63条", "较重处罚情形下当事人可依法要求听证。"),
        ),
    ),
    (
        "行政法",
        ("行政强制", "查封", "扣押", "强制执行"),
        (
            StatuteItem("《中华人民共和国行政强制法》", "第18条", "实施行政强制措施应遵循法定程序与文书要求。"),
            StatuteItem("《中华人民共和国行政强制法》", "第34条", "行政机关作出强制执行决定应先履行催告程序。"),
        ),
    ),
    (
        "行政法",
        ("行政诉讼", "起诉期限", "受案范围"),
        (
            StatuteItem("《中华人民共和国行政诉讼法》", "第12条", "规定人民法院受理行政案件的范围。"),
            StatuteItem("《中华人民共和国行政诉讼法》", "第46条", "规定提起行政诉讼的一般起诉期限。"),
        ),
    ),
    (
        "民法",
        ("合同", "违约", "解除"),
        (
            StatuteItem("《中华人民共和国民法典》", "第465条", "依法成立的合同受法律保护，对当事人具有约束力。"),
            StatuteItem("《中华人民共和国民法典》", "第509条", "当事人应按约全面履行义务并遵循诚信原则。"),
            StatuteItem("《中华人民共和国民法典》", "第563条", "列举法定解除合同的情形。"),
        ),
    ),
    (
        "民法",
        ("民事法律行为", "无效", "撤销"),
        (
            StatuteItem("《中华人民共和国民法典》", "第143条", "民事法律行为有效应具备行为能力、真实意思表示且不违法。"),
            StatuteItem("《中华人民共和国民法典》", "第153条", "违反法律、行政法规强制性规定的行为效力规则。"),
            StatuteItem("《中华人民共和国民法典》", "第157条", "无效、被撤销行为的财产返还及损失分担后果。"),
        ),
    ),
    (
        "民法",
        ("侵权", "损害", "因果关系"),
        (
            StatuteItem("《中华人民共和国民法典》", "第1165条", "过错侵权责任的一般构成规则。"),
            StatuteItem("《中华人民共和国民法典》", "第1179条", "侵害他人人身权益的损害赔偿范围。"),
        ),
    ),
    (
        "民法",
        ("离婚", "抚养", "夫妻共同财产"),
        (
            StatuteItem("《中华人民共和国民法典》", "第1076条", "协议离婚的实质条件及程序要求。"),
            StatuteItem("《中华人民共和国民法典》", "第1079条", "诉讼离婚中人民法院认定夫妻感情破裂的标准。"),
            StatuteItem("《中华人民共和国民法典》", "第1084条", "离婚后子女抚养安排与最佳利益原则。"),
        ),
    ),
    (
        "民法",
        ("继承", "遗嘱", "遗产"),
        (
            StatuteItem("《中华人民共和国民法典》", "第1127条", "法定继承顺序及继承人范围。"),
            StatuteItem("《中华人民共和国民法典》", "第1133条", "遗嘱处分财产及遗赠规则。"),
        ),
    ),
    (
        "刑法",
        ("犯罪", "故意", "过失", "构成"),
        (
            StatuteItem("《中华人民共和国刑法》", "第13条", "犯罪定义与危害行为刑法规制边界。"),
            StatuteItem("《中华人民共和国刑法》", "第14条", "故意犯罪的主观心态认定。"),
            StatuteItem("《中华人民共和国刑法》", "第15条", "过失犯罪的成立条件。"),
            StatuteItem("《中华人民共和国刑法》", "第17条", "刑事责任年龄规则。"),
        ),
    ),
    (
        "刑法",
        ("正当防卫", "紧急避险", "抗辩"),
        (
            StatuteItem("《中华人民共和国刑法》", "第20条", "正当防卫及防卫过当的法律后果。"),
            StatuteItem("《中华人民共和国刑法》", "第21条", "紧急避险的成立条件及限度。"),
        ),
    ),
    (
        "刑法",
        ("盗窃",),
        (StatuteItem("《中华人民共和国刑法》", "第264条", "盗窃罪的基本构成与刑罚幅度。"),),
    ),
    (
        "刑法",
        ("诈骗",),
        (StatuteItem("《中华人民共和国刑法》", "第266条", "诈骗罪的基本构成与刑罚幅度。"),),
    ),
    (
        "民法",
        ("劳动合同", "劳动关系", "辞退", "经济补偿"),
        (
            StatuteItem("《中华人民共和国劳动合同法》", "第10条", "建立劳动关系应依法订立书面劳动合同。"),
            StatuteItem("《中华人民共和国劳动合同法》", "第39条", "用人单位可即时解除劳动合同的法定情形。"),
            StatuteItem("《中华人民共和国劳动合同法》", "第47条", "经济补偿金计算规则。"),
        ),
    ),
)

TITLE_HINTS: Sequence[Tuple[Sequence[str], str]] = (
    (("行政处罚", "听证", "罚款"), "行政处罚程序与权利保障"),
    (("行政复议", "行政诉讼"), "行政救济路径梳理"),
    (("合同", "违约", "解除"), "合同效力与违约责任"),
    (("侵权", "损害赔偿"), "侵权责任构成与赔偿"),
    (("离婚", "抚养"), "婚姻家事争议要点"),
    (("继承", "遗嘱"), "继承规则与遗嘱效力"),
    (("正当防卫", "紧急避险"), "刑事抗辩事由分析"),
    (("诈骗",), "诈骗罪构成审查"),
    (("盗窃",), "盗窃罪构成审查"),
)

LEGAL_TERMS: Sequence[str] = tuple(
    sorted(
        {
            term
            for terms in (
                *DOMAIN_KEYWORDS.values(),
                *SECTION_KEYWORDS.values(),
                *[keywords for _, keywords in SUBTOPIC_HINTS],
                *[keywords for _, keywords, _ in STATUTE_RULES],
            )
            for term in terms
            if len(term) >= 2
        },
        key=lambda item: (-len(item), item),
    )
)


def _clean_text(text: str) -> str:
    cleaned = text.lstrip("\ufeff")
    return re.sub(r"\s+", " ", cleaned).strip()


def _split_sentences(text: str) -> List[str]:
    raw_parts = re.split(r"[。！？；;\n]+", text)
    return [part.strip(" ，、") for part in raw_parts if part.strip(" ，、")]


def _frequency_keywords(text: str, limit: int = 12) -> List[str]:
    matched_terms = [term for term in LEGAL_TERMS if term in text]
    if matched_terms:
        unique_terms: List[str] = []
        for term in matched_terms:
            if term not in unique_terms:
                unique_terms.append(term)
            if len(unique_terms) >= limit:
                return unique_terms
        return unique_terms

    tokens = re.findall(r"[\u4e00-\u9fff]{2,6}", text)
    freq: Dict[str, int] = {}
    for token in tokens:
        if token in STOP_WORDS:
            continue
        if len(token) <= 2 and token not in COMMON_KEYWORD_WHITELIST:
            continue
        freq[token] = freq.get(token, 0) + 1
    sorted_tokens = sorted(freq.items(), key=lambda item: (-item[1], len(item[0]), item[0]))
    filtered = [word for word, count in sorted_tokens if count >= 2]
    return filtered[:limit]


def detect_topics(text: str) -> Tuple[str, List[str]]:
    domain_scores: List[Tuple[str, int]] = []
    for domain, keywords in DOMAIN_KEYWORDS.items():
        score = sum(text.count(keyword) for keyword in keywords)
        domain_scores.append((domain, score))
    domain_scores.sort(key=lambda item: item[1], reverse=True)
    main_domain = domain_scores[0][0] if domain_scores and domain_scores[0][1] > 0 else "法理"

    subtopics: List[str] = []
    for name, keywords in SUBTOPIC_HINTS:
        if any(keyword in text for keyword in keywords):
            subtopics.append(name)
    if not subtopics:
        subtopics = ["核心规则待补全"]
    return main_domain, subtopics[:3]


def detect_content_type(text: str) -> str:
    query_score = sum(text.count(hint) for hint in QUERY_HINTS)
    input_score = sum(text.count(hint) for hint in INPUT_HINTS)
    if query_score > 0 and query_score >= input_score:
        return "查询知识"
    return "输入知识"


def _collect_by_keywords(sentences: Iterable[str], keywords: Sequence[str], limit: int = 4) -> List[str]:
    collected: List[str] = []
    for sentence in sentences:
        if any(keyword in sentence for keyword in keywords):
            collected.append(sentence)
        if len(collected) >= limit:
            break
    return collected


def extract_key_points(text: str, main_domain: str) -> Dict[str, List[str]]:
    sentences = _split_sentences(text)
    points: Dict[str, List[str]] = {}
    for section, keywords in SECTION_KEYWORDS.items():
        matched = _collect_by_keywords(sentences, keywords)
        if matched:
            points[section] = matched
        else:
            points[section] = _domain_fallback_points(main_domain, section)
    return points


def _domain_fallback_points(main_domain: str, section: str) -> List[str]:
    fallback_map: Dict[str, Dict[str, List[str]]] = {
        "行政法": {
            "构成要件": [
                "确认行政主体是否具有法定职权。",
                "审查事实认定是否清楚、证据是否充分。",
                "审查法律依据与裁量基准是否适用正确。",
            ],
            "程序步骤": [
                "立案或启动程序并固定证据。",
                "依法告知当事人权利义务并听取陈述申辩。",
                "作出决定并依法送达，必要时进入复议或诉讼救济。",
            ],
            "例外情形": [
                "紧急状态下可先行处置，但需及时补正程序。",
                "轻微违法且及时改正的，可依法不予处罚或从轻处理。",
            ],
            "争议焦点": [
                "行政行为的合法性与合理性边界。",
                "程序瑕疵是否导致行政行为可撤销或无效。",
            ],
        },
        "刑法": {
            "构成要件": [
                "审查主体、主观方面、客体和客观方面是否齐备。",
                "区分故意与过失及其对定罪量刑的影响。",
                "审查违法阻却事由是否成立。",
            ],
            "程序步骤": [
                "围绕证据链完成事实认定与法律评价。",
                "先定罪后量刑，综合法定与酌定情节。",
            ],
            "例外情形": [
                "正当防卫、紧急避险成立时可阻却违法。",
                "未达刑事责任年龄或无责任能力可能不负刑责。",
            ],
            "争议焦点": [
                "行为是否达到犯罪成立门槛。",
                "因果关系与主观罪过的证明强度是否足够。",
            ],
        },
        "民法": {
            "构成要件": [
                "明确法律关系类型及请求权基础。",
                "核验行为效力、违约或侵权构成要素。",
            ],
            "程序步骤": [
                "确定诉请与抗辩，准备证据材料。",
                "完成起诉、举证质证、庭审与执行衔接。",
            ],
            "例外情形": [
                "不可抗力、情势变更等可能影响责任承担。",
                "无效或可撤销行为会触发返还与损失分配规则。",
            ],
            "争议焦点": [
                "合同解释与责任分配标准。",
                "损害范围、因果关系与过错程度认定。",
            ],
        },
        "诉讼法": {
            "构成要件": [
                "审查管辖、诉权、举证责任与证明标准。",
            ],
            "程序步骤": [
                "立案审查、证据交换、庭审辩论、裁判与执行。",
            ],
            "例外情形": [
                "迟延举证、非法证据排除或程序补正等特殊处理。",
            ],
            "争议焦点": [
                "证据能力与证明力冲突如何裁判。",
                "程序违法是否影响实体结果。",
            ],
        },
        "法理": {
            "构成要件": [
                "明确规范目的、适用边界与价值权衡。",
            ],
            "程序步骤": [
                "先确定法律规则，再进行事实归入与解释论证。",
            ],
            "例外情形": [
                "冲突规范下需运用比例原则与利益衡量。",
            ],
            "争议焦点": [
                "形式合法与实质正义之间的平衡路径。",
            ],
        },
    }
    return fallback_map.get(main_domain, fallback_map["法理"]).get(section, ["待补充"])


def collect_statutes(text: str, main_domain: str) -> List[StatuteItem]:
    picked: Dict[Tuple[str, str], StatuteItem] = {}
    for domain, keywords, statute_items in STATUTE_RULES:
        if domain != main_domain:
            continue
        if any(keyword in text for keyword in keywords):
            for item in statute_items:
                picked[(item.law, item.article)] = item

    if not picked:
        # Domain-level fallback to ensure output remains actionable.
        if main_domain == "行政法":
            defaults = (
                StatuteItem("《中华人民共和国行政处罚法》", "第44条", "作出处罚前应履行告知义务。"),
                StatuteItem("《中华人民共和国行政处罚法》", "第45条", "应保障陈述和申辩权。"),
            )
        elif main_domain == "刑法":
            defaults = (
                StatuteItem("《中华人民共和国刑法》", "第13条", "犯罪定义与违法性边界。"),
                StatuteItem("《中华人民共和国刑法》", "第14条", "故意犯罪成立规则。"),
            )
        elif main_domain == "民法":
            defaults = (
                StatuteItem("《中华人民共和国民法典》", "第143条", "民事法律行为有效条件。"),
                StatuteItem("《中华人民共和国民法典》", "第465条", "合同效力的一般规则。"),
            )
        else:
            defaults = (
                StatuteItem("《中华人民共和国立法法》", "第5条", "立法应符合宪法精神并坚持法治原则。"),
                StatuteItem("《中华人民共和国民法典》", "第10条", "处理民事纠纷可适用法律、习惯与基本原则。"),
            )
        for item in defaults:
            picked[(item.law, item.article)] = item

    sorted_items = sorted(picked.values(), key=lambda item: (item.law, item.article))
    return sorted_items[:8]


def _extract_case_candidates(text: str) -> List[str]:
    patterns = (
        r"[（(]\d{4}[)）][^，。；;\s]{2,20}号",
        r"[\u4e00-\u9fffA-Za-z0-9]{3,40}案",
    )
    found: List[str] = []
    for pattern in patterns:
        for match in re.findall(pattern, text):
            cleaned = match.strip()
            if cleaned and cleaned not in found:
                found.append(cleaned)
    return found[:5]


def build_case_links(text: str, main_domain: str, subtopics: Sequence[str]) -> List[str]:
    cases = _extract_case_candidates(text)
    links: List[str] = []
    if cases:
        for case in cases:
            query = quote_plus(f"{case} site:wenshu.court.gov.cn")
            links.append(f"[{case} - 裁判文书检索](https://www.bing.com/search?q={query})")
            query_spc = quote_plus(f"{case} site:rmfyalk.court.gov.cn")
            links.append(f"[{case} - 人民法院案例库检索](https://www.bing.com/search?q={query_spc})")
        return links[:6]

    seed = main_domain
    if subtopics and subtopics[0] != "核心规则待补全":
        seed = subtopics[0]
    q1 = quote_plus(f"{seed} 指导性案例 site:rmfyalk.court.gov.cn")
    q2 = quote_plus(f"{seed} 裁判文书 site:wenshu.court.gov.cn")
    q3 = quote_plus(f"{seed} 裁判要旨")
    return [
        f"[人民法院案例库检索：{seed}](https://www.bing.com/search?q={q1})",
        f"[裁判文书网检索：{seed}](https://www.bing.com/search?q={q2})",
        f"[综合检索：{seed} 裁判要旨](https://www.bing.com/search?q={q3})",
    ]


def generate_title(text: str, main_domain: str, subtopics: Sequence[str]) -> str:
    for keywords, title in TITLE_HINTS:
        if any(keyword in text for keyword in keywords):
            return f"{title}文档"
    if subtopics and subtopics[0] != "核心规则待补全":
        return f"{subtopics[0]}文档"
    return f"{main_domain}核心问题文档"


def build_flashcards(
    main_domain: str,
    key_points: Dict[str, List[str]],
    statutes: Sequence[StatuteItem],
    subtopics: Sequence[str],
) -> List[Tuple[str, str]]:
    statute_summary = "；".join(f"{item.law}{item.article}" for item in statutes[:3]) or "待补充法条"
    cards: List[Tuple[str, str]] = [
        ("本案/本题主法域是什么？", f"{main_domain}（子主题：{'、'.join(subtopics)}）"),
        ("需要优先审查的构成要件有哪些？", "；".join(key_points.get("构成要件", [])[:3]) or "待补充"),
        ("程序上应按什么顺序推进？", " -> ".join(key_points.get("程序步骤", [])[:3]) or "待补充"),
        ("有哪些例外、抗辩或减责事由？", "；".join(key_points.get("例外情形", [])[:2]) or "待补充"),
        ("最核心的争议焦点是什么？", "；".join(key_points.get("争议焦点", [])[:2]) or "待补充"),
        ("应重点记忆哪些法条？", statute_summary),
    ]
    return cards


def _build_category(main_domain: str, subtopics: Sequence[str], content_type: str) -> str:
    primary_subtopic = subtopics[0] if subtopics else "综合"
    return f"{main_domain}/{primary_subtopic}/{content_type}"


def structure_note(transcript: str) -> Dict[str, object]:
    text = _clean_text(transcript)
    main_domain, subtopics = detect_topics(text)
    content_type = detect_content_type(text)
    key_points = extract_key_points(text, main_domain)
    statutes = collect_statutes(text, main_domain)
    case_links = build_case_links(text, main_domain, subtopics)
    flashcards = build_flashcards(main_domain, key_points, statutes, subtopics)
    keywords = _frequency_keywords(text, limit=10)
    title = generate_title(text, main_domain, subtopics)
    category = _build_category(main_domain, subtopics, content_type)
    now = datetime.now().strftime("%Y-%m-%d %H:%M")

    lines: List[str] = []
    lines.append(f"生成时间：{now}")
    lines.append("说明：以下法条为自动匹配结果，使用前请核对最新有效文本。")
    lines.append("")
    lines.append("【原始内容】")
    lines.append(text or "（空）")
    lines.append("")
    lines.append("【关键要点】")
    lines.append("构成要件：")
    for item in key_points.get("构成要件", ["待补充"]):
        lines.append(f"- {item}")
    lines.append("")

    lines.append("程序步骤：")
    procedure = key_points.get("程序步骤", ["待补充"])
    for idx, item in enumerate(procedure, start=1):
        lines.append(f"{idx}. {item}")
    lines.append("")

    lines.append("例外情形：")
    for item in key_points.get("例外情形", ["待补充"]):
        lines.append(f"- {item}")
    lines.append("")

    lines.append("争议焦点：")
    for item in key_points.get("争议焦点", ["待补充"]):
        lines.append(f"- {item}")
    lines.append("")

    lines.append("【相关法条】")
    for item in statutes:
        lines.append(f"{item.law}{item.article}：{item.point}")
    lines.append("")

    lines.append("【案例线索与检索链接】")
    for link in case_links:
        lines.append(f"- {link}")
    lines.append("")

    lines.append("【复习问答】")
    for idx, (question, answer) in enumerate(flashcards, start=1):
        lines.append(f"Q{idx}: {question}")
        lines.append(f"A{idx}: {answer}")
        lines.append("")

    document = "\n".join(lines)
    return {
        "title": title,
        "domain": main_domain,
        "subtopics": list(subtopics),
        "content_type": content_type,
        "category": category,
        "keywords": keywords,
        "raw_text": text,
        "generated_at": now,
        "document": document,
    }


def format_document(transcript: str) -> str:
    return str(structure_note(transcript)["document"])
