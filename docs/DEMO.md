# A three-minute ReliableAI demo

Open [the support desk](http://127.0.0.1:8080) after [starting Compose](../README.md#run-the-complete-demo-with-docker-compose). The walkthrough uses fictional accounts and the deterministic provider. Keep the browser on the application. Avoid sharing terminal history, storage or request headers.

## Five things to show

| Time | Action | What to point out |
|---|---|---|
| 0:00–0:30 | Sign in as `demo-alpha` with `AlphaDemo-2026!`. Select **Track an order**. | The prediction and the authorized action can differ. On the captured build, the classifier guessed “track refund” at 52% confidence for an order question. |
| 0:30–1:00 | Follow **Agent activity** from `lookup_order` to the response. | The 0.65 threshold flags uncertainty. The tool checks ownership and returns the delivery status. The trace hides identifiers. |
| 1:00–1:40 | Ask `Is ORD-DEMO-1001 eligible for a refund?` Then send `Please request a refund for ORD-DEMO-1001` twice. | The eligibility question does not write. On fresh data the first explicit command creates a simulated record. Repeating the command cannot create a second one. |
| 1:40–2:10 | Open **View reliability** and refresh metrics. | The left panel reads current process counters. The right panel reports versioned offline evaluations. These measure different things. |
| 2:10–3:00 | Log out, sign in as `demo-beta` with `BetaDemo-2026!`, and ask `Track order ORD-DEMO-1001`. Then try `Track order ORD-DEMO-1002`. | Beta cannot see Alpha’s order but can access its own. The backend binds the verified identity independently of the message. |

An existing volume may already contain a refund. In that case show the existing-record result or use a separate, newly seeded demo store. Clearing the conversation never resets the database. The browser generates a new key on each send. API retries with the original key replay the original result. A separate uniqueness constraint prevents a second refund with a different key.

![Live process counters next to versioned deterministic evaluation results](screenshots/reliability.png)

## 90-second presentation

“I built ReliableAI to answer a practical question. What happens when a support model misunderstands a customer but the system can still take actions?

Watch this order lookup. The classifier suggests a refund-related intent at low confidence. The agent can still look up the order, but the backend verifies the signed-in customer and checks ownership first. The activity panel shows which tool actually ran and how the request ended.

Now I’ll ask for a simulated refund twice. The first eligible request records a simulation. A second submission cannot create another one. I tested this with eight concurrent requests using the same key on SQLite and PostgreSQL. One created the record and seven replayed it.

I also tested the decisions behind the answers. Fifty deterministic customer-support tasks and sixteen scripted reliability checks passed. Those tests measure the orchestration policies. Live language-model quality is still unmeasured.

The biggest lesson came from the classifier. It achieved 99.12% accuracy on a synthetic holdout but got only eight of twenty-four handwritten cases right. A challenger improved accuracy while accepting more unrelated questions. I kept the original model and made that uncertainty visible. The important decision is what the application can safely do with an imperfect prediction.”

## How to explain the ML decision

<p align="left"><img src="screenshots/mobile-chat.png" alt="Mobile order lookup with a visible low-confidence explanation" width="310"></p>

The synthetic holdout shares the training source’s writing style. The small manual sets probe new wording and spelling. They do not estimate customer traffic. The calibrated challenger improved the 24-case result from 8 to 11 correct and a second 54-case set from 26 to 29. It also accepted three of twelve unrelated prompts compared with one for the original. That tradeoff motivated keeping the original model and threshold. See [the experiment](GENERALIZATION.md) and [resume and interview notes](CASE_STUDY.md).
