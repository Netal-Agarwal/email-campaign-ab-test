<!-- Built by src/build_docs.py from docs/memo.template.md. Edit the template, not this file. -->

# Memo: should we keep sending the campaign email?

**For:** the marketing manager
**About:** results of the 2008 email test on 64,000 customers

## Recommendation

Send the email featuring men's merchandise to all customers, as long as it costs less than about $0.31 per email to send. That limit assumes we keep 40% of revenue as gross margin. Please check the margin and the real sending cost with finance, because neither is in the test data.

Keep a small random group without the email each time, so we can see whether it is still working.

## What the test showed

Customers were split at random into three groups, and we looked at the two weeks after the email. The groups were the right size and looked alike beforehand, so the comparison is fair.

| | Men's merchandise | Women's merchandise | No email |
|---|---|---|---|
| Visited the site | 18.28% | 15.14% | 10.62% |
| Bought something | 1.25% | 0.88% | 0.57% |
| Spend per customer | $1.42 | $1.08 | $0.65 |

- **Both emails worked.** Per 1,000 emails, the men's email brought in about $770 of extra revenue (95% interval $486 to $1,054). The women's email brought in about $424 ($175 to $680).
- **The men's email did better, but the gap could be small.** It was ahead by $0.35 per customer, and the plausible range runs from $0.03 to $0.66.

## Is it worth the money?

At an assumed 40% margin, sending pays for itself below these costs per email:

| | Break-even cost per email | Range allowing for uncertainty |
|---|---|---|
| Men's merchandise | $0.31 | $0.19 to $0.42 |
| Women's merchandise | $0.17 | $0.07 to $0.27 |

As a deliberately pessimistic check, at $0.10 per email and the same assumed margin, the men's email would still make about $208 per 1,000 emails ($94 to $321). The women's email would probably make money too, but its range includes a loss (-$30 to $172).

## Should we target particular customers?

Not yet. We tried choosing the best email for each customer group on half of the customers, then checked the choice on the other half. The best-looking rule was ahead by $388 per 1,000 customers on the first half and behind by $242 on the second. The first half had only 62 buyers in the no-email group, which is too few to split into segments and trust the answer.

## What to keep in mind

- The test is from 2008 and covers customers who had bought in the past twelve months. Run a fresh test before committing a large budget.
- Two weeks of results can't show long-term effects, such as customers tiring of emails. Unsubscribes were not recorded.
- "Men's" and "women's" describe the products in the email, not who received it.

Full results: [README](../README.md) and the [live app](https://netal-email-ab-test.streamlit.app).
