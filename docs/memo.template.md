# Memo: should we keep sending the campaign email?

**For:** the marketing manager
**About:** results of the 2008 email test on {{n_customers}} customers

## Recommendation

Send the email featuring men's merchandise to all customers, as long as it costs less than about {{mens_breakeven}} per email to send. That limit assumes we keep {{margin}} of revenue as gross margin. Please check the margin and the real sending cost with finance, because neither is in the test data.

Keep a small random group without the email each time, so we can see whether it is still working.

## What the test showed

Customers were split at random into three groups, and we looked at the two weeks after the email. The groups were the right size and looked alike beforehand, so the comparison is fair.

| | Men's merchandise | Women's merchandise | No email |
|---|---|---|---|
| Visited the site | {{mens_visit}} | {{womens_visit}} | {{control_visit}} |
| Bought something | {{mens_conv}} | {{womens_conv}} | {{control_conv}} |
| Spend per customer | {{mens_spend}} | {{womens_spend}} | {{control_spend}} |

- **Both emails worked.** Per 1,000 emails, the men's email brought in about {{mens_rev1000}} of extra revenue (95% interval {{mens_rev1000_low}} to {{mens_rev1000_high}}). The women's email brought in about {{womens_rev1000}} ({{womens_rev1000_low}} to {{womens_rev1000_high}}).
- **The men's email did better, but the gap could be small.** It was ahead by {{mw_spend_diff}} per customer, and the plausible range runs from {{mw_spend_low}} to {{mw_spend_high}}.

## Is it worth the money?

At an assumed {{margin}} margin, sending pays for itself below these costs per email:

| | Break-even cost per email | Range allowing for uncertainty |
|---|---|---|
| Men's merchandise | {{mens_breakeven}} | {{mens_breakeven_low}} to {{mens_breakeven_high}} |
| Women's merchandise | {{womens_breakeven}} | {{womens_breakeven_low}} to {{womens_breakeven_high}} |

As a deliberately pessimistic check, at {{stress_cost}} per email and the same assumed margin, the men's email would still make about {{mens_net}} per 1,000 emails ({{mens_net_low}} to {{mens_net_high}}). The women's email would probably make money too, but its range includes a loss ({{womens_net_low}} to {{womens_net_high}}).

## Should we target particular customers?

Not yet. We tried choosing the best email for each customer group on half of the customers, then checked the choice on the other half. The best-looking rule was ahead by {{rule_gain}} per 1,000 customers on the first half and behind by {{rule_loss}} on the second. The first half had only {{control_buyers_train}} buyers in the no-email group, which is too few to split into segments and trust the answer.

## What to keep in mind

- The test is from 2008 and covers customers who had bought in the past twelve months. Run a fresh test before committing a large budget.
- Two weeks of results can't show long-term effects, such as customers tiring of emails. Unsubscribes were not recorded.
- "Men's" and "women's" describe the products in the email, not who received it.

Full results: [README](../README.md) and the [live app](https://netal-email-ab-test.streamlit.app).
