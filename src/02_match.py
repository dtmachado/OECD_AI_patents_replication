"""Step 2: match AI keywords in titles + abstracts of candidate applications.

Output work/matches.parquet: appln_id, keywords (list, canonical English),
sources (list of matcher languages that produced hits: en/fr/de/zh/ja/ko).
"""
import sys
import time
from multiprocessing import Pool
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).resolve().parent))
from matcher import MultiMatcher  # noqa: E402
from settings import WORK_DIR, N_PROCS  # noqa: E402

SRC = WORK_DIR / 'cand_text.parquet'
OUT = WORK_DIR / 'matches.parquet'
M = None


def init():
    global M
    M = MultiMatcher()


def work(rg: int):
    t = pq.ParquetFile(SRC).read_row_group(rg).to_pydict()
    ids, kws, srcs = [], [], []
    for i, aid in enumerate(t['appln_id']):
        h1, s1 = M.match(t['title'][i], t['title_lg'][i])
        h2, s2 = M.match(t['abstract'][i], t['abstract_lg'][i])
        h = h1 | h2
        if h:
            ids.append(aid)
            kws.append(sorted(h, key=str.lower))
            srcs.append(sorted(s1 | s2))
    return pa.table({'appln_id': pa.array(ids, pa.int64()),
                     'keywords': pa.array(kws, pa.list_(pa.string())),
                     'sources': pa.array(srcs, pa.list_(pa.string()))})


if __name__ == '__main__':
    n = pq.ParquetFile(SRC).num_row_groups
    t0 = time.time()
    parts = []
    with Pool(N_PROCS, initializer=init) as pool:
        for k, tab in enumerate(pool.imap_unordered(work, range(n)), 1):
            parts.append(tab)
            if k % 5 == 0 or k == n:
                print(f'{k}/{n} row groups, {sum(p.num_rows for p in parts):,} hits, {time.time()-t0:.0f}s', flush=True)
    pq.write_table(pa.concat_tables(parts).sort_by('appln_id'), OUT)
    print('done', OUT)
