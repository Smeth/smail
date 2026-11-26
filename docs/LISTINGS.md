# Fiches de Sirro Mail hors Microsoft Store

Textes prêts à copier pour les annuaires et sites de téléchargement. La fiche du Microsoft Store est dans
[STORE.md](STORE.md) ; les paquets winget et Chocolatey se génèrent avec `python tools/package_managers.py X.Y.Z`.

Images (générées, non versionnées) :

- logo : `mailclient/ui/assets/sirro-mail.svg` (source) ; PNG 512 et 300 px dans `dist/visuels-sirro-mail/` ;
- captures : `python tools/store_screenshots.py` (français) et `--lang en` (anglais) ;
- bannières 1024 × 500 (Uptodown « Featured ») et captures en JPEG rangées par langue :
  `dist/visuels-sirro-mail/FRANCAIS/` et `dist/visuels-sirro-mail/ENGLISH/`.

## AlternativeTo (alternativeto.net) — à créer après l’approbation du Store et d’Uptodown

Annuaire d’alternatives : la fiche renvoie vers les liens de téléchargement (pas d’hébergement). Modération 1 à 3 jours.

| Champ | Valeur |
| --- | --- |
| Nom | Sirro Mail |
| Site web | https://github.com/Smeth/smail |
| Plateforme | Windows |
| Licence | Free, Open Source (MIT) |
| Catégorie | Online Services › Email Clients |
| Logo | `dist/visuels-sirro-mail/sirro-mail-icone-512.png` |
| Captures | les 4 captures anglaises |
| Liens de téléchargement | Microsoft Store (`https://apps.microsoft.com/detail/9NZG6PT58G5J`), Uptodown (lien de la fiche une fois publiée), GitHub releases (`https://github.com/Smeth/smail/releases/latest`) |

**Description courte**

> Simple, fast and privacy-friendly email client for Windows. Works with any IMAP/SMTP service; your mail stays on your PC.

**Description complète**

> Sirro Mail is a free and open-source desktop email client for Windows. It works with any IMAP/SMTP service: Gmail, Outlook.com, Yahoo, iCloud or your hosting provider. Your mail and settings stay on your computer: no Sirro Mail account, no intermediate server, no ads and no data collection. Passwords are kept in Windows Credential Manager and the local copy of your mail can be encrypted. It offers a spell checker, formatting, background sending with undo and scheduled send, conversation view, advanced search, sorting rules, junk filter, one-click unsubscribe, offline mode, encrypted backup and a light, dark or same-as-Windows theme. Available in English and French.

**Fonctionnalités à cocher** : Privacy focused, Ad-free, No tracking, Open source, Encrypted, Dark mode, Offline, Spell checker, Unified inbox, Conversation view, Multiple accounts, IMAP, SMTP.

**Alternative à** : Microsoft Outlook, Mozilla Thunderbird, eM Client, Mailbird, Windows Mail (Courrier), BlueMail, Spark Mail.

**Pour faire vivre la fiche** : demander aux premiers utilisateurs un « like » et un avis ; proposer Sirro Mail comme alternative sur les fiches populaires (Outlook, Thunderbird) ; mettre la fiche à jour à chaque version importante.

## Uptodown (uptodown.dev) — mises à jour

Fiche créée le 26/11/2026 (application 1000970916). Pour une nouvelle version : onglet **FILES › + ADD NEW VERSION**,
installateur `Smail-X.Y.Z-installation.exe`, Min. SDK « Windows 10 », Max. « 11 », langues English et French, puis
« New features » dans les deux langues (reprendre la première phrase de la version dans [CHANGELOG.md](../CHANGELOG.md)).

| Champ | Valeur |
| --- | --- |
| Catégorie | Email |
| Âge | All Ages |
| Licence | Free · MIT · IAP No · Subscription No · Ads No |
| Licence (texte) | https://github.com/Smeth/smail/blob/main/LICENSE |
| Code source | https://github.com/Smeth/smail |
| Confidentialité | https://github.com/Smeth/smail/blob/main/PRIVACY.md |

**Description courte** (70 caractères max) — FR : « Client mail Windows simple, rapide et respectueux de votre vie privée » ;
EN : « Simple, fast and privacy-friendly email client for Windows ».

Les descriptions longues (50 mots minimum, intertitres en H3) sont celles de la fiche Microsoft Store ([STORE.md](STORE.md)),
complétées par la mise à jour automatique et la sauvegarde chiffrée.
