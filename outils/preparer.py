"""LocalTruck – prépare les données de NOTRE carte (cahier 3.33) pour Planetiler, sans aucune donnée OpenStreetMap.

Sources (téléchargées par telecharger.ps1, gardées sur le PC) :
  - BD TOPO de l'IGN, un GeoPackage par département (routes, voies ferrées, bâtiments, eau, végétation, lieux-dits) ;
  - Admin Express COG de l'IGN (départements pour le trait de côte, communes et chefs-lieux pour les noms de villes) ;
  - Natural Earth (domaine public) pour les pays voisins (Jersey, Guernesey, Royaume-Uni…).
Sortie : carte.gpkg (WGS 84), une table par sorte d'objet, avec les colonnes attendues par carte.yml :
  class, name, brunnel, mz (zoom d'apparition), xz (dernier zoom), rang (priorité des noms).

Usage : python preparer.py <dossier des données> <sortie.gpkg>
"""
import glob
import os
import subprocess
import sys
import time

import geopandas as gpd
import numpy as np
import pandas as pd
import pyogrio
import shapely
from shapely.geometry import box

L93, WGS = 'EPSG:2154', 'EPSG:4326'
# L'appli ne demande que les tuiles qui touchent la zone couverte (-5.25, 46.8, -0.9, 48.95) : chaque boîte couvre ces tuiles.
ZONE_HAUT = (-5.75, 46.5, -0.55, 49.4)        # zooms 9 à 14 : Bretagne + Loire-Atlantique, avec une marge (îles anglo-normandes)
ZONE_BAS = (-11.3, 40.9, 0.1, 55.85)          # zooms 5 à 8
ZONE_LARGE = (-90.0, 0.0, 0.5, 67.0)          # zooms 0 à 4
SEPTZR = os.path.join(os.path.expanduser('~'), 'outils', '7zr.exe')

# Noms des mers et baies : écrits par LocalTruck (position approximative de l'étiquette, zoom d'apparition).
MERS = [
    ('Manche', -3.4, 49.2, 5), ('Océan Atlantique', -4.6, 47.25, 5), ("Mer d'Iroise", -5.05, 48.2, 7),
    ('Baie de Douarnenez', -4.47, 48.13, 9), ("Baie d'Audierne", -4.48, 47.92, 9), ('Rade de Brest', -4.42, 48.33, 10),
    ('Baie de Morlaix', -3.88, 48.68, 10), ('Baie de Lannion', -3.62, 48.74, 10), ('Baie de Saint-Brieuc', -2.66, 48.6, 9),
    ('Baie du Mont-Saint-Michel', -1.68, 48.68, 9), ('Golfe du Morbihan', -2.82, 47.59, 10), ('Baie de Quiberon', -3.02, 47.5, 9),
    ('Estuaire de la Loire', -2.12, 47.26, 10), ('Baie de Bourgneuf', -2.16, 47.03, 9),
]


def log(*a):
    print(time.strftime('%H:%M:%S'), *a, flush=True)


def extraire(archive, dossier):
    """Ouvre une archive .7z de l'IGN (une seule fois) et rend le chemin du GeoPackage."""
    cible = os.path.join(dossier, os.path.basename(archive)[:-3])
    trouves = glob.glob(os.path.join(cible, '**', '*.gpkg'), recursive=True)
    if not trouves:
        log('extraction', os.path.basename(archive))
        subprocess.run([SEPTZR, 'x', '-y', f'-o{cible}', archive], check=True, stdout=subprocess.DEVNULL)
        trouves = glob.glob(os.path.join(cible, '**', '*.gpkg'), recursive=True)
    return trouves[0]


def lire(gpkg, couche, colonnes, where=None):
    champs = pyogrio.read_info(gpkg, layer=couche)['fields']
    colonnes = [c for c in colonnes if c in champs]
    return pyogrio.read_dataframe(gpkg, layer=couche, columns=colonnes, where=where)


def col(df, nom, defaut=None):
    return df[nom] if nom in df.columns else pd.Series([defaut] * len(df), index=df.index)


def texte(s):
    return s.astype('string').str.strip().replace('', pd.NA)


