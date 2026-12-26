# V8 pilot design, 26 December 2026

Local pre-collection design. No registry entry. [Implementation](policy.py).

Use [the Michigan collection](https://github.com/jkkummerfeld/text2sql-data/tree/5050bad2309a93636ea4788d3660c9202bf11e0e/data) as an external pilot. Select 40 Geography test query groups and 20 Restaurants query groups across folds. Sort groups and sentence choices by seeded digest. Take one distinct instantiated question per group. Check normalized questions and exact table/column signatures against staged Spider and BIRD data. These checks cannot exclude topical overlap or pretraining. Restaurants references call the restaurant key ID. Map this field to RESTAURANT_ID in the SQLite edition. Use the first reference per group. Record missing grades.

Share the original two calls across policies. Use the V5 prompt, model digests, options, training sample and classifiers. Batch by dataset. Use deterministic subsets of rows as two visible probes and two reserved instances. Keep the original query fixed, grade after locking decisions and count unknown grades against releases. Preserve failed calls without retry. No threshold tuning on either new database.

Apply each existing priority, logistic and TabPFN ranking at 15% rounded up among informative agreements, with the quota calculated from the entire batch. V8 requires at least two selections, agreement on both probes and zero conflict flags. Cap at the same quota using unanimous support first, then more visible changes, then seeded order. Show unanimity separately. Report V7, coverage, matches per input, risk and a comparison with simple controls at the realized V8 release count.

Aim for strictly below 5% observed risk and higher match precision without losing matched yield. Show the trade-off if coverage falls. These are only two schemas, with at most nine releases per policy. They cannot certify the target or replace the [independent V6 study](../v6/PLAN.md). Separately replay the same policy on the two earlier Spider waves and pooled BIRD.
