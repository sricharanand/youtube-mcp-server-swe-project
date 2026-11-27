---
title: TF-IDF and Cosine Similarity
type: resource-note
author: Sricharan Anand
status: reviewed
created: 2026-11-09
source: "https://nlp.stanford.edu/IR-book/pdf/irbookonlinereading.pdf"
requirements: [FR-1.3, FR-1.7, FR-2.3, FR-3.2, FR-3.4]
---

# TF-IDF and Cosine Similarity

## Summary
TF-IDF turns a piece of text into a list of word weights. A word weighs more when it is frequent in that text and rare in the other texts. Cosine similarity compares two such lists by the angle between them and gives a score from 0 (no shared weighted words) to 1 (the same direction). The YouTube API has no related-videos endpoint, so we apply this pair of techniques to titles, descriptions and tags to rank similar videos and channels. The method matches words, not meanings, and "matrix" and "matrices" count as different words unless we reduce words to their stems.

## Key points
- **Preparation:** make the text lowercase, split it into words, drop a small list of stop words and count the rest.
- **Term frequency:** tf(t, d) = the number of times word t appears in text d, divided by the number of words in d.
- **Inverse document frequency:** idf(t) = ln(N / df(t)), where N is the number of texts and df(t) is the number of texts that contain t. A word found in every text gets idf 0.
- **Weight:** tf x idf. A text becomes a vector with one weight per word.
- **Cosine similarity:** cos(a, b) = (a . b) / (|a| x |b|), the dot product divided by the product of the vector lengths. With non-negative weights the result lies between 0 and 1.
- **Variants exist.** The textbook (Manning, Raghavan and Schutze, chapter 6) describes several, such as damping the term frequency with a logarithm. The example below uses the simplest one.
- **Libraries may differ.** Implementations can add smoothing or other options, so expected values in tests must be computed with the same formula as the code.

### Worked example (3 video descriptions)
N = 3 texts, stop words removed ("on", "and", "with"), no stemming.

| Text | Description | Words kept |
|---|---|---|
| D1 (seed) | linear algebra lecture on vectors and matrices | linear, algebra, lecture, vectors, matrices (5) |
| D2 | matrices and linear transformations explained | matrices, linear, transformations, explained (4) |
| D3 | easy pasta recipe with tomato sauce | easy, pasta, recipe, tomato, sauce (5) |

**idf:** "linear" and "matrices" appear in 2 of 3 texts, so idf = ln(3/2) = 0.4055. Every other word appears in 1 text, so idf = ln(3) = 1.0986.

**Weights (tf x idf):**
- D1 (tf = 1/5 = 0.2): algebra, lecture, vectors = 0.2197 each; linear, matrices = 0.0811 each. Length = 0.3975.
- D2 (tf = 1/4 = 0.25): explained, transformations = 0.2747 each; linear, matrices = 0.1014 each. Length = 0.4140.
- D3 (tf = 0.2): all five words = 0.2197 each. Length = 0.4913.

**Cosine similarity:**
- D1 and D2 share "linear" and "matrices". Dot product = 2 x (0.0811 x 0.1014) = 0.0164. cos = 0.0164 / (0.3975 x 0.4140) = **0.100** (0.0999 before rounding).
- D1 and D3 share no words, so cos = **0**.

For the seed D1, the ranking is D2 (0.100) first and D3 (0) second. The score for D2 is low because the two words it shares are common in this small collection. This is why FR-1.3 combines the text score with category, duration and channel features.

## How this applies to our project
- **FR-1.3 and FR-2.3:** the text feature is the cosine similarity of the TF-IDF vectors built from title, description and tags (and, for channels, description, keywords and top-video tags). The project uses equal weights as its initial baseline: for video similarity, 0.25 each for TF-IDF cosine similarity, category match, duration closeness and channel overlap; for channel similarity, 1/3 each for TF-IDF cosine similarity, category-mix and subscriber-band closeness. These are transparent baseline weights, not empirically tuned values, and may be revised if evaluation data later justifies different weights.
- **FR-1.7:** when tags are missing, the vector is built from the title and description alone.
- **FR-3.2 and FR-3.4:** the user profile is a vector built by combining the vectors of the user's liked videos, playlist videos and subscribed channels. Candidates are ranked by cosine similarity to it. Whether to add or average the vectors is a design-stage choice.
- **Unit tests (TQ-1):** use the example above as a fixture. Expect cos(D1, D2) = 0.100 within 0.001 and cos(D1, D3) = 0. Also test that identical texts give 1.0 and that an empty text gives 0 (never a division by zero).
- **Ties:** candidates with equal scores need a fixed tie-break rule, so the same input always gives the same order (FR-1.3 AC-2).
- **Design-stage question:** computing idf over a small candidate pool gives unstable values. A fixed background collection is an alternative. This does not change any requirement.

## Links
- Related notes: [[youtube-api-missing-endpoints]], [[srs-conventions]]
- Issues / PRs: #14, #21