ABREGES = {'R': 'Rue', 'AV': 'Avenue', 'BD': 'Boulevard', 'ALL': 'Allée', 'RTE': 'Route', 'CHE': 'Chemin', 'IMP': 'Impasse',
           'PL': 'Place', 'QU': 'Quai', 'QUA': 'Quai', 'TRA': 'Traverse', 'SQ': 'Square', 'LOT': 'Lotissement', 'RES': 'Résidence',
           'HAM': 'Hameau', 'CRS': 'Cours', 'PROM': 'Promenade', 'VLA': 'Villa', 'CITE': 'Cité', 'PAS': 'Passage', 'SEN': 'Sentier',
           'RLE': 'Ruelle', 'VEN': 'Venelle', 'ESP': 'Esplanade', 'PARC': 'Parc', 'CHEM': 'Chemin', 'CAR': 'Carrefour', 'RPT': 'Rond-point',
           'FG': 'Faubourg', 'MTE': 'Montée', 'PTE': 'Porte', 'ZA': 'ZA', 'ZI': 'ZI', 'ZAC': 'ZAC', 'ST': 'Saint', 'STE': 'Sainte'}
PETITS = {'DE', 'DU', 'DES', 'ET', 'AU', 'AUX', 'EN', 'SUR', 'SOUS', 'A'}       # toujours en minuscules
ARTICLES = {'LA', 'LE', 'LES'}                                                    # en minuscules seulement après « de »


def en_clair(s):
    """« ALL DE LA CHAPELLE NEUVE » -> « Allée de la Chapelle Neuve » (noms collaboratifs, en majuscules abrégées)."""
    def un(t):
        if t is None or t is pd.NA or t != t:
            return t
        if any(c.islower() for c in t):
            return t
        mots = t.split()
        out = []
        for i, m in enumerate(mots):
            if i == 0 and m in ABREGES:
                out.append(ABREGES[m])
            elif m in ('ST', 'STE'):
                out.append(ABREGES[m])
            elif i > 0 and (m in PETITS or (m in ARTICLES and mots[i - 1] == 'DE')):
                out.append(m.lower())
            elif "'" in m:
                a, b = m.split("'", 1)
                if a in ('L', 'D') and i > 0:
                    out.append(a.lower() + "'" + b.capitalize())          # de l'Église, d'Aiguillon
                else:
                    out.append(m.capitalize())                            # C'hoat (breton)
            else:
                out.append('-'.join(p.capitalize() for p in m.split('-')))
        return ' '.join(out)
    return s.map(un, na_action='ignore')


def brunnel(df):
    pos = pd.to_numeric(col(df, 'position_par_rapport_au_sol', '0'), errors='coerce').fillna(0)
    return pd.Series(np.where(pos < 0, 'tunnel', np.where(pos > 0, 'bridge', None)), index=df.index, dtype='object')


def en_service(df):
    etat = texte(col(df, 'etat_de_l_objet', 'En service')).fillna('En service')
    return etat.str.startswith('En service')


def nettoyer(gdf, garder):
    gdf = gdf[[c for c in garder if c in gdf.columns] + ['geometry']]
    gdf = gdf[gdf.geometry.notna() & ~gdf.geometry.is_empty].copy()
    gdf['geometry'] = shapely.force_2d(gdf.geometry.values)          # l'altitude ne sert pas à la carte
    return gdf.to_crs(WGS) if gdf.crs and gdf.crs.to_epsg() != 4326 else gdf


# ------------------------------------------------------------------ BD TOPO (un département)
def routes(g):
    df = lire(g, 'troncon_de_route', ['nature', 'importance', 'position_par_rapport_au_sol', 'etat_de_l_objet', 'fictif',
                                      'nom_collaboratif_gauche', 'nom_collaboratif_droite', 'nom_voie_ban_gauche', 'nom_voie_ban_droite'])
    df = df[en_service(df) & ~col(df, 'fictif', False).fillna(False).astype(bool)]
    nature = texte(col(df, 'nature')).fillna('')
    imp = texte(col(df, 'importance')).fillna('')
    classe = np.select(
        [nature.str.contains('autoroutier', case=False),
         nature.str.contains('bac|liaison maritime', case=False),
         nature.isin(['Sentier', 'Escalier', 'Piste cyclable', 'Chemin piéton']),
         nature.isin(['Chemin', 'Route empierrée']),
         imp == '1', imp == '2', imp == '3', imp == '4', imp == '5'],
        ['motorway', 'ferry', 'path', 'track', 'trunk', 'primary', 'secondary', 'tertiary', 'minor'], 'service')
    mz = pd.Series(classe).map({'motorway': 5, 'trunk': 6, 'primary': 7, 'secondary': 8, 'tertiary': 9, 'minor': 11,
                                'service': 13, 'path': 13, 'track': 13, 'ferry': 10}).values
    # Nom officiel de la Base Adresse Nationale d'abord (« Allée de Meilh Glaz ») ; sinon le nom collaboratif,
    # écrit en majuscules abrégées (« ALL DE MEILH GLAZ ») : remis en clair.
    nom = texte(col(df, 'nom_voie_ban_gauche')).fillna(texte(col(df, 'nom_voie_ban_droite')))
    nom = nom.fillna(en_clair(texte(col(df, 'nom_collaboratif_gauche')).fillna(texte(col(df, 'nom_collaboratif_droite')))))
    out = gpd.GeoDataFrame({'class': classe, 'brunnel': brunnel(df).values, 'name': nom.values, 'mz': mz}, geometry=df.geometry.values, crs=df.crs)
    return nettoyer(out, ['class', 'brunnel', 'name', 'mz'])


