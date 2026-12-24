# Registered integer sets under a two-call budget

This is a prospective, locally frozen comparison. The original six families and the earlier library pilot informed design. They are development evidence only. No result on these 10 new domains informed the choice of rule. Local hashes allow integrity checks. This protocol has no external registration.

## Question and decision rule

Does imposing a known result contract increase the proportion verified on all audit cases, with no additional wrong releases or calls? The primary paired contrast is **registered minus raw** at two calls. A positive pilot requires more verified starts, no newly wrong start and no increase in total calls. Report any lost verifications and gate failures. This criterion cannot certify population risk. Distinct-only, one-call and subgroup breakdowns are descriptive.

## Inputs and collection

- Use the exact versions, prompts, schema strings, fixtures and model options pinned by `results/contract/lock.json`. Generate all 20 tasks on both pinned local models once. Each family supplies two tasks. All 40 starts enter the denominator.
- Prompt each model for the unique ascending IDs of registered parent entities. Each child table can have duplicate rows, missing values and dangling references. These domains share a parent–child structure. No ranking, multiplicity, pagination, arbitrary text values or live databases are in scope.
- Keys 0 through 3 are public. On raw public failure only, collect one Qwen3 revision with the original candidate and first failing public fixture. All arms share these candidates. Use model-major order, fixed seed 42, temperature 0, 2,048 context and 160 output tokens. No tuning or task-specific retries. Record empty completions and caught transport errors as invalid charged calls. Stop for changed model pins. Resume only a validated prefix after interruption. Seal the full log before grading.
- Four public databases and eight gate databases (120–127) must pass for release. Test a separate 48 databases (620–667) after decisions. The generator samples six registered entities per database. A second SQL implementation cross-checks the Python oracle for every task and seed before collection. No model sees the reference SQL, gate, or audit.

## Policies

1. Raw checks the exact candidate. Distinct adds an outer `SELECT DISTINCT` sorted by column one. Registered intersects the candidate with the parent IDs and orders by column one. Both rewrites are limited to a conservative single-SELECT grammar. They run as SQL inside the original bounded in-memory checker. Never sort or filter the observed values in the evaluator.
2. At each call, try the chosen form on the public checks. Fall back to raw if rewriting was unavailable or failed the public checks. For a public pass, run the gate once. Withhold on gate failure with no feedback and no further attempts. Only a public failure with budget left permits the one shared revision. Thus no arm can request an uncollected revision.
3. Grade an accepted query as verified only if every audit case matches, otherwise wrong. Withheld cases are neither. Publish totals for all three, verified fraction, coverage (released / starts), selective risk (wrong / released, undefined at zero), model calls and utility per start `(verified - 2 × wrong - 0.05 × extra calls) / starts`. The cost is illustrative. Separate physical generations from charges assigned by replay.

## Analysis

Report paired transitions, family deltas, and an exact two-sided sign-flip sensitivity analysis. Enumerate all 1,024 sign assignments to ten within-family differences in verified counts. Count the fraction whose absolute sum is at least the observed absolute sum. Interpret this descriptively under a symmetry assumption. Families are constructed and can share structure. Neither 40 starts nor 1,920 potential audit checks are independent samples of real users. Publish the complete outcomes, including adverse and null findings. A changed protocol requires separate inputs and new results.
