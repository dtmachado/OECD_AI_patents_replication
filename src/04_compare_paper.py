"""Step 4: statistics comparable with the OECD (2025) paper.

All on PCT applications (appln_kind 'W'):
  - AI applications and share of all PCT by priority year (paper Fig. 4.1 / Annex E)
  - AI applications by filing year (paper Annex D, Fig. A D.1)
  - inventor-country shares, fractional counts (paper Fig. 4.3)
  - top keywords, priority year 2020 (paper Fig. 4.2)
  - share of PCT 2018-21 applications with >=1 keyword per CPC group (paper Table A A.2)
Writes output/paper_comparison.md.
"""
import sys
from pathlib import Path
import duckdb

sys.path.insert(0, str(Path(__file__).resolve().parent))
from settings import PATSTAT_DIR as D, WORK_DIR as W, OUT_DIR as O, N_PROCS, DUCKDB_MEMORY  # noqa: E402

EU27 = ('AT', 'BE', 'BG', 'HR', 'CY', 'CZ', 'DK', 'EE', 'FI', 'FR', 'DE', 'GR', 'HU', 'IE', 'IT',
        'LV', 'LT', 'LU', 'MT', 'NL', 'PL', 'PT', 'RO', 'SK', 'SI', 'ES', 'SE')

con = duckdb.connect()
con.execute(f"SET threads={N_PROCS}; SET memory_limit='{DUCKDB_MEMORY}'")
con.execute(f"""CREATE TABLE pct AS SELECT appln_id, earliest_filing_year py, appln_filing_year fy
                FROM '{D}tls201_appln.parquet' WHERE trim(appln_kind) = 'W'""")
con.execute(f"CREATE TABLE ai AS SELECT * FROM '{O}/patstat_ai_patents.parquet'")
con.execute("CREATE TABLE aip AS SELECT ai.*, py, fy FROM ai JOIN pct USING (appln_id)")

L = ['# Comparison with OECD (2025), PCT applications\n']


def tbl(title, sql):
    r = con.execute(sql)
    cols = [d[0] for d in r.description]
    L.append(f'\n## {title}\n\n| ' + ' | '.join(cols) + ' |\n|' + '---|' * len(cols))
    for row in r.fetchall():
        L.append('| ' + ' | '.join(f'{v:,}' if isinstance(v, int) and 'year' not in c else str(v)
                                   for c, v in zip(cols, row)) + ' |')


tbl('AI PCT applications by priority year', """
    SELECT py AS priority_year, count(*) AS pct_total, count(ai.appln_id) AS ai,
           count(ai.appln_id) FILTER (WHERE classification = 'CORE_AI_CPC') AS ai_core,
           round(100.0 * count(ai.appln_id) / count(*), 2) AS ai_share_pct
    FROM pct LEFT JOIN ai USING (appln_id) WHERE py BETWEEN 2010 AND 2024 GROUP BY 1 ORDER BY 1""")
tbl('AI PCT applications by filing year', """
    SELECT fy AS filing_year, count(*) AS ai FROM aip WHERE fy BETWEEN 2010 AND 2024 GROUP BY 1 ORDER BY 1""")
tbl('Top 10 keywords, priority year 2020', """
    SELECT k AS keyword, count(*) AS n FROM (SELECT unnest(string_split(keywords, ';')) k FROM aip
    WHERE py = 2020 AND keywords <> '') GROUP BY 1 ORDER BY n DESC LIMIT 10""")

con.execute(f"""
CREATE TABLE frac AS
WITH inv AS (
  SELECT DISTINCT pa.appln_id, p.person_ctry_code ctry
  FROM '{D}tls207_pers_appln.parquet' pa JOIN '{D}tls206_person.parquet' p USING (person_id)
  WHERE pa.invt_seq_nr > 0 AND pa.appln_id IN (SELECT appln_id FROM aip)
    AND coalesce(trim(p.person_ctry_code), '') <> '')
SELECT appln_id, ctry, 1.0 / count(*) OVER (PARTITION BY appln_id) AS w FROM inv""")
for lo, hi in [(2010, 2013), (2014, 2016), (2020, 2023)]:
    x = f"SELECT ctry, sum(w) n FROM frac JOIN aip USING (appln_id) WHERE py BETWEEN {lo} AND {hi} GROUP BY 1"
    tbl(f'Inventor-country shares (fractional), priority {lo}-{hi}', f"""
        WITH x AS ({x}), y AS (SELECT ctry, n FROM x UNION ALL
                               SELECT 'EU27', sum(n) FROM x WHERE ctry IN {EU27})
        SELECT ctry AS country, round(100 * n / (SELECT sum(n) FROM x), 1) AS share_pct
        FROM y ORDER BY n DESC LIMIT 16""")

tbl('Share of PCT 2018-21 applications with >=1 keyword, by CPC group (paper Table A A.2)', f"""
    WITH a AS (SELECT appln_id FROM pct WHERE fy BETWEEN 2018 AND 2021),
         g AS (SELECT appln_id, unnest(list_concat(coalesce(core_groups, []), coalesce(related_groups, []))) grp
               FROM '{W}/cand_cpc.parquet' JOIN a USING (appln_id))
    SELECT grp AS cpc_group, count(*) AS pct_appln, round(100.0 * count(m.appln_id) / count(*), 1) AS pct_with_keyword
    FROM g LEFT JOIN '{W}/matches.parquet' m USING (appln_id)
    GROUP BY 1 ORDER BY pct_with_keyword DESC""")

(O / 'paper_comparison.md').write_text('\n'.join(L) + '\n', encoding='utf-8')
print('\n'.join(L))
