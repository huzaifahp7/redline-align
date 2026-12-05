# Attribution and license scope

Original code and documentation: copyright 2026 Huzaifa Pardawala and Alexander Qu,
MIT, as set out in the root `LICENSE`.

Original synthetic briefs, generated candidates and outputs, scores, annotation
records, processed observations and study figures: CC BY 4.0. Attribute these to
Huzaifa Pardawala and Alexander Qu, *RedlineAlign: Preference-Conditioned
Post-Training for Contract Redlining* (2026), and identify any changes. This grant
applies to rights the authors can license. It does not grant rights in provider
models, software dependencies or other third-party works.

| Material | Attribution and terms |
| --- | --- |
| RedlineBench source and localized rubric adaptations | Crosby, [RedlineBench](https://huggingface.co/datasets/crosbylegal/RedlineBench), revision `eee1b6790982ed1279e86bec7616b662a61993e6`. CC BY 4.0. We select first-turn clauses from three source negotiations, supply short commercial context, map priorities and record criterion applicability. The original three-clause check and the additional twelve-clause extension retain separate plans. Original records and adaptations are included in the evidence archive. |
| Qwen base and six derivative adapters | Qwen Team, [Qwen3-4B-Instruct-2507](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507), revision `cdbee75f17c01a7cc42f958dc650907174af0554`. Apache 2.0, included as `QWEN-APACHE-2.0.txt`. The separate weights package contains our trained LoRA adapters. The base weights are downloaded from the original source when training. |
| DPO, LoRA and QLoRA | The manuscript cites Rafailov et al., Hu et al. and Dettmers et al. Training uses TRL's existing sigmoid DPO loss and PEFT's LoRA implementation through bitsandbytes quantization. Our code supplies task data, matched conditioning views, execution checks and analyses. It does not implement a new optimizer. |
| Python dependencies | Installed from the pinned lockfiles, with each distribution retaining its own license. TRL, Transformers, PEFT, Datasets and Accelerate use Apache 2.0. Package license files remain in the installed distributions. Their source code is not vendored here. |

`CC-BY-4.0.txt` contains the standard legal text from the SPDX license list.
`QWEN-APACHE-2.0.txt` is copied from the pinned Qwen revision. Archived source
snapshots retain the same license scope as their corresponding original files.

The paper and code were developed with AI assistance for implementation, debugging,
analysis tooling and editing. The authors supplied the reported reviews and remain
responsible for the study's claims. Review assistance and exposure are described
in `docs/human_review.md`. Full original author records and completed-review mappings
are included for local reproducibility and author inspection before publication.
