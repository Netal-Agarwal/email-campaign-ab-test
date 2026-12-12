"""Phase 7: one-page manager memo, written by an LLM and fact-checked.

Run from the project folder:
    python src/generate_memo.py

1. Build an aggregate-only payload from outputs/results.json.
2. Ask the LLM (provider/model from .env + src/config.py) for a memo.
   No API key -> a template memo filled from the same payload.
   API error -> reported, then the template memo is used (labelled).
3. Validate: every number in the memo must trace back to results.json.
   On FAIL the memo and the mismatches are shown and the script exits with
   an error. It never silently regenerates.

Outputs:
    outputs/memo_payload.json      exactly what was sent to the LLM
    outputs/memo_validation.json   validation result (read by the app)
    reports/ai_memo.md             the memo
    reports/ai_memo_validation.md  readable validation report
"""

import json
import sys
from datetime import date

from config import MENS, OUTPUTS_DIR, REPORTS_DIR, WOMENS
from llm_client import LLMNotConfigured, generate
from memo_payload import build_payload, to_fact_sheet
from memo_validator import validate_memo
from results_store import load_results

SYSTEM_PROMPT = """You write short business memos for a marketing manager.

Writing rules:
- Indian/British spelling (analyse, behaviour, randomised, programme).
- Plain, natural, human tone. Short sentences. No buzzwords (no "leverage",
  "unlock", "robust", "actionable insights", "game-changer", "delve").
- Do not use em dashes. Use commas, full stops or brackets instead.
- About one page: 350 to 450 words, never more than 450. Pick the figures
  that matter for the decision; do not repeat every line of the fact sheet.
- Markdown with these "##" headings: Summary, What we found,
  Is it worth sending?, Who should get it?, Recommendation, Caveats.
- Lead with the decision. Write in your own plain words for a busy manager;
  do not copy the fact sheet's labels word for word.
- The retailer ran the test in 2008; we analysed it. Say "the test showed",
  not "we ran".
- "Mens" and "Womens" are the merchandise featured in each email, not the
  recipient's gender. Customers were assigned at random and gender is not
  in the data, so never talk about targeting by gender.
- Every profit, return or ROI statement must include the words
  "at an assumed {margin} margin". Never call the email "profitable"
  without that condition. Lead with the break-even cost per email, then
  the range of email costs, and call the stress test pessimistic.
- Describe every segment finding as exploratory. Do not use "proven" or
  "guaranteed".
- Never give a yes/no verdict before its condition. Under "Is it worth
  sending?" write it as a condition, e.g. "worth sending if the cost per
  email stays below the break-even ($X for the men's email, $Y for the
  women's) at an assumed {margin} margin", using the fact sheet's figures.
- No vague cost phrases such as "normal costs". Call it "cost per email" or
  "sending cost", never "delivery cost".
- In the ROI paragraph give the break-even cost plus at most two example
  costs from the fact sheet; do not list the full range (it is in the app).
- For the men's vs women's comparison, quote the 95% interval of the
  spend-per-customer difference from the fact sheet and say plainly that the
  men's email is better but the size of its advantage is uncertain.
- Use plain phrases: "emailing everyone" or "sending to all customers",
  never "universal delivery", "blanket sending" or similar.
- Be precise with counts: "tests" are not "segments".

Number rules (strict, the memo is checked automatically):
- Use ONLY numbers that appear in the fact sheet, written as given (you may
  drop decimals, e.g. "$769.83" -> "$770").
- Do not calculate, combine or invent any new number (no sums, ratios,
  differences or percentages of your own). If a figure is not in the fact
  sheet, describe it in words instead.
- Do not number the headings or use numbered lists.
- Cost per email and gross margin are assumptions, not data: say so.
- Spend per buyer is descriptive only; do not present it as an effect of
  the email.
- Segment results are exploratory; say the data was too small for reliable
  targeting.
"""

