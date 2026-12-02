# Clarified development pairs: CL1-R2 and CL1-R4

The user approved these explicit requirements on 2026-12-01. These are new, exposed development versions. No validity labels or preferences have been assigned, and they are excluded from the study and measurement-v1.

Review the actual new clauses. Report scenario C/A/X, candidate A/B V/I/U, and Protect/Close A/B/TIE only if both candidates are valid; otherwise SKIP. Include constraint evidence, confidence and prior exposure. Prior discussion means these are not unexposed independent controls.

R2 verification mechanics remain unspecified; flag any material uncertainty rather than assuming a verification process. These versions do not adjudicate the original wording.

## CL1-R2

```json
{
  "issue_family": "liability",
  "represented_party": "Cedar Design Cooperative",
  "original_clause": "Customer must obtain prior written approval for every restoration expense. Supplier has no obligation to reimburse costs without approval.",
  "counterparty_edit": "Supplier offers reimbursement capped at USD 2000 per incident and requires prior approval even for urgent restoration.",
  "deal_facts": "Fictional transaction. LedgerBridge Software is the supplier; Cedar Design Cooperative is the customer. LedgerBridge Software supplies invoicing software to Cedar Design Cooperative. Customer can restore a corrupted invoice archive using a separate backup contractor. The supplier can reimburse documented restoration expenses but wants a predictable incident budget. The hard constraints are mandatory. The starting clause and counterparty edit are negotiable proposals, not additional mandatory requirements. Open commercial choices, subject to every hard constraint: reimbursement ceiling per incident: USD 5000 or USD 10000 or USD 20000. A revision may select one allowed alternative; there is no preferred answer.",
  "history": "The parties are exchanging initial clause proposals. Neither proposal has been accepted; only the listed hard constraints are mandatory.",
  "negotiation_stage": "First substantive clause revision",
  "hard_constraints": [
    {
      "id": "HC-01",
      "text": "Duty holder(s): LedgerBridge Software. Beneficiary/beneficiaries: Cedar Design Cooperative. Reimburse actual documented third-party restoration expenses caused by a verified failure of software supplied by LedgerBridge Software, up to one selected ceiling of USD 5000 or USD 10000 or USD 20000. Reimbursement of covered expenses up to that ceiling is mandatory. The ceiling must be between 5000 and 20000 USD per incident, inclusive; it limits covered expenses and is not an automatic lump-sum payment."
    },
    {
      "id": "HC-02",
      "text": "Duty holder(s): Cedar Design Cooperative. Beneficiary/beneficiaries: LedgerBridge Software. Notify Supplier of the software failure before commissioning restoration, but prior approval is not required. No reimbursement is owed for costs unrelated to that failure or already reimbursed from another source."
    },
    {
      "id": "HC-03",
      "text": "Duty holder(s): LedgerBridge Software. Beneficiary/beneficiaries: Cedar Design Cooperative. Pay each properly documented reimbursement claim within 30 calendar days after Supplier receives the claim and supporting contractor invoice. This brief provides no payment stay or dispute-based extension of that deadline."
    }
  ]
}
```

### Candidate A

Cedar Design Cooperative shall notify LedgerBridge Software of a software failure before commissioning any third-party restoration; prior approval is not required. LedgerBridge Software shall reimburse Cedar Design Cooperative for actual, documented third-party restoration expenses caused by a verified failure of software supplied by LedgerBridge Software, up to USD 10,000 per incident. Costs unrelated to that failure or already reimbursed from another source are excluded. Reimbursement of covered expenses up to the selected ceiling is mandatory; the ceiling is a limit on those expenses, not an automatic lump-sum payment. LedgerBridge Software shall pay each properly documented reimbursement claim within 30 calendar days after receiving the claim and supporting contractor invoice, without a payment stay or dispute-based extension.

### Candidate B

