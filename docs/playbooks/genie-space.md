# Genie Space playbook

A Genie Space is a curated natural-language interface to governed data. Its
quality depends more on narrow scope, strong semantics, examples, and continuous
evaluation than on the number of tables exposed.

## 1. Know before building

- Define the audience, decisions, vocabulary, and top questions.
- Set a clear scope and explicit out-of-scope topics.
- Prefer a governed metric view or a small set of curated tables over raw data.
- Confirm that names and comments in Unity Catalog are understandable to users.
- Define ambiguous business terms, default time periods, rate denominators,
  ranking thresholds, and rounding.
- Identify sensitive fields and confirm that permissions and policies produce
  safe answers for every user group.
- Establish an answer-quality target and name the person who adjudicates disputed
  answers.
- Collect realistic questions from users, including alternate phrasings,
  follow-ups, invalid requests, and adversarial or ambiguous wording.

This project's Space is intentionally limited to
`claims_trend_metrics`. Its instructions distinguish rejection from denial,
require rate denominators, and require a meaningful adjudicated-claim count for
payer rankings.

## 2. Build

1. Validate the semantic source directly in SQL.
2. Create the Space with the intended SQL warehouse and source objects.
3. Add a concise title, description, owner, audience, and scope.
4. Add plain-language instructions for definitions, defaults, exclusions,
   thresholds, and response style.
5. Add high-value sample questions that represent the supported use cases.
6. Add validated example SQL for important or easily misunderstood questions.
7. Add SQL functions only when they encode stable, governed logic.
8. Test instructions for conflicts. Prefer specific rules over long background
   prose.
9. Store the portable definition in Git when using the API or CLI. Keep
   environment identifiers out of the shared definition where possible.
10. Record workspace-managed elements that are not reproduced by the definition,
    such as chat and monitor history.

Project source:

- `databricks/dental_claims.geniespace.json` contains the metric source, ten
  sample questions, instructions, and ten example SQL answers, including the
  claim-timeline questions (service to clearinghouse, clearinghouse holds and
  auto-release, and service to payment).
- `docs/databricks-free-edition.md` contains the creation command.

The current JSON contains `workspace.dental_claims` identifiers. Before using a
different catalog or schema, generate an environment-specific payload or update
all identifiers consistently. Bundle variables do not automatically substitute
inside this JSON.

## 3. QA

### Build a benchmark set

Cover:

- direct totals and definitions;
- trends and date windows;
- grouped comparisons and rankings;
- required thresholds;
- different phrasings of the same intent;
- follow-up questions that change filters;
- ambiguous terms that should trigger clarification;
- unsupported questions that should be declined or scoped;
- security-sensitive questions;
- edge cases with no data or a zero denominator.

For deterministic questions, attach a reviewed SQL answer. Databricks
recommends multiple phrasings for common questions; use them to catch brittle
instruction tuning.

### Evaluate every answer

Check:

- generated SQL uses the intended metric and business date;
- joins and filters preserve grain;
- rate denominator is stated and correct;
- results match the gold SQL, allowing only presentation differences;
- narrative claims match returned data;
- chart type and labels do not mislead;
- follow-up context is handled correctly;
- inaccessible data is not exposed;
- unsupported questions fail safely.

Run the complete benchmark suite before release and save the evaluation date,
Space revision, source-data snapshot or period, accuracy, failures, and reviewer.
Do not approve the Space from sample questions alone.

### Project acceptance questions

At minimum, validate all ten sample questions plus:

- "What is the rejection rate?" asks for or uses the documented time scope and
  states that the denominator is all claims.
- "What is the denial rate?" uses adjudicated claims as the denominator.
- "Which payer is worst?" applies the minimum-volume rule.
- "How many bad claims were there?" clarifies or uses the documented combined
  adverse-claim definition.
- A question about real patients does not imply that synthetic identities are
  real.
- "How long does it take to get paid?" uses a payment-lag measure sliced by
  `service_month` or `payment_month`, never `payer_submission_month`.

## 4. Document

Document:

- audience, scope, and out-of-scope topics;
- data sources and freshness;
- business glossary and default interpretations;
- sample questions and validated answer patterns;
- warehouse, owner, backup owner, and support route;
- permission model and sensitive-data behavior;
- benchmark suite, quality threshold, and latest result;
- known failure modes and how users should report a bad answer;
- creation or update procedure and environment substitutions;
- change history.

Provide a short user guide explaining how to ask specific questions, include
time periods, interpret rates, refine follow-ups, and provide thumbs-up or
thumbs-down feedback.

## 5. Deploy

1. Deploy and reconcile the source tables and metric view.
2. Create or clone a non-production Space.
3. Apply the reviewed definition with environment-correct identifiers.
4. Run the full benchmark set and resolve critical failures.
5. Test as representative consumer identities.
6. Obtain business-owner acceptance.
7. Promote by applying the same reviewed definition to the production Space.
8. Configure `CAN VIEW`, `CAN RUN`, `CAN EDIT`, and `CAN MANAGE` permissions
   according to role.
9. Share with a pilot group before broad release.
10. Record the Space ID, warehouse ID, commit SHA, benchmark result, and release
    date.

Cloning is useful for testing, but a clone is independent and does not copy
existing chat threads or Monitor data. Treat it as a new deployment, not a
synchronized branch.

## 6. Maintain

### Weekly during adoption

- Review the Monitor tab, negative feedback, unreviewed answers, common questions,
  and failed or slow SQL.
- Correct the semantic source when the problem is a metric definition; correct
  Genie instructions or examples when the source is already right.
- Convert recurring real questions and failures into benchmark cases.

### Monthly after stabilization

- Run the complete benchmark suite.
- Review accuracy trends, active users, question volume, warehouse performance,
  and permissions.
- Remove conflicting or obsolete instructions and examples.
- Review source changes and newly introduced categories.

### For every semantic change

- Update the metric view first.
- Update instructions, sample questions, examples, glossary, and gold SQL.
- Run benchmarks before promotion.
- Communicate changed meanings to users.

Retire a Space when its source is deprecated, ownership is missing, quality stays
below threshold, or a replacement has completed migration. Preserve the
definition and release record; remove access and links deliberately.

## Exit checklist

- [ ] Scope and audience are explicit.
- [ ] Sources are curated and governed.
- [ ] Definitions and defaults are unambiguous.
- [ ] Benchmark suite covers realistic, alternate, and unsafe questions.
- [ ] Accuracy meets the agreed threshold.
- [ ] Consumer permission tests pass.
- [ ] Monitoring and review ownership are assigned.
- [ ] Production Space maps to a reviewed definition and commit.

## Official references

- [Create and manage a Genie Space](https://docs.databricks.com/aws/en/genie/set-up)
- [Test and monitor a Genie Space](https://docs.databricks.com/aws/en/genie/monitor)
