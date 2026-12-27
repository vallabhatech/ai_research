# Keywords, Citations & Multi-Paper Comparison

Part 4 adds deterministic metadata extraction and comparison for selectable-text PDFs.

## Keywords and citations

The analysis page's **Keywords & Citations** tab reports ranked author-listed and
body-extracted keywords, numeric and author-year in-text citation markers, and
reference entries observed under a References/Bibliography heading. Reference
entries preserve the extracted raw text, observed year, reference marker, and
source page; missing bibliographic fields are not inferred.

`POST /api/metadata/extract` accepts a multipart `file` field containing one PDF.
The response includes the document ID, filename, page and word counts, keywords,
citation counts/top numeric markers, and parsed references.

## Compare papers

The **Compare Papers** tab accepts 2–4 PDFs, each up to 20 MB. The report includes
per-document keywords, citation counts, claim-evidence status counts,
reproducibility artifacts and score, and contribution/limitation/gap counts. It
also reports shared and per-document unique keywords, shared datasets/metrics/
frameworks, pairwise lexical similarity, and concise comparison highlights.

`POST /api/compare/analyze` accepts repeated multipart `files` fields. The
endpoint rejects a file count outside 2–4 and applies the same PDF parsing,
size, and page limits as the single-document API.

## Interpretation and limitations

Keyword extraction and reference parsing are deterministic heuristics over
extracted PDF text. Numeric citation markers are not resolved to reference
entries; author-year citations are counted but not ranked. Bibliography
formatting that does not resemble numbered or year-bearing entries may not be
parsed.

The pairwise score is cosine similarity over unigram counts. It indicates
lexical overlap only, not semantic equivalence, research quality, novelty, or
causation. Shared artifacts and highlights are also heuristic and can miss
equivalent names or report false matches. Review the cited passages and source
PDFs before relying on any result. Scanned PDFs without selectable text are not
OCR'd.

Run the API as described in [Readme.md](./Readme.md), then set
`NEXT_PUBLIC_RESEARCH_API_URL` for the frontend.
