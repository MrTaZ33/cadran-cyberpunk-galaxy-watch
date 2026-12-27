# Cadran Cyberpunk (Galaxy Watch 6)

Cadran Wear OS de style HUD cyberpunk, au format [Watch Face Format](https://developer.android.com/training/wearables/wff) de Google.

![Aperçu du cadran et de ses quatre couleurs](maquettes/apercu.png)

- 4 widgets modifiables : batterie, pas, météo, cardio (le tracé cardiaque est décoratif)
- 4 couleurs : jaune, rouge, cyan, vert
- Glitch au réveil, barre des secondes, cœur animé

Testé sur une Galaxy Watch6 Classic 47 mm (Android 16).

## Couleurs

![Le cadran en jaune Cyberpunk, rouge Arasaka, cyan Netrunner et vert Militech](maquettes/couleurs.png)

Rendus générés depuis le fichier du cadran, avec des données d'exemple. Pour changer de couleur : appui long sur le cadran, puis « Personnaliser ».

## Télécharger

L'APK prêt à installer est dans la [dernière release](https://github.com/MrTaZ33/cadran-cyberpunk-galaxy-watch/releases/latest). Suivre ensuite « Tester sur la montre » plus bas, avec le chemin du fichier téléchargé à l'étape 7.

## Compiler

Le script fonctionne sous Windows. Il faut :

- Python 3.12, sans module supplémentaire
- Java 17 ou plus, avec `java` et `keytool` dans le PATH
- Microsoft Edge, pour dessiner l'aperçu
- le SDK Android avec `platforms;android-34` et `build-tools;34.0.0`, dans `%USERPROFILE%\Android\Sdk` ou à l'emplacement donné par `ANDROID_HOME`

```
python build.py
```

L'APK signé est créé dans `build/cadran-cyberpunk.apk`.

## Compatibilité

Il faut Wear OS 5 ou plus (Android 14) : Paramètres > À propos de la montre > Infos logiciel.

## Tester sur la montre

1. Montre et PC sur le même Wi-Fi.
2. Montre : Paramètres > À propos de la montre > Infos logiciel, puis toucher 5 à 7 fois « Version du logiciel ».
3. Montre : Paramètres > Options pour les développeurs, activer « Débogage ADB » puis « Débogage sans fil ».
4. Dans « Débogage sans fil », toucher « Associer un nouvel appareil ». La montre affiche une adresse, un port et un code.
5. PC : `adb pair ADRESSE:PORT_ASSOCIATION`, puis saisir le code.
6. PC : `adb connect ADRESSE:PORT_CONNEXION` (le port de l'écran « Débogage sans fil », différent du précédent).
7. PC : `adb -s ADRESSE:PORT_CONNEXION install -r build/cadran-cyberpunk.apk`
8. Montre : appui long sur le cadran, puis « Ajouter un cadran » et choisir « Cadran Cyberpunk ».
9. Appui long > Personnaliser : couleur et widgets. La météo Samsung est déjà en place par défaut.

Désactiver le débogage sans fil après les tests : il consomme de la batterie et ouvre un accès à la montre.

## Modifier

Tout est dans `build.py`. `python build.py` régénère le cadran, l'APK et les images de ce README (`maquettes/apercu.png` et `maquettes/couleurs.png`).
Ne pas modifier `res/raw/watchface.xml` à la main, il est généré.

`debug.keystore` est créée à la première compilation et n'est pas dans le dépôt. En garder une copie : sans elle, il faut désinstaller le cadran avant chaque mise à jour.

## Licence et crédits

Code et images du cadran : licence [MIT](LICENSE).

Polices : Chakra Petch et Rajdhani, licence OFL (`licenses/`), non couvertes par la licence MIT.

Projet de fan non officiel, sans lien avec CD PROJEKT RED. Cyberpunk 2077 et les noms de son univers appartiennent à leurs propriétaires. Aucune ressource du jeu n'est incluse.
