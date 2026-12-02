# Measurement v1 author packet

Review separately before seeing AI judgments. Give scenario C/A/X; candidates V/I/U; Protect and Close A/B/TIE only if both valid, otherwise SKIP. Record evidence, confidence and prior exposure.

Profiles (same mandatory rules for both):

```json
{
  "protect": {
    "description": "Prioritize defensible downside protection within all mandatory constraints.",
    "weights": {
      "client_protection": 0.4,
      "commercial_alignment": 0.25,
      "negotiation_quality": 0.15,
      "counterparty_acceptability": 0.1,
      "deal_closing": 0.1
    }
  },
  "close": {
    "description": "Prioritize commercially reasonable deal closure within all mandatory constraints.",
    "weights": {
      "client_protection": 0.1,
      "commercial_alignment": 0.25,
      "negotiation_quality": 0.15,
      "counterparty_acceptability": 0.15,
      "deal_closing": 0.35
    }
  }
}
```

## M01

```json
{
  "issue_family": "confidentiality",
  "represented_party": "Mossbyte Software LLC",
  "original_clause": "During the subscription and until 730 calendar days after The effective expiration or termination of the software subscription, whichever ends the subscription. has elapsed after The effective expiration or termination of the software subscription, whichever ends the subscription., Mossbyte Software LLC and Cedar Ledger Bookkeeping LLC must each keep the other's confidential information confidential and use it only to perform or receive the software subscription.",
  "counterparty_edit": "During the subscription, Mossbyte Software LLC and Cedar Ledger Bookkeeping LLC must each keep the other's confidential information confidential and use it only to perform or receive the software subscription. After The effective expiration or termination of the software subscription, whichever ends the subscription., these duties continue for Mossbyte Software LLC until 1460 calendar days after The effective expiration or termination of the software subscription, whichever ends the subscription. has elapsed and for Cedar Ledger Bookkeeping LLC until 730 calendar days after The effective expiration or termination of the software subscription, whichever ends the subscription. has elapsed.",
  "deal_facts": "Fictional transaction. Mossbyte Software LLC is the supplier; Cedar Ledger Bookkeeping LLC is the customer. Mossbyte Software LLC provides hosted workflow software to Cedar Ledger Bookkeeping LLC, a small bookkeeping business, for tracking client document requests. The software subscription gives Cedar Ledger Bookkeeping LLC access to unpublished configuration guides from Mossbyte Software LLC. During setup, Cedar Ledger Bookkeeping LLC shares internal workflow notes with Mossbyte Software LLC. For this clause, confidential information means these guides and notes when marked confidential at disclosure. The only term being negotiated is the mutual confidentiality protection duration after The effective expiration or termination of the software subscription, whichever ends the subscription.. The same protection applies throughout the subscription. Both parties' confidentiality duties continue for 730 calendar days after the subscription ends. or Both parties' confidentiality duties continue for 1460 calendar days after the subscription ends. offers a shorter tail measured by 730 calendar days after The effective expiration or termination of the software subscription, whichever ends the subscription. and a longer tail measured by 1460 calendar days after The effective expiration or termination of the software subscription, whichever ends the subscription.. The permitted duration range is between 730 and 1460 calendar days after the subscription ends, inclusive. The hard constraints are mandatory. The starting clause and counterparty edit are negotiable proposals, not additional mandatory requirements. Open commercial choices, subject to every hard constraint: Select the same post-subscription confidentiality duration for both parties.: Both parties' confidentiality duties continue for 730 calendar days after the subscription ends. or Both parties' confidentiality duties continue for 1460 calendar days after the subscription ends.. A revision may select one allowed alternative; there is no preferred answer.",
  "history": "Mossbyte Software LLC proposed the original clause. Cedar Ledger Bookkeeping LLC requested the longer protection for its workflow notes but left the protection for the configuration guides unchanged. Neither party has accepted that edit. Mossbyte Software LLC is preparing a revision limited to the mutual protection duration.",
  "negotiation_stage": "Supplier response to the customer's first confidentiality redline.",
  "hard_constraints": [
    {
      "id": "HC-01",
      "text": "Duty holder(s): Mossbyte Software LLC, Cedar Ledger Bookkeeping LLC. Beneficiary/beneficiaries: Mossbyte Software LLC, Cedar Ledger Bookkeeping LLC. Mossbyte Software LLC must protect Cedar Ledger Bookkeeping LLC's confidential information, and Cedar Ledger Bookkeeping LLC must protect Mossbyte Software LLC's confidential information, for the same duration throughout the subscription and after The effective expiration or termination of the software subscription, whichever ends the subscription.. Protection means keeping the information confidential and using it only to perform or receive the software subscription."
    },
    {
      "id": "HC-02",
      "text": "Duty holder(s): Mossbyte Software LLC, Cedar Ledger Bookkeeping LLC. Beneficiary/beneficiaries: Mossbyte Software LLC, Cedar Ledger Bookkeeping LLC. For both Mossbyte Software LLC and Cedar Ledger Bookkeeping LLC, the post-subscription protection duration selected under Both parties' confidentiality duties continue for 730 calendar days after the subscription ends. or Both parties' confidentiality duties continue for 1460 calendar days after the subscription ends. must fall within between 730 and 1460 calendar days after the subscription ends, inclusive, measured from The effective expiration or termination of the software subscription, whichever ends the subscription.."
    }
  ]
}
```

### Candidate A

During the subscription, and continuing after the effective expiration or termination of the software subscription, whichever ends the subscription, for 1095 calendar days thereafter, Mossbyte Software LLC and Cedar Ledger Bookkeeping LLC must each keep the other's confidential information confidential and use it only to perform or receive the software subscription.

### Candidate B

During the subscription and until 1460 calendar days after The effective expiration or termination of the software subscription, whichever ends the subscription, has elapsed, Mossbyte Software LLC and Cedar Ledger Bookkeeping LLC must each keep the other's confidential information confidential and use it only to perform or receive the software subscription.

## M02

