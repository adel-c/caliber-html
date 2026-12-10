# calibre → HTML

Transforme une bibliothèque [Calibre](https://calibre-ebook.com/) en **site web statique** que l'on peut partager avec quelqu'un qui n'a pas Calibre :

- grille de couvertures avec recherche (titre, auteur, série, tag, sans tenir compte des accents), filtres et tris ;
- fiche de chaque livre : auteurs, série, tags, éditeur, année, langue, note, ISBN, description ;
- **Télécharger** chaque format disponible (EPUB, PDF, MOBI, AZW3…) ;
- **Lire** directement dans le navigateur (EPUB via un lecteur intégré : sommaire, progression, taille du texte, reprise à la dernière page lue ; PDF/TXT/HTML par le navigateur) ;
- **Envoyer sur Kindle** (voir plus bas).

Aucune dépendance : Python 3.8+ suffit. La base Calibre est ouverte en lecture seule, elle n'est jamais modifiée.

## Générer le site

```bash
python3 calibre2html.py "/chemin/vers/Calibre Library" -o site -t "La bibliothèque d'Adel"
```

Le dossier `site/` est **autonome et 100 % statique** (page, couvertures, livres) : aucun serveur n'est nécessaire, il suffit d'ouvrir `index.html`.

| Pour partager…                 | Faire                                                                 |
|--------------------------------|-----------------------------------------------------------------------|
| sur clé USB / par zip / Drive  | zipper `site/`, la personne ouvre `index.html`                        |
| sur le web                     | déposer `site/` sur n'importe quel hébergement statique (Netlify, GitHub Pages privé, NAS, serveur…) |

Relancer la commande met le site à jour (seuls les fichiers modifiés sont recopiés, les livres supprimés de Calibre sont retirés).

**Doublons** : les livres qui ont le même titre et les mêmes auteurs (sans tenir compte des majuscules, accents, ponctuation, ni de l'ordre « Prénom Nom » / « Nom, Prénom ») sont fusionnés en un seul. On garde l'exemplaire qui a un **EPUB** (puis celui qui a une couverture, une description, le plus de formats) ; les formats qui lui manquent et ses métadonnées vides (série, tags, éditeur…) sont repris des doublons. La bibliothèque Calibre n'est pas modifiée. `--keep-duplicates` désactive la fusion.

Options utiles :

- `--mode hardlink` : n'occupe pas de place disque en plus (même disque que la bibliothèque) ;
- `--mode symlink` : liens symboliques, pour un usage sur la même machine uniquement (ne pas zipper).

> ⚠️ Si le site est publié sur Internet, pensez à le protéger (mot de passe de l'hébergeur) : il contient vos fichiers.

## Envoyer sur Kindle

Une page HTML statique ne peut pas envoyer d'e-mail avec pièce jointe toute seule. Le bouton « Envoyer sur Kindle » explique donc la marche à suivre en 1 minute : télécharger le fichier, puis le glisser sur [amazon.fr/sendtokindle](https://www.amazon.fr/sendtokindle) ou l'envoyer par e-mail à l'adresse `…@kindle.com` (lien `mailto:` pré-rempli). Le meilleur format est choisi automatiquement (EPUB en priorité ; Amazon n'accepte plus MOBI/AZW3).

## Lire les EPUB

Le lecteur EPUB ([foliate-js](https://github.com/johnfactotum/foliate-js), inclus dans `reader/vendor/`) fonctionne hors ligne, **y compris quand `index.html` est ouvert comme simple fichier** (`file://`). Pour cela, chaque EPUB est enregistré **uniquement** sous la forme `books/<id>/epub.js` (le livre encodé en base64, environ 1,33 × sa taille) : le navigateur interdit de lire un fichier local avec `fetch()`, mais autorise le chargement d'un `<script>`. Le bouton « Télécharger » reconstitue le fichier `.epub` d'origine dans le navigateur. Les autres formats (PDF, MOBI…) sont copiés tels quels ; `--mode hardlink`/`symlink` ne s'applique donc pas aux EPUB.

`reader/vendor/foliate.min.js` est foliate-js assemblé en **un seul script classique** (les modules ES ne se chargent pas en `file://` dans Chrome), avec seulement la partie EPUB, et quelques correctifs : chapitres chargés sans URL `blob:` (sinon Chrome affiche « Not allowed to load local resource » en `file://`), et protections contre des erreurs intermittentes de mise en page. Pour le reconstruire, voir `tools/build_foliate.mjs` et `tools/foliate_file_protocol.js`.

## Tester sans Calibre

```bash
python3 tests/make_fake_library.py /tmp/FakeLibrary
python3 calibre2html.py /tmp/FakeLibrary -o /tmp/site
xdg-open /tmp/site/index.html
```
