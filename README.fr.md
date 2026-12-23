[English](README.md) | [Türkçe](README.tr.md) | [简体中文](README.zh.md) | [हिन्दी](README.hi.md) | [Español](README.es.md) | [العربية](README.ar.md) | **Français** | [বাংলা](README.bn.md) | [Português](README.pt.md) | [Bahasa Indonesia](README.id.md) | [Deutsch](README.de.md) | [日本語](README.ja.md) | [License](LICENSE)

# Table optique

Un module gratuit pour Blender : montez votre système optique sur une table virtuelle et voyez où va la lumière avant de toucher au vrai montage. Lasers, lentilles, miroirs, réseaux, interférences et diffraction, aux dimensions réelles, en 3D, en direct et en 12 langues.

![Table optique](docs/images/cover.jpg)

> **Version d'essai.** Nous cherchons des personnes qui travaillent en optique pour l'essayer avant la première version complète. Suivez l'[essai de 10 minutes](docs/TRIAL.md) (en anglais) et [dites-nous le résultat](https://github.com/n2elixai/optical-table/issues/new/choose), même si tout fonctionne. Les retours sous Windows et Linux et les comparaisons avec un montage réel sont les plus utiles.

| | |
|---|---|
| ![Interférences](docs/images/interferometer.png) Interférences | ![Diffraction](docs/images/diffraction.png) Diffraction |
| ![Caméra et puissance-mètre](docs/images/spectrometer.png) Caméra et puissance-mètre | ![Plan d'implantation imprimable](docs/images/layout-plan.png) Plan d'implantation imprimable |

**Testé avec :** Blender 4.2 LTS et 5.3 sous macOS. Sous Windows et Linux, seuls des tests automatiques ont été exécutés ; personne n'y a encore regardé la fenêtre. Les résultats sont comparés aux formules des manuels et à [24 systèmes de la littérature](literature/COMPARISON.md) (en anglais). Il manque encore une comparaison avec un montage mesuré.

## Installation

1. Téléchargez `optical_table-0.12.0.zip` depuis la [page des versions](https://github.com/n2elixai/optical-table/releases). Ne le décompressez pas.
2. Dans Blender : Edit > Preferences > Get Extensions > flèche en haut à droite > **Install from Disk**, puis choisissez le fichier.
3. Appuyez sur **N** dans la vue 3D et ouvrez l'onglet **Optics**. Choisissez la langue dans la liste à l'icône de globe, en haut.

## Premiers pas

1. Cliquez sur **Nouvelle table optique** et choisissez une table vide ou un exemple, comme **Miroir + lentille**.
2. Ajoutez un composant : il se place sur le trou le plus proche du curseur 3D.
3. Déplacez-le avec **G** et tournez-le avec **R Z** ; les rayons suivent en direct. **Aligner sur les trous** l'aligne sur la grille de 25 mm.
4. Saisissez les dimensions de la fiche technique. N'utilisez pas l'échelle (S).
5. **Résultats** affiche la position, la taille de la tache, la puissance et le trajet sur l'écran.

Manuel complet : [English](README.md) · [Türkçe](README.tr.md)

## Ce qui n'est pas inclus

- La diffraction au bord des lentilles et des miroirs ; seul l'iris diffracte.
- Les très grands angles de diffraction : le calcul est paraxial.
- Les franges dues aux aberrations des lentilles.
- L'absorption dans le verre.

Cette traduction n'a pas encore été relue par une personne de langue maternelle. [Proposer une correction](https://github.com/n2elixai/optical-table/issues/new/choose).

## Licence

GPL-3.0-or-later, voir [LICENSE](LICENSE). Les données de verres fournies sont sous CC0 (refractiveindex.info). Le module n'est affilié ni à Blender ni à un fabricant de composants.
