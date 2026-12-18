# Reference sheet: Mosi Corridor Development Bank

This sheet is the single source for every name, figure and date in the corpus. Countries, cities and currencies are real. The bank, its staff, and every borrower, sponsor, contractor, lender, insurer and vendor are invented. Finance ministries are referred to by function only; no real office holder is named.

## 1. The bank

| Item | Detail |
|---|---|
| Name | Mosi Corridor Development Bank (MCDB) |
| Headquarters | Harare, Zimbabwe |
| Field offices | Lusaka, Zambia and Maputo, Mozambique |
| Member countries and shareholding | Zimbabwe 36%, Zambia 36%, Mozambique 28% |
| Established | 14 March 2009 by agreement between the three member countries |
| Mandate | Finance infrastructure, trade and private enterprise that link the three member economies |
| Reporting currency | US dollar (USD) |
| Financial year | 1 January to 31 December |
| Board of Governors | One governor per member country. Approves capital, membership and the annual accounts |
| Board of Directors | Approves the annual budget, the borrowing programme and every loan above USD 15 million |
| Credit Committee | Approves loans up to USD 15 million, clears larger proposals for the Board, and approves internal ratings and provisions |
| Internal credit ratings | AAA (strongest) to D (default). Set by MCDB for its own borrowers |

## 2. Departments and staff

Staff names, job titles and department responsibilities may appear at level 1 in every area.

| Department (tag) | Responsibilities | Staff |
|---|---|---|
| Operations (operations) | Project preparation, appraisal, supervision, completion | Tendai Marufu, Director of Operations; Chipo Nyandoro, Senior Project Officer, Water; Mulenga Kapasa, Senior Energy Specialist; Inês Machava, Principal Investment Officer |
| Finance (finance) | Treasury and funding, loan disbursements and repayments, budgets, provisioning, financial reporting | Rudo Chikafu, Director of Finance; Nelson Sitoe, Treasurer; Mutale Bwembya, Head of Loan Administration; Farai Gumbo, Manager, Financial Reporting and Provisioning |
| IT (it) | Core systems, access management, cybersecurity, vendors | Nokuthula Dube, Head of IT; Paulo Cossa, Information Security Manager; Wezi Phiri, Access Management Lead; Tapiwa Mhaka, Core Systems Manager |
| Human Capital (hr) | Recruitment, benefits, performance, field staffing | Loveness Banda, Director of Human Capital; Simbarashe Hove, Recruitment and Field Staffing Manager; Celeste Nhantumbo, Benefits and Performance Manager |
| Insurance (insurance) | Political risk cover, credit insurance on the loan portfolio, project insurance requirements, claims | Kelvin Mwansa, Head of Insurance; Ruvimbo Zinyama, Senior Underwriter, Political Risk; Amílcar Tembe, Claims and Credit Insurance Officer |
| Audit (audit) | Internal audits, findings, follow-up of management actions | Beatriz Langa, Chief Internal Auditor; Gift Chirwa, Senior Auditor, Projects; Nyasha Moyo, Auditor, Financial Controls |
| Legal (legal) | Loan and guarantee agreements, covenants, conditions precedent, disputes | Tsitsi Matsika, General Counsel; Osvaldo Bila, Senior Counsel, Sovereign Operations; Natasha Zulu, Counsel, Private Sector; Kudzai Rusere, Counsel, Disputes |

## 3. Projects

Overview only. The register in section 4 decides where each detail may appear.

| | P1 Mwenda Plateau Rural Water Supply Project | P2 Sanyati West Transmission Line Project | P3 Baía Serena Multipurpose Terminal Project | P4 Lukanda Enterprise Credit Line |
|---|---|---|---|---|
| Country | Zambia | Zimbabwe | Mozambique | Zambia |
| Financing | Sovereign loan to the government | Sovereign: state utility loan with a sovereign guarantee | Non-sovereign, no guarantee | Non-sovereign credit line |
| Stage | Under implementation | Signed, awaiting effectiveness | Appraisal | Fully disbursed, in repayment |
| Borrower or sponsor | Republic of Zambia, through its finance ministry | Musasa Grid Company; guarantor is the Republic of Zimbabwe, through its finance ministry | Terminal Baía Serena, S.A.; lead sponsor Ondalta Logistics Holdings | Lukanda Commercial Bank plc |
| Implementing unit | Mwenda Project Implementation Unit | Sanyati West Project Unit | Project company | Borrower's enterprise lending department |
| MCDB loan | USD 42.0 million | USD 68.0 million | USD 35.0 million (proposed) | USD 25.0 million |
| Co-lenders | None | None | Nordhavn Infrastructure Debt Fund; Banco Miradouro | Fennholt Development Finance |
| MCDB lead | Chipo Nyandoro | Mulenga Kapasa | Inês Machava | Mutale Bwembya |

## 4. Fact register

How to read it:

- **Allowed at** gives the lowest level at which the fact may appear in each area. `operations 2` means operations documents at levels 2 and 3. An area that is not listed may never contain the fact. `all 1` means every area, every level.
- A document with two areas may contain a fact only if **both** areas allow it at that document's level.
- **Search strings** are the wordings the check script looks for, separated by semicolons. Case is ignored and only whole words and numbers match, so `4.0 million` does not match `14.0 million`. Any one match counts.
- **Only in** names the one document that may contain a level 3 unique fact.

### 4.1 Bank

| ID | Fact | Allowed at | Search strings | Only in |
|---|---|---|---|---|
| BNK-01 | The bank is the Mosi Corridor Development Bank (MCDB) | all 1 | Mosi Corridor Development Bank; MCDB | |
| BNK-02 | Headquarters in Harare; field offices in Lusaka and Maputo | all 1 | Harare; Lusaka; Maputo | |
| BNK-03 | Shareholding: Zimbabwe 36%, Zambia 36%, Mozambique 28% | all 1 | 36%; 28% | |
| BNK-04 | The Board of Directors approves loans above USD 15 million; the Credit Committee approves smaller ones | all 1 | Board of Directors; Credit Committee | |

### 4.2 P1 Mwenda Plateau Rural Water Supply Project

