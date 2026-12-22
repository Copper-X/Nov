"""英语句子关键知识点识别：固定短语、固定搭配、固定句型与语法结构。

纯本地规则实现，不依赖网络与模型配置，翻译完成后立即给出结果。
"""

from __future__ import annotations

from dataclasses import dataclass
import re


@dataclass(frozen=True)
class KnowledgePoint:
    category: str  # 界面多语言键：固定短语 / 固定搭配 / 固定句型 / 语法结构
    text: str  # 句子中命中的知识点（规范形式）
    note: str  # 中文讲解


# ---------------------------------------------------------------------------
# 英文动词变形辅助
# ---------------------------------------------------------------------------

_IRREGULAR_FORMS: dict[str, str] = {
    "be": "am|is|are|was|were|be|been|being",
    "have": "have|has|had|having",
    "do": "do|does|did|done|doing",
    "go": "go|goes|went|gone|going",
    "make": "make|makes|made|making",
    "take": "take|takes|took|taken|taking",
    "get": "get|gets|got|gotten|getting",
    "give": "give|gives|gave|given|giving",
    "come": "come|comes|came|coming",
    "put": "put|puts|putting",
    "keep": "keep|keeps|kept|keeping",
    "find": "find|finds|found|finding",
    "run": "run|runs|ran|running",
    "break": "break|breaks|broke|broken|breaking",
    "bring": "bring|brings|brought|bringing",
    "pay": "pay|pays|paid|paying",
    "deal": "deal|deals|dealt|dealing",
    "spend": "spend|spends|spent|spending",
    "cost": "cost|costs|costing",
    "use": "use|uses|used|using",
    "prefer": "prefer|prefers|preferred|preferring",
    "set": "set|sets|setting",
    "cut": "cut|cuts|cutting",
    "let": "let|lets|letting",
    "begin": "begin|begins|began|begun|beginning",
    "become": "become|becomes|became|becoming",
    "draw": "draw|draws|drew|drawn|drawing",
    "drive": "drive|drives|drove|driven|driving",
    "eat": "eat|eats|ate|eaten|eating",
    "fall": "fall|falls|fell|fallen|falling",
    "forget": "forget|forgets|forgot|forgotten|forgetting",
    "grow": "grow|grows|grew|grown|growing",
    "hear": "hear|hears|heard|hearing",
    "hide": "hide|hides|hid|hidden|hiding",
    "hold": "hold|holds|held|holding",
    "know": "know|knows|knew|known|knowing",
    "leave": "leave|leaves|left|leaving",
    "lose": "lose|loses|lost|losing",
    "meet": "meet|meets|met|meeting",
    "read": "read|reads|reading",
    "ride": "ride|rides|rode|ridden|riding",
    "ring": "ring|rings|rang|rung|ringing",
    "rise": "rise|rises|rose|risen|rising",
    "say": "say|says|said|saying",
    "see": "see|sees|saw|seen|seeing",
    "sell": "sell|sells|sold|selling",
    "send": "send|sends|sent|sending",
    "show": "show|shows|showed|shown|showing",
    "sing": "sing|sings|sang|sung|singing",
    "sit": "sit|sits|sat|sitting",
    "speak": "speak|speaks|spoke|spoken|speaking",
    "stand": "stand|stands|stood|standing",
    "swim": "swim|swims|swam|swum|swimming",
    "teach": "teach|teaches|taught|teaching",
    "tell": "tell|tells|told|telling",
    "think": "think|thinks|thought|thinking",
    "throw": "throw|throws|threw|thrown|throwing",
    "understand": "understand|understands|understood|understanding",
    "wear": "wear|wears|wore|worn|wearing",
    "win": "win|wins|won|winning",
    "write": "write|writes|wrote|written|writing",
    "build": "build|builds|built|building",
    "choose": "choose|chooses|chose|chosen|choosing",
    "feel": "feel|feels|felt|feeling",
}


def _verb(base: str) -> str:
    """生成动词原形/三单/过去式/过去分词/现在分词的匹配片段。"""
    if base in _IRREGULAR_FORMS:
        return rf"(?:{_IRREGULAR_FORMS[base]})"
    if base.endswith("y") and len(base) > 1 and base[-2] not in "aeiou":
        stem = base[:-1]
        return rf"(?:{base}|{stem}ies|{stem}ied|{base}ing)"
    if base.endswith("e"):
        return rf"(?:{base}|{base}s|{base}d|{base[:-1]}ing)"
    return rf"(?:{base}|{base}s|{base}es|{base}ed|{base}ing)"


_BE = r"(?:am|is|are|was|were|be|been|being)"
_BE_ADV = r"(?:not\s+|very\s+|really\s+|so\s+|too\s+|quite\s+|more\s+|most\s+|rather\s+|truly\s+)?"
_W = r"\w+"


def _be_phrase(rest: str) -> str:
    return rf"\b{_BE}\s+{_BE_ADV}{rest}\b"


