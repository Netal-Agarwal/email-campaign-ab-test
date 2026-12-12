<!-- Built by src/build_docs.py from docs/README.template.md. Edit the template, not this file. -->

# Email Campaign A/B Test

**Live app: https://netal-email-ab-test.streamlit.app**

A retailer emailed two thirds of 64,000 customers and left the rest alone. Both emails brought in more visits, orders and revenue than sending nothing. The one featuring men's merchandise did best, and it is worth sending to everyone as long as an email costs less than about $0.31 (at an assumed 40% gross margin).

![Differences between groups, with 95% intervals](docs/screenshots/1_results_differences.png)

## The business question

Did the emails cause more visits, purchases and revenue? Which email works better, for whom, and is it worth sending?

The word "cause" is why this dataset is useful. Customers were put into three groups at random: one got an email featuring men's merchandise, one got an email featuring women's merchandise, and one got no email. With a fair random split, the email is the only systematic difference between the groups, so a gap in results larger than chance can be put down to the email.

## Data

The [Hillstrom MineThatData E-Mail Analytics Challenge](https://blog.minethatdata.com/2008/03/minethatdata-e-mail-analytics-and-data.html) (2008): 64,000 customers who had bought from a US retailer in the past twelve months, what was known about them before the email (how recently they bought, how much they spent, channel, area), and their visits, purchases and spend in the two weeks after it.

"Mens" and "Womens" describe the merchandise in the email, not the customer. Gender is not in the data.

The raw file is not stored in this repo. `src/download_data.py` fetches it.

## Key findings

| | Mens email | Womens email | No email |
|---|---|---|---|
| Customers | 21,307 | 21,387 | 21,306 |
| Visit rate | 18.28% | 15.14% | 10.62% |
| Conversion rate | 1.25% | 0.88% | 0.57% |
| Spend per customer | $1.42 | $1.08 | $0.65 |

- **Both emails worked.** The Mens email added $0.77 of spend per customer over no email (95% interval $0.49 to $1.05). The Womens email added $0.42 ($0.17 to $0.68). 9 of the 9 main tests stay significant after Holm correction.
- **The Mens email is better, but by how much is uncertain.** It beat the Womens email by $0.35 per customer, with a 95% interval of $0.03 to $0.66.
- **It is worth sending if the cost stays below break-even.** At an assumed 40% margin, that is $0.31 per email for Mens and $0.17 for Womens. Allowing for uncertainty in the uplift, the Mens break-even could be anywhere from $0.19 to $0.42.
- **There isn't enough data to target customer groups.** A rule that picked the best email for each past-spend band looked $388 better per 1,000 customers than sending Mens to everyone. On customers it had not seen, the gain disappeared: it came out $242 lower (95% interval -$550 to $66). The sensible choice is to send the Mens email to everyone.

### Return at different sending costs

Cost and margin are not in the data. Both are assumptions, set in `src/config.py`, and you can change them with sliders in the app. This table assumes a 40% margin.

| Assumed cost per email | $0.01 | $0.05 | $0.10 | $0.25 | $0.50 |
|---|---|---|---|---|---|
| Mens email | 2979% | 516% | 208% | 23% | -38% |
| Womens email | 1598% | 240% | 70% | -32% | -66% |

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

1. **Check the experiment before the results.** Group sizes match a random three-way split (sample ratio check, p = 0.90) and the groups looked alike beforehand (largest standardised difference 0.017, against a usual limit of 0.1).
2. **Metrics in SQL.** Views hold the metrics per group and per segment, and the headline figures are recalculated in pandas to catch mistakes.
3. **Tests.** A two-proportion z-test for visits and conversions, and Welch's t-test for spend, backed up by a bootstrap (10,000 resamples) because most customers spend nothing. Holm correction covers the 9 main tests.
4. **Spend per customer, not per buyer.** The email changes who buys, so comparing the average basket of buyers is not a fair comparison. It is reported as a description only.
5. **Segments, treated as exploratory.** 88 tests, with adjusted p-values and a flag wherever a group had fewer than 30 buyers (48 of the tests). Targeting rules were chosen on one random half of the customers and judged on the other.

![Segment results, with thin estimates faded](docs/screenshots/3_segments.png)

### Designing the next test

My [Olist retention project](https://github.com/Netal-Agarwal/olist-retention-analysis) recommended a second-purchase campaign, run as an A/B test. This project works out how big that test needs to be.

- **Who can join:** first-time customers whose first-day order was worth at least R$109.90 and who have not bought again by day 30. The original segment was defined using the full history, which a live campaign would not have. This rule can be applied on the day.
- **Recommended design:** an 80/20 split between campaign and hold-out, able to detect a rise of 1 percentage point in the 180-day repeat rate (1.40% to 2.40%) with 80% power.
- **Size and time:** 9,009 customers and about 8.4 months, including follow-up (9.9 months if sign-ups are slower).

The full tables are in [outputs/experiment_design.md](outputs/experiment_design.md). The app has a calculator for other designs.

![Sample-size calculator with the recommended design](docs/screenshots/4_calculator.png)

### The AI memo and its number check

An LLM (Gemini by default, Groq as an option) writes a one-page memo from a fact sheet of aggregate results. No customer rows are sent. A validator then checks that every number in the memo matches the fact sheet, and that the fact sheet matches the results. If a number doesn't match, the script stops and shows it.

The check covers numbers, not meaning. An early draft called 88 tests "88 segments" and passed, because the number was right and the sentence was wrong. So someone still has to read the memo. The saved version is [reports/ai_memo.md](reports/ai_memo.md). The [business memo](reports/memo.md) is separate: fixed wording filled in from the same results, with no LLM call.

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
- The Olist design uses 2017-2018 order patterns, and its R$109.90 threshold was worked out from the full history. Fix the threshold from past data before running the test.
