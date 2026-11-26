# Vérification manuelle avant la 1.6.0

Environ 25 minutes avec un vrai compte, de préférence un compte Gmail ou Outlook.com. Chaque étape indique le
résultat attendu. Si une étape ne donne pas ce résultat, note son numéro, fais une capture d’écran et passe à la
suivante.

## 0. Préparation (5 min)

La version locale utilise les mêmes comptes et les mêmes données que Sirro Mail 1.5.0 installé.

- [ ] **0.1** Dans Sirro Mail 1.5.0 installé : **Fichier › Sauvegarder les comptes et réglages…**, mot de passe d’au moins 8 caractères. On obtient un fichier `.smailbackup`, qui servira à l’étape 10.
- [ ] **0.2** Quitter complètement Sirro Mail : clic droit sur son icône dans la zone de notification (près de l’horloge) › **Quitter**. Fermer la fenêtre ne suffit pas.
- [ ] **0.3** Dans PowerShell, lancer la version locale :
  ```powershell
  cd C:\Users\MONSTER\Documents\WORKSPACE\smeth-dev-projet\smail
  python -m mailclient.main
  ```
  → Sirro Mail s’ouvre avec tes comptes, sans erreur.
- [ ] **0.4** Préparer de quoi s’envoyer des messages : ton téléphone ou un webmail, avec une **autre** adresse que celle testée.

## 1. Réception

- [ ] **1.1** Depuis le téléphone, envoie un message à l’adresse testée. → Il apparaît dans la boîte de réception en quelques secondes, sans cliquer sur Actualiser.
- [ ] **1.2** Ouvre-le. → Il s’affiche ; s’il contient des images, elles sont bloquées avec un bandeau pour les afficher.

## 2. Envoi

- [ ] **2.1** **Nouveau message** à ton autre adresse, avec 2 pièces jointes d’environ 5 Mo chacune. Clique sur **Envoyer**. → Une barre de progression apparaît, puis « Message envoyé ». Le message arrive sur le téléphone avec ses pièces jointes.
- [ ] **2.2** Nouveau message, **Envoyer**, puis clique tout de suite sur **Annuler** dans la notification. → L’envoi est annulé et la rédaction revient.
- [ ] **2.3** Ouvre **Nouveau message** puis ferme-le sans rien écrire. → Rien n’est demandé, et **Fichier › Brouillons enregistrés sur ce PC** ne contient pas de brouillon vide.

## 3. Réponses

- [ ] **3.1** Réponds au message de l’étape 1.1. → Après l’envoi, une flèche de réponse apparaît sur ce message dans la liste.
- [ ] **3.2** Dans **Envoyés**, ouvre un de tes messages et clique sur **Répondre**. → Le champ « À » contient **son destinataire**, pas ta propre adresse. Ferme sans envoyer.

## 4. Déplacer, supprimer, restaurer

- [ ] **4.1** Dans la réception, **Archiver** un message. → Le message suivant s’affiche tout seul, **sans message d’erreur rouge**.
- [ ] **4.2** Clique sur **Annuler** dans la notification. → Le message revient dans la réception, et lui seul.
- [ ] **4.3** Dans un dossier **autre que la réception** (crée « Test » via **Dossier › Nouveau dossier** si besoin, et glisses-y un message), **Supprime** un message. → Il part dans la Corbeille.
- [ ] **4.4** Dans la **Corbeille**, sélectionne-le, puis **Message › Restaurer** (ou clic droit › Restaurer). → Il revient dans le dossier **Test**, pas dans la réception.
- [ ] **4.5** Hors de la Corbeille, ouvre le menu **Message**. → « Restaurer » n’y figure pas.
- [ ] **4.6** Dans la Corbeille, **Supprimer** un message. → Une confirmation de suppression définitive s’affiche ; clique **Annuler**.
- [ ] **4.7** Sélectionne 3 messages avec les cases à cocher (survol des initiales), puis **Marquer comme lu / non lu** dans la barre du haut. → Les 3 changent d’état.

## 5. Conversations

