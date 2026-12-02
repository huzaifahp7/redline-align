# Approved requirements, new unreviewed development clauses

On 2026-12-01 the user explicitly approved these requirements for future versions:

- R2: reimbursement of actual documented covered costs is mandatory, subject to
  the selected ceiling.
- R4: verification access covers completeness, record accuracy, and image integrity.

The actual new briefs and clauses are in
[the review packet](validity_clarifications_v1_review.md), with machine-readable
records in `data/development/validity_clarifications_v1.json` and validated
specifications in `data/specs/validity_clarifications_v1.json`. These are derivatives
of already discussed development cases, not fresh independent observations.

## What changed

**CL1-R2** makes reimbursement mandatory and distinguishes an expense ceiling
from an automatic lump-sum payment. It spells out supplier software failure as
a failure of software supplied by the named supplier, without adding a separate
supplier-fault condition. Both new clauses use unconditional advance notice,
the same covered-cost scope, exclusions and 30-day payment deadline. They differ
only in the USD 10,000 versus USD 20,000 ceiling.

Verification mechanics remain unspecified. The proposed additional stipulation
of already completed joint verification was **not added**. A reviewer can still
flag a material verification gap rather than assume a process. Approval of the
payment requirement does not settle every possible drafting question.

**CL1-R4** explicitly includes all three verification purposes in the context,
HC-02 and both clauses. The new clauses have identical export, access-scope,
record-preservation, deletion and assistance language; only the 30-day versus
60-day verification period changes.

## What these records establish

Both specifications pass structural validation. String comparisons confirm that
only the selected cap or duration differs within each candidate pair. These
engineering checks do not establish semantic validity or a preferred candidate.
The clauses were drafted by the assistant under the approved requirements;
neither author has yet annotated their actual new text, and no paid AI judgments
have been collected for these versions.

Original v4 clauses, AI findings, original human reviews and revised/carry-over
reviews remain unchanged. The user's approval is approval of the new requirements,
not adjudication of the original wording or assignment of new labels. In particular,
the original R2 SKIPs stay SKIP. These versions are excluded from measurement-v1,
main-study calibration, training, test data, and the planned human study audits.