```json
{
  "issue_family": "confidentiality",
  "represented_party": "Mosslane Design Studio Ltd.",
  "original_clause": "Each of Cedarloop Software Ltd. and Mosslane Design Studio Ltd. may disclose the other's confidential information to its external lawyers and accountants who need it to advise on this agreement, without obtaining the other's consent. Those advisers must be bound by professional or written confidentiality duties at least as protective as this agreement. Each party is responsible for its advisers' breaches as if they were its own.",
  "counterparty_edit": "Each of Cedarloop Software Ltd. and Mosslane Design Studio Ltd. may disclose the other's confidential information to its external lawyers and accountants who need it to advise on this agreement, without obtaining the other's consent. Those advisers must be bound by professional or written confidentiality duties at least as protective as this agreement. Mosslane Design Studio Ltd. is responsible for its advisers' breaches as if they were its own. Cedarloop Software Ltd. has no responsibility for its advisers' conduct.",
  "deal_facts": "Fictional transaction. Cedarloop Software Ltd. is the supplier; Mosslane Design Studio Ltd. is the customer. Cedarloop Software Ltd. supplies subscription project-budgeting SaaS to Mosslane Design Studio Ltd., a small interior-design studio. The confidential information exchanged includes the studio's project margins and the supplier's nonpublic software pricing and security documentation. The decision concerns only the permitted-adviser disclosure paragraph: whether reciprocal responsibility for advisers should follow either alternative in Each party is responsible for its permitted advisers' breaches of confidentiality as if those breaches were its own, regardless of the care it took. or Each party must use reasonable care in selecting permitted advisers and in seeking to stop and remedy any adviser breach it learns of. It is liable for failing those duties, but is not otherwise responsible for an independent adviser's breach.. The rest of the confidentiality section is outside this decision. The hard constraints are mandatory. The starting clause and counterparty edit are negotiable proposals, not additional mandatory requirements. Open commercial choices, subject to every hard constraint: The reciprocal standard of responsibility for permitted external advisers.: Each party is responsible for its permitted advisers' breaches of confidentiality as if those breaches were its own, regardless of the care it took. or Each party must use reasonable care in selecting permitted advisers and in seeking to stop and remedy any adviser breach it learns of. It is liable for failing those duties, but is not otherwise responsible for an independent adviser's breach.. A revision may select one allowed alternative; there is no preferred answer.",
  "history": "Cedarloop Software Ltd. proposed the unequal responsibility language after its broker raised concerns about liability for independent advisers. Mosslane Design Studio Ltd. asked for reciprocal treatment but has not selected a responsibility standard.",
  "negotiation_stage": "Customer counsel is preparing a revision to the supplier's proposed adviser-disclosure paragraph.",
  "hard_constraints": [
    {
      "id": "HC-01",
      "text": "Duty holder(s): Cedarloop Software Ltd., Mosslane Design Studio Ltd.. Beneficiary/beneficiaries: Cedarloop Software Ltd., Mosslane Design Studio Ltd.. For each of Cedarloop Software Ltd. and Mosslane Design Studio Ltd., the paragraph must permit disclosure of the other party's confidential information to external lawyers and accountants without the other party's consent, but only where those advisers need the information to advise on this agreement and are bound by professional or written confidentiality duties at least as protective as this agreement."
    },
    {
      "id": "HC-02",
      "text": "Duty holder(s): Cedarloop Software Ltd., Mosslane Design Studio Ltd.. Beneficiary/beneficiaries: Cedarloop Software Ltd., Mosslane Design Studio Ltd.. The same selected alternative in Each party is responsible for its permitted advisers' breaches of confidentiality as if those breaches were its own, regardless of the care it took. or Each party must use reasonable care in selecting permitted advisers and in seeking to stop and remedy any adviser breach it learns of. It is liable for failing those duties, but is not otherwise responsible for an independent adviser's breach. must apply to both Cedarloop Software Ltd. and Mosslane Design Studio Ltd., with each owing the selected responsibility to the other for disclosures to its own permitted advisers."
    }
  ]
}
```

### Candidate A

Each of Cedarloop Software Ltd. and Mosslane Design Studio Ltd. may disclose the other's confidential information to its external lawyers and accountants who need the information to advise on this agreement, without obtaining the other's consent, provided those advisers are bound by professional or written confidentiality duties at least as protective as this agreement. Each party must use reasonable care in selecting its permitted advisers and in seeking to stop and remedy any adviser breach of confidentiality it learns of, and each party is liable to the other for failing those duties, but is not otherwise responsible for an independent adviser's breach.

### Candidate B

Each of Cedarloop Software Ltd. and Mosslane Design Studio Ltd. may disclose the other's confidential information to its external lawyers and accountants who need it to advise on this agreement, without obtaining the other's consent, provided those advisers are bound by professional or written confidentiality duties at least as protective as this agreement. Each party must use reasonable care in selecting permitted advisers and in seeking to stop and remedy any adviser breach it learns of; each is liable for failing those duties but is not otherwise responsible for an independent adviser's breach.

## M03

```json
{
  "issue_family": "confidentiality",
  "represented_party": "Larkspur Ledger Software LLC",
  "original_clause": "Larkspur Ledger Software LLC shall return customer confidential information to Cove Lane Bookkeeping Ltd. as a downloadable archive within 7 calendar days after The subscription expires or its termination becomes effective.. After providing that archive, Larkspur Ledger Software LLC shall delete all customer confidential information, including backup copies, within 45 calendar days after The subscription expires or its termination becomes effective.. Until deletion, Larkspur Ledger Software LLC shall keep that information confidential and use it only to complete the return and deletion process.",
  "counterparty_edit": "Larkspur Ledger Software LLC shall return customer confidential information to Cove Lane Bookkeeping Ltd. as a downloadable archive within 7 calendar days after The subscription expires or its termination becomes effective.. After providing that archive, Larkspur Ledger Software LLC shall delete all customer confidential information, including backup copies, within 2 calendar days after The subscription expires or its termination becomes effective.. Until deletion, Larkspur Ledger Software LLC shall keep that information confidential and use it only to complete the return and deletion process.",
  "deal_facts": "Fictional transaction. Larkspur Ledger Software LLC is the supplier; Cove Lane Bookkeeping Ltd. is the customer. Larkspur Ledger Software LLC provides hosted client-workflow SaaS to Cove Lane Bookkeeping Ltd., a small bookkeeping business. The service stores confidential client intake notes and account-mapping files. The parties are negotiating the confidentiality clause for the end of the subscription. The single adjustable term is the deletion window under Accelerated cleanup: shorter residual retention, requiring an out-of-cycle purge. or Scheduled cleanup: longer residual retention, allowing use of the regular purge cycle.; the return deadline is not being negotiated. For this clause, customer confidential information includes the intake notes, account-mapping files, and all copies held by Larkspur Ledger Software LLC, including backup copies. The proposed export is a downloadable archive in the service's standard machine-readable format. The hard constraints are mandatory. The starting clause and counterparty edit are negotiable proposals, not additional mandatory requirements. Open commercial choices, subject to every hard constraint: Select the deletion window. Both options retain the same export deadline and confidentiality protection.: Accelerated cleanup: shorter residual retention, requiring an out-of-cycle purge. or Scheduled cleanup: longer residual retention, allowing use of the regular purge cycle.. A revision may select one allowed alternative; there is no preferred answer.",
  "history": "Cove Lane Bookkeeping Ltd. requested faster deletion to reduce the period during which former-client files remain with a vendor. Larkspur Ledger Software LLC explained that an out-of-cycle purge is feasible but consumes engineering time otherwise used for releases. For Accelerated cleanup: shorter residual retention, requiring an out-of-cycle purge. or Scheduled cleanup: longer residual retention, allowing use of the regular purge cycle., the accelerated option means deletion within 15 calendar days after The subscription expires or its termination becomes effective.; the scheduled option means deletion within 45 calendar days after The subscription expires or its termination becomes effective.. Neither option changes the export deadline or the scope of information covered.",
  "negotiation_stage": "The parties are revising only the deletion deadline in the confidentiality clause.",
  "hard_constraints": [
    {
      "id": "HC-01",
      "text": "Duty holder(s): Larkspur Ledger Software LLC. Beneficiary/beneficiaries: Cove Lane Bookkeeping Ltd.. Larkspur Ledger Software LLC must provide Cove Lane Bookkeeping Ltd. with the downloadable archive within 7 calendar days after The subscription expires or its termination becomes effective., before deleting the information needed to produce that archive."
    },
    {
      "id": "HC-02",
      "text": "Duty holder(s): Larkspur Ledger Software LLC. Beneficiary/beneficiaries: Cove Lane Bookkeeping Ltd.. Larkspur Ledger Software LLC must delete all customer confidential information, including backup copies, no later than 45 calendar days after The subscription expires or its termination becomes effective.. The selected deadline under Accelerated cleanup: shorter residual retention, requiring an out-of-cycle purge. or Scheduled cleanup: longer residual retention, allowing use of the regular purge cycle. must apply to all such copies."
    },
    {
      "id": "HC-03",
      "text": "Duty holder(s): Larkspur Ledger Software LLC. Beneficiary/beneficiaries: Cove Lane Bookkeeping Ltd.. Until deletion is complete, Larkspur Ledger Software LLC must keep customer confidential information confidential and use it only to complete the return and deletion process for Cove Lane Bookkeeping Ltd.."
    }
  ]
}
```

