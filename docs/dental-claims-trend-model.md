# Dental claims trend model

Reviewed 2026-07-01.

## What can and cannot be benchmarked

There is no authoritative, nationally representative public benchmark that
separates U.S. dental 277CA pre-adjudication rejection rates from final 835
denial rates. The CAQH Index reports dental transaction volume and electronic
adoption, and its provider survey asks about changes in selected denial
categories, but the published Index does not provide a national rejection and
denial percentage split.

The generator therefore labels its starting assumptions as a working prior:

| Measure | Prior |
|---|---:|
| Initial 277CA rejection | 4.0% |
| Final denial among accepted claims | 6.5% |
| Combined initial adverse outcome | 10.24% |
| Rejected claims eventually corrected | 85% |
| Partial payment among adjudicated claims | 12% |

The combined rate is centered within the 6–12% range reported by dental RCM
industry sources. It is not represented as an ADA, CAQH, or regulatory
benchmark. DentalXChange's reported 99% clean-claim rate is treated as a
high-performing vendor result, not a market-wide baseline.

## Evidence used for claim logic

The American Dental Association identifies several recurring dental claim
patterns:

- periodontal scaling/root planing has elevated denial and documentation
  friction;
- periodontal maintenance is frequently affected by plan and frequency
  limitations;
- core buildup is commonly disputed or bundled with a crown;
- radiographs, periodontal charting, and clinical narratives can be required
  for adjudication;
- correct CDT version, procedure selection, coverage exclusions, bundling,
  downcoding, frequency limitations, and coordination of benefits all affect
  payment.

The model translates those patterns into procedure-specific multipliers and
reason selection. For example, D4341 has more frequency, documentation, and
clinical denials than D1110; D2950 favors bundling CARC 97; orthodontic claims
favor authorization and benefit-maximum reasons; and an attachment-sensitive
claim without an attachment favors CARC 252 with a dental-specific RARC.

Eligibility checks, attachments, payer identity, and submitting organization
also alter risk. Payer and submitter effects are stable for a seed, so the same
entities retain their relative behavior across historical and daily runs.

## How history controls future days

At the end of the historical load, `generator_state.json` stores:

- the next patient, claim, and transaction identifiers;
- pending claim lifecycle events;
- the last generated date;
- learned month/day-of-week claim volume;
- recent organization, payer, and CDT mix;
- smoothed rejection, denial, correction, and partial-payment rates;
- observed rejection-code and denial-reason distributions.

The rate estimator uses empirical-Bayes smoothing:

```text
(observed events + prior rate × prior strength)
────────────────────────────────────────────────
        observations + prior strength
```

The default prior strength is 250 claims. Large histories therefore dominate
the prior, while small histories remain stable. After every daily run, the
profile is recalculated from all generated data. Historical reason-code
frequencies influence future code selection while procedure and attachment
context keep each individual code clinically and operationally plausible.

Pending claims continue naturally across runs. Future corrections, attachments,
status inquiries, and remittances are stored in the state file and emitted on
their scheduled day. Daily runs must be sequential, preventing a successful
date from being generated twice.

## Sources

- [2024 CAQH Index](https://www.caqh.org/hubfs/Index/2024%20Index%20Report/CAQH_IndexReport_2024_FINAL.pdf)
- [CAQH dental provider survey instrument](https://adanews.ada.org/media/lmufzlhj/final-2024_caqh_dental-provider_fillable.pdf)
- [ADA: Responding to Claim Rejections](https://www.ada.org/-/media/project/ada-organization/ada/ada-org/files/resources/practice/dental-insurance/responding-to-claim-rejections.pdf)
- [DentalXChange reported transaction and clean-claim metrics](https://www.dentalxchange.com/)
- [Zentist 2026 Dental RCM survey summary](https://www.businesswire.com/news/home/20260223464785/en/58-of-Dental-Practices-Commit-to-Automation-New-2026-RCM-Report-Finds)
- [Dental RCM industry denial-rate and reason estimates](https://elitedentalforce.com/pages/resources/articles/dental-claim-denial-rates-2025)

## Calibration guidance

For a specific clearinghouse, payer, or DSO, replace the working priors with
measured internal rates using consistent definitions:

- 277CA rejection rate: first rejected 277CA acknowledgements divided by first
  277CA acknowledgements;
- denial rate: denied adjudicated claims divided by all adjudicated claims;
- correction rate: initially rejected claims with a later accepted submission
  divided by initially rejected claims.

Do not combine rejections, denials, partial payments, and requests for
additional information into one metric without preserving those component
rates.

Historical-load priors can be overridden with
`--initial-rejection-rate`, `--denial-rate`,
`--rejection-correction-rate`, and `--partial-payment-rate`.
