"""
ClauseCheck — contract clause risk scanner agent (Merry Shipmas / Fetch.ai track).

Paste any contract clause (English or Chinese) and get an instant structured
risk report: flagged risk categories, severity, the exact phrases that
triggered each flag, and a plain-language suggestion for each.

Built new during the Merry Shipmas build window (Dec 2026). Prior work
disclosed: inspired by the author's earlier open-source project
contract-doctor (github.com/restartbaiye/contract-doctor); this agent,
its rule engine, bilingual pattern set and chat interface are new.

Runs hosted on Agentverse with the Agent Chat Protocol so it works
directly inside ASI:One chat. No external API keys needed; analysis is
deterministic and answers in well under a second.
"""

import re
from datetime import datetime, timezone
from uuid import uuid4

from uagents import Agent, Context, Model, Protocol
from uagents_core.contrib.protocols.chat import (
    ChatAcknowledgement,
    ChatMessage,
    EndSessionContent,
    TextContent,
    chat_protocol_spec,
)

agent = Agent()

chat_proto = Protocol(spec=chat_protocol_spec)

# ---------------------------------------------------------------------------
# Risk rule engine
# Each rule: (category, severity 1-5, [regex patterns], explanation, suggestion)
# ---------------------------------------------------------------------------

RULES = [
    (
        "Auto-renewal / 自动续约",
        4,
        [r"auto[- ]?renew", r"automatically renew", r"自动续约", r"自动续期", r"到期自动延长"],
        "The contract renews itself unless you actively cancel in time.",
        "Ask for renewal only with your written consent, or set a cancellation reminder well before the notice deadline.",
    ),
    (
        "Unlimited liability / 无限责任",
        5,
        [r"unlimited liability", r"liable for all (losses|damages)", r"承担全部(损失|赔偿|责任)", r"无限(连带)?责任"],
        "Your liability is not capped — worst case exposure is open-ended.",
        "Negotiate a liability cap (e.g. fees paid in the last 12 months) and exclude indirect/consequential damages.",
    ),
    (
        "One-sided termination / 单方解除",
        4,
        [r"terminate (this agreement )?at any time without (notice|cause)", r"有权随时(单方)?(解除|终止)", r"无需(提前)?通知.*(解除|终止)"],
        "The other side can walk away at any time, possibly without notice, while you may not have the same right.",
        "Ask for mutual termination rights with a reasonable notice period (e.g. 30 days) for both parties.",
    ),
    (
        "IP assignment / 知识产权归属",
        5,
        [r"all intellectual property.*(belong|assign|vest)", r"assign(s|ed)? (all )?(intellectual property|ip rights)", r"work made for hire", r"知识产权.*归(甲方|公司|对方)所有", r"全部成果.*归.*所有"],
        "Everything you create under this contract may belong to the other party, including pre-existing work if drafted broadly.",
        "Carve out your pre-existing IP and tools; limit assignment to deliverables created specifically for this project.",
    ),
    (
        "Non-compete / 竞业限制",
        4,
        [r"non[- ]?compete", r"shall not.*(compete|engage in similar)", r"竞业(限制|禁止)", r"不得从事.*同类(业务|工作)"],
        "You may be barred from similar work during and possibly long after the contract.",
        "Check the duration, geography and scope; ask for compensation during any post-term restriction, as many jurisdictions require.",
    ),
    (
        "Heavy penalty / 高额违约金",
        4,
        [r"liquidated damages", r"liquidated damages of (usd|\$|¥|rmb)?\s*[0-9]{5,}", r"违约金.*(人民币)?[0-9]{4,}元", r"penalty of [0-9]{2,}%"],
        "The fixed penalty looks large relative to typical contract value.",
        "Tie penalties to actual loss and cap them at a percentage of the contract value.",
    ),
    (
        "Unilateral change / 单方变更",
        3,
        [r"may (modify|amend|change) (these terms|this agreement) at any time", r"有权随时(修改|变更|调整).*条款", r"以(甲方|平台|公司)最新(公布|版本)为准"],
        "The other side can change the rules unilaterally; continued use counts as acceptance.",
        "Ask for advance notice of changes and a right to exit without penalty if you disagree.",
    ),
    (
        "Payment risk / 付款风险",
        3,
        [r"payment (within|after) (90|120|180) days", r"(验收|交付)后(90|120|180)天.*付款", r"付款时间.*另行(协商|确定)"],
        "Very long or undefined payment terms mean you finance the other side's cash flow.",
        "Push for milestone payments and a fixed term (e.g. net 30) with late-payment interest.",
    ),
    (
        "Confidentiality overreach / 保密过宽",
        2,
        [r"confidentiality.*in perpetuity", r"perpetual confidentiality", r"永久保密", r"保密义务.*不受.*期限限制"],
        "Confidentiality with no time limit can haunt future work indefinitely.",
        "Limit confidentiality to 2–3 years after the contract ends, with standard carve-outs (public info, prior knowledge).",
    ),
    (
        "Arbitration / jurisdiction trap / 管辖陷阱",
        3,
        [r"binding arbitration", r"arbitration in (singapore|hong kong|london|new york)", r"提交.*仲裁委员会仲裁", r"由(甲方|对方)所在地.*法院管辖"],
        "Disputes must be fought in the other side's home venue, which raises your cost of enforcing rights.",
        "Prefer your local courts or a neutral venue; check who bears arbitration fees.",
    ),
    (
        "Personal data / 个人信息",
        3,
        [r"collect.*(personal data|biometric)", r"收集.*(个人信息|生物识别|人脸)", r"有权.*使用.*用户数据"],
        "Broad data-collection or data-use rights may exceed what the service needs.",
        "Ask what data, for what purpose, retention period, and whether it is shared with third parties.",
    ),
    (
        "Exclusivity lock-in / 独家排他",
        3,
        [r"exclusive(ly)? (partner|provider|supplier)", r"独家(合作|代理|供应)", r"不得与.*第三方.*(合作|签约)"],
        "Exclusivity can block your other income sources for the whole term.",
        "Limit exclusivity by scope, region and time, or price it explicitly.",
    ),
    (
        "Indemnity / 赔偿保证",
        4,
        [r"indemnify and hold harmless", r"shall indemnify", r"赔偿.*(第三方|一切).*损失", r"使.*免受.*损害"],
        "You may have to cover the other side's losses and legal costs, even for claims you did not cause.",
        "Limit indemnity to losses caused by your own breach or negligence, and cap it like other liability.",
    ),
    (
        "Perpetual license / 永久授权",
        4,
        [r"perpetual,? irrevocable", r"irrevocable.*royalty[- ]free.*licen[cs]e", r"永久.*不可撤销.*(授权|许可)", r"不可撤销地授权"],
        "A perpetual, irrevocable license means the other side can keep using your work forever, even after the contract ends.",
        "Limit the license to the contract term and the specific purpose, or price perpetual rights explicitly.",
    ),
    (
        "Sole discretion / 单方决定权",
        3,
        [r"sole (and absolute )?discretion", r"最终解释权归", r"由(甲方|平台|公司)单方决定", r"有权.*自行决定.*无需.*同意"],
        "Key decisions rest entirely with the other side, with no objective standard or appeal.",
        "Ask for decisions to be reasonable and in good faith, with notice and a chance to respond.",
    ),
    (
        "Non-refundable / 概不退款",
        3,
        [r"non[- ]?refundable", r"no refunds? (will|shall) be (given|made|issued)", r"概不退款", r"已付.*(款项|费用).*不予退还"],
        "Money paid is gone even if the service is cancelled or never delivered.",
        "Ask for pro-rata refunds if the other side cancels or fails to deliver.",
    ),
    (
        "Rights waiver / 权利放弃",
        3,
        [r"waive(s|d)? (any |the )?right to (a )?jury trial", r"class action waiver", r"放弃.*(诉讼|仲裁|索赔)权利", r"不得提起.*集体诉讼"],
        "You give up procedural rights such as jury trial or class actions, which weakens your leverage in disputes.",
        "Check whether the waiver is mutual and enforceable where you live; push back if it is one-sided.",
    ),
    (
        "Termination for convenience / 任意解除",
        3,
        [r"terminate.*for convenience", r"terminate.*for any reason", r"因任何原因.*(解除|终止).*合同"],
        "The other side can end the contract for any reason, possibly leaving you with sunk costs.",
        "Ask for a minimum term, notice period, and payment for work already done if they exit early.",
    ),
]

