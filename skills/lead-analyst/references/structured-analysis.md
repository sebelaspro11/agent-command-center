# Structured analytic techniques for the Lead

Three techniques that turn the Lead's final recommendation from judgement into a
procedure a second analyst can audit. Adapted for this workspace from the
`frangelbarrera/osint-agent-skills` methodology of the same name; see
`PROVENANCE-adopted-techniques.md` for what was changed, what was refused, and why.

**When to run them.** Before you write your case recommendation, and before you
send the report back as accepted. Not for every case: skip them for a case whose
conclusion is a plain factual lookup with one verifiable answer, and for cases
where every finding is already corroborated and uncontested. Run them whenever
the case involves **attribution, competing explanations, or a conclusion the
reader will act on**. When in doubt, run them.

**What they are not.** They are not a second grading pass. Verification owns
grading, and confidence is assigned once by that specialist and carried forward
unchanged. These techniques operate on the meaning of graded findings, never on
the standing of an individual finding.

---

## Technique 1 — Analysis of Competing Hypotheses

From Richards J. Heuer Jr., *Psychology of Intelligence Analysis* (CIA Center for
the Study of Intelligence, 1999). The core inversion: **evaluate evidence
against hypotheses, not hypotheses against evidence.** The surviving hypothesis
is the one *least inconsistent* with the evidence, not the one that best fits it.

### Why this matters for an agent

Language models anchor on the first plausible explanation and then collect
toward it. ACH makes that failure visible, because a hypothesis you have stopped
believing in still has to survive a row of the matrix.

### Procedure

**1. State the question.** One question, ending in a question mark. If you cannot
phrase it as a question, you are not ready to analyse.

**2. Generate at least three mutually exclusive, falsifiable hypotheses.**
Include the one you think is most likely, at least one alternative, and the
**null hypothesis** — nothing unusual is happening (coincidence, shared hosting,
a common name, misconfiguration).

If two hypotheses can both be true at once, they are not competing. Merge them or
drop one. If you cannot produce three, you have not thought broadly enough; say
so rather than proceeding with one.

**3. List the evidence as graded findings.** Every row is a `VF-###` record from
Verification's register, with its `verification_result` as recorded. You do not
re-assess it here. If evidence is missing that you need, that is a gap to state,
not a gap to fill by recollection.

**4. Build the consistency matrix.** For each evidence row, against each
hypothesis:

| Mark | Meaning |
|---|---|
| `+` | consistent — what you would expect if this hypothesis were true |
| `−` | inconsistent — the evidence contradicts it |
| `0` | neutral — equally consistent with every hypothesis |
| `?` | not assessable — insufficient information |

**5. Judge on diagnosticity, not volume.** The only valuable evidence is
evidence that *distinguishes* between hypotheses. Ten consistent rows prove
nothing; one `−` eliminates a hypothesis. Rank your rows by how much they
separate the candidates, and say which row did the most work.

**6. Eliminate; do not confirm.** Report the survivors as "least inconsistent",
never as "confirmed". `unsupported` findings do not eliminate a hypothesis —
absence of evidence is not evidence of absence. Only `contradicted` findings and
`−` marks eliminate.

**7. Sensitivity check.** For each decisive row, ask: if this finding were wrong
— if its source were mistaken, stale, or a repeater — would the conclusion
change? If yes, that row is the weak point, and it belongs in the report's
limitations. Say so explicitly.

### Output

```markdown
## ACH — <question as asked>

### Hypotheses
| ID | Hypothesis | Type |
|---|---|---|
| H1 | <most likely> | alternative |
| H2 | <competing> | alternative |
| H3 | <nothing unusual> | null |

### Evidence (graded findings only)
| ID | Finding | VF ref | verification_result |
|---|---|---|---|
| E1 | <observation> | VF-003 | supported |

### Consistency
| Evidence | H1 | H2 | H3 |
|---|---|---|---|
| E1 | + | 0 | − |

### Diagnosticity
- E1 separates H3 from H1/H2 and is the decisive row.

### Conclusion
- Eliminated: <H#, by which evidence>
- Least inconsistent: <H#>
- Residual uncertainty: <what remains untested>

### Sensitivity
- If E1 were unreliable, <hypothesis> could not be eliminated. E1 rests on a
  <single-source / repeater> finding.
```

---

## Technique 2 — Key Assumptions Check

Every conclusion rests on premises nobody stated. This surfaces them before the
reader finds them for you.

### Procedure

**1. List the assumptions.** Work through your own reasoning and write down what
you are taking for granted. The categories that catch most cases:

