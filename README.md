# calibre → HTML

Transforme une bibliothèque [Calibre](https://calibre-ebook.com/) en **site web statique** que l'on peut partager avec quelqu'un qui n'a pas Calibre :

- grille de couvertures avec recherche (titre, auteur, série, tag, sans tenir compte des accents), filtres et tris ;
- fiche de chaque livre : auteurs, série, tags, éditeur, année, langue, note, ISBN, description ;
- **Télécharger** chaque format disponible (EPUB, PDF, MOBI, AZW3…) ;
- **Lire** directement dans le navigateur (EPUB via un lecteur intégré, PDF/TXT/HTML par le navigateur) ;
- **Envoyer sur Kindle** (voir plus bas).

Aucune dépendance : Python 3.8+ suffit. La base Calibre est ouverte en lecture seule, elle n'est jamais modifiée.

## Générer le site

```bash
python3 calibre2html.py "/chemin/vers/Calibre Library" -o site -t "La bibliothèque d'Adel"
```

Le dossier `site/` est **autonome** (page, couvertures, livres) :

| Pour partager…                 | Faire                                                                 |
|--------------------------------|-----------------------------------------------------------------------|
| sur clé USB / par zip / Drive  | zipper `site/`, la personne ouvre `index.html`                        |
| sur le web                     | déposer `site/` sur n'importe quel hébergement statique (Netlify, GitHub Pages privé, NAS, serveur…) |
| sur le réseau local            | `python3 serve.py site --host 0.0.0.0` puis `http://<ip-de-la-machine>:8000` |

Relancer la commande met le site à jour (seuls les fichiers modifiés sont recopiés, les livres supprimés de Calibre sont retirés).

Options utiles :

- `--mode hardlink` : n'occupe pas de place disque en plus (même disque que la bibliothèque) ;
- `--mode symlink` : liens symboliques, pour un usage sur la même machine ou derrière `serve.py` uniquement (ne pas zipper).

> ⚠️ Si le site est publié sur Internet, pensez à le protéger (mot de passe de l'hébergeur) : il contient vos fichiers.

## Envoyer sur Kindle

Une page HTML statique ne peut pas envoyer d'e-mail avec pièce jointe toute seule. Deux fonctionnements :

1. **Par défaut (site statique)** : le bouton « Envoyer sur Kindle » explique la marche à suivre en 1 minute : télécharger le fichier, puis le glisser sur [amazon.fr/sendtokindle](https://www.amazon.fr/sendtokindle) ou l'envoyer par e-mail à l'adresse `…@kindle.com` (lien `mailto:` pré-rempli). Le meilleur format est choisi automatiquement (EPUB en priorité ; Amazon n'accepte plus MOBI/AZW3).
2. **En un clic, avec `serve.py`** : si le site est servi par `serve.py` avec un compte SMTP configuré, le bouton envoie directement le livre à l'adresse Kindle saisie (mémorisée dans le navigateur).

```bash
export SMTP_HOST=smtp.gmail.com SMTP_PORT=587
export SMTP_USER=moi@gmail.com SMTP_PASSWORD="mot-de-passe-d-application"
python3 serve.py site --host 0.0.0.0
```

L'adresse d'expédition (`SMTP_FROM`, par défaut `SMTP_USER`) doit être ajoutée aux **e-mails approuvés** du compte Amazon du destinataire (*Gérer votre contenu et vos appareils → Préférences → Paramètres des documents personnels*). Pour Gmail, il faut un [mot de passe d'application](https://myaccount.google.com/apppasswords). Par sécurité, le serveur n'envoie qu'à des adresses `@kindle.com` et seulement des fichiers du site (50 Mo max).

## Lire les EPUB

Le lecteur EPUB ([epub.js](https://github.com/futurepress/epub.js), inclus dans `vendor/`, fonctionne hors ligne) a besoin que le site soit servi en `http(s)://`. Si la page est ouverte comme simple fichier, le lecteur propose de choisir l'EPUB téléchargé.

## Tester sans Calibre

```bash
python3 tests/make_fake_library.py /tmp/FakeLibrary
python3 calibre2html.py /tmp/FakeLibrary -o /tmp/site
python3 serve.py /tmp/site
```