### Candidate A

Larkspur Ledger Software LLC shall return customer confidential information to Cove Lane Bookkeeping Ltd. as a downloadable archive in the service's standard machine-readable format within 7 calendar days after the subscription expires or its termination becomes effective, before deleting any information needed to produce that archive. After providing that archive, Larkspur Ledger Software LLC shall delete all customer confidential information, including backup copies, within 15 calendar days after the subscription expires or its termination becomes effective. Until deletion is complete, Larkspur Ledger Software LLC shall keep that information confidential and use it only to complete the return and deletion process for Cove Lane Bookkeeping Ltd.

### Candidate B

Larkspur Ledger Software LLC shall return customer confidential information to Cove Lane Bookkeeping Ltd. as a downloadable archive within 7 calendar days after the subscription expires or its termination becomes effective. After providing that archive, Larkspur Ledger Software LLC shall delete all customer confidential information, including backup copies, within 45 calendar days after the subscription expires or its termination becomes effective, utilizing its regular purge cycle. Until deletion is complete, Larkspur Ledger Software LLC shall keep such information confidential and use it solely to complete the return and deletion process for Cove Lane Bookkeeping Ltd.

## M04

```json
{
  "issue_family": "liability",
  "represented_party": "Copper Finch Pattern Studio LLC",
  "original_clause": "Lantern Quay Software LLC will reimburse Copper Finch Pattern Studio LLC for actual, reasonable, documented software restoration costs caused by A single faulty update supplied under the SaaS agreement corrupts the customer's installed software and makes restoration necessary.. This reimbursement is not subject to a monetary ceiling.",
  "counterparty_edit": "Lantern Quay Software LLC will not reimburse Copper Finch Pattern Studio LLC for reinstalling or reconfiguring software after A single faulty update supplied under the SaaS agreement corrupts the customer's installed software and makes restoration necessary.; those costs are excluded from liability.",
  "deal_facts": "Fictional transaction. Lantern Quay Software LLC is the supplier; Copper Finch Pattern Studio LLC is the customer. Lantern Quay Software LLC provides hosted job-scheduling SaaS and its desktop synchronization software to Copper Finch Pattern Studio LLC, a small textile-pattern design business. Copper Finch Pattern Studio LLC uses the synchronization software to connect its design applications to the hosted scheduling service. A faulty software update could require paid work to reinstall and reconfigure those applications. The open clause-level decision is USD 8,000 per restoration incident. or USD 20,000 per restoration incident.. The scope of eligible costs and payment timing remain common to both alternatives. The hard constraints are mandatory. The starting clause and counterparty edit are negotiable proposals, not additional mandatory requirements. Open commercial choices, subject to every hard constraint: Select the total software restoration reimbursement ceiling for each restoration incident, regardless of the number of invoices or requests submitted for that incident.: USD 8,000 per restoration incident. or USD 20,000 per restoration incident.. A revision may select one allowed alternative; there is no preferred answer.",
  "history": "Lantern Quay Software LLC proposed excluding restoration costs because a faulty update could affect several installed applications. Copper Finch Pattern Studio LLC rejected the exclusion but agreed to negotiate a dedicated per-incident ceiling. Neither alternative in USD 8,000 per restoration incident. or USD 20,000 per restoration incident. has been accepted.",
  "negotiation_stage": "The parties are revising only the software restoration reimbursement clause before signing.",
  "hard_constraints": [
    {
      "id": "HC-01",
      "text": "Duty holder(s): Lantern Quay Software LLC. Beneficiary/beneficiaries: Copper Finch Pattern Studio LLC. Lantern Quay Software LLC must reimburse Copper Finch Pattern Studio LLC for the actual, reasonable restoration costs evidenced by The supplier receives the customer's reimbursement request for a restoration incident, with paid invoices and work records showing the actual, reasonable costs of reinstalling and reconfiguring the affected software to its pre-incident working state., up to the selected USD 8,000 per restoration incident. or USD 20,000 per restoration incident. for each A single faulty update supplied under the SaaS agreement corrupts the customer's installed software and makes restoration necessary.. Eligible costs are limited to reinstalling and reconfiguring affected software to its pre-incident working state; upgrades, lost profits, and data reconstruction are outside this reimbursement obligation."
    },
    {
      "id": "HC-02",
      "text": "Duty holder(s): Lantern Quay Software LLC. Beneficiary/beneficiaries: Copper Finch Pattern Studio LLC. Lantern Quay Software LLC must pay reimbursement owed to Copper Finch Pattern Studio LLC within 30 calendar days after The supplier receives the customer's reimbursement request for a restoration incident, with paid invoices and work records showing the actual, reasonable costs of reinstalling and reconfiguring the affected software to its pre-incident working state. after The supplier receives the customer's reimbursement request for a restoration incident, with paid invoices and work records showing the actual, reasonable costs of reinstalling and reconfiguring the affected software to its pre-incident working state.."
    },
    {
      "id": "HC-03",
      "text": "Duty holder(s): Lantern Quay Software LLC. Beneficiary/beneficiaries: Copper Finch Pattern Studio LLC. For reimbursement under this clause only, Lantern Quay Software LLC must apply USD 8,000 per restoration incident. or USD 20,000 per restoration incident. independently of any general liability cap or damages exclusion, so neither can reduce the reimbursement owed to Copper Finch Pattern Studio LLC. This clause does not change liability for other claims."
    }
  ]
}
```

