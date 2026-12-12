# Email Campaign A/B Test

**Live app: https://netal-email-ab-test.streamlit.app**

A retailer emailed two thirds of {{n_customers}} customers and left the rest alone. Both emails brought in more visits, orders and revenue than sending nothing. The one featuring men's merchandise did best, and it is worth sending to everyone as long as an email costs less than about {{mens_breakeven}} (at an assumed {{margin}} gross margin).

![Differences between groups, with 95% intervals](docs/screenshots/1_results_differences.png)

## The business question

Did the emails cause more visits, purchases and revenue? Which email works better, for whom, and is it worth sending?

The word "cause" is why this dataset is useful. Customers were put into three groups at random: one got an email featuring men's merchandise, one got an email featuring women's merchandise, and one got no email. With a fair random split, the email is the only systematic difference between the groups, so a gap in results larger than chance can be put down to the email.

## Data

The [Hillstrom MineThatData E-Mail Analytics Challenge](https://blog.minethatdata.com/2008/03/minethatdata-e-mail-analytics-and-data.html) (2008): {{n_customers}} customers who had bought from a US retailer in the past twelve months, what was known about them before the email (how recently they bought, how much they spent, channel, area), and their visits, purchases and spend in the two weeks after it.

"Mens" and "Womens" describe the merchandise in the email, not the customer. Gender is not in the data.

The raw file is not stored in this repo. `src/download_data.py` fetches it.

## Key findings

| | Mens email | Womens email | No email |
|---|---|---|---|
| Customers | {{mens_n}} | {{womens_n}} | {{control_n}} |
| Visit rate | {{mens_visit}} | {{womens_visit}} | {{control_visit}} |
| Conversion rate | {{mens_conv}} | {{womens_conv}} | {{control_conv}} |
| Spend per customer | {{mens_spend}} | {{womens_spend}} | {{control_spend}} |

- **Both emails worked.** The Mens email added {{mc_spend_diff}} of spend per customer over no email (95% interval {{mc_spend_low}} to {{mc_spend_high}}). The Womens email added {{wc_spend_diff}} ({{wc_spend_low}} to {{wc_spend_high}}). {{n_significant}} of the {{n_tests}} main tests stay significant after Holm correction.
- **The Mens email is better, but by how much is uncertain.** It beat the Womens email by {{mw_spend_diff}} per customer, with a 95% interval of {{mw_spend_low}} to {{mw_spend_high}}.
- **It is worth sending if the cost stays below break-even.** At an assumed {{margin}} margin, that is {{mens_breakeven}} per email for Mens and {{womens_breakeven}} for Womens. Allowing for uncertainty in the uplift, the Mens break-even could be anywhere from {{mens_breakeven_low}} to {{mens_breakeven_high}}.
- **There isn't enough data to target customer groups.** A rule that picked the best email for each past-spend band looked {{rule_gain}} better per 1,000 customers than sending Mens to everyone. On customers it had not seen, the gain disappeared: it came out {{rule_loss}} lower (95% interval {{rule_diff_low}} to {{rule_diff_high}}). The sensible choice is to send the Mens email to everyone.

### Return at different sending costs

Cost and margin are not in the data. Both are assumptions, set in `src/config.py`, and you can change them with sliders in the app. This table assumes a {{margin}} margin.

| Assumed cost per email | {{cost_1}} | {{cost_2}} | {{cost_3}} | {{cost_4}} | {{cost_5}} |
|---|---|---|---|---|---|
| Mens email | {{mens_roi_1}} | {{mens_roi_2}} | {{mens_roi_3}} | {{mens_roi_4}} | {{mens_roi_5}} |
| Womens email | {{womens_roi_1}} | {{womens_roi_2}} | {{womens_roi_3}} | {{womens_roi_4}} | {{womens_roi_5}} |

![Cost and margin sliders with the break-even cost](docs/screenshots/2_worth_sending.png)

## How I approached it

```mermaid
flowchart LR
    A[Raw CSV] --> B[PostgreSQL table<br/>typed, with CHECK rules]
    B --> C[SQL views<br/>one definition per metric]
    C --> D[Python tests<br/>and economics]
    D --> E[Saved outputs]
    E --> F[Streamlit app]
    E --> G[AI memo<br/>with number check]
    E --> H[README and<br/>business memo]
```

1. **Check the experiment before the results.** Group sizes match a random three-way split (sample ratio check, p = {{srm_p}}) and the groups looked alike beforehand (largest standardised difference {{max_smd}}, against a usual limit of {{smd_threshold}}).
2. **Metrics in SQL.** Views hold the metrics per group and per segment, and the headline figures are recalculated in pandas to catch mistakes.
3. **Tests.** A two-proportion z-test for visits and conversions, and Welch's t-test for spend, backed up by a bootstrap ({{n_bootstrap}} resamples) because most customers spend nothing. Holm correction covers the {{n_tests}} main tests.
4. **Spend per customer, not per buyer.** The email changes who buys, so comparing the average basket of buyers is not a fair comparison. It is reported as a description only.
5. **Segments, treated as exploratory.** {{seg_tests}} tests, with adjusted p-values and a flag wherever a group had fewer than {{min_buyers}} buyers ({{seg_small}} of the tests). Targeting rules were chosen on one random half of the customers and judged on the other.

![Segment results, with thin estimates faded](docs/screenshots/3_segments.png)

### Designing the next test

My [Olist retention project](https://github.com/Netal-Agarwal/olist-retention-analysis) recommended a second-purchase campaign, run as an A/B test. This project works out how big that test needs to be.

- **Who can join:** first-time customers whose first-day order was worth at least {{olist_threshold}} and who have not bought again by day {{olist_contact_day}}. The original segment was defined using the full history, which a live campaign would not have. This rule can be applied on the day.
- **Recommended design:** an {{olist_split}} split between campaign and hold-out, able to detect a rise of {{olist_mde}} percentage point in the {{olist_window}}-day repeat rate ({{olist_base}} to {{olist_target}}) with {{olist_power}} power.
- **Size and time:** {{olist_n}} customers and about {{olist_total}} months, including follow-up ({{olist_total_slow}} months if sign-ups are slower).

The full tables are in [outputs/experiment_design.md](outputs/experiment_design.md). The app has a calculator for other designs.

![Sample-size calculator with the recommended design](docs/screenshots/4_calculator.png)

### The AI memo and its number check

An LLM (Gemini by default, Groq as an option) writes a one-page memo from a fact sheet of aggregate results. No customer rows are sent. A validator then checks that every number in the memo matches the fact sheet, and that the fact sheet matches the results. If a number doesn't match, the script stops and shows it.

The check covers numbers, not meaning. An early draft called {{seg_tests}} tests "{{seg_tests}} segments" and passed, because the number was right and the sentence was wrong. So someone still has to read the memo. The saved version is [reports/ai_memo.md](reports/ai_memo.md). The [business memo](reports/memo.md) is separate: fixed wording filled in from the same results, with no LLM call.

## Run it yourself

**Only the app** (no database or API key needed), from the project folder in Windows CMD:

```
python -m venv venv
venv\Scripts\activate
pip install -r app\requirements.txt
streamlit run app\streamlit_app.py
```

**Rebuild everything.** You need Python 3.11 and PostgreSQL.

1. Create an empty database: `CREATE DATABASE email_ab_test;`
2. Copy `.env.example` to `.env` and fill in your PostgreSQL login.
3. Run:

```
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python run_all.py
```

`run_all.py` downloads the data, loads it, builds the SQL views, and runs the sanity checks, tests, segments, documents and unit tests in order. Two steps are skipped with a message if you don't have what they need, and their saved outputs stay as they are:

- **Olist test design**, which needs the database from my Olist project.
- **AI memo**, which needs `GEMINI_API_KEY` or `GROQ_API_KEY` in `.env`. Use `python run_all.py --skip-memo` to keep the saved memo even when a key is set.

## What is where

| Folder | Contents |
|---|---|
| `sql/` | Table definition, metric views, read-only Olist queries |
| `src/` | One script per step, plus shared helpers for statistics, targeting and sample size |
| `app/` | Streamlit app. It only reads saved files |
| `outputs/` | Saved results and readable reports |
| `reports/` | Business memo, AI memo and its validation report |
| `docs/` | Templates for this README and the memo, and the screenshots |
| `tests/` | Unit tests for the statistics, targeting, validator, app and runner |

Every result in this README is filled in from `outputs/` by `src/build_docs.py`, not typed by hand.

## Limitations

- The data is from 2008 and covers recent customers of one US retailer, so it says nothing about lapsed or new customers. Email habits have changed, so test again before relying on these figures today.
- Results were tracked for two weeks. The data can't show whether the extra orders were simply bought sooner, or whether repeated emails would keep working.
- Email cost and gross margin are assumptions, not data.
- Unsubscribes and complaints are not in the data, so their cost is not counted.
- Segment results are exploratory. They are ideas for a future test, not proof.
- The Olist design uses 2017-2018 order patterns, and its {{olist_threshold}} threshold was worked out from the full history. Fix the threshold from past data before running the test.