# (正则, 规范表达, 讲解, 类别)
_PHRASE_RULES: list[tuple[str, str, str, str]] = [
    # ------------------------------------------------ 常见动词短语
    (rf"\b{_verb('look')}\s+forward\s+to\b", "look forward to", "期待；盼望（to 是介词，后接名词或动名词）", "固定短语"),
    (rf"\b{_verb('look')}\s+after\b", "look after", "照顾；照料", "固定短语"),
    (rf"\b{_verb('look')}\s+for\b", "look for", "寻找", "固定短语"),
    (rf"\b{_verb('look')}\s+into\b", "look into", "调查；研究", "固定短语"),
    (rf"\b{_verb('look')}\s+through\b", "look through", "浏览；翻阅", "固定短语"),
    (rf"\b{_verb('look')}\s+up\b", "look up", "查阅；抬头看", "固定短语"),
    (rf"\b{_verb('take')}\s+care\s+of\b", "take care of", "照顾；处理", "固定短语"),
    (rf"\b{_verb('take')}\s+part\s+in\b", "take part in", "参加；参与", "固定短语"),
    (rf"\b{_verb('take')}\s+place\b", "take place", "发生；举行", "固定短语"),
    (rf"\b{_verb('take')}\s+off\b", "take off", "起飞；脱下；休假", "固定短语"),
    (rf"\b{_verb('take')}\s+up\b", "take up", "开始从事；占用（时间、空间）", "固定短语"),
    (rf"\b{_verb('take')}\s+on\b", "take on", "承担；呈现；雇用", "固定短语"),
    (rf"\b{_verb('take')}\s+over\b", "take over", "接管；接替", "固定短语"),
    (rf"\b{_verb('take')}\s+(?:full\s+|good\s+|the\s+)?advantage\s+of\b", "take advantage of", "利用；占……的便宜", "固定短语"),
    (rf"\b{_verb('take')}\s+(?:\w+\s+){{1,4}}for\s+granted\b", "take ... for granted", "认为……理所当然；对……习以为常", "固定短语"),
    (rf"\b{_verb('give')}\s+up\b", "give up", "放弃；停止", "固定短语"),
    (rf"\b{_verb('give')}\s+in\b", "give in", "屈服；让步；上交", "固定短语"),
    (rf"\b{_verb('give')}\s+away\b", "give away", "赠送；泄露", "固定短语"),
    (rf"\b{_verb('give')}\s+out\b", "give out", "分发；用完；发出", "固定短语"),
    (rf"\b{_verb('give')}\s+rise\s+to\b", "give rise to", "引起；导致", "固定短语"),
    (rf"\b{_verb('put')}\s+off\b", "put off", "推迟；拖延", "固定短语"),
    (rf"\b{_verb('put')}\s+up\s+with\b", "put up with", "忍受；容忍", "固定短语"),
    (rf"\b{_verb('put')}\s+on\b", "put on", "穿上；上演；增加（体重）", "固定短语"),
    (rf"\b{_verb('put')}\s+away\b", "put away", "收好；放回原处", "固定短语"),
    (rf"\b{_verb('put')}\s+forward\b", "put forward", "提出（建议、观点）", "固定短语"),
    (rf"\b{_verb('put')}\s+into\s+practice\b", "put into practice", "付诸实践", "固定短语"),
    (rf"\b{_verb('carry')}\s+out\b", "carry out", "执行；实施", "固定短语"),
    (rf"\b{_verb('carry')}\s+on\b", "carry on", "继续进行", "固定短语"),
    (rf"\bcome\s+up\s+with\b", "come up with", "想出；提出（主意、计划）", "固定短语"),
    (rf"\b{_verb('come')}\s+true\b", "come true", "实现；成真", "固定短语"),
    (rf"\bcome\s+across\b", "come across", "偶然遇到；被理解", "固定短语"),
    (rf"\bcome\s+into\s+being\b", "come into being", "形成；产生", "固定短语"),
    (rf"\bcome\s+up\b", "come up", "出现；被提出；走近", "固定短语"),
    (rf"\b{_verb('run')}\s+out\s+of\b", "run out of", "用完；耗尽", "固定短语"),
    (rf"\b{_verb('run')}\s+into\b", "run into", "遇到（困难）；撞上；偶然遇见", "固定短语"),
    (rf"\b{_verb('find')}\s+out\b", "find out", "查明；发现；弄清楚", "固定短语"),
    (rf"\b{_verb('figure')}\s+out\b", "figure out", "弄明白；想出", "固定短语"),
    (rf"\b{_verb('work')}\s+out\b", "work out", "解决；算出；锻炼；进展顺利", "固定短语"),
    (rf"\b{_verb('point')}\s+out\b", "point out", "指出", "固定短语"),
    (rf"\b{_verb('turn')}\s+out\b", "turn out", "结果是；证明是", "固定短语"),
    (rf"\b{_verb('turn')}\s+down\b", "turn down", "拒绝；调低（音量）", "固定短语"),
    (rf"\b{_verb('turn')}\s+up\b", "turn up", "出现；调高（音量）", "固定短语"),
    (rf"\b{_verb('turn')}\s+into\b", "turn into", "变成", "固定短语"),
    (rf"\b{_verb('set')}\s+up\b", "set up", "建立；设置；创办", "固定短语"),
    (rf"\b{_verb('set')}\s+out\b", "set out", "出发；着手做", "固定短语"),
    (rf"\b{_verb('set')}\s+off\b", "set off", "出发；引发；使爆炸", "固定短语"),
    (rf"\b{_verb('set')}\s+aside\b", "set aside", "留出；搁置", "固定短语"),
    (rf"\b{_verb('break')}\s+down\b", "break down", "出故障；分解；崩溃", "固定短语"),
    (rf"\b{_verb('break')}\s+out\b", "break out", "爆发（战争、火灾等）", "固定短语"),
    (rf"\b{_verb('break')}\s+through\b", "break through", "突破；冲破", "固定短语"),
    (rf"\bbring\s+about\b", "bring about", "引起；导致", "固定短语"),
    (rf"\bbring\s+up\b", "bring up", "抚养；提出", "固定短语"),
    (rf"\bbring\s+in\b", "bring in", "引入；赚得", "固定短语"),
    (rf"\bcall\s+off\b", "call off", "取消", "固定短语"),
    (rf"\bcall\s+for\b", "call for", "要求；需要；号召", "固定短语"),
    (rf"\b{_verb('get')}\s+along\s+with\b", "get along with", "与……相处；进展顺利", "固定短语"),
    (rf"\b{_verb('get')}\s+rid\s+of\b", "get rid of", "摆脱；除掉", "固定短语"),
    (rf"\b{_verb('get')}\s+over\b", "get over", "克服；从……中恢复", "固定短语"),
    (rf"\b{_verb('get')}\s+in\s+touch\s+with\b", "get in touch with", "与……取得联系", "固定短语"),
    (rf"\b{_verb('keep')}\s+in\s+mind\b", "keep in mind", "记住；牢记", "固定短语"),
    (rf"\b{_verb('keep')}\s+up\s+with\b", "keep up with", "跟上；赶上", "固定短语"),
    (rf"\b{_verb('keep')}\s+on\b", "keep on", "继续（做某事）", "固定短语"),
    (rf"\b{_verb('keep')}\s+away\s+from\b", "keep away from", "远离；避开", "固定短语"),
    (rf"\b{_verb('keep')}\s+in\s+touch\b", "keep in touch", "保持联系", "固定短语"),
    (rf"\b{_verb('make')}\s+up\s+(?:one's|my|your|his|her|our|their)\s+mind\b", "make up one's mind", "下定决心", "固定短语"),
    (rf"\b{_verb('make')}\s+use\s+of\b", "make use of", "利用", "固定短语"),
    (rf"\b{_verb('make')}\s+sense\b", "make sense", "有道理；讲得通", "固定短语"),
    (rf"\b{_verb('make')}\s+sure\b", "make sure", "确保；查明", "固定短语"),
    (rf"\b{_verb('make')}\s+a\s+difference\b", "make a difference", "产生影响；起作用", "固定短语"),
    (rf"\b{_verb('make')}\s+friends?\s+with\b", "make friends with", "与……交朋友", "固定短语"),
    (rf"\b{_verb('make')}\s+fun\s+of\b", "make fun of", "取笑；嘲弄", "固定短语"),
    (rf"\b{_verb('make')}\s+progress\b", "make progress", "取得进步", "固定短语"),
    (rf"\b{_verb('pay')}\s+attention\s+to\b", "pay attention to", "注意；关注（to 是介词，后接名词或动名词）", "固定短语"),
    (rf"\b{_verb('pay')}\s+off\b", "pay off", "得到回报；还清（债务）", "固定短语"),
    (rf"\b{_verb('focus')}\s+on\b", "focus on", "专注于；集中于", "固定短语"),
    (rf"\b{_verb('depend')}\s+on\b", "depend on", "依赖；取决于", "固定短语"),
    (rf"\b{_verb('deal')}\s+with\b", "deal with", "处理；应对；与……打交道", "固定短语"),
    (rf"\b{_verb('do')}\s+(?:one's|my|your|his|her|our|their|the)\s+best\b", "do one's best", "尽某人最大努力", "固定短语"),
    (rf"\b{_verb('do')}\s+(?:no\s+|much\s+|great\s+)?harm\s+to\b", "do harm to", "对……有害", "固定短语"),
    (rf"\b{_verb('spend')}\s+(?:time|money)\s+on\b", "spend time/money on", "在某事上花费时间/金钱", "固定搭配"),
    (rf"\b{_verb('spend')}\s+(?:time|money)\s+(?:in\s+)?\w+ing\b", "spend time/money (in) doing", "花费时间/金钱做某事（in 可省略）", "固定搭配"),
    (rf"\b{_verb('prefer')}\s+\w+(?:\s+\w+)?\s+to\s+\w+\b", "prefer A to B", "比起 B 更喜欢 A（to 是介词）", "固定搭配"),
    (rf"\b{_verb('prefer')}\s+to\s+\w+[^.!?]{{1,40}}?\brather\s+than\b", "prefer to do rather than do", "宁愿做……而不愿做……", "固定句型"),

    # ------------------------------------------------ be + 形容词/分词 固定搭配
    (_be_phrase(r"interested\s+in"), "be interested in", "对……感兴趣", "固定搭配"),
    (_be_phrase(r"good\s+at"), "be good at", "擅长……", "固定搭配"),
    (_be_phrase(r"afraid\s+of"), "be afraid of", "害怕……；担心……", "固定搭配"),
    (_be_phrase(r"proud\s+of"), "be proud of", "为……感到自豪", "固定搭配"),
    (_be_phrase(r"fond\s+of"), "be fond of", "喜欢……", "固定搭配"),
    (_be_phrase(r"tired\s+of"), "be tired of", "对……感到厌倦", "固定搭配"),
    (_be_phrase(r"full\s+of"), "be full of", "充满……", "固定搭配"),
    (_be_phrase(r"filled\s+with"), "be filled with", "充满……", "固定搭配"),
    (_be_phrase(r"busy\s+with"), "be busy with", "忙于……", "固定搭配"),
    (_be_phrase(r"busy\s+\w+ing"), "be busy doing", "忙于做某事", "固定搭配"),
    (_be_phrase(r"famous\s+for"), "be famous for", "因……而闻名", "固定搭配"),
    (_be_phrase(r"known\s+for"), "be known for", "因……而闻名", "固定搭配"),
    (_be_phrase(r"known\s+as"), "be known as", "作为……而闻名；被称为", "固定搭配"),
    (_be_phrase(r"responsible\s+for"), "be responsible for", "对……负责", "固定搭配"),
    (_be_phrase(r"similar\s+to"), "be similar to", "与……相似", "固定搭配"),
    (_be_phrase(r"different\s+from"), "be different from", "与……不同", "固定搭配"),
    (_be_phrase(r"ready\s+for"), "be ready for", "为……做好准备", "固定搭配"),
    (_be_phrase(r"ready\s+to\s+\w+"), "be ready to do", "准备好做某事；乐意做某事", "固定搭配"),
    (_be_phrase(r"willing\s+to\s+\w+"), "be willing to do", "愿意做某事", "固定搭配"),
    (_be_phrase(r"able\s+to\s+\w+"), "be able to do", "能够做某事", "固定搭配"),
    (_be_phrase(r"supposed\s+to\s+\w+"), "be supposed to do", "应该做某事；理应做某事", "固定搭配"),
    (_be_phrase(r"about\s+to\s+\w+"), "be about to do", "即将做某事；正要", "固定搭配"),
    (_be_phrase(r"engaged\s+in"), "be engaged in", "忙于；从事于", "固定搭配"),
    (_be_phrase(r"satisfied\s+with"), "be satisfied with", "对……感到满意", "固定搭配"),
    (_be_phrase(r"strict\s+with"), "be strict with", "对……严格要求", "固定搭配"),
    (_be_phrase(r"angry\s+with"), "be angry with", "生……的气", "固定搭配"),
    (_be_phrase(r"grateful\s+to"), "be grateful to", "对……心存感激", "固定搭配"),
    (_be_phrase(r"aware\s+of"), "be aware of", "意识到；知道", "固定搭配"),
    (_be_phrase(r"capable\s+of"), "be capable of", "有能力做……", "固定搭配"),
    (_be_phrase(r"short\s+of"), "be short of", "缺少……", "固定搭配"),
    (_be_phrase(r"late\s+for"), "be late for", "……迟到", "固定搭配"),
    (_be_phrase(r"absent\s+from"), "be absent from", "缺席……", "固定搭配"),
    (_be_phrase(r"married\s+to"), "be married to", "与……结婚", "固定搭配"),
    (_be_phrase(r"keen\s+on"), "be keen on", "热衷于……；喜欢……", "固定搭配"),
    (_be_phrase(r"crazy\s+about"), "be crazy about", "为……着迷；热衷于……", "固定搭配"),
    (_be_phrase(r"covered\s+with"), "be covered with", "被……覆盖", "固定搭配"),
    (_be_phrase(r"crowded\s+with"), "be crowded with", "挤满……", "固定搭配"),
    (_be_phrase(r"connected\s+(?:with|to)"), "be connected with/to", "与……相连；与……有关", "固定搭配"),
    (_be_phrase(r"compared\s+(?:with|to)"), "be compared with/to", "与……相比", "固定搭配"),
    (_be_phrase(r"made\s+(?:of|from)"), "be made of/from", "由……制成（看得出原材料用 of，看不出用 from）", "固定搭配"),
    (_be_phrase(r"made\s+in"), "be made in", "在……（地方）制造", "固定搭配"),
    (_be_phrase(r"worth\s+\w+ing"), "be worth doing", "值得做（用主动形式表示被动意义）", "固定句型"),
    (rf"\b{_BE}\s+{_BE_ADV}(?:get\s+|got\s+)?used\s+to\s+\w+ing\b", "be/get used to doing", "习惯于做某事（to 是介词，后接名词或动名词）", "固定搭配"),

    # ------------------------------------------------ 介词 / 副词短语
    (r"\baccording\s+to\b", "according to", "根据；按照", "固定短语"),
    (r"\bbecause\s+of\b", "because of", "因为；由于（后接名词、代词或动名词）", "固定短语"),
    (r"\binstead\s+of\b", "instead of", "代替；而不是", "固定短语"),
    (r"\bin\s+spite\s+of\b", "in spite of", "尽管；不管", "固定短语"),
    (r"\bas\s+a\s+result\s+of\b", "as a result of", "由于；作为……的结果", "固定短语"),
    (r"\bas\s+a\s+result\b", "as a result", "结果；因此", "固定短语"),
    (r"\bas\s+soon\s+as\b", "as soon as", "一……就……", "固定短语"),
    (r"\bas\s+long\s+as\b", "as long as", "只要；长达", "固定短语"),
    (r"\bas\s+well\s+as\b", "as well as", "也；和；除……之外（还）", "固定短语"),
    (r"\bas\s+far\s+as\b", "as far as", "就……而言；远至", "固定短语"),
    (r"\bas\s+for\b", "as for", "至于；关于", "固定短语"),
    (r"\bin\s+order\s+to\b", "in order to", "为了（后接动词原形）", "固定短语"),
    (r"\bin\s+order\s+that\b", "in order that", "为了；以便（后接从句）", "固定短语"),
    (r"\bso\s+as\s+to\b", "so as to", "以便；为了（后接动词原形）", "固定短语"),
    (r"\bin\s+addition\s+to\b", "in addition to", "除……之外（还）", "固定短语"),
    (r"\bin\s+addition\b", "in addition", "此外；另外", "固定短语"),
    (r"\bin\s+fact\b", "in fact", "事实上；实际上", "固定短语"),
    (r"\bin\s+general\b", "in general", "一般来说；总体上", "固定短语"),
    (r"\bin\s+common\b", "in common", "共同；共有", "固定短语"),
    (r"\bin\s+detail\b", "in detail", "详细地", "固定短语"),
    (r"\bin\s+advance\b", "in advance", "提前；预先", "固定短语"),
    (r"\bin\s+time\b", "in time", "及时", "固定短语"),
    (r"\bon\s+time\b", "on time", "准时", "固定短语"),
    (r"\bat\s+present\b", "at present", "目前；现在", "固定短语"),
    (r"\bat\s+least\b", "at least", "至少", "固定短语"),
    (r"\bat\s+most\b", "at most", "最多；不超过", "固定短语"),
    (r"\bat\s+once\b", "at once", "立刻；马上", "固定短语"),
    (r"\bat\s+first\b", "at first", "起初；开始时", "固定短语"),
    (r"\bat\s+last\b", "at last", "最后；终于", "固定短语"),
    (r"\bby\s+chance\b|\bby\s+accident\b", "by chance / by accident", "偶然；碰巧", "固定短语"),
    (r"\bby\s+means\s+of\b", "by means of", "通过；借助", "固定短语"),
    (r"\bby\s+the\s+way\b", "by the way", "顺便说一下", "固定短语"),
    (r"\bfor\s+example\b|\bfor\s+instance\b", "for example / for instance", "例如", "固定短语"),
    (r"\bfor\s+the\s+first\s+time\b", "for the first time", "第一次", "固定短语"),
    (r"\bfrom\s+then\s+on\b", "from then on", "从那时起", "固定短语"),
    (r"\bfrom\s+time\s+to\s+time\b", "from time to time", "不时；偶尔", "固定短语"),
    (r"\bin\s+the\s+end\b", "in the end", "最后；终于", "固定短语"),
    (r"\bin\s+the\s+future\b", "in the future", "在未来", "固定短语"),
    (r"\bin\s+the\s+past\b", "in the past", "在过去", "固定短语"),
    (r"\bin\s+front\s+of\b", "in front of", "在……前面", "固定短语"),
    (r"\bon\s+behalf\s+of\b", "on behalf of", "代表", "固定短语"),
    (r"\bon\s+purpose\b", "on purpose", "故意地", "固定短语"),
    (r"\bonce\s+upon\s+a\s+time\b", "once upon a time", "从前", "固定短语"),
    (r"\bthanks\s+to\b", "thanks to", "多亏；由于", "固定短语"),
    (r"\bwith\s+the\s+help\s+of\b", "with the help of", "在……的帮助下", "固定短语"),
    (r"\bwithout\s+doubt\b", "without doubt", "毫无疑问", "固定短语"),
    (r"\bno\s+longer\b|\bnot\s+any\s+longer\b", "no longer / not ... any longer", "不再", "固定短语"),
    (r"\bno\s+more\s+than\b", "no more than", "只有；不过是", "固定短语"),
    (r"\bmore\s+and\s+more\b", "more and more", "越来越多", "固定短语"),
    (r"\bfewer\s+and\s+fewer\b", "fewer and fewer", "越来越少", "固定短语"),
    (r"\bsooner\s+or\s+later\b", "sooner or later", "迟早；早晚", "固定短语"),
    (r"\ball\s+over\s+the\s+world\b", "all over the world", "全世界", "固定短语"),
    (r"\bday\s+and\s+night\b", "day and night", "日日夜夜；夜以继日", "固定短语"),
    (r"\bfirst\s+of\s+all\b", "first of all", "首先", "固定短语"),
    (r"\bafter\s+all\b", "after all", "毕竟；终究", "固定短语"),
    (r"\babove\s+all\b", "above all", "最重要的是；首先", "固定短语"),
    (r"\bin\s+a\s+word\b", "in a word", "总之；简而言之", "固定短语"),
    (r"\bin\s+other\s+words\b", "in other words", "换句话说", "固定短语"),
    (r"\bin\s+short\b", "in short", "简而言之", "固定短语"),
    (r"\bin\s+conclusion\b", "in conclusion", "总之；综上所述", "固定短语"),
    (r"\bin\s+summary\b", "in summary", "总之；概括地说", "固定短语"),
    (r"\bgenerally\s+speaking\b", "generally speaking", "一般来说", "固定短语"),
    (r"\bto\s+be\s+honest\b", "to be honest", "老实说", "固定短语"),
    (r"\bto\s+tell\s+(?:you\s+)?the\s+truth\b", "to tell the truth", "说实话", "固定短语"),
    (r"\bwhat's\s+more\b|\bwhat\s+is\s+more\b", "what's more", "而且；更重要的是", "固定短语"),
    (r"\bfrom\s+now\s+on\b", "from now on", "从现在起", "固定短语"),
    (r"\bso\s+far\b", "so far", "到目前为止", "固定短语"),
    (r"\bin\s+the\s+meantime\b|\bin\s+the\s+mean\s+time\b", "in the meantime", "在此期间；与此同时", "固定短语"),
    (r"\bat\s+the\s+same\s+time\b", "at the same time", "同时；与此同时", "固定短语"),
    (r"\bon\s+the\s+way\b", "on the way", "在路上；即将到来", "固定短语"),
    (r"\bin\s+the\s+way\b", "in the way", "挡路；妨碍", "固定短语"),
    (r"\bmore\s+or\s+less\b", "more or less", "或多或少；大约", "固定短语"),
    (r"\brather\s+than\b", "rather than", "而不是；与其……不如……", "固定短语"),
    (r"\bas\s+well\b", "as well", "也；同样地", "固定短语"),
    (r"\bwould\s+like\s+to\b|\b'd\s+like\s+to\b", "would like to do", "想要做某事", "固定搭配"),
    (r"\bhad\s+better\b|\b'd\s+better\b", "had better do", "最好做某事（后接动词原形，否定加 not）", "固定搭配"),
    (r"\bwould\s+rather\b|\b'd\s+rather\b", "would rather do", "宁愿做某事（后接动词原形）", "固定搭配"),
    (r"\bhow\s+about\b|\bwhat\s+about\b", "How/What about ...?", "……怎么样？（后接名词或动名词）", "固定句型"),
    (r"\bwhy\s+not\s+\w+", "Why not do ...?", "为什么不……呢？（后接动词原形，用于提建议）", "固定句型"),
    (r"\bwould\s+you\s+mind\s+\w+ing\b", "Would you mind doing ...?", "你介意做……吗？（mind 后接动名词）", "固定句型"),
    (r"\bwhat\s+if\b", "What if ...?", "要是……怎么办？", "固定句型"),
    (r"\bcan'?t\s+wait\s+to\s+\w+|\bcannot\s+wait\s+to\s+\w+", "can't wait to do", "迫不及待想做某事", "固定搭配"),
    (r"\b(?:can'?t|cannot|couldn'?t)\s+help\s+\w+ing\b", "can't help doing", "情不自禁做某事", "固定搭配"),
    (rf"\b{_verb('have')}\s+(?:no|little|not\s+much)\s+choice\s+but\s+to\s+\w+", "have no choice but to do", "别无选择，只能做……", "固定搭配"),
    (rf"\b{_verb('have')}\s+(?:much\s+|great\s+|some\s+|no\s+|a\s+lot\s+of\s+)?(?:difficulty|trouble|problems?)\s+(?:in\s+)?\w+ing\b", "have difficulty (in) doing", "做某事有困难", "固定搭配"),
    (rf"\b{_verb('have')}\s+(?:something|anything|nothing|a\s+lot|much|little)\s+to\s+do\s+with\b", "have something to do with", "与……有关", "固定搭配"),
    (rf"\b{_verb('have')}\s+an?\s+(?:good|great|wonderful)\s+time\b", "have a good time", "玩得开心；过得愉快", "固定短语"),
    (rf"\b{_verb('have')}\s+fun\b", "have fun", "玩得开心", "固定短语"),
    (rf"\b{_verb('have')}\s+an?\s+effect\s+on\b", "have an effect on", "对……有影响", "固定搭配"),
    (rf"\b{_verb('use')}\s+to\s+(?!\w+ing\b)\w+\b", "used to do", "过去常常做某事（后接动词原形）", "固定搭配"),
    (rf"\b{_BE}\s+used\s+to\s+(?!\w+ing\b)\w+\b", "be used to do", "被用来做某事（被动语态）", "固定搭配"),
    (rf"\b{_BE}\s+used\s+for\s+\w+ing\b", "be used for doing", "被用于做某事", "固定搭配"),
    (r"\bthere\s+(?:is|was)\s+no\s+doubt\s+that\b", "There is no doubt that ...", "毫无疑问……（that 引导同位语从句）", "固定句型"),
    (r"\bthere\s+(?:is|was)\s+no\s+need\s+(?:for\s+\w+\s+)?to\s+\w+", "There is no need to do ...", "没有必要做……", "固定句型"),
    (r"\bthere\s+(?:is|was)\s+no\s+point\s+in\s+\w+ing\b", "There is no point in doing ...", "做……没有意义", "固定句型"),
    (r"\bit\s+(?:is|was)\s+no\s+(?:use|good)\s+\w+ing\b", "It is no use/good doing ...", "做……没有用/没有好处", "固定句型"),
    (r"\bit\s+(?:is|was)\s+time\s+(?:for\s+\w+\s+)?to\s+\w+", "It is time (for sb) to do ...", "到了（某人）做某事的时间了", "固定句型"),
]