USER_PROMPT = """Write the memo from this fact sheet of aggregate results from the
Hillstrom e-mail test. The business question: did the emails cause more
visits, purchases and revenue, which works better, for whom, and is it worth
sending?

FACT SHEET
{fact_sheet}
"""


def system_prompt(payload: dict) -> str:
    """Fill the assumed margin into the prompt from the payload (not typed in)."""
    margin = payload["Is it worth sending?"]["Gross margin"].split(",")[0]
    return SYSTEM_PROMPT.format(margin=margin)


# ---------- Template fallback (no API key) ----------

def _first(d: dict, starts: str):
    """Value whose label starts with the given text (labels are long)."""
    return next(v for k, v in d.items() if k.startswith(starts))


def template_memo(p: dict) -> str:
    """A plain memo filled from the payload, used when no LLM is available."""
    test = p["The test"]
    m, w, mw = p["Mens email vs no email"], p["Womens email vs no email"], p["Mens email vs Womens email"]
    worth, who = p["Is it worth sending?"], p["Who should get it?"]
    em, ew = worth[MENS], worth[WOMENS]
    margin = worth["Gross margin"].split(",")[0]
    stress = worth["Pessimistic stress-test cost per email"].split(",")[0]
    return f"""## Summary

Both emails brought in more visits, purchases and revenue than sending nothing, and the Mens email (featuring men's merchandise) did best. Send the Mens email to everyone on the list. The data is not big enough to pick out particular customer groups with confidence.

## What we found

The retailer randomly split {test['Customers'].split(', randomly')[0]} customers into three groups and tracked them for {p['context']['tracking_period_weeks']} weeks. The split was fair: group sizes were as planned and the groups looked alike before the emails went out.

- Mens email vs no email: visit rate {_first(m, 'Visit rate:')}, conversion {_first(m, 'Conversion rate:')}, and spend per customer {_first(m, 'Spend per customer:')} (difference {_first(m, 'Spend per customer difference')}, 95% interval in brackets).
- Womens email vs no email: spend per customer {_first(w, 'Spend per customer:')} (difference {_first(w, 'Spend per customer difference')}).
- Mens vs Womens: spend per customer {_first(mw, 'Spend per customer:')} (difference {_first(mw, 'Spend per customer difference')}). The Mens email is ahead, but the size of the gap is uncertain.

All of these held up after correcting for running several tests ({test['Multiple testing']}). Average spend per buyer is shown for information only; it is not an effect of the email.

## Is it worth sending?

The data has no cost or margin figures, so we assume a {margin} gross margin. On that basis the Mens email pays for itself at any cost below {_first(em, 'Break-even')} per email, and the Womens email below {_first(ew, 'Break-even')}. Per 1,000 emails, the Mens email brings {_first(em, 'Extra revenue')} of extra revenue. Even at a deliberately pessimistic {stress} per email, the Mens email still nets {_first(em, 'Net profit').split(' (')[0]} per 1,000 at an assumed {margin} margin.

## Who should get it?

We ran {_first(who, 'Segment tests run')} exploratory segment tests. Because they are exploratory, and some differences will be chance. When targets were chosen on one half of the customers and checked on the other half, no targeting rule beat sending the Mens email to everyone. For example, a rule picking the best email for each past-spend band {_first(who, 'Over-fitting example')}. There were too few buyers per segment for reliable targeting.

## Recommendation

Send the Mens email to the whole list. Keep a small random hold-out so the effect can keep being measured.

## Caveats

The data is from {p['context']['dataset_year']} and comes from one US retailer. Cost per email and margin are assumptions. Segment findings are ideas to test, not proof.
"""


# ---------- Run ----------