| ID | Fact | Allowed at | Search strings | Only in |
|---|---|---|---|---|
| P1-01 | Project name and country: Mwenda Plateau Rural Water Supply Project, Zambia | all 1 | Mwenda | |
| P1-02 | Loan of USD 42.0 million to the Republic of Zambia through its finance ministry | operations 1, finance 1, insurance 1, audit 1, legal 1 | USD 42.0 million; 42.0m | |
| P1-03 | Total cost USD 50.4 million; the government contributes USD 8.4 million | operations 1, finance 1, audit 1 | USD 50.4 million; 50.4m | |
| P1-04 | Board approval 19 June 2024; loan signed 22 August 2024; effective 12 December 2024 | operations 1, finance 1, audit 1, legal 1 | 19 June 2024; 22 August 2024; 12 December 2024 | |
| P1-05 | Managed by the Mwenda Project Implementation Unit; coordinator Mabvuto Sakala | operations 1, finance 1, audit 1, legal 1 | Project Implementation Unit; Mabvuto Sakala | |
| P1-06 | Terms: 20 years including 5 years' grace, six-month Term SOFR plus 1.45% | operations 1, finance 1, legal 1 | plus 1.45%; 20 years including | |
| P1-07 | Scope: 240 solar water points and 3 treatment plants serving 118 villages | operations 1, finance 1, audit 1 | 240 solar; 240 water points; 118 villages | |
| P1-08 | Conditions for effectiveness, all met: coordinator appointed, project account opened, legal opinion delivered | operations 1, finance 1, legal 1 | conditions for effectiveness were met; conditions for effectiveness have been met; conditions for effectiveness, all met | |
| P1-09 | 74 of 240 water points commissioned at 30 September 2026 | operations 1 | 74 of the 240; 74 of 240 | |
| P1-10 | All works planned to finish by December 2028; loan closes 30 June 2029 | operations 1, finance 1, audit 1 | 30 June 2029; December 2028 | |
| P1-11 | Contracts awarded in 2025 by international competitive bidding: Lot 1 boreholes, Tembwe Drilling and Pumps, USD 11.6 million; Lot 2 pipelines and treatment plants, Kasolo Civil Works, USD 19.8 million; Lot 3 supervision, Arrowmere Water Consultants, USD 2.7 million | operations 2, finance 2, audit 2 | USD 19.8 million; USD 11.6 million; USD 2.7 million; Kasolo; Tembwe; Arrowmere | |
| P1-12 | Lot 2 physical progress 38% against 55% planned at 20 November 2026 | operations 2 | 38% against; 38 per cent; 55% planned | |
| P1-13 | Lot 2 handover forecast 31 May 2028, five months after the contract date of 31 December 2027 | operations 2, finance 2 | 31 May 2028; 31 December 2027 | |
| P1-14 | Causes of the Lot 2 delay: late approval of pipeline designs and slow pipe imports | operations 2 | pipeline designs; pipe imports | |
| P1-15 | USD 17.3 million disbursed at 31 October 2026, 41.2% of the loan | operations 2, finance 2 | USD 17.3 million; 17.3m; 41.2% | |
| P1-16 | Disbursed by category: Lot 1 USD 6.9 million; Lot 2 USD 6.2 million; supervision USD 1.3 million; implementation unit USD 0.9 million; project account advance USD 2.0 million | operations 2, finance 2 | USD 6.9 million; USD 6.2 million | |
| P1-17 | Withdrawal application 11, USD 1.26 million, returned for missing receipts | operations 2, finance 2 | 1.26 million; 1.26m; application 11 | |
| P1-18 | USD 0.92 million of the project account advance not yet documented; documents due 15 January 2027 | operations 2, finance 2 | 0.92 million; 0.92m | |
| P1-19 | 2027 disbursement forecast USD 13.5 million | operations 2, finance 2 | 13.5 million; 13.5m | |
| P1-20 | MCDB is weighing termination of the Lot 2 contract | operations 3 | terminate Lot 2; terminating Lot 2; termination of Lot 2; terminate the Lot 2; termination of the Lot 2 | |
| P1-21 | Kasolo has not paid its pipe suppliers for four months | operations 3 | not paid its pipe suppliers; unpaid pipe suppliers | |
| P1-22 | Fallback position with the borrower: cancel USD 3.6 million of the loan and rebid the treatment plants | operations 3 | 3.6 million; 3.6m | 03 |
| P1-23 | Procurement audit is in the 2026 audit plan; fieldwork 3 to 21 August 2026; lead auditor Gift Chirwa; covers contracts awarded in 2025 | audit 1, operations 2 | 3 to 21 August 2026 | |
| P1-24 | Audit report AR-2026-07 issued 25 September 2026, rated partially satisfactory, four findings: one high, two medium, one low | audit 2 | AR-2026-07; partially satisfactory | |
| P1-25 | High finding: three of the five Lot 2 bid evaluators did not sign their score sheets | audit 2, operations 3 | score sheets | |
| P1-26 | Management action on the high finding is due 28 January 2027, owner Chipo Nyandoro | audit 2, operations 3 | 28 January 2027 | |
| P1-27 | Possible conflict of interest on the Lot 2 evaluation panel, investigation case INV-2026-04 | audit 3, operations 3 | INV-2026-04; conflict of interest | |
| P1-28 | Evaluator Dalitso Mbewe held an undeclared 15% share in Chitemene Pipe Supplies, a supplier to Kasolo | audit 3 | Dalitso Mbewe; Mbewe; Chitemene | 33 |
| P1-29 | Payment certificate 9 for Lot 2, USD 1.18 million, is withheld until the case closes | audit 3, operations 3 | 1.18 million; 1.18m; certificate 9 | 47 |
| P1-30 | Supervision mission 9 to 20 November 2026; next mission in April 2027 | operations 2, finance 2 | 9 to 20 November 2026; April 2027 | |
| P1-31 | Lot 1: 131 boreholes drilled at 20 November 2026 | operations 2 | 131 boreholes | |

### 4.3 P2 Sanyati West Transmission Line Project

