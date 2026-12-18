"""Affiche les couches, champs et valeurs utiles d'une BD TOPO (GeoPackage) et d'Admin Express. Sert à régler preparer.py."""
import sys
import pyogrio

COUCHES = ['troncon_de_route', 'troncon_de_voie_ferree', 'batiment', 'surface_hydrographique', 'troncon_hydrographique',
           'zone_de_vegetation', 'terrain_de_sport', 'cimetiere', 'zone_d_activite_ou_d_interet', 'zone_d_habitation',
           'commune', 'departement', 'chflieu_commune', 'region']
VALEURS = {
    'troncon_de_route': ['nature', 'importance', 'position_par_rapport_au_sol', 'etat_de_l_objet', 'fictif', 'cpx_classement_administratif'],
    'troncon_de_voie_ferree': ['nature', 'etat_de_l_objet', 'position_par_rapport_au_sol', 'usage'],
    'zone_de_vegetation': ['nature'],
    'surface_hydrographique': ['nature', 'persistance', 'position_par_rapport_au_sol'],
    'troncon_hydrographique': ['nature', 'persistance', 'fictif', 'position_par_rapport_au_sol'],
    'zone_d_habitation': ['nature', 'importance'],
    'zone_d_activite_ou_d_interet': ['categorie', 'nature'],
    'terrain_de_sport': ['nature'],
    'batiment': ['nature', 'usage_1'],
}


def main():
    for path in sys.argv[1:]:
        print('#####', path)
        dispo = {n for n, _ in pyogrio.list_layers(path)}
        print('couches :', ', '.join(sorted(dispo)))
        for c in COUCHES:
            if c not in dispo:
                continue
            info = pyogrio.read_info(path, layer=c)
            print(f'\n=== {c} ({info["features"]} objets, {info["geometry_type"]}, {info["crs"]})')
            print('   champs :', ', '.join(info['fields']))
            for champ in VALEURS.get(c, []):
                if champ not in info['fields']:
                    continue
                df = pyogrio.read_dataframe(path, sql=f'SELECT "{champ}" v, count(*) n FROM "{c}" GROUP BY v ORDER BY n DESC LIMIT 40',
                                            sql_dialect='SQLITE', read_geometry=False)
                print(f'   {champ} :', ' | '.join(f'{r.v}={r.n}' for r in df.itertuples()))
            noms = [f for f in info['fields'] if f.startswith(('nom', 'toponyme', 'cpx_numero', 'cpx_toponyme', 'population', 'insee', 'code_insee'))]
            if noms:
                df = pyogrio.read_dataframe(path, layer=c, columns=noms[:6], read_geometry=False, max_features=3)
                print('   exemple :', df.to_dict('records'))


main()
