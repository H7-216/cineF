# CineF

Catalogue de séries turques doublées en arabe, à partir de chaînes YouTube et de comptes Dailymotion. Site statique hébergé sur GitHub Pages ; le scraping (yt-dlp + API publique Dailymotion, sans clé) tourne chaque nuit dans GitHub Actions et met à jour `data/catalog.json`.

## Réglages GitHub (une seule fois)
1. Settings → Pages : Deploy from a branch, `main`, `/ (root)`.
2. Settings → Actions → General → Workflow permissions : Read and write permissions.
3. Actions → « Mise à jour du catalogue » → Run workflow.

## Ajouter des séries
Modifie `config.json` (icône crayon sur GitHub). L'action se relance toute seule.
- `youtube` : chaînes (toutes leurs playlists deviennent des séries)
- `dailymotion_users` : comptes Dailymotion
- `playlists` : playlists isolées
- `filters.title_must_contain` : ex. `["مدبلج"]` pour ne garder que le doublé
- `category_rules` : mots-clés → catégorie
- `overrides` : corriger titre, catégories, affiche ou résumé d'une série via son id (`yt_PL…`, `dm_…`)

## Si YouTube bloque l'action
Lance `python scraper.py` sur ton PC et envoie le `data/catalog.json` obtenu.
