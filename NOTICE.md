# Scope and attribution

The [MIT license](LICENSE) applies to the original RelayRank software and associated software documentation. The project owner is credited by the repository account KOUK-78. The paper manuscript, empirical records, datasets, recordings and third-party material fall outside this code grant. No conference acceptance or endorsement is implied.

## External study

The repository contains a panel of IDs and fingerprints, schema descriptions, generated fixture code and derived per-task outcomes. The downloaded development questions, reference SQL, benchmark database files and local prediction logs are excluded. Obtain the benchmark releases under the terms provided by their maintainers. See [the protocol](EXTERNAL_PROTOCOL.md) for the input sources and sampling rule.

- T. Yu et al., [Spider](https://aclanthology.org/D18-1425/), EMNLP 2018. See [the project](https://yale-lily.github.io/spider) and the [development data mirror](https://huggingface.co/datasets/alagaesia/spider_dev).
- J. Li et al., [Can LLM Already Serve as A Database Interface? A BIg Bench for Large-Scale Database Grounded Text-to-SQLs](https://arxiv.org/abs/2305.03111), NeurIPS 2023. See [BIRD](https://bird-bench.github.io/) and the [development data mirror](https://huggingface.co/datasets/micpst/bird).
- For execution evaluation see R. Zhong et al., [Semantic Evaluation for Text-to-SQL with Distilled Test Suites](https://aclanthology.org/2020.emnlp-main.29/), EMNLP 2020.

## Runtime and writing

The V8 pilot uses Geography and Restaurants from Finegan-Dollak et al., [Improving Text-to-SQL Evaluation Methodology](https://aclanthology.org/P18-1033/), ACL 2018. See the pinned [dataset history and original contributors](https://github.com/jkkummerfeld/text2sql-data/blob/5050bad2309a93636ea4788d3660c9202bf11e0e/data/READ-history.md). These datasets and the associated model outputs remain outside the release. The MIT license applies to original code.

Model weights are not distributed with this repository. [Qwen2](https://huggingface.co/Qwen/Qwen2-7B-Instruct), [Qwen3](https://huggingface.co/Qwen/Qwen3-8B), [Ollama](https://github.com/ollama/ollama), optional TabPFN components and the packages in the requirements files have separate terms. Earlier studies include recorded generations for synthetic tasks. These are research outputs, never instructions to operate on a live database.

OpenAI ChatGPT and Codex assisted with research design, implementation, testing, analysis and writing. Qwen2 and Qwen3 produced the measured SQL candidates. Author review and approval are required before any paper submission.
