"""Step 3: build the final AI-patent table and a summary with paper benchmarks."""
import sys
from pathlib import Path
import duckdb

sys.path.insert(0, str(Path(__file__).resolve().parent))
from settings import PATSTAT_DIR, WORK_DIR, OUT_DIR, N_PROCS, DUCKDB_MEMORY  # noqa: E402

W, O = WORK_DIR, OUT_DIR
O.mkdir(parents=True, exist_ok=True)
D = PATSTAT_DIR

con = duckdb.connect()
con.execute(f"SET threads={N_PROCS}; SET memory_limit='{DUCKDB_MEMORY}'")
con.execute(f"""
CREATE TABLE ai AS
SELECT c.appln_id,
       CASE WHEN len(coalesce(c.core_groups, [])) > 0 THEN 'CORE_AI_CPC' ELSE 'KEYWORD' END AS classification,
       array_to_string(CASE WHEN len(coalesce(c.core_groups, [])) > 0 THEN c.core_groups
                            ELSE c.related_groups END, ';') AS cpc,
       array_to_string(m.keywords, ';') AS keywords,
       m.sources
FROM '{W}/cand_cpc.parquet' c
LEFT JOIN '{W}/matches.parquet' m USING (appln_id)
WHERE len(coalesce(c.core_groups, [])) > 0 OR m.appln_id IS NOT NULL
""")
con.execute(f"COPY (SELECT appln_id, classification, cpc, keywords FROM ai ORDER BY appln_id) "
            f"TO '{O}/patstat_ai_patents.parquet' (FORMAT parquet)")
con.execute(f"COPY (SELECT appln_id, classification, cpc, keywords FROM ai ORDER BY appln_id) "
            f"TO '{O}/patstat_ai_patents.csv' (HEADER, DELIMITER ',')")

L = ['# PATSTAT 2026 Spring – AI patents (OECD 2025 method)\n']


def tbl(title, sql):
    r = con.execute(sql)
    cols = [d[0] for d in r.description]
    rows = r.fetchall()
    L.append(f'\n## {title}\n\n| ' + ' | '.join(cols) + ' |\n|' + '---|' * len(cols))
    for row in rows:
        L.append('| ' + ' | '.join(f'{v:,}' if isinstance(v, int) and c != 'filing_year' else str(v) for c, v in zip(cols, row)) + ' |')


tbl('By classification', "SELECT classification, count(*) n FROM ai GROUP BY 1 ORDER BY 1")
tbl('Keyword match sources (KEYWORD rows; language of matcher that hit)',
    "SELECT s, count(*) n FROM (SELECT unnest(sources) s FROM ai WHERE classification='KEYWORD') GROUP BY 1 ORDER BY n DESC")
tbl('Rows where hits came only from non-English matchers',
    "SELECT classification, count(*) n FROM ai WHERE NOT list_contains(sources, 'en') GROUP BY 1")
tbl('Top 40 keywords (all AI rows)',
    "SELECT k, count(*) n FROM (SELECT unnest(string_split(keywords, ';')) k FROM ai WHERE keywords <> '') GROUP BY 1 ORDER BY n DESC LIMIT 40")
tbl('AI applications by filing year (all authorities) and PCT share',
    f"""WITH a AS (SELECT appln_id, appln_filing_year y, appln_kind FROM '{D}tls201_appln.parquet'),
         pct AS (SELECT y, count(*) n_pct FROM a WHERE trim(appln_kind)='W' GROUP BY 1)
    SELECT a.y AS filing_year, count(*) n_ai, count(*) FILTER (WHERE trim(a.appln_kind)='W') n_ai_pct,
           round(100.0*count(*) FILTER (WHERE trim(a.appln_kind)='W')/any_value(pct.n_pct),2) pct_share_of_pct
    FROM ai JOIN a USING (appln_id) JOIN pct USING (y)
    WHERE a.y BETWEEN 2010 AND 2025 GROUP BY 1 ORDER BY 1""")
tbl('Benchmark vs paper Table A A.2: PCT 2018-21, share with >=1 keyword per CPC group',
    f"""WITH a AS (SELECT appln_id FROM '{D}tls201_appln.parquet'
                WHERE trim(appln_kind)='W' AND appln_filing_year BETWEEN 2018 AND 2021),
         g AS (SELECT appln_id, unnest(list_concat(coalesce(core_groups,[]), coalesce(related_groups,[]))) grp
               FROM '{W}/cand_cpc.parquet' JOIN a USING (appln_id))
    SELECT grp, count(*) n_pct, round(100.0*count(m.appln_id)/count(*),1) pct_kw
    FROM g LEFT JOIN '{W}/matches.parquet' m USING (appln_id)
    WHERE grp IN ('G06N3','G06N20','G06F18','G06N7','G06N5','G06V10','G06T7','G06Q10','G06F16','B64U10','G16H50','B60W60')
    GROUP BY 1 ORDER BY pct_kw DESC""")
L.append('\nPaper Table A A.2 (PCT 2018-21): G06N3 21,682/69%; G06N20 13,615/56%; G06F18 13,507/53%; '
         'G06N7 2,920/53%; G06N5 5,939/51%; G06V10 14,338/46%; B64U10 2,286/36%; G06T7 22,857/33%; '
         'B60W60 2,732/29%; G16H50 9,157/26%; G06F16 20,840/17%; G06Q10 17,526/12%.')
(O / 'summary.md').write_text('\n'.join(L) + '\n', encoding='utf-8')
print('\n'.join(L))