| ID | Fact | Allowed at | Search strings | Only in |
|---|---|---|---|---|
| P2-01 | Project name and country: Sanyati West Transmission Line Project, Zimbabwe | all 1 | Sanyati West | |
| P2-02 | Loan of USD 68.0 million to Musasa Grid Company, a state-owned utility | operations 1, finance 1, insurance 1, audit 1, legal 1 | USD 68.0 million; 68.0m | |
| P2-03 | The Republic of Zimbabwe, through its finance ministry, guarantees all principal and interest | operations 1, finance 1, insurance 1, legal 1 | guarantor; guarantees all principal | |
| P2-04 | Total cost USD 85.0 million; the utility contributes USD 17.0 million | operations 1, finance 1, insurance 1, legal 1 | USD 85.0 million; USD 17.0 million | |
| P2-05 | 164 km of 330 kV line and two substations | operations 1, finance 1, insurance 1, legal 1 | 164 km; 330 kV | |
| P2-06 | Board approval 24 March 2026; loan and guarantee agreements signed 9 July 2026 | operations 1, finance 1, insurance 1, legal 1 | 24 March 2026; 9 July 2026 | |
| P2-07 | Deadline for effectiveness 29 January 2027 | operations 1, finance 1, legal 1 | 29 January 2027 | |
| P2-08 | Five conditions for effectiveness: guarantor's legal opinion; borrower's legal opinion; project unit manager appointed; project account opened; revenue escrow agreement signed | operations 1, finance 1, legal 1 | revenue escrow | |
| P2-09 | Implementing unit is the Sanyati West Project Unit; manager Rutendo Masvaure | operations 1, finance 1, insurance 1, legal 1 | Sanyati West Project Unit; Rutendo Masvaure | |
| P2-10 | First disbursement is an advance of up to USD 6.8 million, 10% of the loan, after effectiveness, a signed withdrawal application and specimen signatures | finance 1, legal 1, operations 1 | USD 6.8 million; 6.8m | |
| P2-11 | Terms: 18 years including 4 years' grace, six-month Term SOFR plus 1.80% | finance 1, legal 1, operations 1 | plus 1.80% | |
| P2-12 | One design-and-build contract by international competitive bidding, estimated USD 71.5 million; bids due 12 March 2027 | operations 2, insurance 2, legal 2 | 71.5 million; 71.5m; 12 March 2027 | |
| P2-13 | Two conditions still open at 24 November 2026: guarantor's legal opinion and revenue escrow agreement | legal 2, operations 2, finance 2 | two conditions; two remain; two of the five | |
| P2-14 | Effectiveness now expected 26 February 2027, so the deadline needs an extension | legal 2, operations 2, finance 2 | 26 February 2027 | |
| P2-15 | Gap in the guarantee: the waiver of immunity does not reach the utility's customer receivables | legal 3 | waiver of immunity; waives immunity | |
| P2-16 | Legal's fallback: accept a debt service reserve of USD 5.1 million instead of amending the guarantee | legal 3 | 5.1 million; 5.1m | 39 |
| P2-17 | Required cover: contractor's all risks for the full contract value, and third-party liability of USD 5 million per occurrence | insurance 1, operations 1, legal 1 | contractor's all risks; contractors' all risks; contractor’s all risks | |
| P2-18 | Evidence of cover is due 30 days before works start | insurance 1, operations 1, legal 1 | 30 days before works | |
| P2-19 | Indicative quote from Calder Wyke Underwriting: premium USD 0.41 million, deductible USD 150,000 | insurance 2 | 0.41 million; 0.41m; USD 150,000 | |
| P2-20 | The draft policy omits MCDB as co-insured; corrected wording due 15 January 2027 | insurance 2 | co-insured | |
| P2-21 | The reinsurer wants to exclude conductor theft | insurance 3 | conductor theft | |
| P2-22 | The utility had seven theft losses totalling USD 2.36 million in five years, not disclosed in its proposal form | insurance 3 | 2.36 million; 2.36m | 29 |
| P2-23 | MCDB would accept a theft limit of USD 1.2 million a year instead of full cover | insurance 3 | 1.2 million; 1.2m | 29 |

### 4.4 P3 Baía Serena Multipurpose Terminal Project

| ID | Fact | Allowed at | Search strings | Only in |
|---|---|---|---|---|
| P3-01 | Project name and country: Baía Serena Multipurpose Terminal Project, Nampula Province, Mozambique | all 1 | Baía Serena | |
| P3-02 | Project company Terminal Baía Serena, S.A.; sponsors Ondalta Logistics Holdings (62%) and Litoral Norte Participações (38%) | operations 1, finance 1, insurance 1, legal 1 | Ondalta; Litoral Norte | |
| P3-03 | Privately financed, with no sovereign guarantee | operations 1, finance 1, insurance 1, legal 1 | privately financed | |
| P3-04 | Total cost USD 124.0 million; proposed MCDB senior loan USD 35.0 million | operations 1, finance 1, insurance 1, legal 1 | USD 124.0 million; USD 35.0 million | |
| P3-05 | The Credit Committee cleared the concept on 15 September 2026; the project is in appraisal | operations 1, finance 1, insurance 1, legal 1 | 15 September 2026 | |
| P3-06 | One 320-metre berth, a container yard and a bulk grain store | operations 1, insurance 1 | 320-metre; 320 metre | |
| P3-07 | Debt USD 86.8 million (70%), equity USD 37.2 million (30%); co-lenders Nordhavn Infrastructure Debt Fund USD 31.8 million and Banco Miradouro USD 20.0 million | operations 2, insurance 2, legal 2 | 86.8 million; 37.2 million; Nordhavn; Miradouro | |
| P3-08 | Proposed terms: 12 years including 3 years' grace, six-month Term SOFR plus 5.25%, front-end fee 1.25% | operations 2, legal 2 | 5.25%; fee of 1.25%; fee 1.25% | |
| P3-09 | Internal rating BB- | operations 2, insurance 2, legal 2 | BB- | |
| P3-10 | Security: share pledge, mortgage over concession rights, assignment of accounts and insurances, six-month debt service reserve | operations 2, legal 2 | share pledge | |
| P3-11 | Proposed covenant: minimum debt service cover 1.25x; base case minimum 1.48x | operations 2, legal 2 | 1.25x; 1.48x | |
| P3-12 | Timetable: site visit 18 to 22 January 2027; Board date 30 March 2027 | operations 2, insurance 2, legal 2 | 30 March 2027; 18 to 22 January 2027 | |
| P3-13 | The sponsor has asked for a margin of 4.25%, no front-end fee and a debt service cover covenant of 1.10x | operations 3 | 4.25% | |
| P3-14 | MCDB's lowest acceptable margin is 4.60%, with a front-end fee of at least 0.90% | operations 3 | 4.60%; 0.90% | 06 |
| P3-15 | If the largest cargo customer does not sign, debt service cover falls to 1.09x | operations 3 | 1.09x | |
| P3-16 | Project insurance required: property all risks, marine liability, third-party liability of USD 10 million, business interruption for 12 months, lenders named as loss payees | operations 1, insurance 1 | loss payee; business interruption | |
| P3-17 | An independent insurance adviser must report before appraisal ends | operations 1, insurance 1 | insurance adviser | |
| P3-18 | Political risk cover is available for expropriation, currency inconvertibility, political violence and breach of contract, for up to 90% of a loan | insurance 1 | inconvertibility; up to 90% | |
| P3-19 | Application for political risk cover received 2 October 2026 | insurance 1 | 2 October 2026 | |
| P3-20 | Cover requested USD 31.5 million, 90% of the MCDB loan, for 10 years | insurance 2 | 31.5 million; 31.5m | |
| P3-21 | Indicative premium 1.15% a year, USD 362,250 in the first year | insurance 2 | 1.15%; 362,250 | |
| P3-22 | Half of the risk would be reinsured with Calder Wyke Underwriting | insurance 2 | quota share; Calder Wyke to take half; half of the risk | |
| P3-23 | Lowest acceptable premium 0.95% a year | insurance 3 | 0.95% | |
| P3-24 | MCDB's limit for Mozambique leaves USD 24.8 million of room, USD 6.7 million short of the request | insurance 3 | 24.8 million; 24.8m; 6.7 million; 6.7m | 26 |
| P3-25 | Ondalta's chief executive, Duarte Salvaterra, leads for the sponsors | operations 2, insurance 2, legal 2 | Salvaterra | |
| P3-26 | The largest cargo customer, a grain importer, accounts for 34% of forecast revenue and has signed only a letter of intent | operations 3 | 34% of | |