# ---------------------------------------------------------------------------
# 固定句型 / 语法结构（正则）
# ---------------------------------------------------------------------------

_STRUCTURE_RULES: list[tuple[str, str, str, str]] = [
    (r"\bnot\s+only\b[^.!?]{1,90}?\bbut\b[^.!?]{0,24}?\balso\b|\bnot\s+only\b[^.!?]{1,90}?\bbut\s+as\s+well\b", "not only ... but also ...", "不但……而且……；连接并列成分，not only 位于句首时所在分句要部分倒装", "固定句型"),
    (r"\bboth\b[^.!?]{1,60}?\band\b", "both ... and ...", "既……又……；两者都……", "固定句型"),
    (r"\beither\b[^.!?]{1,60}?\bor\b", "either ... or ...", "要么……要么……；或者……或者……", "固定句型"),
    (r"\bneither\b[^.!?]{1,60}?\bnor\b", "neither ... nor ...", "既不……也不……（谓语动词遵循就近原则）", "固定句型"),
    (r"\bwhether\b[^.!?]{1,60}?\bor\b", "whether ... or ...", "是……还是……；无论……还是……", "固定句型"),
    (r"\btoo\s+(?:\w+\s+){1,3}?to\s+(?:be\s+)?\w+\b", "too ... to ...", "太……而不能……（表示否定结果）", "固定句型"),
    (r"\bso\s+(?!that\b)(?:\w+\s+){1,3}?that\b", "so ... that ...", "如此……以至于……（so 修饰形容词或副词）", "固定句型"),
    (r"\bsuch\s+(?:a\s+|an\s+)?(?:\w+\s+){1,3}?that\b", "such ... that ...", "如此……以至于……（such 修饰名词）", "固定句型"),
    (r"\bso\s+that\b", "so that", "以便；结果是（引导目的或结果状语从句）", "固定句型"),
    (r"\b\w+\s+enough\s+to\s+(?:be\s+)?\w+\b", "adj/adv + enough + to do", "足够……可以做……", "固定句型"),
    (
        r"\bthe\s+(?:more|less|fewer|better|worse|greater|higher|lower|larger|smaller|bigger|longer|shorter|faster|slower|harder|easier|earlier|later|older|younger|richer|stronger|busier|happier|healthier|cheaper|colder|warmer|closer|safer|more\s+\w+|less\s+\w+)\b[^.!?]{0,40}?,\s*the\s+(?:more|less|fewer|better|worse|greater|higher|lower|larger|smaller|bigger|longer|shorter|faster|slower|harder|easier|earlier|later|older|younger|richer|stronger|busier|happier|healthier|cheaper|colder|warmer|closer|safer|more\s+\w+|less\s+\w+)\b",
        "The + 比较级 ..., the + 比较级 ...",
        "越……，就越……",
        "固定句型",
    ),
    (
        r"\bit\s+(?:is|was)\s+(?:not\s+|also\s+)?(?:important|necessary|essential|easy|hard|difficult|possible|impossible|kind|nice|good|polite|rude|clever|smart|wise|foolish|silly|careless|generous|helpful|dangerous|safe|common|natural|normal|unusual|strange|surprising|interesting|exciting|amazing|wonderful|great|lucky|unlucky|right|wrong|better|best|a\s+good\s+idea|a\s+pity|a\s+shame)\s+(?:for|of)\s+\w+\s+to\s+(?:be\s+)?\w+",
        "It is + adj + for/of sb + to do ...",
        "对某人来说做某事是……的（for 说明事物的性质，of 说明人的品质）",
        "固定句型",
    ),
    (
        r"\bit\s+(?:takes|took|will\s+take|has\s+taken|can\s+take|may\s+take)\s+(?:\w+\s+){0,4}?to\s+(?:be\s+)?\w+",
        "It takes sb + 时间 + to do ...",
        "做某事花费某人……时间（it 是形式主语，真正的主语是后面的不定式）",
        "固定句型",
    ),
    (
        r"\bit\s+(?:is|was)\s+(?:said|reported|believed|known|thought|expected|hoped|supposed|suggested|announced)\s+that\b",
        "It is said / reported / believed that ...",
        "据说 / 据报道 / 人们相信……（it 作形式主语，that 引导主语从句）",
        "固定句型",
    ),
    (
        r"\bit\s+(?:is|has\s+been)\s+[^.!?,]{1,24}?\bsince\b",
        "It is/has been ... since ...",
        "自从……以来已经……",
        "固定句型",
    ),
    (
        r"\bit\s+(?:will\s+be|was)\s+[^.!?,]{1,24}?\bbefore\b",
        "It will be / was ... before ...",
        "过……才…… / 没过……就……",
        "固定句型",
    ),
    (
        r"\b(?:hardly|scarcely)\b[^.!?]{1,50}?\bwhen\b|\bno\s+sooner\b[^.!?]{1,50}?\bthan\b",
        "Hardly ... when / No sooner ... than ...",
        "一……就……（主句常用过去完成时，且置于句首时要倒装）",
        "固定句型",
    ),
    (
        r"\b(?:not|n't|never)\b[^.!?]{1,50}?\buntil\b",
        "not ... until ...",
        "直到……才……（主句谓语用非延续性动词）",
        "固定句型",
    ),
    (
        r"\bthere\s+(?:is|are|was|were|has\s+been|have\s+been|will\s+be|would\s+be|used\s+to\s+be|seems\s+to\s+be)\b",
        "There be 句型",
        "表示某处存在某物；be 动词的单复数由后面的名词决定",
        "固定句型",
    ),
    (
        r"\b(?:find|finds|found|make|makes|made|think|thinks|thought|consider|considers|considered|feel|feels|felt)\s+it\s+(?:\w+\s+){0,2}?(?:to\s+(?:be\s+)?\w+|that\b)",
        "find/make/think + it + adj + to do/that ...",
        "it 作形式宾语，真正的宾语是后面的不定式或从句",
        "固定句型",
    ),
    (
        r"\b(?:would|'d)\s+rather\b[^.!?]{1,40}?\bthan\b",
        "would rather do ... than do ...",
        "宁愿做……而不愿做……",
        "固定句型",
    ),
    (
        r"\b(?:am|is|are|was|were|be|been|being)\s+(?:not\s+|already\s+|often\s+|usually\s+|always\s+|never\s+|also\s+|just\s+)?(?:done|made|given|taken|seen|known|found|built|written|spoken|told|asked|called|used|held|kept|sent|shown|drawn|grown|thrown|chosen|driven|eaten|forgotten|hidden|worn|born)\b|\b(?:am|is|are|was|were|be|been|being)\s+(?:not\s+|already\s+|often\s+|usually\s+|always\s+|never\s+|also\s+|just\s+)?\w+ed\b(?=\s+(?:by\b|in\b|on\b|at\b|to\b|with\b|for\b|from\b|into\b|as\b))",
        "被动语态：be + 过去分词",
        "表示主语是动作的承受者，动作执行者可由 by 引出",
        "语法结构",
    ),
    (
        r"\b(?:have|has)\s+(?:not\s+|already\s+|just\s+|ever\s+|never\s+|still\s+|also\s+|recently\s+)?(?:been|\w+ed\b(?=\s+\w+|\s*[.,;!?]|\s*$)|done|made|given|taken|seen|known|found|built|written|spoken|told|sent|kept|held|shown|chosen|driven|eaten|forgotten|hidden|worn|gone|come|become|begun|run|swum|sung|drunk|risen)\b",
        "现在完成时：have/has + 过去分词",
        "表示过去发生的动作对现在造成影响，或从过去持续到现在的动作",
        "语法结构",
    ),
    (
        r"\bhad\s+(?:not\s+|already\s+|just\s+|never\s+)?(?:been|\w+ed\b(?=\s+\w+|\s*[.,;!?]|\s*$)|done|made|given|taken|seen|known|found|built|written|spoken|told|sent|kept|held|shown|chosen|driven|eaten|forgotten|hidden|worn|gone|come|become|begun|run|risen)\b",
        "过去完成时：had + 过去分词",
        "表示“过去的过去”，即在过去某一时间或动作之前已经完成的动作",
        "语法结构",
    ),
]

