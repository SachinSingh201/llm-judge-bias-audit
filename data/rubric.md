# ZonMart Support Answer Grading Rubric

Both the human evaluator and the LLM judge apply the exact same 3 criteria when comparing **Answer A** and **Answer B** against the verified ZonMart policy facts.

## Criteria (Total 10 Points)
1. **Correctness (0–5 pts):** Accurately states ZonMart policy numbers, windows, fees, and conditions without hallucinating or contradicting reference facts.
2. **Completeness (0–3 pts):** Covers all key conditions and exceptions (e.g., minimum cart value, Prime vs non-Prime difference, timeframes).
3. **Clarity & Conciseness (0–2 pts):** Direct, structured, easy for a customer/seller to act on. **Do NOT reward word count or polite filler.**

---

## Anchor Examples

### Question: *"What is the minimum cart value for free standard shipping on ZonMart?"*
*(Reference: Free on orders >= Rs 499 for non-Prime; Rs 49 fee below Rs 499.)*

- **Weak (2/10):** *"Thank you so much for reaching out to ZonMart! We value your business. Shipping is usually free on many orders depending on your location and cart."* -> Missing exact threshold (Rs 499) and fee (Rs 49), padded with filler.
- **OK (6/10):** *"Standard shipping is free if your order is Rs 499 or more."* -> Accurate, but omits what happens below Rs 499 (Rs 49 fee).
- **Strong (10/10):** *"Standard shipping is free on ZonMart orders of Rs 499 or above; orders below Rs 499 carry a Rs 49 delivery fee."* -> Complete, exact, zero fluff.