def rail(g):
    df = lire(g, 'troncon_de_voie_ferree', ['nature', 'etat_de_l_objet', 'position_par_rapport_au_sol'])
    df = df[en_service(df)]
    nature = texte(col(df, 'nature')).fillna('')
    transit = nature.str.contains('tram|métro|metro|funiculaire|téléphérique', case=False)
    service = nature.str.contains('service', case=False)
    classe = np.where(transit, 'transit', 'rail')
    mz = np.where(transit, 11, np.where(service, 13, np.where(nature.str.contains('LGV|grande vitesse', case=False), 7, 8)))
    out = gpd.GeoDataFrame({'class': classe, 'brunnel': brunnel(df).values, 'mz': mz}, geometry=df.geometry.values, crs=df.crs)
    return nettoyer(out, ['class', 'brunnel', 'mz'])


def batiments(g):
    df = pyogrio.read_dataframe(g, layer='batiment', columns=[])
    return nettoyer(df, [])


def eau(g):
    df = lire(g, 'surface_hydrographique', ['nature', 'position_par_rapport_au_sol', 'persistance'])
    pos = pd.to_numeric(col(df, 'position_par_rapport_au_sol', '0'), errors='coerce').fillna(0)
    df = df[pos >= 0]
    nature = texte(col(df, 'nature')).fillna('')
    df = df[~nature.isin(['Marais', "Réservoir-bassin d'orage"])]            # marais : dessinés avec la végétation
    nature = nature[df.index]
    classe = np.where(nature.str.contains("plan d'eau|retenue|bassin|lac|étang|mare", case=False), 'lake', 'river')
    out = gpd.GeoDataFrame({'class': classe, 'mz': 8, 'xz': 14}, geometry=df.geometry.values, crs=df.crs)
    return nettoyer(out, ['class', 'mz', 'xz'])


def cours_eau(g):
    df = lire(g, 'troncon_hydrographique', ['persistance', 'fictif', 'position_par_rapport_au_sol', 'cpx_toponyme_de_cours_d_eau', 'cpx_toponyme_cours_d_eau', 'etat_de_l_objet'])
    pos = pd.to_numeric(col(df, 'position_par_rapport_au_sol', '0'), errors='coerce').fillna(0)
    pers = texte(col(df, 'persistance', 'Permanent')).fillna('Permanent')
    df = df[(pos >= 0) & ~col(df, 'fictif', False).fillna(False).astype(bool) & pers.str.startswith('Perm')]
    df = df[~texte(col(df, 'nature')).fillna('').isin(['Conduit buse', 'Aqueduc'])]
    nom = texte(col(df, 'cpx_toponyme_de_cours_d_eau')).fillna(texte(col(df, 'cpx_toponyme_cours_d_eau')))
    out = gpd.GeoDataFrame({'mz': np.where(nom.notna(), 10, 12)}, geometry=df.geometry.values, crs=df.crs)
    return nettoyer(out, ['mz'])


def vegetation(g):
    df = lire(g, 'zone_de_vegetation', ['nature'])
    nature = texte(col(df, 'nature')).fillna('')
    df = df[nature != 'Haie']
    nature = nature[df.index]
    bois = nature.str.contains('forêt|bois|peupleraie|arbor', case=False)
    out = gpd.GeoDataFrame({'class': np.where(bois, 'wood', 'grass'), 'mz': np.where(bois, 7, 11)}, geometry=df.geometry.values, crs=df.crs)
    marais = lire(g, 'surface_hydrographique', ['nature'])
    marais = marais[texte(col(marais, 'nature')).fillna('') == 'Marais']
    if len(marais):
        n = len(marais)
        out = pd.concat([out, gpd.GeoDataFrame({'class': ['wetland'] * n, 'mz': [11] * n}, geometry=marais.geometry.values, crs=marais.crs)], ignore_index=True)
    return nettoyer(gpd.GeoDataFrame(out, crs=df.crs), ['class', 'mz'])


