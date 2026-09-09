# Starting floor: directed the whole migration, wrote almost none of it

Harriet designed and directed the entire Neon migration — twelve ADRs, six phase specs, and
seven merged PRs — but the implementation was agent-written. So the prior knowledge is
unusually shaped: **decision-level understanding is complete and mechanism-level
understanding is patchy**, which is the inverse of a normal learner.

She knows why every choice was made, because she made them. She has not read most of the
resulting code. Lessons should therefore skip motivation almost entirely — she will find
"here is why this matters" patronising — and go straight at mechanism, then connect it back
to the ADR she already knows.

**Evidence:** authored `CONTEXT.md`; ruled on the estimator contradiction, the staging
data-loss path, the snapshot window, and the contract-test design during the migration;
spotted the frontend/backend alignment gap unprompted; identified that the Göteborg API key
was available when an agent had reported it missing.

**Implications:** do not teach the domain vocabulary, ADR reasoning, or git/PR workflow.
Do teach: what the code actually does, where to look, and how to verify a claim about the
system without asking an agent.