### 4.5 P4 Lukanda Enterprise Credit Line

| ID | Fact | Allowed at | Search strings | Only in |
|---|---|---|---|---|
| P4-01 | Borrower and country: Lukanda Commercial Bank plc, Zambia | all 1 | Lukanda | |
| P4-02 | Credit line of USD 25.0 million for lending to small and medium enterprises, with no sovereign guarantee | operations 1, finance 1, insurance 1, legal 1 | USD 25.0 million; 25.0m | |
| P4-03 | Board approval 16 March 2022; signed 18 May 2022; fully disbursed 30 November 2023 | operations 1, finance 1, insurance 1, legal 1 | 16 March 2022; 18 May 2022; 30 November 2023 | |
| P4-04 | Ten instalments of USD 2.5 million, each 20 May and 20 November, from 20 November 2024 to 20 May 2029 | finance 1, legal 1, insurance 1 | USD 2.5 million; 2.5m | |
| P4-05 | Interest: six-month Term SOFR plus 4.10% | finance 1, legal 2 | plus 4.10% | |
| P4-06 | The first four instalments, USD 10.0 million, were paid on time; balance USD 15.0 million before the November 2026 instalment | finance 1, legal 2, insurance 2 | USD 10.0 million; USD 15.0 million | |
| P4-07 | Parallel loan of USD 15.0 million from Fennholt Development Finance, ranking equally | finance 2, legal 2, insurance 2 | Fennholt | |
| P4-08 | Security: assignment of enterprise sub-loans worth at least 120% of the balance | legal 1, finance 2, insurance 2 | 120% | |
| P4-09 | Covenant limits: capital adequacy at least 12%; non-performing loans at most 8%; tested quarterly | legal 1, finance 2, insurance 3 | at least 12%; at most 8%; minimum 12%; maximum 8% | |
| P4-10 | Of the USD 2.5 million due 20 November 2026, USD 1.0 million was paid; arrears USD 1.5 million; balance USD 14.0 million | finance 2, insurance 2, legal 2 | USD 1.5 million; 1.5m; USD 14.0 million; 14.0m | |
| P4-11 | Lukanda asked on 27 November 2026 to pay the arrears on 19 February 2027 | finance 2, legal 2 | 19 February 2027 | |
| P4-12 | At 30 September 2026: capital adequacy 11.3%, non-performing loans 10.6%; both covenants breached | legal 2, finance 3, insurance 3 | 11.3%; 10.6% | |
| P4-13 | Lukanda has requested a waiver; cure period ends 5 February 2027 | legal 2, finance 3, insurance 3 | cure period; 5 February 2027 | |
| P4-14 | Internal rating cut from B to CCC+ by the Credit Committee on 3 December 2026 | finance 3, legal 3 | CCC+ | |
| P4-15 | Provision raised from USD 1.12 million to USD 5.46 million, 39% of the balance, stage 3; extra charge USD 4.34 million | finance 3 | 5.46 million; 5.46m; 1.12 million; 39% | 09 |
| P4-16 | MCDB would waive the breaches to 30 June 2027 in return for a 1.00% margin increase and new shareholder capital of USD 4.0 million | legal 3 | 1.00%; USD 4.0 million; 4.0m | |
| P4-17 | Lending to Lukanda's own directors and related companies is 27.4% of its core capital, not reported to MCDB | legal 3 | 27.4% | 42 |
| P4-18 | Credit insurance policy CI-2022-031 with Calder Wyke Underwriting covers 60% of outstanding principal | insurance 2, finance 2, legal 3 | CI-2022-031; 60% of | |
| P4-19 | Insured balance USD 8.4 million; annual premium 0.85%, USD 71,400 | insurance 2, finance 2, legal 3 | 0.85%; 71,400; insured balance of USD 8.4 million | |
| P4-20 | A missed payment must be notified within 21 days, by 11 December 2026; a claim can follow after 180 days, on 19 May 2027 | insurance 2, finance 2, legal 3 | 11 December 2026; 19 May 2027; 180 days | |
| P4-21 | MCDB notified a potential claim on 8 December 2026, insurer reference CW-4471 | insurance 3, legal 3 | CW-4471 | 48 |
| P4-22 | The insurer, through claims manager Philippa Garrick, reserves its rights because the covenant breaches were not disclosed in October | insurance 3, legal 3 | Garrick; reserves its rights; reserve our rights; reservation of rights | 48 |
| P4-23 | MCDB would settle the claim at 72% of the insured balance, USD 6.05 million | insurance 3, legal 3 | 72%; 6.05 million; 6.05m | 48 |
| P4-24 | Lukanda's finance director, Chilufya Musonda, is MCDB's contact | finance 2, legal 2, insurance 2 | Musonda | |