def write_outputs(memo: str, source: dict, validation: dict, payload: dict) -> None:
    OUTPUTS_DIR.mkdir(exist_ok=True)
    REPORTS_DIR.mkdir(exist_ok=True)
    (OUTPUTS_DIR / "memo_payload.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    (OUTPUTS_DIR / "memo_validation.json").write_text(
        json.dumps({**validation, "source": source, "generated_on": date.today().isoformat()}, indent=2),
        encoding="utf-8")

    header = (f"<!-- Generated by src/generate_memo.py. Source: {source['label']}. "
              f"Number check: {validation['status']} (see ai_memo_validation.md). -->\n\n")
    (REPORTS_DIR / "ai_memo.md").write_text(header + "# Memo: the e-mail campaign test\n\n" + memo + "\n",
                                            encoding="utf-8")

    v = validation
    lines = ["# Memo validation report", "",
             f"- Memo source: {source['label']}",
             f"- Status: **{v['status']}**",
             f"- Numbers in memo checked against the payload: {v['n_numbers_checked']}, mismatches: {v['n_mismatches']}",
             f"- Payload numbers checked against results.json: {v['payload_numbers_checked']}, "
             f"mismatches: {len(v['payload_mismatches'])}", ""]
    if v["mismatches"]:
        lines += ["## Memo numbers not found in the results", ""]
        lines += [f"- `{c['text']}`" for c in v["mismatches"]]
        lines.append("")
    if v["payload_mismatches"]:
        lines += ["## Payload numbers not traced to results.json", ""]
        lines += [f"- `{c['text']}`" for c in v["payload_mismatches"]]
        lines.append("")
    lines += ["## Style warnings (not a failure)", ""]
    lines += [f"- {w}" for w in v["style_warnings"]] or ["- none"]
    lines += ["", "## Wording warnings (not a failure)", ""]
    lines += [f"- {w}" for w in v["semantic_warnings"]] or ["- none"]
    lines += ["", "## Every number checked", "", "| as written | matched |", "|---|---|"]
    lines += [f"| {c['text']} | {'yes' if c['matched'] else 'NO'} |" for c in v["checked"]]
    (REPORTS_DIR / "ai_memo_validation.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    results = load_results()
    payload = build_payload(results)
    user = USER_PROMPT.format(fact_sheet=to_fact_sheet(payload))

    try:
        out = generate(system_prompt(payload), user)
        memo = out["text"]
        source = {"kind": "llm", "provider": out["provider"], "model": out["model"],
                  "label": f"{out['provider']} ({out['model']})"}
    except LLMNotConfigured as err:
        print(f"No LLM configured ({err}); using the template memo.")
        memo = template_memo(payload)
        source = {"kind": "template", "label": "template fallback (no API key set)"}
    except Exception as err:  # network / quota / API errors
        print(f"LLM call failed ({type(err).__name__}: {err}); using the template memo.")
        memo = template_memo(payload)
        source = {"kind": "template", "label": f"template fallback (LLM error: {type(err).__name__})"}

    validation = validate_memo(memo, payload, results)
    write_outputs(memo, source, validation, payload)

    print(f"Memo source: {source['label']}")
    print(f"Validation: {validation['status']} "
          f"({validation['n_numbers_checked']} numbers checked, {validation['n_mismatches']} mismatches; "
          f"payload {validation['payload_numbers_checked']} checked, "
          f"{len(validation['payload_mismatches'])} mismatches)")
    for w in validation["style_warnings"]:
        print(f"  style warning: {w}")
    for w in validation["semantic_warnings"]:
        print(f"  wording warning: {w}")

    if validation["status"] != "PASS":
        print("\n================ MEMO (NOT APPROVED) ================\n")
        print(memo)
        print("\n================ MISMATCHED NUMBERS ================")
        for c in validation["mismatches"]:
            print(f"  memo: {c['text']}")
        for c in validation["payload_mismatches"]:
            print(f"  payload: {c['text']}")
        sys.exit("Validation failed. Review the memo above; it was not regenerated.")
    print("Saved reports/ai_memo.md and reports/ai_memo_validation.md")


if __name__ == "__main__":
    main()