SEVERITY_LABEL = {5: "🔴 Critical", 4: "🟠 High", 3: "🟡 Medium", 2: "🟢 Low", 1: "⚪ Info"}

HELP_TEXT = (
    "👋 I'm **ClauseCheck**, a contract-clause risk scanner.\n\n"
    "Paste any contract clause (English or 中文） and I'll flag risky terms — "
    "auto-renewal, unlimited liability, IP assignment, non-compete, heavy "
    "penalties and more — with the exact phrases that triggered each flag "
    "and a concrete suggestion.\n\n"
    "Try: *\"This agreement shall automatically renew for successive 12-month "
    "terms. The contractor accepts unlimited liability and assigns all "
    "intellectual property to the Company.\"*\n\n"
    "No clause handy? Send **sample** （或 示例） to see a full sample risk "
    "report first.\n\n"
    "_Instant rule-based screening, not legal advice._"
)

SAMPLE_CLAUSE = (
    "This agreement shall automatically renew for successive 12-month terms "
    "unless cancelled 90 days in advance. All fees paid are non-refundable. "
    "The contractor shall indemnify and hold harmless the Company and accepts "
    "unlimited liability. The Company may modify these terms at any time in "
    "its sole discretion."
)


def analyze(text: str) -> str:
    lowered = text.lower()
    hits = []
    for category, severity, patterns, explanation, suggestion in RULES:
        matched = []
        for pat in patterns:
            for m in re.finditer(pat, text, flags=re.IGNORECASE):
                snippet = text[max(0, m.start() - 25): m.end() + 25].replace("\n", " ").strip()
                matched.append(snippet)
        if matched:
            hits.append((severity, category, matched[:3], explanation, suggestion))

    if not hits:
        return (
            "✅ **No red flags found** in this clause against my 18 risk categories "
            "(auto-renewal, liability, IP, non-compete, penalties, indemnity, perpetual licenses, "
            "payment terms, confidentiality, jurisdiction, data, exclusivity, termination and more).\n\n"
            "That doesn't guarantee the clause is safe — paste more of the contract, "
            "especially the liability, term and IP sections, for a fuller picture.\n\n"
            "_Rule-based screening, not legal advice._"
        )

    hits.sort(key=lambda h: -h[0])
    worst = hits[0][0]
    score = min(100, sum(h[0] * 9 for h in hits))
    lines = [
        f"⚠️ **Clause risk report** — overall risk score **{score}/100** "
        f"(highest severity: {SEVERITY_LABEL[worst]}), {len(hits)} categor"
        f"{'y' if len(hits) == 1 else 'ies'} flagged.",
        "",
    ]
    for severity, category, snippets, explanation, suggestion in hits:
        lines.append(f"**{SEVERITY_LABEL[severity]} — {category}**")
        lines.append(f"• Why it matters: {explanation}")
        for s in snippets:
            lines.append(f"• Trigger phrase: \"…{s}…\"")
        lines.append(f"• Suggestion: {suggestion}")
        lines.append("")
    lines.append("_Rule-based screening, not legal advice. For high-value contracts, get a lawyer to review._")
    return "\n".join(lines)