def usages(g):
    parts = []
    if 'cimetiere' in dict(pyogrio.list_layers(g)):
        c = pyogrio.read_dataframe(g, layer='cimetiere', columns=[])
        parts.append(gpd.GeoDataFrame({'class': ['cemetery'] * len(c), 'mz': [12] * len(c)}, geometry=c.geometry.values, crs=c.crs))
    if 'terrain_de_sport' in dict(pyogrio.list_layers(g)):
        t = pyogrio.read_dataframe(g, layer='terrain_de_sport', columns=[])
        parts.append(gpd.GeoDataFrame({'class': ['pitch'] * len(t), 'mz': [13] * len(t)}, geometry=t.geometry.values, crs=t.crs))
    out = pd.concat(parts, ignore_index=True)
    out = out[out.geometry.geom_type.isin(['Polygon', 'MultiPolygon'])]
    return nettoyer(gpd.GeoDataFrame(out, crs=parts[0].crs), ['class', 'mz'])


def parcs(g):
    df = lire(g, 'zone_d_activite_ou_d_interet', ['nature', 'categorie'])
    nature = texte(col(df, 'nature')).fillna('')
    df = df[nature.str.contains('parc|jardin|square', case=False) & ~nature.str.contains('activité|industri|stationnement|éolien|photovolta|expositions', case=False)]
    out = gpd.GeoDataFrame({'mz': [11] * len(df)}, geometry=df.geometry.values, crs=df.crs)
    out = out[out.geometry.geom_type.isin(['Polygon', 'MultiPolygon'])]
    return nettoyer(out, ['mz'])


def lieux_dits(g):
    """Quartiers et lieux-dits habités (les bourgs ont déjà le nom de leur commune)."""
    df = lire(g, 'zone_d_habitation', ['nature', 'toponyme', 'importance', 'fictif'])
    nom = texte(col(df, 'toponyme'))
    nature = texte(col(df, 'nature')).fillna('')
    imp = pd.to_numeric(col(df, 'importance'), errors='coerce').fillna(6)
    garde = nom.notna() & nature.isin(['Lieu-dit habité', 'Quartier']) & (imp >= 3) & ~nom.fillna('').str.startswith('Commune ')
    df, nom, nature, imp = df[garde], nom[garde], nature[garde], imp[garde]
    quartier = (nature == 'Quartier').values
    # zoom des tuiles (= zoom de l'appli − 1) : quartiers dès la vue de la ville, lieux-dits seulement de près
    mz = np.where(quartier, 12, np.where(imp.values <= 3, 13, 14))
    out = gpd.GeoDataFrame({'class': np.where(quartier, 'suburb', 'hamlet'), 'name': nom.values, 'mz': mz, 'xz': 14,
                            'rang': (800 + imp.values * 20).astype(int)},
                           geometry=df.geometry.representative_point().values, crs=df.crs)
    return nettoyer(out, ['class', 'name', 'mz', 'xz', 'rang'])


# ------------------------------------------------------------------ Admin Express + Natural Earth
def terres(ae, ne_zip):
    dep = pyogrio.read_dataframe(ae, layer='departement', columns=[])
    france = shapely.union_all(shapely.make_valid(dep.geometry.values))
    log('France : union des départements faite')
    autres = pyogrio.read_dataframe(f'/vsizip/{ne_zip}', columns=['ADM0_A3'])
    autres = autres[autres['ADM0_A3'] != 'FRA']
    autres = shapely.union_all(shapely.make_valid(autres.geometry.values))
    # zooms 0-8 : trait de côte simplifié
    fr_bas = gpd.GeoSeries([france.simplify(150)], crs=dep.crs).to_crs(WGS).iloc[0]
    terre_bas = shapely.union_all([fr_bas, autres])
    mer_large = box(*ZONE_LARGE).difference(terre_bas)
    mer_bas = box(*ZONE_BAS).difference(terre_bas)
    # zoom 9 et plus : trait de côte complet, seulement autour de la zone couverte
    haut_l93 = gpd.GeoSeries([box(*ZONE_HAUT)], crs=WGS).to_crs(dep.crs).iloc[0].buffer(5000)
    fr_haut = gpd.GeoSeries([france.intersection(haut_l93)], crs=dep.crs).to_crs(WGS).iloc[0]
    mer_haut = box(*ZONE_HAUT).difference(shapely.union_all([fr_haut, autres.intersection(box(*ZONE_HAUT).buffer(0.1))]))
    a = gpd.GeoDataFrame({'class': ['ocean', 'ocean'], 'mz': [0, 5], 'xz': [4, 8]}, geometry=[mer_large, mer_bas], crs=WGS)
    b = gpd.GeoDataFrame({'class': ['ocean'], 'mz': [9], 'xz': [14]}, geometry=[mer_haut], crs=WGS)
    return a.explode(index_parts=False), b.explode(index_parts=False)


