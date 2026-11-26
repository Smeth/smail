# Chaîne de publication : durcissements à faire

Points relevés par l’audit de sécurité du 26/11/2026, à appliquer quand le dépôt sera de nouveau poussé sur GitHub
(après l’approbation du Microsoft Store et d’Uptodown). Aucun n’est exploitable sans compromettre d’abord une
dépendance ou une action GitHub, mais ils réduisent l’impact d’une telle compromission.

1. **Dépendances Python figées par empreinte.** Générer `requirements.lock` avec
   `pip-compile --generate-hashes` (pip-tools) et installer en CI avec `pip install --require-hashes -r requirements.lock`.
2. **Actions GitHub figées par SHA** (et non par étiquette `@v4`) : `actions/checkout@<sha>  # v4.x.y`, etc.
   Dependabot (`.github/dependabot.yml`, écosystème `github-actions`) propose ensuite les mises à jour.
3. **Signature dans un job séparé.** La clé de signature des mises à jour ne doit être disponible que dans un job
   `sign` sans exécution de tests ni installation de dépendances de test, protégé par un environnement GitHub
   (`environment: release`, approbation manuelle requise, secret limité à cet environnement).
4. **Permissions minimales** : `permissions: contents: read` par défaut, `contents: write` seulement pour le job qui
   publie la version.

La clé privée reste hors du dépôt (`%USERPROFILE%\.smail-release\`), jamais affichée ni copiée.
