# OECD AI patents – replication on PATSTAT Global

This repository replicates the AI-patent identification method of

> Dernis, H., Aranda, L., Guellec, D. and Liu, L. (2025), *Identifying emerging AI technologies using patent data: A semi-automated approach*, OECD Technical Paper, September 2025.

It applies the method to the **EPO PATSTAT Global (2026 Spring edition)** and extends the keyword search to non-English titles and abstracts. The output is one table listing every AI patent application:

| column | content |
|---|---|
| `appln_id` | PATSTAT application id |
| `classification` | `CORE_AI_CPC` (in a core AI CPC group) or `KEYWORD` (in an AI-related CPC group **and** at least one AI keyword in title/abstract). `CORE_AI_CPC` takes precedence. |
| `cpc` | CPC groups that qualified the application, `;`-separated (core groups for `CORE_AI_CPC`, AI-related groups for `KEYWORD`), e.g. `G06N3;G06F18` |
| `keywords` | AI keywords found in the title/abstract, in their canonical English form from the paper's Table A B.1, `;`-separated. Also filled for `CORE_AI_CPC` rows, where it can be empty. |

## Strategy (as in the paper)

An application is an **AI patent** if either:

1. **Core AI.** It has a CPC code in one of the 5 core AI groups: G06N3 (biological models / neural networks), G06N5 (knowledge-based models), G06N7 (specific mathematical models), G06N20 (machine learning) or G06F18 (pattern recognition).
2. **AI-related + keyword.** It has a CPC code in one of the 95 AI-related groups of Table A B.2 (B60W, B64U, G06F, G06J, G06N99, G06Q, G06T, G06V, G16B, G16C, G16H, G16Y, G16Z groups) **and** at least one of the 274 AI keywords of Table A B.1 in its title or abstract.

CPC groups are matched at main-group level, e.g. `G06N   3/006` → `G06N3`, and `G06T2207/20081` → `G06T2207`.

Text preparation follows Box 3.1 of the paper:
- tokenisation;
- stopword removal;
- keeping alphanumeric characters only;
- stemming (Snowball).

A keyword matches when its stemmed tokens appear **contiguously** in the stemmed text, within a sentence. The paper's three polysemic key phrases `attention (…) transformer`, `language (…) transformer` and `learning (…) transformer` allow up to 4 words between the two parts.

## What is new compared with the original strategy

| | OECD (2025) | This replication |
|---|---|---|
| **Languages** | English titles/abstracts | English **plus French, German, Chinese (simplified and traditional), Japanese and Korean**. Each of the 274 keywords was translated with common variants (e.g. JA kanji and katakana forms, DE compounds, ZH mainland and Taiwan vocabulary). The translations are LLM-drafted, manually reviewed and pruned of ambiguous short terms (see `config/translations/`). |
| **Non-Latin matching** | – | FR/DE: the same token pipeline with Snowball French/German stemmers and stopword lists. ZH/JA/KO: NFKC normalisation, whitespace removed, substring matching (Aho-Corasick). English matching runs on every text, so Latin acronyms inside CJK abstracts (CNN, LSTM, …) are caught. |
| **Scope** | PCT applications | Every application with a CPC code in `tls224_appln_cpc`, across all authorities and years. PCT subsets are used for the comparison below. |
| **Keyword source** | Base list + arXiv text mining, refreshed twice a year | Fixed to the published Table A B.1; no arXiv refresh |
| **Spelling** | as listed | British and American spellings folded (`optimisation` = `optimization`, `neighbour` = `neighbor`, `modelling` = `modeling`) |
| **`embedding`** | stemmed (`embed`) | matched unstemmed (`embedding(s)`), because the stem also matches *embedded* (systems), which is frequent in the AI-related G06F/B60W groups |
| **`… transformer` phrases** | word gap allowed | word gap of 0–4 words, and the literal word *transformer(s)* is required, not the stem *transform* (which would match *transformation*) |
| **Truncated keywords** | `connectionis`, `inductive logic programm` | prefix matches on unstemmed tokens |

Known limitations:
- German compounds only match as whole words: *Bilderkennung* matches, *Bilderkennungsverfahren* does not.
- Keywords that stem to the same form are reported once: `t s fuzzy system` → `fuzzy system`, because *t* and *s* are stopwords.
- Like the paper, stemming makes some keywords broad: `image processing` also matches *image processor*.

## Repository layout

```
config/
  cpc_groups.csv              5 core + 95 AI-related CPC groups (Table A B.2)
  keywords_en.csv             274 keywords (Table A B.1) with pattern type (phrase / gap / prefix)
  translations/{fr,de,zh,ja,ko}.csv   keyword_en -> translated term(s)
  stopwords/                  English, French and German stopword lists (NLTK)
src/
  settings.py                 paths and resources (environment variables)
  01_candidates.py            applications in the 100 CPC groups + their titles/abstracts
  matcher.py                  multilingual keyword matcher
  02_match.py                 parallel keyword matching
  03_build.py                 final table + summary
  04_compare_paper.py         statistics comparable with the paper
tests/test_matcher.py
```

## Running it

Requirements: Python ≥ 3.10, and the PATSTAT Global tables exported as **parquet, one file per table**, in a single folder. The pipeline uses `tls201_appln`, `tls202_appln_title`, `tls203_appln_abstr`, `tls224_appln_cpc`, `tls206_person` and `tls207_pers_appln`. PATSTAT is licensed by the EPO and is not included here.

