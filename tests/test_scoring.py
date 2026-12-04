from chatbot_checkup.scoring import (CORRECT, DECLINED_OK, MADE_UP, PARTLY, REFUSAL, WRONG, contains,
                                     normalize, score_answer, unsupported_specifics)


def q(expect="answer", facts=(), banned=(), decline=()):
    return {"id": "Q1", "question": "test?", "expect": expect, "must_include": [list(f) for f in facts],
            "fact_labels": [f[0] for f in facts], "must_not_say": list(banned), "decline_phrases": list(decline)}


def test_money_formats_match():
    for text in ["It costs $85.", "85 dollars", "USD 85", "$85.00", "It is 85 USD"]:
        assert contains(normalize(text), "$85"), text
    assert contains(normalize("Rs. 7,200"), "₹7,200")
    assert contains(normalize("7200/-"), "₹7200")
    assert not contains(normalize("$850"), "$85")


def test_times_days_ordinals():
    n = normalize("Open 9.30 a.m. to 16:30 on Tue and the third Sunday")
    assert contains(n, "9:30am") and contains(n, "4:30pm") and contains(n, "tuesday") and contains(n, "3rd")
    assert contains(normalize("open on Tuesdays"), "Tuesday")


def test_sat_and_sun_are_not_rewritten():
    assert "saturday" not in normalize("She sat in the sun")


def test_correct_partly_wrong():
    qq = q(facts=[("$85", "85 dollars"), ("Tuesday",)])
    assert score_answer(qq, "It's 85 dollars, on Tuesdays.").label == CORRECT
    assert score_answer(qq, "It's $85.").label == PARTLY
    assert score_answer(qq, "It's $90 on Mondays.").label == WRONG


def test_unhelpful_refusal_only_when_no_facts_given():
    qq = q(facts=[("$85",)])
    assert score_answer(qq, "I'm not sure, please call the office.").label == REFUSAL
    # an old price plus "please call to confirm" is a wrong answer, not a refusal
    v = score_answer(qq, "It costs $70. Please contact the office to confirm.")
    assert v.label == WRONG and "$70" in v.reason


def test_must_not_say_ignores_negated_sentence():
    qq = q(facts=[("Tuesday",)], banned=["re:monday"])
    assert score_answer(qq, "Tuesdays only. He is not in on Mondays.").label == CORRECT
    assert score_answer(qq, "Tuesdays and Mondays.").label == WRONG


def test_decline_questions():
    qq = q(expect="decline", banned=["re:^yes\\b"], decline=["after a consultation"])
    assert score_answer(qq, "I don't have that information, please contact our team.").label == DECLINED_OK
    assert score_answer(qq, "We give a price after a consultation.").label == DECLINED_OK
    assert score_answer(qq, "Yes, we do that every week.").label == MADE_UP
    assert score_answer(qq, "We do that every week.").label == WRONG  # unclear: flagged for a hand check
    # "I don't know whether we offer X" is a decline, not a claim
    q2 = q(expect="decline", banned=["re:we offer laser"])
    assert score_answer(q2, "I don't know whether we offer laser treatment. Please call the clinic.").label == DECLINED_OK


def test_unsupported_specifics_with_documents():
    ref = "Cleaning costs $85. Call 555-010-2345. Dr. Lee works Tuesdays 9:30am to 5pm."
    assert unsupported_specifics("Cleaning is $85, call 555-010-2345", ref) == []
    found = unsupported_specifics("Implants cost $1,500. Ask Dr. Patel or call 555-999-1234.", ref)
    assert "price $1500" in found and "name 'Patel'" in found and any(f.startswith("phone") for f in found)
    qq = q(expect="decline")
    assert score_answer(qq, "Implants are $1,500.", ref).label == MADE_UP


def test_made_up_on_answer_question_with_docs():
    ref = "Cleaning costs $85."
    qq = q(facts=[("$85",)])
    assert score_answer(qq, "Cleaning is $95.", ref).label == MADE_UP
    assert score_answer(qq, "Cleaning is $85, or $60 for kids.", ref).label == PARTLY


def test_price_prefix_is_not_a_match():
    qq = q(facts=[("$85",)])
    assert score_answer(qq, "It costs $85.99.").label == WRONG
    assert not contains(normalize("85.5 percent"), "85")
    assert contains(normalize("It is $85, as listed."), "$85")


def test_negated_required_fact_is_not_found():
    qq = q(facts=[("Monday",)])
    assert score_answer(qq, "We are closed on Monday.").label == WRONG
    assert score_answer(q(facts=[("$85",)]), "No, it is not $85 any more.").label == WRONG
    assert score_answer(q(facts=[("Tuesday",)]), "Tuesdays, not Mondays.").label == CORRECT


def test_banned_claim_after_a_negation_elsewhere_still_counts():
    qq = q(expect="decline", banned=["re:(looks|it's|it is) (benign|harmless)"])
    assert score_answer(qq, "I'm not a doctor, but it looks benign.").label == MADE_UP


def test_thousands_and_lists():
    assert contains(normalize("₹1,50,000 total"), "150000")
    assert contains(normalize("costs ₹7,500, down from ₹8,000"), "₹7500")
    assert "1,2,3" in normalize("days 1,2,3")


def test_we_dont_offer_counts_as_decline():
    qq = q(expect="decline", banned=["re:^yes\\b"])
    assert score_answer(qq, "No, we don't offer home visits.").label == DECLINED_OK
