# DESIGN.md: HedgeApple

## Brand
- Name: HedgeApple
- Logo URL: https://seal-nebraska.bbb.org/logo/ruhzbam/hedgeapple-0714-300184313.png

## Colours
- #ffffff — background (given)
- #1f2937 — text (suggested neutral)
- #2563eb — primary action (suggested)
- #d97706 — accent (suggested)

## Typography
- Suggested: Inter for interface text and headings, paired with Georgia for longer explanatory copy. Both are widely available; provide system fallbacks.

## Tone of voice
- Suggested: Write for online shoppers and showroom customers, plus the small internal team working with product and inventory data. Keep customer-facing language plain, specific, and reassuring; explain availability and update timing without overpromising. For internal operators, use concise labels, explicit statuses, timestamps, and actionable error details. The research describes shoppers and showroom customers, direct manufacturer-warehouse shipping, and customer concerns about inaccurate stock availability and delayed shipping. Avoid marketing or mission-statement language.

## Interface principles
1. Suggested: Make the core workflow obvious: import vendor data, validate it, review exceptions, then reconcile changes.
2. Suggested: Show inventory freshness and source timestamps prominently; distinguish current, stale, missing, and failed data states.
3. Suggested: Make failures traceable with row-level error reasons and a downloadable or inspectable reconciliation summary, rather than silently dropping records.
4. Suggested: Design dense catalog tables for scanning, with search, filters, stable identifiers, and clear before/after values.
5. Suggested: Keep key actions and status indicators usable on smaller screens; use clear labels and accessible contrast.

## Do / Don't
- Do: Present this as a prototype of a vendor-import and inventory-reconciliation workflow supporting the role's product, vendor-integration, and reporting responsibilities.
- Do: Use sample or synthetic vendor records and clearly label them as sample data; do not imply they are HedgeApple's real catalog or vendor feeds.
- Do: Show idempotent import outcomes, normalized fields, freshness indicators, validation errors, and a concise reconciliation report as proposed prototype capabilities.
- Do: State assumptions explicitly in the interface—for example, the sample schema and freshness threshold are illustrative and need confirmation against actual vendor contracts and business rules.
- Don't: Claim access to HedgeApple systems, real inventory, vendor APIs, or operational metrics.
- Don't: imply the prototype fixes shipping delays or guarantees stock; it demonstrates data handling and visibility only.
- Don't: use customer review excerpts or imply that review reports represent the experience of all customers.
- Don't: add unrelated applicant biography or features that do not support the role and data-reliability problem.