# 避免把形容词化的过去分词误判为被动语态
_PASSIVE_ADJECTIVES = {
    "interested", "excited", "tired", "bored", "surprised", "amazed", "worried", "frightened",
    "pleased", "satisfied", "married", "dressed", "lost", "gone", "dead", "used", "supposed",
    "related", "located", "situated", "disappointed", "embarrassed", "confused", "relaxed",
    "encouraged", "inspired", "moved", "touched", "shocked", "scared", "crowded", "covered", "filled",
}


def _compile_rules() -> tuple[list[tuple[re.Pattern[str], str, str, str]], list[tuple[re.Pattern[str], str, str, str]]]:
    phrases = [
        (re.compile(pattern, re.IGNORECASE), display, note, category)
        for pattern, display, note, category in _PHRASE_RULES
    ]
    structures = [
        (re.compile(pattern, re.IGNORECASE), display, note, category)
        for pattern, display, note, category in _STRUCTURE_RULES
    ]
    return phrases, structures


_PHRASE_COMPILED, _STRUCTURE_COMPILED = _compile_rules()


def _is_false_positive(display: str, matched: str) -> bool:
    """过滤容易误判的规则命中。"""
    if "被动语态" in display:
        tokens = re.findall(r"[a-z]+", matched.lower())
        if tokens and tokens[-1] in _PASSIVE_ADJECTIVES:
            return True
    return False