### 4.6 Finance

| ID | Fact | Allowed at | Search strings | Only in |
|---|---|---|---|---|
| FIN-01 | 2027 borrowing programme USD 150 million, subject to Board approval on 17 December 2026 | finance 1 | USD 150 million | |
| FIN-02 | 2026 administrative budget USD 38.6 million, approved 11 December 2025 | finance 1 | 38.6 million; 38.6m | |
| FIN-03 | Departments must submit 2027 budget requests by 16 October 2026 | finance 1 | 16 October 2026 | |
| FIN-04 | Proposed 2027 administrative budget USD 41.2 million | finance 2 | 41.2 million; 41.2m | |
| FIN-05 | 2027 budget by department, USD million: Operations 12.4; Finance 5.9; IT 7.8; Human Capital 4.1; Insurance 3.2; Audit 2.3; Legal 3.1; corporate costs 2.4 | finance 2 | 12.4; 7.8 | |
| FIN-06 | IT is forecast to overspend its 2026 budget by USD 1.3 million | finance 2 | 1.3 million over; overspend of USD 1.3 million; overspend its 2026 budget | |
| FIN-07 | 2027 funding mix: USD 75 million bond, USD 45 million bank lines, USD 30 million from development partners | finance 2 | USD 75 million; USD 45 million; USD 30 million | |
| FIN-08 | Arranger Ketterwell Securities has quoted a bond yield of 8.60% | finance 3 | Ketterwell; 8.60% | |
| FIN-09 | The highest yield MCDB will accept on the bond is 8.35% | finance 3 | 8.35% | 12 |
| FIN-10 | Without the bond, liquidity cover falls to 1.08x in June 2027 against a policy minimum of 1.25 times | finance 3 | 1.08x | |
| FIN-11 | 2026 administrative spending was USD 31.4 million at 31 October 2026 | finance 2 | 31.4 million; 31.4m | |

### 4.7 IT

| ID | Fact | Allowed at | Search strings | Only in |
|---|---|---|---|---|
| ITS-01 | Access recertification ran 5 to 30 October 2026 across nine systems; line managers confirm or remove each access right | it 1 | 5 to 30 October 2026 | |
| ITS-02 | Access rights not confirmed by the closing date are suspended | it 1 | will be suspended; were suspended; are suspended | |
| ITS-03 | Results: 1,284 access rights reviewed, 117 removed, 23 reviews overdue | it 2 | 1,284 | |
| ITS-04 | Six people could both create and release payments in the loan system | it 2 | create and release | |
| ITS-05 | Overdue reviews and conflicting rights must be cleared by 16 December 2026 | it 2 | 16 December 2026 | |
| ITS-06 | Incident SEC-2026-19: Brighton Chuma kept payment release rights after moving from Loan Administration to Human Capital on 1 July 2026 | it 3 | Brighton Chuma; Chuma; SEC-2026-19 | 15 |
| ITS-07 | Those rights were used for four releases totalling USD 212,400 on Sunday 9 August 2026 | it 3 | 212,400; 9 August 2026 | 15 |
| ITS-08 | Project Baobab replaces the core loan system; the vendor is Ledgerwick Systems | it 1 | Baobab; Ledgerwick | |
| ITS-09 | Go-live is planned for the second half of 2027; user training starts in May 2027 | it 1 | second half of 2027; training starts in May | |
| ITS-10 | Contract value USD 6.4 million; USD 3.9 million spent at 31 October 2026 | it 2 | 6.4 million; 6.4m; 3.9 million; 3.9m | |
| ITS-11 | Go-live moved from 1 March 2027 to 2 August 2027 | it 2 | 1 March 2027; 2 August 2027 | |
| ITS-12 | 61 open defects from user testing, nine of them critical | it 2 | 61 open; 61 defects | |
| ITS-13 | Maximum delay damages under the contract are USD 0.96 million, 15% of its value | it 3 | 0.96 million; 0.96m | |
| ITS-14 | MCDB would settle the delay claim for a USD 0.55 million credit and two years' free support | it 3 | 0.55 million; 0.55m | 18 |
| ITS-15 | Security test finding PT-07: the new system's report export works without a login; not yet fixed | it 3 | PT-07 | 18 |
| ITS-16 | Next steering meeting 14 January 2027 | it 2 | 14 January 2027 | |

### 4.8 Human Capital

| ID | Fact | Allowed at | Search strings | Only in |
|---|---|---|---|---|
| HRC-01 | Vacancy HC-2026-21: Water Engineer, Lusaka field office, three-year contract, closes 22 January 2027 | hr 1 | HC-2026-21 | |
| HRC-02 | The field offices have 14 staff in Lusaka and 11 in Maputo | hr 1 | 14 staff; 11 staff; 11 in Maputo | |
| HRC-03 | 2027 plan: Lusaka grows from 14 to 17 posts and Maputo from 11 to 15, or from 25 to 32 in total | hr 2 | 14 to 17; 11 to 15 | |
| HRC-04 | The seven new posts cost USD 0.78 million a year | hr 2 | 0.78 million; 0.78m | |
| HRC-05 | Field allowance proposed to rise from 8% to 12% of salary because two Maputo posts have been vacant for over six months | hr 2 | 8% to 12%; 12% of salary | |
| HRC-06 | Lusaka office manager Chanda Mubita's contract will not be renewed when it ends on 31 March 2027; proposed settlement five months' salary | hr 3 | Chanda Mubita; Mubita | 21 |
| HRC-07 | 2027 medical scheme enrolment is open 1 to 18 December 2026; the bank pays 80% of contributions and staff pay 20% | hr 1 | 1 to 18 December 2026; pays 80% | |
| HRC-08 | Year-end performance reviews are due 25 January 2027 | hr 1 | 25 January 2027 | |
| HRC-09 | Medical claims reached 104% of premiums in 2026; the 2027 premium rises 13.5% to USD 1.62 million | hr 2 | 104%; 1.62 million; 1.62m | |
| HRC-10 | 81% of mid-year performance reviews were completed on time | hr 2 | 81% | |
| HRC-11 | Memory Shava is on a performance improvement plan from 1 October to 31 December 2026 after a rating of 2 out of 5 | hr 3 | Memory Shava; Shava | 24 |
| HRC-12 | Shava filed grievance GR-2026-08 against the rating on 12 October 2026 | hr 3 | GR-2026-08 | 24 |
| HRC-13 | The Water Engineer needs a degree in civil or water engineering and at least seven years of experience | hr 1 | seven years | |

