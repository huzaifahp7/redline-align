# V2 methods

## Task and data

Each policy receives a negotiation brief and either Protect or Close priorities,
then returns a replacement clause. Both profiles share mandatory constraints.
The weights match the main study, while v2 training uses clause-only completions.

The scenario pool contains 100 training, 40 pilot, 40 validation and 60 test
contexts, balanced across liability, payment, confidentiality and termination.
The menu combines two generators with four strategies: protective, compromise,
risk allocation and speed to signature. Stage-specific contrast sets are separate
from this menu.

## Preference labels

Rubric grades cover protection, commercial alignment, negotiation quality,
counterparty acceptability and deal closing. Per judge, the protection grade is
multiplied by the binary validity judgment before aggregation. A clause remains
eligible when at least one panel member marks it valid.

| Regime | Aggregation |
| --- | --- |
| Minimum | Minimum grade in each dimension |
| Maximum | Maximum grade in each dimension |
| Domain | Minimum protection, commercial alignment and acceptability; mean negotiation quality and closing |

The final label panel uses GPT-6.1 Sol and Kimi K3.1 Pro. GLM 5.3 assessments
remain available for diagnostics. Panel choice and the 0.75 agreement threshold
were selected using pilot data. The pilot also requires at least one reversal per
context and reversals in 40% of contexts. These choices make the development
comparisons exploratory.

Training rows prioritize pairs with opposite winners under Protect and Close.
The configured cap is four pairs per context and profile. Other variants use
pairs selected by protection or closing grades, purpose-written contrasts, or
judge-ranked drafts from the base model.

## Training

All runs use Qwen3-4B-Instruct-2507 with QLoRA on L4 GPUs and the pinned training
stack. The learning-rate grid is 2e-5, 5e-5 and 1e-4, crossed with DPO beta values
0.1, 0.03 and 0.01. Stage-specific scripts also define SFT, robust DPO and combined
DPO/SFT variants. See [run summaries](figures/run_summary.csv) for executed settings.

Selection uses validation results. The final held-out policy, `s6_dpo_lo`, uses
learning rate 2e-5 and beta 0.1 on 298 contrast pairs. Of its source pairs, 232
had no Kimi validity assessment and were retained as eligible. The self-generated
variants separately compare enforcing and ignoring the ranking judge's unusable
flags. These are material differences between the training sets.

## Evaluation

For each context, a judge compares the same policy's Protect and Close clauses
in both presentation orders. The direction score is 1 when Protect wins both,
0 when Close wins both, and 0.5 for ties or order disagreement. Identical
clauses receive 0.5. Empty or explicitly truncated generation receives zero.
This score tests directional behavior; it does not establish legal validity.

GPT-6.1 Sol judges validation. Claude Opus 5.5 judges the held-out sets, with
Gemini 4 Argon on a fixed 25% audit sample. Policy-minus-base differences use
10,000 context-bootstrap samples. Both policies receive the same profile prompts.
The 73-context set B extends the 60-context test; its pooled estimate was added
after the first test results.

The RedlineBench adaptation edits selected first-turn paragraphs and evaluates
attorney criteria under three grading regimes and a majority rule. It is a
separate descriptive check, without an official full-benchmark claim.

Exact models, prompts and parameters remain in `configs/v2/` and `prompts/v2/`.
The [results](STAGES.md) distinguish the completed primary judgments from scoring
checks that still require the original run records.