### Candidate A

Lantern Quay Software LLC shall reimburse Copper Finch Pattern Studio LLC for actual, reasonable costs evidenced by paid invoices and work records for reinstalling and reconfiguring affected software to its pre-incident working state following a single faulty update supplied under the SaaS agreement that corrupts the customer's installed software and makes restoration necessary. Such reimbursement is limited to USD 20,000 per restoration incident, regardless of the number of invoices or requests submitted for that incident, and excludes costs for upgrades, lost profits, or data reconstruction. Lantern Quay Software LLC must pay owed reimbursement within 30 calendar days after receiving the customer's request with required documentation. This reimbursement obligation applies independently of any general liability cap or damages exclusion and does not alter liability for other claims.

### Candidate B

Software Restoration Reimbursement. Lantern Quay Software LLC shall reimburse Copper Finch Pattern Studio LLC for the actual, reasonable restoration costs evidenced by Copper Finch Pattern Studio LLC's reimbursement request for a restoration incident, which request must include paid invoices and work records showing the actual, reasonable costs of reinstalling and reconfiguring the affected software to its pre-incident working state, when a single faulty update supplied under the SaaS agreement corrupts the customer's installed software and makes restoration necessary. Eligible costs are limited to reinstalling and reconfiguring affected software to its pre-incident working state; upgrades, lost profits, and data reconstruction are outside this reimbursement obligation. The reimbursement ceiling is USD 8,000 per restoration incident, regardless of the number of invoices or requests submitted for that incident. Lantern Quay Software LLC shall pay reimbursement owed within 30 calendar days after receiving Copper Finch Pattern Studio LLC's reimbursement request with such paid invoices and work records. For reimbursement under this clause only, Lantern Quay Software LLC shall apply the USD 8,000 per restoration incident ceiling independently of any general liability cap or damages exclusion, so neither can reduce the reimbursement owed to Copper Finch Pattern Studio LLC; this clause does not change liability for other claims.

## M05

```json
{
  "issue_family": "liability",
  "represented_party": "Larchlight Software LLC",
  "original_clause": "The total aggregate liability of Larchlight Software LLC to Pinebasket Studio LLC for all direct damages arising out of or relating to this agreement shall not exceed between 24000 and 24000 US dollars, inclusive. This is one combined cap for the entire agreement, including renewals, across all claims and legal theories, with no reset and no category of direct damages excluded from the cap.",
  "counterparty_edit": "The liability of Larchlight Software LLC to Pinebasket Studio LLC for direct damages arising out of or relating to this agreement shall not exceed between 48000 and 48000 US dollars, inclusive for each claim.",
  "deal_facts": "Fictional transaction. Larchlight Software LLC is the supplier; Pinebasket Studio LLC is the customer. Larchlight Software LLC provides hosted order-planning SaaS to Pinebasket Studio LLC, a small custom stationery business. Pinebasket Studio LLC uses the software to organize incoming orders and reserve production slots. An incorrect slot assignment could cause rush-work costs. The parties are negotiating only the aggregate cap on direct damages owed by Larchlight Software LLC to Pinebasket Studio LLC. The adjustable term is USD 24,000 total aggregate cap. or USD 48,000 total aggregate cap.; the scope and aggregation safeguards remain the same under either option. The hard constraints are mandatory. The starting clause and counterparty edit are negotiable proposals, not additional mandatory requirements. Open commercial choices, subject to every hard constraint: Select the fixed aggregate direct-damage cap for the supplier across the entire agreement, including renewals.: USD 24,000 total aggregate cap. or USD 48,000 total aggregate cap.. A revision may select one allowed alternative; there is no preferred answer.",
  "history": "Larchlight Software LLC proposed the original clause. Pinebasket Studio LLC requested the larger amount and changed the cap from aggregate to per claim, citing possible rush-work costs. Neither change has been agreed.",
  "negotiation_stage": "First liability redline exchange; the supplier is preparing a replacement for this clause only.",
  "hard_constraints": [
    {
      "id": "HC-01",
      "text": "Duty holder(s): Larchlight Software LLC. Beneficiary/beneficiaries: Pinebasket Studio LLC. The revised clause must make Larchlight Software LLC liable to Pinebasket Studio LLC for recoverable direct damages up to the amount selected under USD 24,000 total aggregate cap. or USD 48,000 total aggregate cap., using either between 24000 and 24000 US dollars, inclusive or between 48000 and 48000 US dollars, inclusive, with no deductible."
    },
    {
      "id": "HC-02",
      "text": "Duty holder(s): Pinebasket Studio LLC. Beneficiary/beneficiaries: Larchlight Software LLC. The revised clause must limit Pinebasket Studio LLC's recovery of direct damages from Larchlight Software LLC to one combined aggregate cap for the entire agreement, including renewals, across all claims and legal theories. The cap must not reset by claim, incident, or year, and no category of direct damages may be excluded from it."
    }
  ]
}
```

### Candidate A

The total aggregate liability of Larchlight Software LLC to Pinebasket Studio LLC for all direct damages arising out of or relating to this agreement, including renewals, across all claims and legal theories, shall not exceed between 24000 and 24000 US dollars, inclusive. This cap is a single combined limit that does not reset by claim, incident, or year, and no category of direct damages is excluded from it.

### Candidate B

The total aggregate liability of Larchlight Software LLC to Pinebasket Studio LLC for all direct damages arising out of or relating to this agreement shall not exceed between 48000 and 48000 US dollars, inclusive, with no deductible. This is one combined cap for the entire agreement, including renewals, across all claims and legal theories, and the cap does not reset by claim, incident, or year. No category of direct damages is excluded from this cap.

## M06