- [ ] **5.1** Ouvre une conversation de plusieurs messages (**Affichage › Regrouper par conversation** activé). Clique sur un message plus ancien du fil, puis **Répondre**. → La réponse s’adresse à l’auteur de **ce** message, avec son objet.

## 6. Indésirables

- [ ] **6.1** Dans le dossier **Spam**, ouvre un message et clique sur **Répondre**. → Un avertissement « Message indésirable » s’affiche. Clique **Annuler** : aucune rédaction ne s’ouvre.
- [ ] **6.2** Même message, **Message › Ouvrir dans une fenêtre**, puis **Répondre** dans cette fenêtre. → Le même avertissement s’affiche.

## 7. Brouillons du serveur

- [ ] **7.1** Depuis le téléphone ou le webmail, crée un brouillon sans l’envoyer. Dans Sirro Mail, ouvre **Brouillons** et double-clique dessus. → La rédaction s’ouvre avec le titre **« Brouillon »**.
- [ ] **7.2** Modifie le texte, puis le menu **Enregistrer ▾ › Enregistrer aussi dans les Brouillons du serveur**. → La liste des Brouillons se met à jour avec la nouvelle version, sans doublon.

## 8. Filtres et règles

- [ ] **8.1** Lis tous les messages d’un dossier, puis clique sur le filtre **Non lus**. → « Aucun message non lu » s’affiche, avec une explication pour revenir à « Tous ».
- [ ] **8.2** **Message › Créer une règle à partir du message…**, action « Déplacer ». → Le dossier proposé est « Choisir un dossier… », pas « Brouillons ».

## 9. Préférences

- [ ] **9.1** **Préférences › Apparence**, choisis **Comme Windows**. → L’aperçu suit le thème de Windows, clair ou sombre.
- [ ] **9.2** **Préférences › Comptes › Paramètres**, puis **Réglages des serveurs**. → Les cadres IMAP et SMTP tiennent dans la fenêtre, sans barre de défilement horizontale.

## 10. Sauvegarde et restauration

- [ ] **10.1** **Fichier › Sauvegarder les comptes et réglages…** → Le fichier proposé se termine par **`.sirrobackup`** ; enregistre-le.
- [ ] **10.2** **Fichier › Restaurer une sauvegarde…**, choisis le fichier **`.smailbackup`** de l’étape 0.1. → Il est accepté, avec le résumé de son contenu ; confirme. Tes comptes restent identiques, avec les mêmes serveurs.

## 11. Langues

- [ ] **11.1** **Préférences › Général › Langue de l’interface : Español**, **Enregistrer**, quitte (zone de notification › Quitter), puis relance (étape 0.3). → Tout est en espagnol, et la réception s’appelle « Recibidos ».
- [ ] **11.2** Fais un tour rapide : ouvre un message, **Responder**, **Posponer…** (le sélecteur de date affiche le jour en espagnol), puis **Configuración**. → Aucun texte coupé, aucun mot en français.
- [ ] **11.3** Recommence avec **Türkçe**. → Tout est en turc, et la réception s’appelle « Gelen Kutusu ».
- [ ] **11.4** Remets **Français** et relance.

## 12. Facultatif : affichage à 150 %

- [ ] **12.1** Paramètres de Windows › Système › Écran › **Échelle : 150 %**, puis relance Sirro Mail. → Le bouton « … » du lecteur et « Nouveau message » sont entiers. Remets ensuite ton échelle habituelle.

## Fin

- [ ] Quitte la version locale et relance Sirro Mail 1.5.0 installé (menu Démarrer). → Il démarre normalement avec tes comptes.

## Après la publication de la 1.6.0 (plus tard)

- [ ] Avec la 1.5.0 installée, attends la proposition de mise à jour (ou redémarre Sirro Mail). → La 1.6.0 se télécharge, s’installe à la fermeture, et l’application s’appelle désormais « Sirro Mail » dans le menu Démarrer.
- [ ] Installe la version du Microsoft Store sur un autre PC ou une session Windows de test. → Elle démarre, et l’ajout d’un compte fonctionne.
