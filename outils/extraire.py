"""Écrit chaque tuile d'un fichier .mbtiles en fichier z/x/y.pbf (décompressé), prêt à servir tel quel."""
import gzip
import os
import sqlite3
import sys

src, out = sys.argv[1], sys.argv[2]
db = sqlite3.connect(src)
n = total = 0
par_zoom = {}
for z, x, row, data in db.execute('select zoom_level, tile_column, tile_row, tile_data from tiles'):
    y = (1 << z) - 1 - row                      # le .mbtiles compte les lignes depuis le bas
    if data[:2] == b'\x1f\x8b':
        data = gzip.decompress(data)
    d = os.path.join(out, str(z), str(x))
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, f'{y}.pbf'), 'wb') as f:
        f.write(data)
    n += 1
    total += len(data)
    par_zoom[z] = par_zoom.get(z, 0) + 1
print(f'{n} tuiles, {total / 1e6:.0f} Mo', dict(sorted(par_zoom.items())))