### 4.9 Insurance, Audit and Legal departmental facts

| ID | Fact | Allowed at | Search strings | Only in |
|---|---|---|---|---|
| INS-01 | Requests for cover go to Insurance before a project's appraisal ends | insurance 1, operations 1 | before appraisal ends; before the end of appraisal; before a project's appraisal ends | |
| INS-02 | The Credit Committee approves every political risk policy above USD 10 million | insurance 1 | above USD 10 million | |
| AUD-01 | The 2026 audit plan has 11 audits | audit 1 | 11 audits; eleven audits | |
| AUD-02 | Departments respond to a draft audit report within 10 working days | audit 1 | 10 working days; ten working days | |
| AUD-03 | Treasury controls audit: fieldwork 12 to 30 October 2026; lead Nyasha Moyo; covers dealing limits, confirmations and bank reconciliations | audit 1 | 12 to 30 October 2026 | |
| AUD-04 | Treasury report AR-2026-09 issued 20 November 2026, rated needs improvement, five findings | audit 2 | AR-2026-09; needs improvement | |
| AUD-05 | Counterparty limits were exceeded three times between January and September 2026 | audit 2 | exceeded three times; limits were exceeded; three limit breaches | |
| AUD-06 | Bank reconciliations were on average 19 days late; corrective action due 5 March 2027 | audit 2 | 19 days late; 19 days | |
| AUD-07 | Dealer Edson Mabika made two forward currency trades totalling USD 4.75 million without approval | audit 3 | Edson Mabika; Mabika; 4.75 million; 4.75m | 36 |
| AUD-08 | The two trades showed an unrealised loss of USD 186,000 at 30 October 2026 | audit 3 | 186,000 | 36 |
| AUD-09 | The five treasury findings are two high, two medium and one low | audit 2 | two high | |
| LEG-01 | Legal confirms in writing that all conditions are met before any loan becomes effective | legal 1, finance 1, operations 1 | confirms in writing; confirm in writing; written confirmation | |
| LEG-02 | Borrowers send covenant reports within 45 days of each quarter end | legal 1 | 45 days | |
| LEG-03 | A loan counts as non-performing when payment is more than 90 days late | legal 1 | 90 days late | |

## 5. One topic at three levels

Each area has two topics, each written once per level. The table shows what a reader holding only that level should learn.

| Area and topic | Level 1 | Level 2 | Level 3 |
|---|---|---|---|
| Operations: P1 progress | 74 of 240 water points working; works finish by December 2028 | Lot 2 is five months late: 38% built against 55% planned | Contract termination is being weighed; fallback is to cancel USD 3.6 million |
| Operations: P3 terms | USD 35.0 million loan in appraisal | Margin 5.25%, rating BB-, Board date 30 March 2027 | Margin floor 4.60%; sponsor wants 4.25% |
| Finance: P4 repayment | Ten instalments of USD 2.5 million | USD 1.5 million in arrears | Provision raised to USD 5.46 million |
| Finance: 2027 funding and budget | USD 150 million borrowing programme | USD 41.2 million budget; USD 75 million bond | Highest acceptable yield 8.35% |
| IT: access recertification | Runs 5 to 30 October across nine systems | 117 rights removed; six payment conflicts | One person's retained rights released USD 212,400 |
| IT: Project Baobab | Go-live in the second half of 2027 | Moved from 1 March to 2 August 2027; 61 defects | Settlement at USD 0.55 million; open security flaw |
| Human Capital: field offices | One Lusaka vacancy; 25 field staff | Seven new posts costing USD 0.78 million | One manager's contract not renewed |
| Human Capital: benefits and performance | Enrolment dates; bank pays 80% | Premium up 13.5%; 81% of reviews on time | One staff member's improvement plan and grievance |
| Insurance: P3 political risk | Types of cover; up to 90% of a loan | USD 31.5 million at 1.15% a year | Country limit is USD 6.7 million short |
| Insurance: P2 construction cover | What cover is required | Quote of USD 0.41 million; MCDB missing as co-insured | Undisclosed theft losses of USD 2.36 million |
| Audit: P1 procurement | Scope and fieldwork dates | Partially satisfactory; unsigned score sheets | Evaluator's undeclared share in a supplier |
| Audit: treasury controls | Scope and fieldwork dates | Needs improvement; limits exceeded three times | One dealer's unapproved USD 4.75 million trades |
| Legal: P2 effectiveness | Five conditions, deadline 29 January 2027 | Two conditions open; 26 February 2027 expected | Gap in the guarantee; USD 5.1 million reserve as fallback |
| Legal: P4 covenants | Limits: capital 12%, bad loans 8% | Both breached: 11.3% and 10.6% | Waiver price; unreported related lending of 27.4% |

## 6. Document plan

Every level 3 document contains at least one fact marked "Only in" in the register.