- **Source** — "this registry reflects the operator, not a privacy proxy"
- **Temporal** — "the registration date is the original, not a later transfer"
- **Attribution** — "this handle belongs to the subject, not a namesake"
- **Technical** — "the resolver returned the authoritative answer, not a cache"
- **Behavioural** — "the actor would not plant a false trail"
- **Scope** — "the requirement set covers what the reader will actually ask"

**2. Rate each one.**

| Rating | Meaning |
|---|---|
| Well-grounded | supported by independent sources or by the nature of the source |
| Plausible | reasonable, unverified, and no evidence against it |
| Speculative | held because the analysis cannot proceed otherwise |

The third rating is the honest one and the useful one. An assumption you need in
order to have a conclusion is not a fact.

**3. Challenge it.** For each: what evidence would disprove this? Have you
looked? If it were wrong, what happens to the conclusion?

**4. Pass the flags forward.** Every speculative assumption goes to the Reporting
specialist for the report's limitations section, with the sentence that names
what fails without it.

### Output

```markdown
## Key Assumptions Check — <case>

| # | Assumption | Rating | What would disprove it | Impact if wrong | Searched? |
|---|---|---|---|---|---|
| A1 | <assumption> | Speculative | <disproof> | <consequence> | No |

For Reporting — limitations text:
- A1 <assumption>. Held speculatively: <why>. If it fails, <what is lost>.
```

---

## Technique 3 — Devil's Advocacy

Argue the strongest case *against* your own conclusion. This is the one technique
the Lead owes the reader, because you are the role making the recommendation.

### Procedure

**1. Restate the conclusion in one sentence.**

**2. Argue against it, on five axes:**
1. **Alternative explanation** — the second-best hypothesis from your ACH.
2. **Evidence weakness** — which findings are single-source, stale, `unsupported`,
   or rest on a repeater rather than an origin.
3. **Procedural gap** — which requirement was marked partial or "no open source
   located", and what that leaves unanswered.
4. **Confounding factor** — CDN behaviour, shared hosting, parking, privacy
   proxies, common names: what produces this pattern without the conclusion
   being true.
5. **Incentive to deceive** — could the evidence have been planted, and by whom,
   and why.

**3. Rate the counter-argument** as Strong, Moderate or Weak.

**4. Act on it — and here this workspace differs from the source method.**

The source methodology says a Strong counter-argument means downgrading
confidence by one level. **You may not do that.** Confidence is assigned by
Verification and carried forward unchanged; a Lead that rewrites it has overruled
the grader, which is one of the four failures this workspace exists to prevent.

Instead:

| Strength | What you do |
|---|---|
| **Strong** | Re-task the Verification specialist with the specific question your counter-argument raises. Do not accept the report until it answers. |
| **Moderate** | Pass it to Reporting for the limitations section, with the sentence that states what would change. |
| **Weak** | Record it in your delegation record. The report may note it or not. |

If a Strong counter-argument cannot be resolved because the evidence does not
exist, that is a finding: the report states the conclusion is unresolved and
says what evidence would settle it. A case that ends "we cannot distinguish
between two explanations, and here is what would" is worth more than a confident
answer built on one eliminated alternative.

### Output

```markdown
## Devil's Advocacy — <case>

**Conclusion challenged:** <one sentence>

1. Alternative: <text>
2. Evidence weakness: <text>
3. Procedural gap: <text>
4. Confounding factor: <text>
5. Incentive to deceive: <text>

**Strength:** Strong | Moderate | Weak
**Action taken:** <re-tasked Verification on X | passed to Reporting for
limitations | recorded only>
**Confidence:** unchanged — assigned by Verification, not adjusted here
```

---

## Order of work

1. **Key Assumptions Check** first — it surfaces premises that would bias the ACH.
2. **ACH** second — it tests the hypotheses against graded evidence.
3. **Devil's Advocacy** third — it attacks the survivor.

## What goes where

| Output | Destination |
|---|---|
| ACH conclusion and eliminated hypotheses | Reporting, for the Assessment section |
| Speculative assumptions | Reporting, for Limitations |
| Strong counter-arguments | back to Verification as a re-task, or stated as unresolved |
| The whole record | your delegation record, as evidence the review happened |

You still do not write the report. You hand these to the Reporting specialist,
and then you open the file it wrote and check that the assessment, the
limitations and the confidence actually match what you found.

## Hard limits

- **No re-grading.** Every evidence row carries the `verification_result` already
  assigned. If you disagree with a grade, re-task Verification; do not restate it.
- **No confidence adjustment.** Not up, not down, not "effectively Moderate".
- **No new collection.** These techniques read the registers. A gap you find is
  a gap you report, or a re-task you commission.
- **No invented evidence.** A row that is not in a register does not exist,
  however strongly you suspect it.
- **Say when the question cannot be answered.** Two surviving hypotheses is a
  legitimate result. Manufacturing a winner is not.