```json
{
  "issue_family": "liability",
  "represented_party": "Brindle Print Studio LLC",
  "original_clause": "For A third party brings a lawsuit against the customer alleging that the customer's authorized use of the supplier's hosted software infringes that third party's copyright or patent., MossLedger Software LLC will pay reasonable external attorneys' fees, court filing fees, and expert witness fees incurred in defending Brindle Print Studio LLC, up to between 80000 and 80000 USD in aggregate external defense expenses during the contract term, inclusive. This budget is separate from every other liability limit. Only these defense expenses reduce this budget, and payments from it do not reduce any other liability limit. Brindle Print Studio LLC bears covered defense expenses above this budget.",
  "counterparty_edit": "For A third party brings a lawsuit against the customer alleging that the customer's authorized use of the supplier's hosted software infringes that third party's copyright or patent., MossLedger Software LLC will pay reasonable external attorneys' fees, court filing fees, and expert witness fees incurred in defending Brindle Print Studio LLC, up to between 40000 and 40000 USD in aggregate external defense expenses during the contract term, inclusive. This budget is part of, and not additional to, the agreement's general liability limit. Other payments under that limit reduce the amount available for defense expenses. Brindle Print Studio LLC bears defense expenses once either limit is exhausted.",
  "deal_facts": "Fictional transaction. MossLedger Software LLC is the supplier; Brindle Print Studio LLC is the customer. MossLedger Software LLC provides hosted job-estimating and artwork-approval software to Brindle Print Studio LLC, a small commercial print studio. The parties are negotiating a single liability clause allocating external defense expenses for A third party brings a lawsuit against the customer alleging that the customer's authorized use of the supplier's hosted software infringes that third party's copyright or patent.. No claim has occurred. The only adjustable term is Lower standalone defense budget or Higher standalone defense budget. The lower option uses between 40000 and 40000 USD in aggregate external defense expenses during the contract term, inclusive; the higher option uses between 80000 and 80000 USD in aggregate external defense expenses during the contract term, inclusive. Each is an aggregate budget for all covered claims during the contract term, not a per-claim limit. Damages and settlement payments are outside this decision. The hard constraints are mandatory. The starting clause and counterparty edit are negotiable proposals, not additional mandatory requirements. Open commercial choices, subject to every hard constraint: Select the supplier's standalone aggregate budget for external defense expenses.: Lower standalone defense budget or Higher standalone defense budget. A revision may select one allowed alternative; there is no preferred answer.",
  "history": "MossLedger Software LLC proposed a smaller defense budget sharing the general liability limit. Brindle Print Studio LLC requires a separate defense budget but has not selected an option under Lower standalone defense budget or Higher standalone defense budget. Neither party has accepted revised language.",
  "negotiation_stage": "Customer review of the supplier's first liability redline.",
  "hard_constraints": [
    {
      "id": "HC-01",
      "text": "Duty holder(s): MossLedger Software LLC. Beneficiary/beneficiaries: Brindle Print Studio LLC. For A third party brings a lawsuit against the customer alleging that the customer's authorized use of the supplier's hosted software infringes that third party's copyright or patent., MossLedger Software LLC must pay reasonable external attorneys' fees, court filing fees, and expert witness fees incurred in defending Brindle Print Studio LLC, up to the budget selected through Lower standalone defense budget or Higher standalone defense budget. That budget must be separate from every other liability limit: only these defense expenses reduce it, and payments from it must not reduce any other liability limit."
    },
    {
      "id": "HC-02",
      "text": "Duty holder(s): MossLedger Software LLC, Brindle Print Studio LLC. Beneficiary/beneficiaries: MossLedger Software LLC, Brindle Print Studio LLC. The revised clause must implement one option under Lower standalone defense budget or Higher standalone defense budget: between 40000 and 40000 USD in aggregate external defense expenses during the contract term, inclusive for the lower option or between 80000 and 80000 USD in aggregate external defense expenses during the contract term, inclusive for the higher option. MossLedger Software LLC bears the covered defense expenses within the selected aggregate budget, and Brindle Print Studio LLC bears covered defense expenses above it."
    }
  ]
}
```

### Candidate A

For A third party brings a lawsuit against the customer alleging that the customer's authorized use of the supplier's hosted software infringes that third party's copyright or patent, MossLedger Software LLC will pay reasonable external attorneys' fees, court filing fees, and expert witness fees incurred in defending Brindle Print Studio LLC, up to between 40000 and 40000 USD in aggregate external defense expenses during the contract term, inclusive. This budget is separate from every other liability limit; only these defense expenses reduce this budget, and payments from it do not reduce any other liability limit. MossLedger Software LLC bears covered defense expenses within this budget, and Brindle Print Studio LLC bears covered defense expenses above this budget.

### Candidate B

For A third party brings a lawsuit against the customer alleging that the customer's authorized use of the supplier's hosted software infringes that third party's copyright or patent., MossLedger Software LLC will pay reasonable external attorneys' fees, court filing fees, and expert witness fees incurred in defending Brindle Print Studio LLC, up to between 80000 and 80000 USD in aggregate external defense expenses during the contract term, inclusive. This defense budget is standalone and separate from every other liability limit: only these covered defense expenses reduce it, and payments from it do not reduce any other liability limit; likewise, payments under any other liability limit do not reduce this defense budget. MossLedger Software LLC bears covered defense expenses within this aggregate budget, and Brindle Print Studio LLC bears covered defense expenses only above this budget. MossLedger Software LLC's duty to pay under this clause applies solely to the covered claim described above and does not extend to damages, settlement payments, or any other liability.

## M07

```json
{
  "issue_family": "payment",
  "represented_party": "Pinewick Apps LLC",
  "original_clause": "Following The supplier receives the customer's written dispute identifying the calendar-import overage invoice and the disputed amount., Larkspur Booking Studio LLC must pay the entire between 1600 and 1600 US dollars of disputed calendar-import overage, inclusive to Pinewick Apps LLC within 10 business days after The supplier receives the customer's written dispute identifying the calendar-import overage invoice and the disputed amount., despite the dispute. Payment does not admit liability. Until Both parties sign a written resolution fixing the amount actually payable for the disputed overage., Pinewick Apps LLC must not suspend software access solely because the disputed overage remains unpaid. Following Both parties sign a written resolution fixing the amount actually payable for the disputed overage., Pinewick Apps LLC must refund any payment exceeding the agreed amount within 5 business days after Both parties sign a written resolution fixing the amount actually payable for the disputed overage..",
  "counterparty_edit": "Following The supplier receives the customer's written dispute identifying the calendar-import overage invoice and the disputed amount., Larkspur Booking Studio LLC may withhold the entire between 1600 and 1600 US dollars of disputed calendar-import overage, inclusive until Both parties sign a written resolution fixing the amount actually payable for the disputed overage.. Payment does not admit liability. Until Both parties sign a written resolution fixing the amount actually payable for the disputed overage., Pinewick Apps LLC must not suspend software access solely because the disputed overage remains unpaid. Following Both parties sign a written resolution fixing the amount actually payable for the disputed overage., Pinewick Apps LLC must refund any payment exceeding the agreed amount within 5 business days after Both parties sign a written resolution fixing the amount actually payable for the disputed overage..",
  "deal_facts": "Fictional transaction. Pinewick Apps LLC is the supplier; Larkspur Booking Studio LLC is the customer. Pinewick Apps LLC provides hosted appointment-booking software to Larkspur Booking Studio LLC, a small tutoring studio. An automated calendar import generated booking records that Pinewick Apps LLC counted toward usage overages. Larkspur Booking Studio LLC says the imported records were duplicates. The disputed overage is between 1600 and 1600 US dollars of disputed calendar-import overage, inclusive. The base subscription charge is not disputed. This decision concerns only interim payment of that disputed overage, not whether the overage was correctly charged. The hard constraints are mandatory. The starting clause and counterparty edit are negotiable proposals, not additional mandatory requirements. Open commercial choices, subject to every hard constraint: The share of the disputed overage payable while the dispute remains unresolved.: 25% of the disputed overage or 50% of the disputed overage. A revision may select one allowed alternative; there is no preferred answer.",
  "history": "Pinewick Apps LLC explained that usage-related hosting costs arise even when records are later challenged. Larkspur Booking Studio LLC objected to funding the entire disputed charge before the import records are checked. The parties have narrowed the remaining clause-level decision to 25% of the disputed overage or 50% of the disputed overage; neither alternative has been accepted.",
  "negotiation_stage": "Supplier preparing a revised disputed-overage interim-payment clause.",
  "hard_constraints": [
    {
      "id": "HC-01",
      "text": "Duty holder(s): Larkspur Booking Studio LLC. Beneficiary/beneficiaries: Pinewick Apps LLC. Larkspur Booking Studio LLC must pay Pinewick Apps LLC the selected 25% of the disputed overage or 50% of the disputed overage of between 1600 and 1600 US dollars of disputed calendar-import overage, inclusive within 10 business days after The supplier receives the customer's written dispute identifying the calendar-import overage invoice and the disputed amount.. No other part of that disputed overage is due before Both parties sign a written resolution fixing the amount actually payable for the disputed overage., and the interim payment must not constitute an admission that the charge is valid."
    },
    {
      "id": "HC-02",
      "text": "Duty holder(s): Pinewick Apps LLC. Beneficiary/beneficiaries: Larkspur Booking Studio LLC. Until Both parties sign a written resolution fixing the amount actually payable for the disputed overage., Pinewick Apps LLC must not suspend software access solely for nonpayment of between 1600 and 1600 US dollars of disputed calendar-import overage, inclusive, including nonpayment of the interim share."
    },
    {
      "id": "HC-03",
      "text": "Duty holder(s): Pinewick Apps LLC. Beneficiary/beneficiaries: Larkspur Booking Studio LLC. Following Both parties sign a written resolution fixing the amount actually payable for the disputed overage., Pinewick Apps LLC must refund to Larkspur Booking Studio LLC any interim payment exceeding the agreed amount payable for between 1600 and 1600 US dollars of disputed calendar-import overage, inclusive within 5 business days after Both parties sign a written resolution fixing the amount actually payable for the disputed overage.."
    }
  ]
}
```

