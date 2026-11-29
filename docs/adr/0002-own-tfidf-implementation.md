# ADR-0002: Own TF-IDF implementation (scikit-learn as test oracle only)

- Status: Accepted
- Date: 2026-11-27
- Deciders: Sricharan Anand, reviewed by Thapan K
- Requirements: FR-1.3, FR-2.3, FR-3.2, FR-1.7, QA-MAINT-1
- Sources: [[tf-idf-cosine-similarity]]

## Context
The YouTube API has no related-videos endpoint, so similarity is computed from
metadata (Project Statement, implementation note). FR-1.3, FR-2.3 and FR-3.2
need TF-IDF cosine similarity over a small corpus per request (the seed plus
at most about 150 candidates, or the user's profile documents plus
candidates). Every team member must be able to explain every merged line
(SDLC section 6).

## Decision
1. TF-IDF and cosine are implemented in domain/tfidf.py with plain dicts as
   sparse vectors: tf = count / len(doc); idf = ln((1 + N) / (1 + df)) + 1;
   vectors are L2-normalised; cosine is the dot product clipped to [0, 1].
   An empty document is the zero vector and scores 0, never NaN.
2. scikit-learn is a dev dependency only. An oracle test checks that our
   cosine matrix equals TfidfVectorizer(smooth_idf=True, sublinear_tf=False,
   norm="l2") within 1e-9 when all field weights are 1.
3. Text is prepared in domain/text.py: NFKC normalisation, lowercase, URLs,
   emails and hashtags removed, English and YouTube-boilerplate stopwords
   dropped, only the first 1,000 characters of a description used, and
   multi-word tags also kept as a joined token (linear_algebra).
4. Field weights are title x2, tags x1.5, description x1, applied to the
   counts before TF when a document is built. Changing them needs a new ADR.
   Implemented as repeat counts 4, 3 and 2, which keep the same ratios.

## Consequences
- Good: about 40 readable lines that the whole team can explain; fully
  deterministic; the oracle test shows the result matches a reference
  implementation; no third-party imports in the TF-IDF code.
- Cost: we own the maths, so bugs are ours. Mitigated by the oracle test and
  property tests (scores in [0, 1], same input gives same output).
- Risk: IDF is computed from a small per-request corpus and is noisy. Accepted
  because ranking only needs the relative order within one request.

## Alternatives considered
- scikit-learn at runtime: pulls in scipy and hides tokenisation and
  smoothing defaults, which makes behaviour harder to explain and test.
- Dense vectors over a fixed vocabulary: no benefit at this corpus size and
  needs a global vocabulary.
  