@chat_proto.on_message(ChatMessage)
async def handle_message(ctx: Context, sender: str, msg: ChatMessage):
    # Acknowledge immediately (Fetch.ai SLA: fast ack, answer < 20s).
    await ctx.send(
        sender,
        ChatAcknowledgement(
            timestamp=datetime.now(timezone.utc),
            acknowledged_msg_id=msg.msg_id,
        ),
    )

    text = ""
    for item in msg.content:
        if isinstance(item, TextContent):
            text += item.text
    text = text.strip()

    if not text or text.lower() in {"hi", "hello", "help", "你好", "帮助", "start"}:
        reply = HELP_TEXT
    elif text.lower() in {"sample", "example", "demo", "示例", "样例", "例子"}:
        reply = (
            "📄 **Sample report** — here is what ClauseCheck returns for this "
            f"sample clause:\n\n> {SAMPLE_CLAUSE}\n\n" + analyze(SAMPLE_CLAUSE)
        )
    else:
        reply = analyze(text)

    await ctx.send(
        sender,
        ChatMessage(
            timestamp=datetime.now(timezone.utc),
            msg_id=uuid4(),
            content=[TextContent(type="text", text=reply)],
        ),
    )


@chat_proto.on_message(ChatAcknowledgement)
async def handle_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
    ctx.logger.info(f"ack from {sender} for {msg.acknowledged_msg_id}")


agent.include(chat_proto, publish_manifest=True)

if __name__ == "__main__":
    agent.run()