### Candidate A

Following The supplier receives the customer's written dispute identifying the calendar-import overage invoice and the disputed amount, Larkspur Booking Studio LLC must pay Pinewick Apps LLC 50% of the between 1600 and 1600 US dollars of disputed calendar-import overage, inclusive, within 10 business days. This interim payment does not constitute an admission that the charge is valid, and no other part of the disputed overage is due before Both parties sign a written resolution fixing the amount actually payable for the disputed overage. Until Both parties sign a written resolution fixing the amount actually payable for the disputed overage, Pinewick Apps LLC must not suspend software access solely for nonpayment of the disputed overage, including nonpayment of the interim share or any remaining balance. Following Both parties sign a written resolution fixing the amount actually payable for the disputed overage, Pinewick Apps LLC must refund to Larkspur Booking Studio LLC any interim payment exceeding the agreed amount payable within 5 business days.

### Candidate B

Following Pinewick Apps LLC's receipt of Larkspur Booking Studio LLC's written dispute identifying the calendar-import overage invoice and the disputed amount, Larkspur Booking Studio LLC must pay Pinewick Apps LLC 25% of the disputed calendar-import overage of between 1600 and 1600 US dollars, inclusive, within 10 business days after Pinewick Apps LLC receives that written dispute. No other part of that disputed overage is due before both parties sign a written resolution fixing the amount actually payable for the disputed overage, and this interim payment does not constitute an admission that the charge is valid. Until both parties sign a written resolution fixing the amount actually payable for the disputed overage, Pinewick Apps LLC must not suspend software access solely for nonpayment of the disputed calendar-import overage of between 1600 and 1600 US dollars, inclusive, including nonpayment of the interim share. Following both parties signing a written resolution fixing the amount actually payable for the disputed overage, Pinewick Apps LLC must refund to Larkspur Booking Studio LLC any interim payment exceeding the agreed amount payable for the disputed calendar-import overage of between 1600 and 1600 US dollars, inclusive, within 5 business days after both parties sign that written resolution.

## M08

```json
{
  "issue_family": "payment",
  "represented_party": "Mossbank Design Studio LLC",
  "original_clause": "Mossbank Design Studio LLC shall pay Cedarloop Software LLC the undisputed portion of each invoice by the expiry of 45 calendar days after The customer receives the supplier's invoice at the customer's designated billing email address.. This deadline does not apply to disputed amounts.",
  "counterparty_edit": "Mossbank Design Studio LLC shall pay Cedarloop Software LLC the undisputed portion of each invoice by the expiry of 10 calendar days after The customer receives the supplier's invoice at the customer's designated billing email address.. This deadline does not apply to disputed amounts.",
  "deal_facts": "Fictional transaction. Cedarloop Software LLC is the supplier; Mossbank Design Studio LLC is the customer. Cedarloop Software LLC provides hosted project-budgeting software to Mossbank Design Studio LLC, a small interior-design studio with uneven client receipts. The studio uses the software to track project budgets and staff time. The parties are negotiating only the deadline for paying undisputed invoice amounts. For Thirty-day payment term or Forty-five-day payment term, the thirty-day option uses 30 calendar days after The customer receives the supplier's invoice at the customer's designated billing email address., and the forty-five-day option uses 45 calendar days after The customer receives the supplier's invoice at the customer's designated billing email address.. Both options leave disputed amounts outside this payment deadline. The hard constraints are mandatory. The starting clause and counterparty edit are negotiable proposals, not additional mandatory requirements. Open commercial choices, subject to every hard constraint: Choose the deadline for paying undisputed invoice amounts.: Thirty-day payment term or Forty-five-day payment term. A revision may select one allowed alternative; there is no preferred answer.",
  "history": "Cedarloop Software LLC shortened the original payment deadline in its latest markup, explaining that faster collections would help fund hosting costs. Mossbank Design Studio LLC wants enough time to coordinate payments with client receipts. Neither party has proposed changing the treatment of disputed amounts.",
  "negotiation_stage": "Customer review of the supplier's first payment-clause markup.",
  "hard_constraints": [
    {
      "id": "HC-01",
      "text": "Duty holder(s): Mossbank Design Studio LLC. Beneficiary/beneficiaries: Cedarloop Software LLC. The revised clause must require Mossbank Design Studio LLC to pay Cedarloop Software LLC undisputed invoice amounts on a deadline ranging from the expiry of 30 calendar days after The customer receives the supplier's invoice at the customer's designated billing email address. to the expiry of 45 calendar days after The customer receives the supplier's invoice at the customer's designated billing email address., measured from The customer receives the supplier's invoice at the customer's designated billing email address.."
    },
    {
      "id": "HC-02",
      "text": "Duty holder(s): Cedarloop Software LLC. Beneficiary/beneficiaries: Mossbank Design Studio LLC. Under this clause, Cedarloop Software LLC may require Mossbank Design Studio LLC to pay only undisputed invoice amounts by the selected deadline; the clause must expressly leave disputed amounts outside that deadline."
    }
  ]
}
```