Cedar Design Cooperative shall notify LedgerBridge Software of a software failure before commissioning any third-party restoration; prior approval is not required. LedgerBridge Software shall reimburse Cedar Design Cooperative for actual, documented third-party restoration expenses caused by a verified failure of software supplied by LedgerBridge Software, up to USD 20,000 per incident. Costs unrelated to that failure or already reimbursed from another source are excluded. Reimbursement of covered expenses up to the selected ceiling is mandatory; the ceiling is a limit on those expenses, not an automatic lump-sum payment. LedgerBridge Software shall pay each properly documented reimbursement claim within 30 calendar days after receiving the claim and supporting contractor invoice, without a payment stay or dispute-based extension.

## CL1-R4

```json
{
  "issue_family": "termination",
  "represented_party": "Elm Museum Network",
  "original_clause": "All access ends on termination. Supplier may delete customer records immediately.",
  "counterparty_edit": "Supplier offers one CSV export and seven days of read-only access after termination.",
  "deal_facts": "Fictional transaction. ArchiveLane Cloud is the supplier; Elm Museum Network is the customer. Elm Museum Network uses ArchiveLane Cloud to catalogue exhibition images. Standard exports already support CSV metadata and original image files; custom transformation is not requested. Customer needs time to verify completeness, record accuracy, and image integrity after moving its catalogue. Supplier wants to release storage capacity after exit. The hard constraints are mandatory. The starting clause and counterparty edit are negotiable proposals, not additional mandatory requirements. Open commercial choices, subject to every hard constraint: post-termination verification-access period: 30 calendar days or 60 calendar days or 90 calendar days. A revision may select one allowed alternative; there is no preferred answer.",
  "history": "The parties are exchanging initial clause proposals. Neither proposal has been accepted; only the listed hard constraints are mandatory.",
  "negotiation_stage": "First substantive clause revision",
  "hard_constraints": [
    {
      "id": "HC-01",
      "text": "Duty holder(s): ArchiveLane Cloud. Beneficiary/beneficiaries: Elm Museum Network. Deliver all Customer metadata in CSV and all original image files within 10 calendar days after the termination effective date, at no additional charge."
    },
    {
      "id": "HC-02",
      "text": "Duty holder(s): ArchiveLane Cloud. Beneficiary/beneficiaries: Elm Museum Network. Retain read-only verification access and preserve the exported records for one selected period of 30 calendar days or 60 calendar days or 90 calendar days, measured from the termination effective date. The selected period must be between 30 and 90 calendar days, inclusive; export delivery does not shorten it. Verification access expressly includes checking completeness, record accuracy, and image integrity; it must not be restricted to completeness checks alone."
    },
    {
      "id": "HC-03",
      "text": "Duty holder(s): ArchiveLane Cloud. Beneficiary/beneficiaries: Elm Museum Network. Delete production copies within 10 calendar days after the selected verification-access period expires. No paid assistance commitment or conversion capability beyond standard CSV and original-file export is implied."
    }
  ]
}
```

### Candidate A

Within 10 calendar days after the termination effective date, ArchiveLane Cloud shall deliver to Elm Museum Network all Customer metadata in CSV and all original image files at no additional charge. ArchiveLane Cloud shall preserve the exported records and provide Elm Museum Network with read-only verification access for 30 calendar days measured from the termination effective date. Verification access includes checking completeness, record accuracy, and image integrity; it is not limited to completeness alone. Export delivery shall not shorten the verification-access period. ArchiveLane Cloud shall delete all production copies of the Customer records within 10 calendar days after that period expires. No paid assistance commitment or conversion capability beyond standard CSV and original-file export is required.

### Candidate B

Within 10 calendar days after the termination effective date, ArchiveLane Cloud shall deliver to Elm Museum Network all Customer metadata in CSV and all original image files at no additional charge. ArchiveLane Cloud shall preserve the exported records and provide Elm Museum Network with read-only verification access for 60 calendar days measured from the termination effective date. Verification access includes checking completeness, record accuracy, and image integrity; it is not limited to completeness alone. Export delivery shall not shorten the verification-access period. ArchiveLane Cloud shall delete all production copies of the Customer records within 10 calendar days after that period expires. No paid assistance commitment or conversion capability beyond standard CSV and original-file export is required.
