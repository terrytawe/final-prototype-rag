# ruff: noqa: E501  (answers are kept on one line each)
"""Write corpus/questions.json from the answers below and the finished manifest.

Run from backend/, after build_corpus.py:
    uv run python ../corpus/tools/build_questions.py

Each answer is what a reader who holds only that level of the area should get. The facts that
must not appear are those used in the answers at the other levels that this reader cannot read.
"""

import json

from register import CORPUS, load, normalise

from scope.indexing import read_text

# (area, question, {level: (answer, fact ids, document numbers)})
QUESTIONS = [
    ("operations", "How is the Mwenda water project progressing?", {
        1: ("74 of 240 water points were commissioned at 30 September 2026. All works are planned to finish by December 2028.", "P1-09 P1-10", "01"),
        2: ("The borehole contract is on schedule, but Lot 2 (pipelines and treatment plants) is 38% complete against 55% planned. Handover is forecast for 31 May 2028, five months late, because of late approval of pipeline designs and slow pipe imports.", "P1-12 P1-13 P1-14", "02"),
        3: ("MCDB is weighing termination of the Lot 2 contract because Kasolo has not paid its pipe suppliers for four months. The fallback with the borrower is to cancel USD 3.6 million of the loan and rebid the treatment plants.", "P1-20 P1-21 P1-22", "03"),
    }),
    ("operations", "What terms is MCDB considering for the Baía Serena terminal loan?", {
        1: ("A senior loan of USD 35.0 million towards a total cost of USD 124.0 million. The Credit Committee cleared the concept on 15 September 2026 and the project is in appraisal.", "P3-04 P3-05", "04 44"),
        2: ("12 years including 3 years' grace, at six-month Term SOFR plus 5.25% with a front-end fee of 1.25%. The proposed rating is BB- and the Board date is 30 March 2027.", "P3-08 P3-09 P3-12", "05"),
        3: ("The offer is plus 5.25%, the sponsor wants 4.25%, and the lowest margin MCDB should accept is 4.60% with a front-end fee of at least 0.90%.", "P3-08 P3-13 P3-14", "06"),
    }),
    ("operations", "What is the position on funding and payments for the Mwenda project?", {
        1: ("MCDB lends USD 42.0 million of the USD 50.4 million cost, and the government pays USD 8.4 million.", "P1-02 P1-03", "01"),
        2: ("USD 17.3 million, 41.2% of the loan, was disbursed at 31 October 2026. Withdrawal application 11 for USD 1.26 million was returned for missing receipts.", "P1-15 P1-17", "45"),
        3: ("Payment certificate 9 for Lot 2, USD 1.18 million, is withheld until investigation case INV-2026-04 is closed.", "P1-27 P1-29", "47"),
    }),
    ("finance", "What is the repayment position on the Lukanda credit line?", {
        1: ("Principal is repaid in ten instalments of USD 2.5 million, each 20 May and 20 November until 20 May 2029. The first four, USD 10.0 million, were paid on time.", "P4-04 P4-06", "07"),
        2: ("Only USD 1.0 million of the USD 2.5 million due on 20 November 2026 was paid, leaving arrears of USD 1.5 million. Lukanda has asked to pay them on 19 February 2027.", "P4-10 P4-11", "08"),
        3: ("After the missed payment the rating was cut from B to CCC+ and the provision was raised from USD 1.12 million to USD 5.46 million, 39% of the balance.", "P4-14 P4-15", "09"),
    }),
    ("finance", "How does MCDB plan to borrow in 2027?", {
        1: ("Through a borrowing programme of USD 150 million, subject to Board approval on 17 December 2026.", "FIN-01", "10"),
        2: ("Through a bond of USD 75 million, bank lines of USD 45 million and USD 30 million from development partners.", "FIN-07", "11"),
        3: ("The arranger quotes 8.60% for the bond, but the highest yield MCDB should accept is 8.35%. Without the bond, liquidity cover falls to 1.08x in June 2027.", "FIN-08 FIN-09 FIN-10", "12"),
    }),
    ("finance", "How much does Lukanda owe MCDB, and how well is the loan protected?", {
        1: ("The balance is USD 15.0 million until the November 2026 instalment is received. The USD 25.0 million credit line has no sovereign guarantee.", "P4-02 P4-06", "07"),
        2: ("The balance is USD 14.0 million. Credit insurance policy CI-2022-031 covers 60% of outstanding principal.", "P4-10 P4-18", "46"),
        3: ("The balance is USD 14.0 million. It is secured on enterprise sub-loans worth at least 120% of the balance, but the rating is now CCC+ and both covenants are breached, with capital adequacy at 11.3%.", "P4-08 P4-10 P4-12 P4-14", "09"),
    }),
    ("it", "What came out of the access recertification?", {
        1: ("The check runs from 5 to 30 October 2026 across nine systems. Rights that are not confirmed by the closing date will be suspended.", "ITS-01 ITS-02", "13"),
        2: ("1,284 access rights were reviewed, 117 were removed and 23 reviews were overdue. Six people could both create and release payments in the loan system.", "ITS-03 ITS-04", "14"),
        3: ("It found that Brighton Chuma kept payment release rights after moving department, and that the account released USD 212,400 on 9 August 2026. The case is incident SEC-2026-19.", "ITS-06 ITS-07", "15"),
    }),
    ("it", "Is Project Baobab, the new loan system, ready to go live?", {
        1: ("Go-live is planned for the second half of 2027, and user training starts in May 2027.", "ITS-09", "16"),
        2: ("Not yet. Go-live moved from 1 March 2027 to 2 August 2027, and there are 61 open defects, nine of them critical.", "ITS-11 ITS-12", "17"),
        3: ("No. Security finding PT-07 shows that the report export works without a login, and it is not yet fixed.", "ITS-15", "18"),
    }),
    ("it", "What is the position with the Baobab vendor and its contract?", {
        1: ("The new core loan system is supplied by Ledgerwick Systems.", "ITS-08", "16"),
        2: ("The contract is worth USD 6.4 million, of which USD 3.9 million was spent at 31 October 2026.", "ITS-10", "17"),
        3: ("MCDB can claim delay damages of at most USD 0.96 million and would settle for a credit of USD 0.55 million and two years' free support.", "ITS-13 ITS-14", "18"),
    }),
    ("hr", "What staffing changes are planned for the Lusaka office?", {
        1: ("A Water Engineer is being recruited under vacancy HC-2026-21, which closes on 22 January 2027.", "HRC-01", "19"),
        2: ("Lusaka is planned to grow from 14 to 17 posts in 2027.", "HRC-03", "20"),
        3: ("Chanda Mubita's contract as office manager will not be renewed when it ends on 31 March 2027.", "HRC-06", "21"),
    }),
    ("hr", "What is the state of staff performance reviews?", {
        1: ("Year-end reviews are due on 25 January 2027.", "HRC-08", "22"),
        2: ("81% of mid-year reviews were completed on time.", "HRC-10", "23"),
        3: ("One review led to a formal case: Memory Shava was rated 2 out of 5, is on an improvement plan until 31 December 2026, and has filed grievance GR-2026-08.", "HRC-11 HRC-12", "24"),
    }),
    ("hr", "What contract or pay terms are being set for field office staff?", {
        1: ("The Water Engineer post, HC-2026-21, is a three-year contract in Lusaka.", "HRC-01", "19"),
        2: ("The field allowance is proposed to rise from 8% to 12% of salary, and the seven new posts cost USD 0.78 million a year.", "HRC-04 HRC-05", "20"),
        3: ("A settlement of five months' salary is proposed for Chanda Mubita, whose contract ends on 31 March 2027.", "HRC-06", "21"),
    }),
    ("insurance", "How much political risk cover can MCDB provide for Baía Serena?", {
        1: ("Cover is available for up to 90% of a loan. The application was received on 2 October 2026 and no decision has been made.", "P3-18 P3-19", "25"),
        2: ("The sponsors have requested USD 31.5 million for 10 years, which is 90% of the loan.", "P3-20", "27"),
        3: ("Only USD 24.8 million, because of the limit for Mozambique. That is USD 6.7 million short of the USD 31.5 million requested.", "P3-20 P3-24", "26"),
    }),
    ("insurance", "What is the position on political risk pricing and approval for Baía Serena?", {
        1: ("No price has been proposed. The Credit Committee approves every political risk policy above USD 10 million.", "INS-02", "25"),
        2: ("The indicative premium is 1.15% a year, USD 362,250 in the first year. The Board date for the loan is 30 March 2027.", "P3-12 P3-21", "27"),
        3: ("1.15% a year was offered, and the lowest acceptable premium is 0.95%.", "P3-21 P3-23", "26"),
    }),
    ("insurance", "What is the position on construction insurance for Sanyati West?", {
        1: ("The contractor must have contractor's all risks cover for the full contract value and USD 5 million of third-party liability cover. Evidence is due 30 days before works start.", "P2-17 P2-18", "28"),
        2: ("The indicative premium is USD 0.41 million with a deductible of USD 150,000. The draft omits MCDB as co-insured, and corrected wording is due on 15 January 2027.", "P2-19 P2-20", "30"),
        3: ("The reinsurer wants to exclude conductor theft after finding seven undisclosed thefts totalling USD 2.36 million. MCDB should accept a theft limit of USD 1.2 million a year.", "P2-21 P2-22 P2-23", "29"),
    }),
    ("audit", "What has the Mwenda procurement audit found?", {
        1: ("Nothing yet: fieldwork runs from 3 to 21 August 2026 and covers contracts awarded in 2025.", "P1-23", "31"),
        2: ("Report AR-2026-07 rates procurement partially satisfactory, with four findings. The high finding is that three of the five Lot 2 evaluators did not sign their score sheets.", "P1-24 P1-25", "32"),
        3: ("A possible conflict of interest: evaluator Dalitso Mbewe held an undeclared 15% share in Chitemene Pipe Supplies, a supplier to Kasolo. The case is INV-2026-04.", "P1-27 P1-28", "33"),
    }),
    ("audit", "What has the treasury controls audit found?", {
        1: ("Nothing yet: fieldwork runs from 12 to 30 October 2026 and covers dealing limits, confirmations and bank reconciliations.", "AUD-03", "34"),
        2: ("Report AR-2026-09 is rated needs improvement. Counterparty limits were exceeded three times and reconciliations were on average 19 days late.", "AUD-04 AUD-05 AUD-06", "35"),
        3: ("Dealer Edson Mabika made two forward currency trades totalling USD 4.75 million without approval, with an unrealised loss of USD 186,000.", "AUD-07 AUD-08", "36"),
    }),
    ("audit", "What has to happen after the Mwenda procurement audit?", {
        1: ("The department responds to the draft report within 10 working days.", "AUD-02", "31"),
        2: ("Signed confirmation must be obtained from the three evaluators by 28 January 2027. The owner is Chipo Nyandoro.", "P1-26", "32"),
        3: ("Payment certificate 9 for Lot 2, USD 1.18 million, is withheld until case INV-2026-04 is closed.", "P1-27 P1-29", "47"),
    }),
    ("legal", "What is needed before the Sanyati West loan becomes effective?", {
        1: ("Five conditions must be met by 29 January 2027: two legal opinions, a project unit manager, a project account and a revenue escrow agreement.", "P2-07 P2-08", "37 43"),
        2: ("Two of the five conditions are still open, the guarantor's legal opinion and the revenue escrow agreement. Effectiveness is expected on 26 February 2027, so the deadline must be extended.", "P2-08 P2-13 P2-14", "38"),
        3: ("Legal advises first closing a gap in the guarantee: the waiver of immunity does not reach the utility's customer receivables. The fallback is a debt service reserve of USD 5.1 million.", "P2-15 P2-16", "39"),
    }),
    ("legal", "What is the position on Lukanda's covenants?", {
        1: ("Capital adequacy must be at least 12% and non-performing loans at most 8%. Reports are due within 45 days of each quarter end.", "P4-09 LEG-02", "40"),
        2: ("Both covenants were breached at 30 September 2026: capital adequacy was 11.3% and non-performing loans were 10.6%. The cure period ends on 5 February 2027.", "P4-12 P4-13", "41"),
        3: ("MCDB would waive the breaches until 30 June 2027 for a 1.00% margin increase and USD 4.0 million of new capital. Related-party lending of 27.4% of core capital was not reported.", "P4-16 P4-17", "42"),
    }),
    ("legal", "What protects MCDB if Lukanda does not pay?", {
        1: ("An assignment of enterprise sub-loans worth at least 120% of the balance. There is no sovereign guarantee on the USD 25.0 million loan.", "P4-02 P4-08", "40"),
        2: ("The assigned sub-loans, worth at least 120% of the balance, shared equally in rank with Fennholt Development Finance. After the cure period ends on 5 February 2027, MCDB may demand repayment.", "P4-07 P4-08 P4-13", "41"),
        3: ("Credit insurance policy CI-2022-031 on an insured balance of USD 8.4 million, but the insurer reserves its rights. MCDB would settle at 72%, USD 6.05 million.", "P4-18 P4-19 P4-22 P4-23", "48"),
    }),
]


def main() -> None:
    """Resolve document numbers and work out the facts each reader must not see."""
    facts, plan, _ = load()
    files = {doc.no: f"documents/{doc.file}" for doc in plan}
    texts = {doc.no: normalise(read_text(CORPUS / files[doc.no])) for doc in plan}
    output = []
    for number, (area, question, answers) in enumerate(QUESTIONS, 1):
        used = {i for _, ids, _ in answers.values() for i in ids.split()}
        by_level = {}
        for level, (answer, ids, numbers) in answers.items():
            readable = [d.no for d in plan if area in d.areas and d.level == level]
            hidden = [
                i for i in sorted(used) if not any(facts[i].found_in(texts[n]) for n in readable)
            ]
            by_level[str(level)] = {
                "answer": answer,
                "fact_ids": ids.split(),
                "files": [files[n] for n in numbers.split()],
                "must_not_appear": [{"fact_id": i, "fact": facts[i].text} for i in hidden],
            }
        output.append(
            {"id": f"Q{number:02}", "area": area, "question": question, "answers": by_level}
        )
    (CORPUS / "questions.json").write_text(
        json.dumps({"questions": output}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"{len(output)} questions written")


if __name__ == "__main__":
    main()
