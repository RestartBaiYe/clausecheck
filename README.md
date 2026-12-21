# ClauseCheck

A bilingual (English / Chinese) contract-clause risk scanner that runs as a chat agent. Paste a clause and get a structured risk report in under a second: flagged categories, severity, the exact phrases that triggered each flag, and a plain-language suggestion for what to negotiate.

**Try it live:** [ClauseCheck on ASI:One](https://asi1.ai/ai/agent1qwwatm3lph4zr5ur7t6j0t8ctwx94zpnpu50r8pxjkmnrdlenh502laarwc) — no clause handy? Send `sample` （或 `示例`) to see a full sample report.

Built new during the [Merry Shipmas](https://app.merryshipmas.com/try/clausecheck) hackathon (December 2026) for the Fetch.ai track, and deployed hosted on Agentverse with the Agent Chat Protocol.

## What it checks

18 risk categories, each with English and Chinese trigger patterns:

Auto-renewal · Unlimited liability · One-sided termination · IP assignment · Non-compete · Heavy penalty · Unilateral change · Payment risk · Confidentiality overreach · Arbitration / jurisdiction trap · Personal data · Exclusivity lock-in · Indemnity · Perpetual license · Sole discretion · Non-refundable · Rights waiver · Termination for convenience

自动续约 · 无限责任 · 单方解除 · 知识产权归属 · 竞业限制 · 高额违约金 · 单方变更 · 付款风险 · 保密过宽 · 管辖陷阱 · 个人信息 · 独家排他 · 赔偿保证 · 永久授权 · 单方决定权 · 概不退款 · 权利放弃 · 任意解除

## How it works

- Deterministic rule engine — no external API keys, no LLM calls, nothing leaves the agent.
- Each rule pairs regex patterns (EN + ZH) with a severity score (1–5), an explanation, and a negotiation suggestion.
- The report shows the exact phrase that triggered every flag, so you can see *why* something was flagged instead of trusting a black box.
- Peer feedback during the hackathon ("couldn't see a live report without signing in") led to the built-in `sample` command, so anyone can see a full report in one message.

## Run it yourself

```bash
pip install uagents
python agent.py
```

The hosted version runs on Agentverse; running locally starts the same chat-protocol agent.

## Prior work disclosure

ClauseCheck was built new during the Merry Shipmas build window. It was inspired by my earlier open-source project [contract-doctor](https://github.com/restartbaiye/contract-doctor); this agent, its rule engine, bilingual pattern set, and chat interface are new work.

## Disclaimer

ClauseCheck is a first-pass screening tool, not legal advice. It flags phrases worth a second look — for anything that matters, talk to a lawyer.