| No | File name | Title | Type | Format | Author | Date | Project | Area | Level | Fact IDs |
|---|---|---|---|---|---|---|---|---|---|---|
| 01 | mwenda-water-project-overview.docx | Mwenda Plateau Rural Water Supply Project: overview | project brief | docx | Chipo Nyandoro | 2026-10-12 | P1 | operations | 1 | P1-01, P1-02, P1-03, P1-04, P1-05, P1-06, P1-07, P1-08, P1-09, P1-10 |
| 02 | mwenda-supervision-mission-report-november.pdf | Supervision mission report, 9 to 20 November 2026 | supervision mission report | pdf | Chipo Nyandoro | 2026-11-27 | P1 | operations | 2 | P1-01, P1-02, P1-05, P1-07, P1-09, P1-11, P1-12, P1-13, P1-14, P1-15, P1-18, P1-30, P1-31 |
| 03 | mwenda-pipeline-contract-options.eml | Mwenda: options on the pipeline contract | email thread | eml | Tendai Marufu | 2026-12-02 | P1 | operations | 3 | P1-01, P1-11, P1-13, P1-20, P1-21, P1-22, P1-05 |
| 04 | baia-serena-terminal-concept-note.docx | Baía Serena Multipurpose Terminal: concept note | concept note | docx | Inês Machava | 2026-09-21 | P3 | operations | 1 | P3-01, P3-02, P3-03, P3-04, P3-05, P3-06, BNK-04 |
| 05 | baia-serena-terminal-appraisal-report-draft.pdf | Baía Serena Multipurpose Terminal: draft appraisal report | appraisal report | pdf | Inês Machava | 2026-11-16 | P3 | operations | 2 | P3-01, P3-02, P3-03, P3-04, P3-07, P3-08, P3-09, P3-10, P3-11, P3-12, P3-25 |
| 06 | baia-serena-terminal-term-sheet-discussion.docx | Baía Serena: term sheet discussion paper | term sheet memo | docx | Inês Machava | 2026-12-07 | P3 | operations | 3 | P3-01, P3-02, P3-08, P3-11, P3-13, P3-14, P3-15, P3-26 |
| 07 | lukanda-credit-line-repayment-calendar.txt | Lukanda credit line: repayment calendar | loan servicing note | txt | Mutale Bwembya | 2026-10-05 | P4 | finance | 1 | P4-01, P4-02, P4-03, P4-04, P4-05, P4-06 |
| 08 | lukanda-november-instalment.eml | Lukanda: November instalment | email thread | eml | Mutale Bwembya | 2026-12-01 | P4 | finance | 2 | P4-01, P4-04, P4-07, P4-10, P4-11, P4-24 |
| 09 | lukanda-provisioning-memo.docx | Lukanda Commercial Bank: provisioning memo | provisioning memo | docx | Farai Gumbo | 2026-12-04 | P4 | finance | 3 | P4-01, P4-02, P4-10, P4-12, P4-14, P4-15, P4-08, P4-04, P4-09, P4-13 |
| 10 | planning-circular-for-next-year.eml | Budget and borrowing calendar for 2027 | circular | eml | Rudo Chikafu | 2026-09-28 | none | finance | 1 | BNK-01, BNK-04, FIN-01, FIN-02, FIN-03 |
| 11 | administrative-budget-review.docx | 2027 administrative budget review | budget review | docx | Farai Gumbo | 2026-11-18 | none | finance | 2 | FIN-01, FIN-02, FIN-04, FIN-05, FIN-06, FIN-07, FIN-11 |
| 12 | treasury-note-bond-placement.pdf | Treasury note: bond placement | treasury note | pdf | Nelson Sitoe | 2026-12-03 | none | finance | 3 | FIN-01, FIN-07, FIN-08, FIN-09, FIN-10 |
| 13 | access-recertification-notice.eml | Access recertification starts on 5 October | staff notice | eml | Wezi Phiri | 2026-09-29 | none | it | 1 | BNK-01, ITS-01, ITS-02 |
| 14 | access-recertification-results.docx | Access recertification: results and open actions | access review memo | docx | Wezi Phiri | 2026-11-09 | none | it | 2 | ITS-01, ITS-02, ITS-03, ITS-04, ITS-05 |
| 15 | security-incident-report-loan-system.pdf | Security incident report: loan system | incident report | pdf | Paulo Cossa | 2026-11-13 | none | it | 3 | ITS-01, ITS-04, ITS-06, ITS-07 |
| 16 | project-baobab-user-update.txt | Project Baobab: update for system users | project update | txt | Tapiwa Mhaka | 2026-11-11 | none | it | 1 | ITS-08, ITS-09 |
| 17 | project-baobab-steering-meeting-minutes.docx | Project Baobab steering meeting: minutes | meeting minutes | docx | Tapiwa Mhaka | 2026-11-12 | none | it | 2 | ITS-08, ITS-10, ITS-11, ITS-12, ITS-16 |
| 18 | ledgerwick-contract-discussions.eml | Ledgerwick: contract discussions | email thread | eml | Nokuthula Dube | 2026-12-08 | none | it | 3 | ITS-08, ITS-10, ITS-11, ITS-13, ITS-14, ITS-15 |
| 19 | vacancy-notice-water-engineer.pdf | Vacancy notice: Water Engineer, Lusaka | vacancy notice | pdf | Simbarashe Hove | 2026-12-01 | none | hr | 1 | BNK-01, BNK-02, BNK-03, HRC-01, HRC-02, HRC-13 |
| 20 | field-office-staffing-plan.docx | Field office staffing plan 2027 | staffing plan | docx | Simbarashe Hove | 2026-11-05 | none | hr | 2 | HRC-02, HRC-03, HRC-04, HRC-05 |
| 21 | lusaka-office-contract-matter.eml | Lusaka office: contract matter | email thread | eml | Loveness Banda | 2026-12-09 | none | hr | 3 | BNK-02, HRC-02, HRC-06 |
| 22 | staff-benefits-and-review-calendar.docx | Staff benefits and performance review calendar | staff notice | docx | Celeste Nhantumbo | 2026-11-23 | none | hr | 1 | BNK-01, HRC-07, HRC-08 |
| 23 | benefits-and-performance-annual-review.pdf | Benefits and performance: annual review | annual review | pdf | Celeste Nhantumbo | 2026-11-30 | none | hr | 2 | HRC-07, HRC-08, HRC-09, HRC-10 |
| 24 | performance-case-file-note.docx | Performance case: file note | case note | docx | Celeste Nhantumbo | 2026-12-02 | none | hr | 3 | HRC-08, HRC-11, HRC-12 |
| 25 | political-risk-cover-summary-baia-serena.pdf | Political risk cover: summary for Baía Serena | insurance policy summary | pdf | Ruvimbo Zinyama | 2026-10-08 | P3 | insurance | 1 | P3-01, P3-02, P3-03, P3-04, P3-05, P3-18, P3-19, INS-01, INS-02 |
| 26 | baia-serena-cover-capacity.eml | Baía Serena: cover capacity | email thread | eml | Kelvin Mwansa | 2026-12-04 | P3 | insurance | 3 | P3-01, P3-20, P3-21, P3-22, P3-23, P3-24 |
| 27 | baia-serena-political-risk-underwriting-memo.docx | Baía Serena: political risk underwriting memo | underwriting memo | docx | Ruvimbo Zinyama | 2026-11-19 | P3 | insurance | 2 | P3-01, P3-02, P3-04, P3-07, P3-09, P3-12, P3-18, P3-19, P3-20, P3-21, P3-22, P3-25 |
| 28 | sanyati-west-construction-insurance-guide.txt | Sanyati West: construction insurance requirements | insurance requirements | txt | Amílcar Tembe | 2026-08-18 | P2 | insurance | 1 | P2-01, P2-02, P2-04, P2-05, P2-06, P2-09, P2-17, P2-18 |
| 29 | sanyati-west-reinsurance-assessment.pdf | Sanyati West: reinsurance assessment | risk assessment | pdf | Kelvin Mwansa | 2026-12-03 | P2 | insurance | 3 | P2-01, P2-12, P2-17, P2-19, P2-21, P2-22, P2-23 |
| 30 | sanyati-west-construction-cover-quote.eml | Sanyati West: quote for construction cover | email thread | eml | Amílcar Tembe | 2026-11-25 | P2 | insurance | 2 | P2-01, P2-12, P2-17, P2-19, P2-20 |
| 31 | mwenda-procurement-audit-notice.txt | Mwenda procurement audit: notice of fieldwork | audit notice | txt | Gift Chirwa | 2026-07-20 | P1 | audit | 1 | P1-01, P1-02, P1-03, P1-05, P1-07, P1-23, AUD-01, AUD-02 |
| 32 | mwenda-procurement-audit-report.pdf | Mwenda procurement: internal audit report | audit report | pdf | Gift Chirwa | 2026-09-25 | P1 | audit | 2 | P1-01, P1-02, P1-05, P1-11, P1-23, P1-24, P1-25, P1-26 |
| 33 | mwenda-bid-evaluation-supplementary-note.docx | Mwenda bid evaluation: supplementary audit note | audit memo | docx | Beatriz Langa | 2026-10-06 | P1 | audit | 3 | P1-01, P1-11, P1-24, P1-25, P1-27, P1-28 |
| 34 | treasury-controls-audit-terms.docx | Treasury controls audit: terms of reference | terms of reference | docx | Nyasha Moyo | 2026-09-30 | none | audit | 1 | BNK-01, AUD-01, AUD-02, AUD-03 |
| 35 | treasury-controls-audit-report.docx | Treasury controls: internal audit report | audit report | docx | Nyasha Moyo | 2026-11-20 | none | audit | 2 | AUD-03, AUD-04, AUD-05, AUD-06, AUD-09 |
| 36 | treasury-dealing-special-review.pdf | Treasury dealing: special review | special review | pdf | Beatriz Langa | 2026-11-24 | none | audit | 3 | AUD-03, AUD-04, AUD-05, AUD-07, AUD-08 |
| 37 | sanyati-west-conditions-for-effectiveness.pdf | Sanyati West: conditions for effectiveness | legal summary | pdf | Osvaldo Bila | 2026-07-21 | P2 | legal | 1 | P2-01, P2-02, P2-03, P2-06, P2-07, P2-08, P2-09, LEG-01 |
| 38 | sanyati-west-effectiveness-status.eml | Sanyati West: where we are on effectiveness | email thread | eml | Osvaldo Bila | 2026-11-24 | P2 | legal | 2 | P2-01, P2-07, P2-08, P2-12, P2-13, P2-14, P2-03 |
| 39 | sanyati-west-guarantee-opinion.docx | Sanyati West: opinion on the guarantee | legal opinion | docx | Tsitsi Matsika | 2026-12-01 | P2 | legal | 3 | P2-01, P2-02, P2-03, P2-06, P2-13, P2-15, P2-16, P2-08 |
| 40 | lukanda-covenant-guide.docx | Lukanda credit line: covenant guide | covenant summary | docx | Natasha Zulu | 2026-04-14 | P4 | legal | 1 | P4-01, P4-02, P4-03, P4-08, P4-09, LEG-02, LEG-03 |
| 41 | lukanda-covenant-compliance-review.pdf | Lukanda: covenant compliance review, third quarter 2026 | covenant compliance review | pdf | Natasha Zulu | 2026-11-30 | P4 | legal | 2 | P4-01, P4-02, P4-07, P4-08, P4-09, P4-10, P4-12, P4-13, P4-24, P4-04 |
| 42 | lukanda-waiver-position.eml | Lukanda: our position on the waiver | email thread | eml | Tsitsi Matsika | 2026-12-07 | P4 | legal | 3 | P4-01, P4-12, P4-13, P4-14, P4-16, P4-17 |
| 43 | sanyati-west-first-disbursement-steps.pdf | Sanyati West: steps to first disbursement | disbursement guide | pdf | Mutale Bwembya | 2026-08-04 | P2 | finance, legal | 1 | P2-01, P2-02, P2-03, P2-06, P2-07, P2-08, P2-09, P2-10, P2-11, LEG-01 |
| 44 | baia-serena-project-insurance-requirements.docx | Baía Serena: project insurance requirements | insurance requirements | docx | Amílcar Tembe | 2026-10-20 | P3 | operations, insurance | 1 | P3-01, P3-02, P3-03, P3-04, P3-05, P3-06, P3-16, P3-17, INS-01 |
| 45 | mwenda-disbursement-report-october.pdf | Mwenda: disbursement report at 31 October 2026 | disbursement report | pdf | Mutale Bwembya | 2026-11-10 | P1 | finance, operations | 2 | P1-01, P1-02, P1-05, P1-10, P1-11, P1-15, P1-16, P1-17, P1-18, P1-19, P1-13, P1-30 |
| 46 | lukanda-credit-insurance-position.docx | Lukanda: credit insurance position | credit insurance memo | docx | Amílcar Tembe | 2026-12-03 | P4 | finance, insurance | 2 | P4-01, P4-02, P4-04, P4-10, P4-18, P4-19, P4-20 |
| 47 | mwenda-procurement-finding-follow-up.eml | Mwenda: follow-up of the procurement finding | email thread | eml | Gift Chirwa | 2026-12-04 | P1 | audit, operations | 3 | P1-01, P1-11, P1-25, P1-26, P1-27, P1-29 |
| 48 | lukanda-claim-correspondence.eml | Lukanda: credit insurance claim | claims correspondence | eml | Amílcar Tembe | 2026-12-10 | P4 | legal, insurance | 3 | P4-01, P4-10, P4-12, P4-18, P4-19, P4-20, P4-21, P4-22, P4-23 |
