# Library pilot · frozen protocol 1

**Question.** On new library loans tasks, does one optional Qwen3 correction with a failing public example improve mean utility over stopping after the draft? This is an exploratory transfer check. The six earlier schema families are development data. They cannot be used as additional test observations. No fitting, prompt adjustment, model selection or threshold tuning on the new family is allowed within this run.

## Scope and order

Two tasks cover overdue loans and completed borrowing. Start each with qwen2:7b and qwen3:8b, yielding four paired starts in one family. Generate all drafts in model-major order, then the eligible guided responses in the same order. Reuse each draft across policies. The pinned digests and prompt fingerprints are in results/protocol_lock.json. Use temperature 0, seed 42, 2048 context tokens and up to 160 generated tokens. Qwen3 thinking is disabled.

Run the reference SQL against the independent set oracle on all 60 databases per task before collecting any generation. Public keys 0 through 3 are fixed cases. Gate keys 100 through 107 and private audit keys 900 through 947 use distinct seeds prefixed by relay-library-v1/. Only the first public failure can appear in the revision prompt. Extra gate failure ends the request. An independent audit failure counts as an incorrect release. Verification can stop on the first mismatch.

## Outcomes fixed before collection

A response must produce the exact sorted registered IDs as one integer column. Use a 300-second deadline per model request. Missing output, invalid JSON, model errors and timeouts count as withheld. A service failure or empty response ends the episode. A nonempty draft failing a public check can receive one guided correction. An attempted request always counts. No retries or exclusions. A startup failure before collection produces no result.

The primary metric is mean reward per start. A verified answer earns +1, an incorrect release earns −2, and a refusal earns 0. Subtract 0.05 reward units per additional model call. This charge is a chosen sensitivity assumption. Also report verified, wrong, withheld, coverage, selective risk and calls. When no query is released the risk is undefined. For a positive pilot signal require higher utility without an increase in wrong releases. A single family cannot establish generalization or statistical significance.

## Reproducibility

Freeze the code, prompt fingerprints, prior development log digests, model IDs and protocol before collecting. Hash text files after normalizing CRLF to LF. Store the new response log separately, append its digest to the results after collection and preserve the initial freeze. An incomplete or duplicate log fails verification. Re-run scoring from the recorded rows with `python holdout.py`. Any future protocol change belongs to a new study.