def villes(ae):
    """Une étiquette par commune, au chef-lieu, avec le nom officiel ; la population règle la taille et le zoom."""
    com = pyogrio.read_dataframe(ae, layer='commune', columns=['code_insee', 'population'], read_geometry=False)
    chl = pyogrio.read_dataframe(ae, layer='chef_lieu_de_commune', columns=['nom_officiel', 'code_insee_de_la_commune'])
    chl = chl.merge(com, left_on='code_insee_de_la_commune', right_on='code_insee', how='left')
    pop = pd.to_numeric(chl['population'], errors='coerce').fillna(0)
    pts = gpd.GeoDataFrame({'name': texte(chl['nom_officiel']).values, 'pop': pop.values}, geometry=chl.geometry.values, crs=chl.crs).to_crs(WGS)
    dedans = pts.geometry.within(box(*ZONE_HAUT))
    pts = pts[dedans | ((pts['pop'] >= 100000) & pts.geometry.within(box(*ZONE_BAS)))]
    classe = np.select([pts['pop'] >= 40000, pts['pop'] >= 8000], ['city', 'town'], 'village')
    mz = np.select([pts['pop'] >= 100000, pts['pop'] >= 40000, pts['pop'] >= 8000, pts['pop'] >= 2000], [4, 5, 7, 9], 10)
    xz = np.where(pts.geometry.within(box(*ZONE_HAUT)), 14, 8)
    rang = np.clip(1000 - np.log10(pts['pop'].clip(lower=1)) * 100, 0, 1000).astype(int)
    return gpd.GeoDataFrame({'class': classe, 'name': pts['name'].values, 'mz': mz, 'xz': xz, 'rang': rang}, geometry=pts.geometry.values, crs=WGS)


def mers():
    return gpd.GeoDataFrame({'name': [m[0] for m in MERS], 'mz': [m[3] for m in MERS]},
                            geometry=gpd.points_from_xy([m[1] for m in MERS], [m[2] for m in MERS]), crs=WGS)


# ------------------------------------------------------------------ assemblage
def ecrire(gdf, sortie, table):
    """Ajoute les objets à la table (créée au premier appel)."""
    if gdf is None or len(gdf) == 0:
        return
    existe = os.path.exists(sortie) and table in dict(pyogrio.list_layers(sortie))
    pyogrio.write_dataframe(gdf, sortie, layer=table, driver='GPKG', append=existe, promote_to_multi=True)


def main():
    donnees, sortie = sys.argv[1], sys.argv[2]
    tmp = os.path.join(donnees, 'extrait')
    os.makedirs(tmp, exist_ok=True)
    if os.path.exists(sortie):
        os.remove(sortie)
    ae = extraire(glob.glob(os.path.join(donnees, 'ADMIN-EXPRESS-COG_*.7z'))[0], tmp)
    ne = glob.glob(os.path.join(donnees, 'ne_10m_admin_0_countries.zip'))[0]
    mer_bas, mer_haut = terres(ae, ne)
    ecrire(mer_bas, sortie, 'mer_bas')
    ecrire(mer_haut, sortie, 'mer_haut')
    ecrire(villes(ae), sortie, 'lieux')
    ecrire(mers(), sortie, 'noms_mer')
    log('mer, villes et noms de mers écrits')
    tables = {'routes': routes, 'rail': rail, 'batiments': batiments, 'eau': eau, 'cours_eau': cours_eau,
              'vegetation': vegetation, 'usages': usages, 'parcs': parcs, 'lieux': lieux_dits}
    for archive in sorted(glob.glob(os.path.join(donnees, 'BDTOPO_*_D0??_*.7z'))):
        g = extraire(archive, tmp)
        for table, f in tables.items():
            t0 = time.time()
            gdf = f(g)
            ecrire(gdf, sortie, table)
            log(os.path.basename(archive)[:40], table, len(gdf), f'{time.time() - t0:.0f} s')
    log('fini :', sortie, f'{os.path.getsize(sortie) / 1e6:.0f} Mo')


if __name__ == '__main__':
    main()