def analyze_english_sentence(text: str, max_points: int = 6) -> list[KnowledgePoint]:
    """从英文句子中识别关键知识点（按在句中出现的位置排序）。"""
    clean = " ".join(str(text or "").split()).strip()
    if not clean or len(clean) < 4:
        return []
    candidates: list[tuple[int, int, str, str, str]] = []  # (start, end, category, display, note, )
    for compiled, display, note, category in _PHRASE_COMPILED + _STRUCTURE_COMPILED:
        try:
            matches = list(compiled.finditer(clean))
        except re.error:
            continue
        for match in matches:
            start, end = match.span()
            if end <= start:
                continue
            matched = match.group(0)
            if _is_false_positive(display, matched):
                continue
            candidates.append((start, end, category, display, note))

    if not candidates:
        return []

    # 同一位置优先保留匹配范围最长（更具体）的知识点，并去除相互重叠的匹配
    candidates.sort(key=lambda item: (item[1] - item[0], -item[0]), reverse=True)
    selected: list[tuple[int, int, str, str, str]] = []
    for candidate in candidates:
        start, end = candidate[0], candidate[1]
        if any(not (end <= s or start >= e) for s, e, *_ in selected):
            continue
        selected.append(candidate)
        if len(selected) >= max_points:
            break

    selected.sort(key=lambda item: item[0])
    result: list[KnowledgePoint] = []
    seen: set[tuple[str, str]] = set()
    for _start, _end, category, display, note in selected:
        key = (category, display)
        if key in seen:
            continue
        seen.add(key)
        result.append(KnowledgePoint(category=category, text=display, note=note))
    return result


def pick_english_text(source_text: str, translated_text: str, source_lang: str, target_lang: str) -> tuple[str, bool]:
    """挑选用于知识点分析的英文文本；返回 (文本, 是否来自译文)。"""
    from ..languages import canonical_lang, detect_language

    source_clean = str(source_text or "").strip()
    translated_clean = str(translated_text or "").strip()
    source_code = canonical_lang(source_lang) or ""
    target_code = canonical_lang(target_lang) or ""
    if source_code == "en" or (not source_code and detect_language(source_clean) == "en"):
        return source_clean, False
    if target_code == "en":
        return translated_clean, True
    if detect_language(source_clean) == "en":
        return source_clean, False
    if translated_clean and detect_language(translated_clean) == "en":
        return translated_clean, True
    return "", False