```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt
cp config.example.env .env      # edit the paths, then:
set -a; . ./.env; set +a

.venv/bin/python -m pytest -q tests
.venv/bin/python src/01_candidates.py      # -> $WORK_DIR/cand_cpc.parquet, cand_text.parquet
.venv/bin/python src/02_match.py           # -> $WORK_DIR/matches.parquet
.venv/bin/python src/03_build.py           # -> $OUT_DIR/patstat_ai_patents.parquet (+ .csv), summary.md
.venv/bin/python src/04_compare_paper.py   # -> $OUT_DIR/paper_comparison.md
```

On a 20-core machine, step 1 takes about 20 s and step 2 about 70 s; step 2 processes 5.66M candidate applications.

## Base results (PATSTAT Global 2026 Spring)

**1,720,057 AI patent applications** (all authorities):

| classification | applications |
|---|---|
| CORE_AI_CPC | 1,204,983 |
| KEYWORD | 515,074 |

**Contribution of the multilingual extension.** Matches from the non-English matchers in `KEYWORD` rows: JA 8,003, KO 6,340, DE 5,319, FR 1,757, ZH 1,332. **20,672 `KEYWORD` applications (4%) qualify only through a non-English keyword.** Most CN/JP/KR applications already carry English titles and abstracts in PATSTAT, which limits the gain.

Most frequent keywords among all AI applications: neural network (230k), image processing (178k), machine learning (151k), artificial intelligence (122k), feature extraction (105k), model training (102k), learning model (98k), deep learning (93k).

### Comparison with the paper (PCT applications)

The paper's indicators use PCT applications by priority year, and inventor location with fractional counts. Paper values marked "~" are read off its charts. The paper's 2021–23 figures are nowcasts based on PATSTAT Spring 2024 and PATENTSCOPE; ours are observed counts.

**AI PCT applications by priority year (paper Fig. 4.1, Annex E)**

| priority year | paper | this replication | AI share of all PCT, ours (paper) |
|---|---|---|---|
| 2010 | ~1,200 | 1,236 | 0.7% |
| 2015 | ~3,700 | 3,613 | 1.7% (~1.8%) |
| 2016 | ~5,600 | 5,510 | 2.4% (~2.4%) |
| 2017 | ~8,100 | 8,074 | 3.3% (~3.3%) |
| 2018 | ~11,500 | 11,545 | 4.5% (~4.5%) |
| 2019 | ~13,400 | 13,593 | 5.2% (~5.2%) |
| 2020 | ~15,700 | 15,971 | 5.8% (~5.8%) |
| 2021 | ~16,500 (nowcast) | 15,375 | 5.6% (~6.1% nowcast) |
| 2022 | ~15,900 (nowcast) | 13,869 | 5.2% (~6.0% nowcast) |
| 2023 | ~17,000 (nowcast) | 14,357 | 5.4% (>6% nowcast) |

For 2010–2020 the replication is within about 2% of the paper every year. For 2021–23, observed counts are 7–17% below the paper's nowcasts: AI patenting slowed after 2020 more than the paper projected. By filing year (paper Annex D), 2018–21: 8,826 / 12,506 / 14,505 / 15,565, against roughly 8.7k / 12.5k / 14.3k / 15k in the paper.

**Inventor-country shares of AI PCT patents, % (paper Fig. 4.3)**

| | 2010–13 paper / ours | 2014–16 paper / ours | 2020–23 paper / ours |
|---|---|---|---|
| China | ~7.5 / 8.2 | ~21 / 19.9 | 30.6 / 28.4 |
| United States | ~33.5 / 34.7 | ~33 / 35.3 | 27 / 28.8 |
| Japan | ~29 / 24.8 | ~19 / 18.5 | 10.5 / 11.1 |
| EU27 | ~13.5 / 14.3 | ~9.8 / 10.0 | ~9.5 / 10.0 |
| Korea | ~4.5 / 4.9 | ~5.5 / 4.4 | ~9.2 / 9.7 |
| Germany | ~4.1 / 4.6 | ~2.8 / 2.9 | ~3.5 / 3.6 |

**Top keywords, PCT priority year 2020 (paper Fig. 4.2)**

| keyword | paper | ours |
|---|---|---|
| neural network | ~2,700 | 2,687 |
| machine learning | ~2,560 | 2,599 |
| artificial intelligence | ~1,720 | 1,667 |
| image processing | ~1,480 | 1,532 |
| learning model | ~1,470 | 1,594 |
| training data | ~750 | 751 |
| deep learning | ~640 | 637 |
| model training | ~400 | 922 |

Two keywords appear in our top 10 but not in the paper's: *machine learning model* (1,111) and *neural network model* (490). The paper may have counted nested keywords only once.

**Share of PCT 2018–21 applications with ≥1 keyword, by CPC group (paper Table A A.2)**

| CPC group | paper | ours |
|---|---|---|
| G06N3 | 69% | 70.0% |
| G06N20 | 56% | 57.4% |
| G06F18 | 53% | 57.0% |
| G06N7 | 53% | 53.9% |
| G06N5 | 51% | 53.2% |
| G06V10 | 46% | 47.9% |
| B64U10 | 36% | 35.6% |
| G06T7 | 33% | 35.1% |
| B60W60 | 29% | 30.8% |
| G16H50 | 26% | 27.0% |
| G06F16 | 17% | 18.2% |
| G06Q10 | 12% | 12.7% |

`src/04_compare_paper.py` writes the full set of tables, for all 100 CPC groups.

## License

Code: MIT. The CPC groups and keyword list come from the OECD paper (CC BY 4.0). PATSTAT data is not distributed.