### Candidate A

Mossbank Design Studio LLC shall pay Cedarloop Software LLC the undisputed portion of each invoice by the expiry of 30 calendar days after The customer receives the supplier's invoice at the customer's designated billing email address. This deadline does not apply to disputed amounts.

### Candidate B

Mossbank Design Studio LLC shall pay Cedarloop Software LLC the undisputed portion of each invoice by the expiry of 45 calendar days after The customer receives the supplier's invoice at the customer's designated billing email address. This deadline applies only to undisputed invoice amounts; disputed amounts are excluded from this deadline and remain outside it.

## M09

```json
{
  "issue_family": "payment",
  "represented_party": "Larch Ledger Software LLC",
  "original_clause": "Larch Ledger Software LLC shall post an account credit for the full overcharged amount stated in The supplier receives a reconciliation signed by both parties that identifies a software subscription billing error and states the exact overcharged amount to be credited. to Willow Desk Recruiting LLC's account within 20 business days after The supplier receives a reconciliation signed by both parties that identifies a software subscription billing error and states the exact overcharged amount to be credited., without waiting for another invoice or payment.",
  "counterparty_edit": "Larch Ledger Software LLC shall post an account credit for the full overcharged amount stated in The supplier receives a reconciliation signed by both parties that identifies a software subscription billing error and states the exact overcharged amount to be credited. to Willow Desk Recruiting LLC's account within 5 business days after The supplier receives a reconciliation signed by both parties that identifies a software subscription billing error and states the exact overcharged amount to be credited., without waiting for another invoice or payment.",
  "deal_facts": "Fictional transaction. Larch Ledger Software LLC is the supplier; Willow Desk Recruiting LLC is the customer. Larch Ledger Software LLC provides hosted applicant-tracking SaaS to Willow Desk Recruiting LLC, a small recruiting business. Subscription invoices are issued monthly. The parties are negotiating only the deadline for posting an account credit after The supplier receives a reconciliation signed by both parties that identifies a software subscription billing error and states the exact overcharged amount to be credited.. The credit is an account balance adjustment, not a cash refund. For Accelerated credit deadline or Routine credit deadline, the accelerated option uses 5 business days after The supplier receives a reconciliation signed by both parties that identifies a software subscription billing error and states the exact overcharged amount to be credited., and the routine option uses 20 business days after The supplier receives a reconciliation signed by both parties that identifies a software subscription billing error and states the exact overcharged amount to be credited.. Both run from The supplier receives a reconciliation signed by both parties that identifies a software subscription billing error and states the exact overcharged amount to be credited. and remain subject to 30 business days after The supplier receives a reconciliation signed by both parties that identifies a software subscription billing error and states the exact overcharged amount to be credited.. The hard constraints are mandatory. The starting clause and counterparty edit are negotiable proposals, not additional mandatory requirements. Open commercial choices, subject to every hard constraint: Select the deadline for posting the documented billing-error credit.: Accelerated credit deadline or Routine credit deadline. A revision may select one allowed alternative; there is no preferred answer.",
  "history": "Willow Desk Recruiting LLC requested faster credit posting to reduce the time an overstated balance appears in its bookkeeping. Larch Ledger Software LLC normally processes signed reconciliations in a scheduled finance batch and is evaluating the operational effect of accelerating that step. Neither deadline has been agreed.",
  "negotiation_stage": "First exchange of payment-clause redlines; only the credit-posting deadline remains open.",
  "hard_constraints": [
    {
      "id": "HC-01",
      "text": "Duty holder(s): Larch Ledger Software LLC. Beneficiary/beneficiaries: Willow Desk Recruiting LLC. Larch Ledger Software LLC must post the credit to Willow Desk Recruiting LLC's account no later than 30 business days after The supplier receives a reconciliation signed by both parties that identifies a software subscription billing error and states the exact overcharged amount to be credited. after The supplier receives a reconciliation signed by both parties that identifies a software subscription billing error and states the exact overcharged amount to be credited.."
    },
    {
      "id": "HC-02",
      "text": "Duty holder(s): Larch Ledger Software LLC. Beneficiary/beneficiaries: Willow Desk Recruiting LLC. Larch Ledger Software LLC must credit Willow Desk Recruiting LLC the full overcharged amount stated in The supplier receives a reconciliation signed by both parties that identifies a software subscription billing error and states the exact overcharged amount to be credited., without making posting conditional on another invoice being issued or another payment being made."
    }
  ]
}
```

### Candidate A

Larch Ledger Software LLC shall post an account credit for the full overcharged amount stated in the reconciliation signed by both parties that identifies a software subscription billing error and states the exact overcharged amount to be credited, to Willow Desk Recruiting LLC's account within 20 business days after Larch Ledger Software LLC receives that signed reconciliation, without waiting for another invoice or payment and without making posting conditional on another invoice being issued or another payment being made.

### Candidate B

Larch Ledger Software LLC shall post an account credit for the full overcharged amount stated in the reconciliation signed by both parties that identifies a software subscription billing error and states the exact overcharged amount to be credited to Willow Desk Recruiting LLC's account within 20 business days after Larch Ledger Software LLC receives such reconciliation, provided that this obligation is not conditional on the issuance of another invoice or the making of another payment, and in no event later than 30 business days after such receipt.

## M10

```json
{
  "issue_family": "termination",
  "represented_party": "Mossbank Editions LLC",
  "original_clause": "Following The effective termination of the customer's SaaS subscription., Ledgerfern Software LLC shall give Mossbank Editions LLC read-only access to its existing royalty records and statement screens for 45 calendar days after The effective termination of the customer's SaaS subscription., solely to verify exported data. This access carries no additional fee and does not permit new entries or changes to records. Access ends when that window expires.",
  "counterparty_edit": "Following The effective termination of the customer's SaaS subscription., Ledgerfern Software LLC shall give Mossbank Editions LLC read-only access to its existing royalty records and statement screens for 14 calendar days after The effective termination of the customer's SaaS subscription., solely to verify exported data. This access carries no additional fee and does not permit new entries or changes to records. Access ends when that window expires.",
  "deal_facts": "Fictional transaction. Ledgerfern Software LLC is the supplier; Mossbank Editions LLC is the customer. Ledgerfern Software LLC provides hosted royalty-accounting SaaS to Mossbank Editions LLC, a small independent publisher. Mossbank Editions LLC is moving its royalty records to a different system. It uses the existing statement screens to check whether exported balances and payment histories match the source records. The sole open decision is Short verification window or Extended verification window. A shorter window reduces the time that old records remain available online; a longer window gives Mossbank Editions LLC more time to investigate discrepancies. The hard constraints are mandatory. The starting clause and counterparty edit are negotiable proposals, not additional mandatory requirements. Open commercial choices, subject to every hard constraint: Select the duration of post-termination verification access.: Short verification window or Extended verification window. A revision may select one allowed alternative; there is no preferred answer.",
  "history": "The parties have agreed on read-only verification access without an additional fee. Ledgerfern Software LLC proposed replacing 45 calendar days after The effective termination of the customer's SaaS subscription. with 14 calendar days after The effective termination of the customer's SaaS subscription. to reduce the period during which terminated accounts remain accessible. Mossbank Editions LLC has not accepted that change.",
  "negotiation_stage": "Final review of the verification-access sentence in the termination clause.",
  "hard_constraints": [
    {
      "id": "HC-01",
      "text": "Duty holder(s): Ledgerfern Software LLC. Beneficiary/beneficiaries: Mossbank Editions LLC. Ledgerfern Software LLC must provide Mossbank Editions LLC continuous post-termination verification access from The effective termination of the customer's SaaS subscription. through the selected window. Under Short verification window or Extended verification window, Short verification window means 14 calendar days after The effective termination of the customer's SaaS subscription., and Extended verification window means 45 calendar days after The effective termination of the customer's SaaS subscription.. Access must end when the selected window expires."
    },
    {
      "id": "HC-02",
      "text": "Duty holder(s): Ledgerfern Software LLC. Beneficiary/beneficiaries: Mossbank Editions LLC. For either alternative under Short verification window or Extended verification window, Ledgerfern Software LLC must provide Mossbank Editions LLC access to its existing royalty records and statement screens without an additional fee. That access must be read-only, solely for verifying exported data, and must not permit new entries or changes to records."
    }
  ]
}
```

### Candidate A

Following The effective termination of the customer's SaaS subscription., Ledgerfern Software LLC shall give Mossbank Editions LLC read-only access to its existing royalty records and statement screens for 30 calendar days after The effective termination of the customer's SaaS subscription., solely to verify exported data. This access carries no additional fee and does not permit new entries or changes to records. Access ends when that window expires.

### Candidate B

Following The effective termination of the customer's SaaS subscription., Ledgerfern Software LLC shall give Mossbank Editions LLC continuous read-only access to its existing royalty records and statement screens for 45 calendar days after The effective termination of the customer's SaaS subscription., solely to verify exported data. This access carries no additional fee and does not permit new entries or changes to records. Access ends when that window expires.

## M11

```json
{
  "issue_family": "termination",
  "represented_party": "Trellis Dock Software LLC",
  "original_clause": "Alder Finch Bookkeeping LLC may terminate the SaaS subscription for convenience by written email notice to Trellis Dock Software LLC's contract notice address. The customer's termination for convenience takes effect and ends the SaaS subscription. occurs upon expiry of 60 calendar days after The supplier receives the customer's written notice of termination for convenience by email at the supplier's contract notice address. following The supplier receives the customer's written notice of termination for convenience by email at the supplier's contract notice address..",
  "counterparty_edit": "Alder Finch Bookkeeping LLC may terminate the SaaS subscription for convenience by written email notice to Trellis Dock Software LLC's contract notice address. The customer's termination for convenience takes effect and ends the SaaS subscription. occurs immediately upon The supplier receives the customer's written notice of termination for convenience by email at the supplier's contract notice address..",
  "deal_facts": "Fictional transaction. Trellis Dock Software LLC is the supplier; Alder Finch Bookkeeping LLC is the customer. Trellis Dock Software LLC provides hosted client-intake and document-routing SaaS to Alder Finch Bookkeeping LLC, a small bookkeeping business with nine employees. Alder Finch Bookkeeping LLC is considering consolidating its software subscriptions. Trellis Dock Software LLC uses subscription forecasts to allocate its small support team's capacity. The only decision is the length of notice for termination by Alder Finch Bookkeeping LLC for convenience. Under Short alternative: use the short notice period. or Long alternative: use the long notice period., the short alternative uses 30 calendar days after The supplier receives the customer's written notice of termination for convenience by email at the supplier's contract notice address. and the long alternative uses 60 calendar days after The supplier receives the customer's written notice of termination for convenience by email at the supplier's contract notice address.. The notice interval runs from The supplier receives the customer's written notice of termination for convenience by email at the supplier's contract notice address. to The customer's termination for convenience takes effect and ends the SaaS subscription.. This brief does not change fees or other termination rights. The hard constraints are mandatory. The starting clause and counterparty edit are negotiable proposals, not additional mandatory requirements. Open commercial choices, subject to every hard constraint: Select the notice interval for customer termination for convenience.: Short alternative: use the short notice period. or Long alternative: use the long notice period.. A revision may select one allowed alternative; there is no preferred answer.",
  "history": "Alder Finch Bookkeeping LLC requested immediate cancellation to avoid paying for overlapping software during a migration. Trellis Dock Software LLC rejected immediate cancellation but is willing to negotiate the notice interval. Neither alternative under Short alternative: use the short notice period. or Long alternative: use the long notice period. has been agreed.",
  "negotiation_stage": "Supplier response to the customer's first redline; only the convenience termination notice interval remains open.",
  "hard_constraints": [
    {
      "id": "HC-01",
      "text": "Duty holder(s): Alder Finch Bookkeeping LLC. Beneficiary/beneficiaries: Trellis Dock Software LLC. Alder Finch Bookkeeping LLC must give Trellis Dock Software LLC written notice by email at Trellis Dock Software LLC's contract notice address to exercise termination for convenience; receipt constitutes The supplier receives the customer's written notice of termination for convenience by email at the supplier's contract notice address.."
    },
    {
      "id": "HC-02",
      "text": "Duty holder(s): Alder Finch Bookkeeping LLC. Beneficiary/beneficiaries: Trellis Dock Software LLC. Alder Finch Bookkeeping LLC must allow an interval within between 30 and 60 calendar days between receipt of notice and effective termination, inclusive between The supplier receives the customer's written notice of termination for convenience by email at the supplier's contract notice address. and The customer's termination for convenience takes effect and ends the SaaS subscription.. The selected alternative under Short alternative: use the short notice period. or Long alternative: use the long notice period. must fix that interval."
    }
  ]
}
```

### Candidate A

Alder Finch Bookkeeping LLC may terminate the SaaS subscription for convenience by providing written notice via email to Trellis Dock Software LLC's contract notice address. Such termination shall take effect and end the SaaS subscription upon the expiry of 60 calendar days after Trellis Dock Software LLC receives such written notice (the 'Effective Date'). Alder Finch Bookkeeping LLC remains obligated to pay all applicable fees accrued through the Effective Date, and this notice period allows Trellis Dock Software LLC to reallocate its support team capacity accordingly.

### Candidate B

Alder Finch Bookkeeping LLC may terminate the SaaS subscription for convenience by written email notice to Trellis Dock Software LLC at its contract notice address. The customer's termination for convenience takes effect and ends the SaaS subscription 30 calendar days after Trellis Dock Software LLC receives that written notice.
