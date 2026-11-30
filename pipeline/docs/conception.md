# Pipeline d'antenne — conception

Seul document de conception et d'exploitation du pipeline. La vision produit et l'architecture
d'AubeSonore, au-dessus des quatre pièces, sont dans `docs/vision.md` à la racine du dépôt. Les preuves (mesures, sources datées)
sont dans `docs/recherches/`. Quand le système réel contredit ce document, le système a raison et
ce document se corrige.

État au 2026-11-28 : la radio note les dépôts reçus avec l'accord de leurs artistes et tire ses
repères de la bibliothèque Plex (§3) ; la passe tourne chaque semaine, la grille chaque soir ; la
CI veille, la page de vote est en service. L'antenne ne diffuse que `antenne/`.

## Vocabulaire

Un mot par concept, le même dans ce document, les commandes, les unités, le code, la base et les
réglages (« Ubiquitous Language », Evans, *Domain-Driven Design* ;
<https://martinfowler.com/bliki/UbiquitousLanguage.html>). Les mots du métier sont en français ;
les identifiants restent en ASCII, sans accents (PEP 8, « Source File Encoding ») ; les termes
techniques (`conn`, `path`, `client`, `retry`) et les noms des outils (`song_id` d'AzuraCast,
`plex_key`) gardent les leurs.

**Les mots**

| Mot | Ce qu'il désigne |
|---|---|
| passe | La passe hebdomadaire du dimanche, toutes étapes, rattachée par `$INVOCATION_ID`. Rien d'autre. |
| étape | Une commande de la passe ; chacune écrit son rapport. |
| dépôt | Un titre reçu avec l'accord de son artiste, dans `depots/<id>/` avec sa fiche (§3.1). |
| attente | Les dépôts accueillis dont l'audio est encore là : ni publiés ni effacés. |
| famille | Découvertes ou nouveautés, dite par la fiche du dépôt ; chacune a sa coupure. |
| découvertes | La famille par défaut des dépôts, et la catégorie d'antenne du même nom. |
| nouveautés | La famille des sorties récentes, et sa catégorie d'antenne. |
| fond (goût) | Les dépôts sans vote, négatifs faibles du modèle (`poids_fond`). |
| empreinte | Vecteur Discogs-EffNet des 30 s centrales du fichier ; ce que le modèle lit. |
| modèle | La régression logistique du goût ; *en service* ou non. |
| note | Le score d'un dépôt en attente par le modèle en service. |
| coupure | La note sous laquelle une famille ne retient plus. |
| plancher | La note sous laquelle aucune nouveauté n'est retenue (`plancher_nouveautes`). Rien d'autre. |
| retenu | Dépôt au-dessus de la coupure, et du plancher pour une nouveauté. |
| tirage | Les bulletins d'une semaine : examen et leçon (ex-« sélection »). |
| bulletin | Un titre soumis au vote, d'examen ou de leçon. |
| examen | Bulletins tirés au hasard, qui jugent le modèle et les sources, jamais l'entraînent. |
| leçon | Bulletins proches de la coupure, qui entraînent le modèle. |
| antenne | La bibliothèque publiée sur AzuraCast, et l'étape qui la tient. |
| provenance | D'où vient un titre : `bibliotheque` (Plex) ou `depot`. |
| catégorie | Sa place dans la grille : `nouveautes`, `decouvertes`, `fond`, `repos`, `reperes`. |
| séjour | Le premier passage d'un titre en nouveautés ou découvertes (6 semaines). |
| fond | Titres promus en fin de séjour, qui alternent avec le repos. |
| repos | Catégorie hors antenne, au moins 12 semaines. Rien d'autre. |
| péremption | Sortie définitive, 78 semaines après la première diffusion. |
| repère | Titre de la bibliothèque Plex diffusé, en rotation. |
| mesures | Énergie, dansabilité et tempo d'un titre à l'antenne, que lit la grille. |
| grille | Les 7 × 24 playlists horaires ; *créneau* : une place d'une heure. |
| écart minimal | Repos minimal entre deux passages d'un titre dans la grille (`ecart_min`, ex-`repos`). |
| rapport | La ligne d'une étape dans la base ; *bilan* : le jugement de la passe entière. |

**Les anciens noms**

Appliqués une PR à la fois : le code et les commandes, puis les unités, puis la base (migration
`018_noms_de_la_base.sql`). Les commandes, les unités, les paquets, les classes et fonctions du
métier, les réglages, la base et les champs Python qui reprennent une colonne
(`Bulletin.titre_id`, `Tirage.tirage_id`…) portent les noms de droite. La colonne de gauche aide
à lire les notes datées de `docs/recherches/` et les migrations figées.

| Avant | Aujourd'hui |
|---|---|
| unités `radio-weekly`, `radio-backup`, `radio-votes`, `radio-alert@` | `radio-passe`, `radio-sauvegarde`, `radio-page-votes`, `radio-alerte@` ; `radio-grille` reste |
| `library-sync`, `discover`, `nouveautes`, `favoris`, `negatives-sync` | `bibliotheque`, `decouverte`, `nouveautes`, `favoris`, `negatifs` |
| `signals`, `train`, `votes-select`, `votes-serve` | `empreintes`, `gout`, `tirage`, `page-votes` |
| `acquire`, `antenne`, `mesures`, `grille` | `telechargement`, `antenne`, `mesures`, `grille` |
| `check`, `report`, `backup`, `alert` | `bilan`, `rapport`, `sauvegarde`, `alerte` |
| paquets `cli`, `core`, `library`, `discover`, `signals`, `model` | `commandes`, `socle`, `bibliotheque`, `decouverte`, `empreintes` et `mesures`, `gout` |
| paquets `acquire`, `antenna`, `votes`, `sources` | `telechargement`, `antenne` et `grille`, `votes`, `sources` ; `check`, `report`, `backup`, `alert` dans `exploitation` |
| réglages `[library]`, `[discover]`, `[model]`, `[acquisition]`, `[backup]` | `[bibliotheque]`, `[decouverte]`, `[gout]`, `[telechargement]`, `[sauvegarde]` |
| `keep_decouvertes`, `keep_nouveautes`, `min_score_nouveautes` | `retenus_decouvertes`, `retenus_nouveautes`, `plancher_nouveautes` |
| `min_attempts_for_rate`, `[grille] repos` | `tentatives_min_pour_taux`, `ecart_min` (les autres clés : même traduction, au fil du code) |
| tables `library_tracks`, `deezer_matches`, `artists`, `tracks` | `bibliotheque`, `rapprochements`, `artistes`, `titres` |
| `discover_runs`, `run_seeds`, `candidates`, `negative_artists` | `fournees`, `graines`, `candidats`, `artistes_negatifs` |
| `track_measures`, `models`, `scores`, `selections`, `ballots`, `votes` | `empreintes`, `modeles`, `notes`, `tirages`, `bulletins`, `votes` |
| `acquisitions`, `antenne`, `repere_sorties`, `track_features`, `grille`, `stage_reports` | `telechargements`, `antenne`, `reperes_sortis`, `mesures`, `grille`, `rapports` |
| colonnes `deezer_track_id`, `deezer_artist_id`, `run_id`, `origin` | `titre_id`, `artiste_id` (identifiants Deezer), `fournee_id`, `provenance` |
| `selection_id`, `model_id`, `report_id`, `ballots.retained` | `tirage_id`, `modele_id`, `rapport_id`, `bulletins.retenu` |
| `arousal*`, `bpm*`, `accepted`, `floored`, `kind` (`exam`, `lesson`) | `energie*`, `tempo*`, `retenu`, `sous_plancher`, `type` (`examen`, `lecon`) |
| valeurs `library`, `candidate`, `negative`, `favorite` ; `decouverte` | `bibliotheque`, `candidat`, `negatif`, `favori` ; `telecharge` |
| valeurs `ready`, `failed`, `published` ; `matched`, `unmatched` ; `no_preview`, `audio_failed`, `gone` | `pret`, `echec`, `publie` ; `trouve`, `non_trouve` ; `sans_extrait`, `audio_rate`, `disparu` |

La migration 019 (2026-11-28) a remis la base à neuf pour le nouveau circuit (§3) : les tables
de l'ancien (`bibliotheque`, `rapprochements`, `fournees`, `graines`, `candidats`,
`artistes_negatifs`, `telechargements`) ont disparu, et `titre_id`, `artiste_id` ne sont plus
des identifiants Deezer mais ceux de la base. L'ancienne base reste dans les sauvegardes, pour
l'historique que lisent les études datées.

## 1. But

AubeSonore est une webradio de découverte dans la couleur de Victor : des titres qu'il ne connaît
pas, qu'il aurait pu choisir, enchaînés selon le moment de la journée.

**Critères de réussite**

- **Goût.** Taux de « oui » à l'aveugle sur les titres retenus, mesuré avec son intervalle de
  Wilson. L'horizon est 90 %, mais Victor ne se répète lui-même qu'à 85 % [64–95 %] : c'est le
  plafond (`recherches/2026-09-30-modele-audio-seul.md`).
- **Antenne.** Le flux ne s'arrête jamais et joue la bibliothèque d'antenne, pas le secours.
- **Renouvellement.** Chaque semaine, des découvertes entrent à l'antenne.

## 2. Principes

- **Plex est la seule vérité du goût, en lecture seule.** Section `Musique`, racine
  `/media/plex/Musique`. Jamais « Musique second wave ». Jamais le disque de Maël
  (`/media/musique`), pas même un `find`.
- **AzuraCast fait autorité sur l'antenne.** La base du pipeline s'y réaligne. Un média inconnu
  du pipeline est signalé, jamais supprimé.
- **Rien d'inventé.** Un outil existant, maintenu et vérifié le jour du choix, plutôt que du code
  maison. Le code du pipeline n'est que la colle entre ces outils.
- **Un repli silencieux est pire qu'une panne.** Tout ce qui est sauté est compté et nommé dans
  le rapport de passe.
- **Tout se mesure.** Un signal ou un mécanisme qui ne prouve pas son utilité est retiré.
- **Aucun secret** dans les journaux, les exceptions, les tests ou les commits : jeton Plex, clé
  d'API AzuraCast, mots de passe SMTP.
- **En règle.** Aucune source dont les conditions excluent une webradio, aucun fichier dont
  l'artiste n'a pas donné son accord ou que Victor ne possède pas (§3).

## 3. La chaîne

Depuis le 2026-11-28, la radio ne cherche plus de titres à télécharger : elle note ce qu'elle
reçoit avec l'accord des artistes, et garde ce qui est dans sa couleur. Deezer, Hype Machine,
Last.fm et Soulseek sont sortis, leurs conditions ou la loi l'imposant
(`docs/vision.md` §4 à la racine du dépôt) :
- **Deezer** interdit son API à une webradio et tout usage de ses extraits hors de son widget
  (developers.deezer.com/termsofuse §III.3, §III.4, §III.7) ;
- **Hype Machine** interdit les robots et la copie de son contenu (hypem.com/terms §5) ;
- **télécharger sur Soulseek** est une reproduction sans l'accord des producteurs (L213-1 CPI,
  punie par L335-4), que le dossier soit partagé ou non.

```
Plex « Musique » ─► 1 bibliothèque ─────────────┐
depots/<id>/ ─────► 2 dépôts ─► 3 empreinte ─► 4 goût ─► 5 antenne ─► AzuraCast
                                    ▲            ▲         │
                                    └── votes ───┘         ▼
                                              6 mesures (passe) et grille (passe et chaque soir)
```

Une passe hebdomadaire enchaîne les étapes. Chacune écrit ses compteurs dans le rapport de passe
(§8.1) : le travail fait est gardé et la passe suivante reprend.

| Étape | Rôle | Outils |
|---|---|---|
| 1 Bibliothèque | Lire la section Plex « Musique » : un titre par piste, avec son artiste, son nombre d'écoutes et son fichier | python-plexapi |
| 2 Dépôts | Accueillir chaque dépôt (§3.1) : contrôle du fichier et de sa fiche, doublons écartés | ffprobe |
| 3 Empreinte | Empreinte Discogs-EffNet des 30 s centrales du fichier lui-même | essentia-tensorflow, modèle MTG épinglé |
| 4 Goût | Régression logistique sur l'empreinte ; les dépôts en attente sont classés par famille (découvertes, nouveautés) et les mieux notés de chacune sont retenus, au-dessus d'un plancher pour les nouveautés | scikit-learn |
| 5 Antenne | Publier les dépôts retenus (préparés : MP3 V0, ReplayGain, points de coupe, balises du fichier), effacer les autres, faire vivre chaque titre et tourner les repères de la bibliothèque | ffmpeg, rsgain, API AzuraCast |
| 6 Enchaînement | Fil qui dérive selon une grille 7 × 24 h | Essentia (MusiCNN, DEAM, TempoCNN), AzuraCast |

### 3.1 Les dépôts

Un dépôt est un titre reçu avec l'accord de son artiste : une promo envoyée à la radio, un titre
proposé par l'artiste, et demain la page « Proposer un titre » du site, qui écrira dans le même
dossier (`docs/vision.md` §4.3). Il arrive dans `RADIO_DEPOTS_DIR` (par défaut `data/depots/`),
un dossier par dépôt :

```
depots/<id>/titre.flac
depots/<id>/fiche.json   facultative : artiste, titre, album, isrc, credits, famille,
                         licence {version, acceptee_le}, declaration_ia
```

`radio depots` (`radio/depots/accueil.py`) accueille chaque nouveau dossier :
- **Un seul fichier audio**, au plus `taille_max_mo` (200 Mo), lisible par ffprobe, entre
  `duree_min_s` et `duree_max_s` (60 s et 20 min), et pour un MP3 un débit d'au moins
  `debit_mp3_min_kbps` (200 kbit/s).
- **Les balises du fichier**, que la fiche remplace quand elle les donne : artiste et titre
  obligatoires, album, ISRC (validé sur 12 caractères).
- **La famille** : `decouvertes` par défaut, `nouveautes` si la fiche le dit.
- **Pas de doublon** : un titre de même ISRC, ou de même clé de dédoublonnage (`socle/noms.py`),
  déjà connu, bibliothèque comprise, est refusé.
- **Pas d'IA déclarée** : une fiche qui déclare le titre généré par IA est refusée, comme une
  déclaration qui n'est pas un booléen (`"true"` en texte : ambiguë, on ne la devine pas).
- **Pas de copie en cours** : un dossier dont un fichier a bougé depuis moins de 10 min
  (`ATTENTE_COPIE_S`) n'est pas jugé ; il le sera à la passe suivante. Un gros FLAC encore en
  cours de copie paraîtrait illisible ou trop court, et serait refusé pour de bon. Le rapport le
  compte « en cours de copie ».

Un dépôt refusé part dans `depots/refuses/<id>/`, avec sa raison dans `raison.txt` ; il n'entre
jamais en base. Un dépôt accepté devient un titre de provenance `depot`, noté par `gout`, puis
publié ou effacé par `antenne` (§7.1). Son audio est effacé une fois publié ou écarté ; sa fiche
reste dans son dossier, preuve de l'accord donné.

**Jugement des familles.** L'examen tire uniformément dans chaque famille des dépôts en attente :
il juge ce qui arrive, avant le modèle. `radio rapport` et la page `/suivi` donnent le taux de
« oui » à l'examen par famille, avec son intervalle de Wilson.

## 4. Le goût (étapes 1 à 4)

- **Positifs.** Les titres de la bibliothèque, pondérés par l'écoute (`1 + log(1 + écoutes)`,
  plafonné à 4), et les « oui » de leçon.
- **Négatifs.** Les « non » de leçon, et le fond : les dépôts sans vote, au poids `poids_fond`
  (0,1), ce que la radio reçoit sans qu'on l'ait jugé, contre quoi la bibliothèque se détache.
  Ils remplacent les négatifs faibles tirés de Deezer jusqu'au 2026-11-28, qui ne pesaient que
  0,018 d'AUC (`recherches/2026-11-27-gout-references.md`). Avant le premier dépôt mesuré, il n'y a
  pas de négatif : `gout` le dit, sans échouer, et aucun modèle n'est encore en service ; `tirage`
  aussi, et la passe va jusqu'à `antenne`, qui fait tourner les repères.
- **Note hors échantillon.** Un dépôt en attente est aussi un exemple du fond : noté par le modèle
  qui l'a appris comme à rejeter, sa note baisserait. `renoter` le note donc en 5 plis sur
  `titre_id` : la même recette d'entraînement, sans les dépôts de son pli. Un pli qui n'a plus de
  négatif sans eux (au démarrage) est noté par le modèle en service, qui reste celui que l'examen
  juge et que `notes.modele_id` nomme.
- **Empreinte.** Les 30 s centrales du fichier lui-même, celui de Plex ou du dépôt
  (`MODEL_TAG` `…/fichier-30s`) : le coût et la nature des extraits sur lesquels le modèle a été
  réglé. Les empreintes d'extraits Deezer sont parties avec la base d'avant (migration 019).
- **Poids des classes.** Chacune pèse 1 au total. C = 0,1. Les réglages ont été fixés sur les
  159 votes du banc.
- **Signaux retirés.** Popularité, tags et proximité étaient au niveau du hasard (AUC 0,52 à 0,58).
  L'empreinte seule donnait une AUC d'examen de 0,82, contre 0,76 pour l'ancien modèle empilé,
  sur un examen qui avait aussi servi au réglage, donc optimiste ; l'estimation propre, en
  validation croisée, est 0,727 (`recherches/2026-09-30-modele-audio-seul.md`). Sur l'examen
  d'aujourd'hui (60 votes), le modèle en service a 0,751 (`radio rapport`, 2026-11-22).
- **Rétention.** Parmi les dépôts en attente, découvertes et nouveautés ont chacune leur coupure :
  les `retenus_decouvertes` et `retenus_nouveautes` mieux notées sont retenues (80 et 80, ce que
  la grille d'antenne absorbe par semaine, `recherches/2026-10-02-cycle-de-vie.md` §3 à §5). Avec
  moins de dépôts, chaque titre reste plus longtemps et les repères comblent la grille.
- **Plancher des nouveautés.** Au plus `retenus_nouveautes`, et jamais une nouveauté notée sous
  `plancher_nouveautes` (`config/editorial.toml`) : décision du 2026-10-19
  (`recherches/2026-10-19-plancher-nouveautes.md`) ; les nouveautés, peu nombreuses, passaient
  presque toutes. Une nouveauté sous le plancher ne prend pas la place de son artiste ; celles
  qu'il écarte sont comptées (`notes.sous_plancher`) une par artiste et dans la limite des places
  restantes, ce que l'attente aurait retenu sans lui, dans le rapport de `gout` et de
  `radio rapport`. Tant qu'il écarte des titres, le plancher est la coupure de leçon de la famille.
  Les découvertes n'ont pas de plancher. Quand le stock de nouveautés
  baisse, la grille réduit leur part d'antenne en proportion et la rend aux autres (§7.3).
- **Un titre par artiste.** L'attente retient au plus un titre par artiste, toutes familles
  confondues : son mieux noté (règle de Spotify Release Radar, « one song per artist per week »).
  **Un artiste n'a qu'un titre à l'antenne**, repos compris (un titre au repos revient au fond),
  repères compris : décision de Victor du 2026-10-11, la variété d'abord. L'antenne ne publie
  pas un retenu dont l'artiste a déjà un titre à l'antenne : il attend que le précédent soit
  sorti, comme BBC 6 Music enchaîne les singles d'un artiste au lieu de les
  empiler. Faute d'artistes libres, il entre moins de titres ; le rapport compte les retenus en
  attente (`recherches/2026-10-02-programmation.md` §1 et §2 : FIP joue 2,8 titres par artiste et
  par an, Nova 1,6). La règle précédente, deux titres dont un au fond ou en repère, laissait 100
  artistes à plusieurs titres le 2026-10-11 (jusqu'à 9 pour Holy Wave, hérités du 2026-10-01).
- **Face à des références simples** (2026-11-27, 160 votes d'examen) : le modèle en service a
  0,773 [0,70 ; 0,84] ; le centre de la bibliothèque 0,596, ses plus proches voisins 0,48 à 0,49.
  Sans vote de leçon, il a 0,762, et sans négatifs faibles 0,755 : des écarts sous le bruit. Les
  votes servent surtout à juger le modèle (`recherches/2026-11-27-gout-references.md`).
- **Pistes écartées après mesure** : ressemblance kNN sur l'empreinte (AUC 0,67), filtre
  « couleur » à négatifs par catégories, têtes de style Essentia, modèle Jev (texte seul). Leurs
  recherches sont dans l'historique git (`git show f7d7081:docs/recherches/`).

**Votes.** Chaque semaine, 15 titres d'examen et 5 de leçon, présentés à l'aveugle (10 et 10
jusqu'au 2026-11-28 : les leçons n'améliorent presque plus le modèle et l'examen le juge,
`recherches/2026-11-27-gout-references.md`).

- **Examen.** Tirage uniforme dans chaque famille des dépôts en attente, à parts égales (8 et 7,
  dans un sens ou dans l'autre) : une famille peu fournie reçoit quand même ses votes. Le verdict
  « retenu » au moment du tirage est gardé. Ces votes jugent le modèle et ne servent jamais à
  l'entraîner. Une semaine sans dépôt noté, il n'y a pas de tirage, et ce n'est pas une panne.
- **Leçon.** Les titres les plus proches de la coupure de leur famille, un par artiste, jamais d'un artiste déjà
  tiré à l'examen : le modèle candidat l'aurait vu et pas celui en service. Ces votes entraînent
  le modèle, avec un gain décroissant : AUC 0,76 sans vote, 0,79 avec 50, 0,82 avec 99. Une
  autre version d'un titre d'examen (même titre normalisé) n'entre pas non plus à
  l'entraînement.
- **Promotion.** Un nouveau modèle n'est mis en service que si son AUC d'examen égale au moins
  celle du modèle en service.

La page de vote (FastAPI derrière Cloudflare Access) est en service depuis le
2026-10-01 sur `votes.aubesonore.fr`. Chaque passe tire une nouvelle sélection après `gout`.
La page fait écouter le fichier local du titre (celui du dépôt tant qu'il attend, sinon la copie
d'antenne), jamais un fichier hors de ces deux dossiers. La page `/semaine` relit les votes de la
sélection en cours, avec leur écoute, et permet de
corriger un geste malheureux jusqu'à la passe suivante : `gout` apprend alors le vote corrigé,
puis la nouvelle sélection le fige. Une correction garde l'heure du premier vote, pour que la
fenêtre d'examen ne bouge pas. Tant qu'un bulletin attend, aucune sélection n'est tirée : un vote
déjà appris reste corrigeable d'une passe à l'autre. `gout` réentraîne donc quand l'empreinte de
ses exemples diffère de celle que le dernier modèle a vue (`params.votes_digest`) : les votes
(titre, examen ou leçon, réponse ; « passer » exclu) et les dépôts mesurés, le fond. Une correction
de vote la change, alors que le nombre de votes ne bouge pas.

## 5. Plus d'acquisition

`radio telechargement` et Sockseek ont été retirés le 2026-11-28 (§3) : rien n'est téléchargé.
Le contrôle d'un fichier (débit du flux audio, `stream=bit_rate`, que ffprobe donne aussi pour un
VBR, et non celui du fichier, qu'une pochette intégrée gonfle) se fait à l'accueil du dépôt (§3.1).
ffprobe, ffmpeg et rsgain ont 300 s par fichier ; au-delà, c'est un échec du fichier (`ToolError`).
Le téléchargement tel qu'il était est décrit dans l'historique git de ce document et dans
`recherches/2026-09-30-acquisition-publication-observabilite.md`.

## 6. Préparation (étape 5, à la publication)

- **Conversion.** Tout ce qui n'est pas du MP3 (FLAC, AAC, OGG…) passe en MP3 V0 :
  `ffmpeg -af aresample=resampler=soxr:osr=44100 -c:a libmp3lame -q:a 0`. Un MP3 n'est jamais
  réencodé.
- **ReplayGain.** `rsgain custom -s i -c p`, avec rsgain 3.8 en binaire figé, extrait de
  l'archive de release `rsgain-3.8-Linux.tar.xz`, dont `scripts/dev-setup.sh` porte la somme et
  qu'il installe sur un poste comme dans la CI (binaire extrait :
  `7b73e7aa2a607af0e8c23bff647aa3b01f8219f02a6307bcbc41f2ae3f70bb4e`). Sans ces balises,
  Liquidsoap recalcule le gain à chaque titre, ce qui coûte beaucoup de CPU (doc AzuraCast,
  « optimizing »).
- **Points de coupe.** Mesuré le 2026-10-04 : 15 titres sur 40 finissaient sur plus de 3 s de
  quasi-silence (jusqu'à 7 s), où le fondu de 3 s d'AzuraCast tombait, d'où des blancs entre
  les titres. Chaque fichier reçoit les balises `cue_in` et `cue_out`, qu'AzuraCast lit (ses
  balises inconnues vont dans `extra_metadata`), passe à Liquidsoap et retire de la durée du
  titre (`StationMedia::getCalculatedLength`, 0.23.8) : la file et la grille comptent la partie
  jouée. Le calcul est celui de l'AutoCue de Liquidsoap 2.4.5 (`autocue.liq`) : sonie
  momentanée EBU R128 par trame de 100 ms (filtre `ebur128` de ffmpeg), début avant la première
  trame à plus de la sonie intégrée − 34 dB, fin après la dernière à plus de − 42 dB. Comparé
  à Liquidsoap lancé dans le conteneur sur 12 titres de l'antenne : débuts identiques, fins
  identiques sauf quand Liquidsoap raccourcit une fin douce pour son fondu (`max_overlap`),
  qu'on garde ici. AutoCue reste coupé dans AzuraCast : il calcule ses points à la lecture et ne
  les donne pas à la file, qui prendrait de l'avance sur la grille. Avec des points de coupe,
  AzuraCast donne à Liquidsoap un fondu égal au réglage `crossfade`, 2 s, quand sa file compte
  `crossfade` × 1,5, 3 s (`Annotations.php`, `Queue::addDurationToTime`, 0.23.8) : la grille suit
  la file, qui choisit l'heure de chaque titre, et une heure joue ~14 s de plus que prévu, ce
  que ses titres de fin absorbent.
- **Balises** (ffmpeg, qui remplace toutes les balises d'origine) : artiste, titre, album et ISRC
  du titre en base, venus de la fiche ou des balises du fichier source, et sa pochette intégrée,
  reprise telle quelle. La pochette est un flux image intégré en APIC (ffmpeg-formats, muxer
  mp3) ; `-map 0:a:0` seul la perdait. Un fichier sans pochette est préparé sans, et compté. Un
  échec de ffmpeg ou de rsgain ne laisse aucun fichier temporaire.
- **Repères.** Des titres de la bibliothèque Plex, copiés sans jamais y écrire, préparés de la
  même façon, avec les balises et la pochette du fichier Plex, et rangés en catégorie `reperes`.
  Leur stock suit leur part de la grille, un sixième (`editorial.toml`,
  `[grille.categories.reperes]`). Le chemin du fichier vient de Plex (`Media/Part`) ; un chemin
  hors de `/media/plex/Musique` n'est jamais lu. Un repère qui échoue est sauté, compté et nommé,
  sans faire échouer l'étape : un autre sera tiré à la passe suivante.

## 7. Antenne (étape 7)

### 7.1 Bibliothèque d'antenne

Chaque titre suit un cycle de vie (`recherches/2026-10-02-cycle-de-vie.md` §3 et §4, pratiques
sourcées dans `recherches/2026-10-02-rotation-radio.md`). Il sort par âge, jamais par score : le
score choisit seulement qui est promu. La passe hebdomadaire applique ces règles dans l'ordre :

- **Entrées.** Tout dépôt retenu, jamais voté « non », dont l'artiste n'a pas déjà un titre à
  l'antenne, est préparé (§6) et publié dans la catégorie de sa famille, `nouveautes` ou
  `decouvertes`. Son audio est alors effacé (`titres.file` vide) : sorti ensuite, il n'est jamais
  republié. Un dépôt non retenu n'est effacé que s'il a été jugé : noté sous le plancher de sa
  famille, ou en attente depuis plus de `attente_max_semaines` (6, `editorial.toml`). Un dépôt
  gardé seulement par le quota de sa famille ou par un autre titre de son artiste (le reste d'un
  EP) attend, et se renote chaque semaine. Jamais tant qu'un bulletin l'attend, ni tant qu'il est
  dans la dernière sélection, que `/semaine` fait réécouter jusqu'au tirage suivant. Un repère,
  titre de la bibliothèque, entre en catégorie `reperes`. La catégorie suit ensuite le cycle de
  vie.
- **Votes « non ».** Un titre voté « non » sort à la passe suivante, quelle que soit sa catégorie.
  Un dépôt en attente voté « non » n'est jamais publié. Un repère voté « non » n'est jamais tiré.
- **Un titre par artiste.** Un artiste à plusieurs titres n'en garde qu'un : un « oui » d'abord,
  puis un titre en nouveautés ou découvertes, puis la note du modèle, puis le plus récent. Les
  autres sortent ; un repère sorti n'est pas tiré de nouveau avant 12 semaines. À la première passe, le
  2026-10-11, cela fait sortir 191 titres (156 découvertes, 35 repères) et en laisse 511, un par
  artiste ; chaque titre passe donc plus souvent, jusqu'à ce que les entrées regarnissent le
  stock.
- **Fin du premier séjour** (`sejour_semaines`, 6 semaines, KEXP) : la part `part_promue` (12 %)
  la meilleure de la cohorte, un « oui » d'abord puis la note du modèle, part au repos ; le reste
  sort. Un titre dont l'artiste a encore un autre titre à l'antenne (un titre en trop qui jouait
  à la passe et attend la suivante) n'est pas promu : il est compté et sa place va au suivant.
- **Fond, par auto-platooning** (MusicMaster) : un recurrent présent au fond depuis 6 semaines
  part au repos ; les places libres du fond reviennent à ceux qui se reposent depuis le plus
  longtemps, au moins `repos_semaines` (12 semaines).
- **Péremption** (`vie_semaines`, 78 semaines, BBC Radio 2) : un recurrent sort pour de bon 18 mois
  après sa première diffusion.
- **Repères** : chacun reste au moins 6 semaines, puis cède sa place à un autre, tiré selon
  l'écoute parmi ceux qui ne sont pas passés depuis 12 semaines (`reperes_sortis`). Au plus un
  repère sur 6 sort par passe, les plus anciens d'abord : entrés ensemble, ils sortent étalés, et
  la part de la bibliothèque se renouvelle chaque semaine plutôt que d'un bloc (en régime, ~400
  préparés et mesurés par passe, environ 1 h 30). Le stock se complète à chaque passe. Tant que
  les dépôts ne remplissent pas les nouveautés, les découvertes et le fond, la bibliothèque porte
  l'antenne (décision de Victor du 2026-11-30) : les repères prennent d'un coup la part qui
  manque, chaque titre manquant compté en passages par semaine (`a_combler`) ; les repères en
  trop sortent avec les autres, à mesure que les dépôts arrivent. Le tirage, pondéré sans remise
  (Efraimidis et Spirakis, 2006), continue jusqu'au besoin : un titre dont l'artiste a déjà un
  titre à l'antenne est écarté, un titre qui échoue ne prend pas la place de son artiste, et ce
  qui manque à la fin est compté. Une seule copie préparée à la fois sur le disque.
- **Stocks.** Ceux du fond et des repères découlent de la grille (`[grille]` de
  `editorial.toml`) : part d'antenne × titres par heure × 168 / passages par semaine, ~409
  chacun. Les nouveautés et les découvertes entrent au rythme de la rétention (§4).
- **Toujours épargnés** : le titre en cours (`GET /nowplaying/{station}`, `now_playing.song.id`)
  et la file de l'AutoDJ (`GET /station/{id}/queue`) ne sortent ni ne bougent ; ils attendent la
  passe suivante.
- **Retrait manuel** : supprimer le fichier dans AzuraCast ; la passe suivante l'oublie et ne le
  republie jamais.

### 7.2 Publication sur AzuraCast

Justification : `recherches/…-observabilite.md` §3.

- **Dépôt.** `POST /station/1/files` dans le dossier `antenne/`. L'`id` et l'`unique_id`
  renvoyés sont gardés en base avec l'origine du titre.
- **Diffusion.** Le dossier `antenne/` est rattaché à une seule playlist « AubeSonore », non
  programmée, en `shuffle` avec `avoid_duplicates`. AzuraCast y range lui-même les fichiers.
- **Repos.** Un titre au repos est déplacé dans `repos/` par `PUT /station/1/files/batch` avec
  `do=move` (`BatchAction::doMove`, 0.23.8 : déplacement sans réécriture des balises ; Flysystem
  crée le dossier). `repos/` n'est rattaché à aucune playlist : la synchronisation des dossiers
  (`CheckFolderPlaylistsTask`, toutes les 5 min) retire de la playlist un fichier sorti de son
  dossier.
- **Retrait.** `PUT /station/1/files/batch` avec `do=delete`.
- **Interdit.** Jamais de `PUT /file/{id}` : il réécrit et supprime les balises.
- **ISRC.** L'ISRC du titre, venu de la fiche du dépôt ou des balises du fichier quand il est bien
  formé (ISO 3901, 12 caractères), est écrit en
  trame ID3 `TSRC` (`-metadata TSRC=…` ; `-metadata ISRC=…` donnerait une trame libre `TXXX`).
  AzuraCast lit les balises avec getID3, qui range `TSRC` sous `isrc` (`PhpReader`,
  `MetadataTags::Isrc`, `StationMedia` : vérifié dans le conteneur le 2026-10-04) ; le titre en
  cours l'expose dans `song.isrc`, que le site lit pour identifier le titre et son artiste
  (`docs/vision.md` à la racine du dépôt, §4.4).
- **Réalignement à chaque passe.** On compare la base au contenu de `antenne/` et on rapporte les
  écarts.

- **Interdit aussi.** `POST /station/1/art/{id}` : il finit par la même réécriture
  (`StationMediaRepository::updateAlbumArt` → `writeToFile`). La pochette est intégrée au fichier
  à la préparation (§6) ; redéposer un fichier sur le même chemin remplace le média en place
  (`MediaProcessor::processAndUpload`, `findByPath`).

La playlist « AubeSonore » (id 10), rattachée à `antenne/`, sert de secours à la grille (§7.3) ;
les anciennes playlists et leurs titres sont partis à la bascule du 2026-10-01.

### 7.3 Enchaînement et grille

Une grille horaire fixe la part d'antenne de chaque catégorie (`[grille]` de `editorial.toml` :
1/3 nouveautés, 1/3 découvertes, 1/6 fond, 1/6 repères), et le même planificateur ordonne
chaque heure (`recherches/2026-10-02-cycle-de-vie.md` §2 et §6). `radio grille` écrit chaque
soir à 23:00 la journée du lendemain ; la passe du dimanche réécrit les heures qui restent après
avoir fait entrer et sortir des titres (`--aujourdhui`, jamais l'heure en cours).

- **Une heure se remplit au temps, pas au nombre.** AzuraCast prend chaque titre dans la
  playlist programmée à l'heure prévue de son passage : la fin du précédent moins
  `crossfade` × 1,5, soit 3 s (`Queue::addDurationToTime`, `getCrossfadeDuration`, 0.23.8, lu
  par `start_next_s`). Un titre passe donc s'il commence avant la fin de l'heure, et l'heure
  suivante démarre après lui : mesuré le 2026-10-04, chaque heure a commencé 0 à 4 min après
  l'heure pile et a joué 13 à 16 titres. Une heure reçoit des titres, de la durée mesurée de
  leur fichier (`mesures.duration_s`), jusqu'à couvrir toute sa durée ; avec 16 titres
  fixes, une heure de titres courts s'épuisait (5 h le 2026-10-04 : 3 585 s) et le secours
  jouait. Les catégories se suivent par smooth weighted round-robin ; tant qu'une catégorie n'a
  pas son stock, sa part est réduite en proportion et rendue aux autres.
- **Les plus en retard partent à coup sûr.** L'heure démarre après la fin du dernier titre de la
  précédente, d'au plus sa durée : les titres qui partent avant la fin de l'heure dans
  n'importe quel ordre, les plus en retard choisis d'abord, forment le fil ; les moins pressés
  viennent après, où l'heure suivante peut les couper. Sans cela, le fil rangeait en fin d'heure
  les titres entrés d'office, loin de l'ambiance des autres : coupés, ils restaient en retard
  (32 titres la nuit du 2026-10-03).
- **Remplissage, créneau par créneau**, avec la mécanique des logiciels du métier
  (`recherches/2026-10-02-programmation.md` §3) : la catégorie est parcourue dans l'ordre de
  rotation (pile de MusicMaster : dernier passage dans l'historique d'AzuraCast, 14 jours), sur
  une fenêtre de `marge − 1` fois les passages du jour. Le retard d'un titre se compte en tours de
  sa catégorie (le temps de la jouer en entier) depuis son dernier passage, ou depuis son entrée
  s'il n'a jamais joué.
  - **Deux règles incassables.** Écart minimal : `ecart_min` (60 %) d'un tour, le conseil de
    MusicMaster, soit ~2,2 jours en nouveautés et découvertes. Séparation d'artiste :
    `separation_h` (3 h), la fenêtre de la règle DMCA et celle de l'anti-doublon de la station.
  - **L'ambiance est un objectif, jamais une condition** (objectifs et règles de GSelector) :
    parmi les titres permis, le pris minimise l'écart à la cible de l'heure ; un titre en retard
    de plus de `avantage` tours (150 %) y gagne jusqu'à `retard`, et à `force` tours (200 %) il
    passe d'office, le plus en retard d'abord (règle anti-famine « Airplay Starvation » de
    GSelector). Chaque titre passe donc au moins une fois tous les deux tours.
  - **La grille publiée compte** (table `grille`) : à 23:00, l'heure de 23 h n'est pas encore
    dans l'historique d'AzuraCast. Un titre publié mais pas encore joué compte comme joué à la
    fin de son heure, le pire cas ; sans cela, les titres et les artistes de 23 h repassaient dès
    minuit. Un titre de fin d'heure coupé n'y perd qu'un jour de rotation. Les
    heures que la grille réécrit ne comptent pas : elles ne joueront pas ce qu'elles avaient. Le
    2026-10-04, la passe du dimanche les comptait encore ; elle a bloqué jusqu'au soir les titres
    et les artistes de la grille de la nuit, et de midi à 23 h chaque heure n'avait que 4 à 6
    titres sur 16 (121 créneaux vides).
  - **La file d'attente d'AzuraCast compte aussi** : environ 4 titres, 15 à 20 min d'avance
    (mesuré le 2026-10-04). Vider une playlist retire de la file ses titres pas encore remis à
    Liquidsoap, pas les autres (`emptyPlaylist` puis `clearForPlaylist`, 0.23.8) : un titre en
    file compte comme joué à l'heure prévue de son passage (`played_at`, ou `cued_at` tant
    qu'elle n'est pas estimée), le pire cas. Sans cela, une passe finie peu avant une heure
    replaçait dans la journée un titre déjà en file.
  - Un titre placé repart en fin de rotation. Le rapport donne le tour de chaque catégorie, les
    heures courtes, les créneaux cédés, les titres pas joués depuis plus de deux tours (doit être
    nul) et le plus grand nombre de titres d'un même artiste à l'antenne (doit rester à 1).
  - **Une catégorie sans titre permis cède son créneau** à la suivante : l'heure continue au
    lieu de laisser un trou, et le rapport compte les créneaux cédés.
  - **Une heure trop courte fait échouer la commande**, après la publication : ses titres ne la
    couvrent pas, elle s'épuise et le secours joue à la place de la grille (§1). La grille
    publiée est gardée, et l'unité `radio-grille` est en échec (§8.2).
  - **Vérifié par simulation** (14 jours sur l'antenne du 2026-10-04, 532 titres, durées
    réelles, lecture selon `Queue::addDurationToTime`) : 0 min de secours contre 33 avec 16
    titres par heure, titres en retard de plus de deux tours de 8-19 par jour à 0 dès le
    troisième, aucune heure courte, aucun créneau cédé ; le titre le moins joué passe 1,5 fois
    par semaine au lieu de 1.
- **Séparation** : entre deux passages d'un même artiste, au moins 3 h, comptées depuis la fin de
  l'heure où l'artiste est placé : le fil qui dérive réordonne l'heure, et les compter depuis son
  créneau laissait 15,6 % des retours sous 3 h.
- **Cibles** : énergie (arousal), dansabilité et tempo, en quantiles des titres mesurés à
  l'antenne. Six blocs : matin dès 6 h, après-midi dès 12 h, soir dès 20 h, nuit dès 23 h, fin de
  nuit dès 4 h (5 h le samedi et le dimanche), d'après Heggli, Stupacher et Vuust (*Royal
  Society Open Science*, 2021, PMC8580447) ; fête le vendredi et le samedi de 20 h à 3 h
  (décision du 2026-09-23). Un titre pas encore mesuré est neutre.
- **Ordre** : fil qui dérive, du dernier titre de l'heure précédente au plus proche, de la fin
  d'un titre au début du suivant, sur les titres qui partent à coup sûr, puis sur les autres.
- **Style** (`style`, 1) : la proximité se mesure aussi en style, 1 - cosinus des empreintes
  Discogs-EffNet, au choix de chaque créneau (le titre qui ressemble au précédent) comme à
  l'ordre. Sans elle, deux titres qui se suivaient se ressemblaient presque comme deux titres au
  hasard (cosinus médian 0,44 contre 0,40 ; 0,62 pour deux titres d'un même artiste) ; avec,
  0,57 en simulation, sans heure courte ni titre en retard, et le style dérive toujours d'une
  heure à l'autre (`recherches/2026-10-11-fil-de-style.md`).
- **AzuraCast** : 168 playlists « Grille {jour} {hh}h », séquentielles, programmées une heure par
  semaine avec `loop_once`, sans `avoid_duplicates`, créées au premier usage
  (`POST /station/1/playlists` avec `schedule_items` ; `start_date` et `end_date` à `null`
  obligatoires). Remplissage : `DELETE …/empty` puis `POST …/import` (M3U, ordre conservé,
  `ImportAction` 0.23.8). Les playlists programmées passent devant la playlist « AubeSonore »,
  qui reste le secours (`QueueBuilder`, 0.23.8).
- **Heures murales** : AzuraCast programme chaque playlist horaire sur l'heure de la station
  (`Scheduler::shouldPlayInSchedulePeriod`, 0.23.8), et la grille date chaque heure de même
  (`hour_spans`), jamais `minuit + h × 3600`, qui se décale d'une heure les jours de changement
  d'heure, deux dimanches, jour de la passe. Le 2026-10-25, l'heure de 2 h se répète : son
  créneau dure deux heures et reçoit deux heures de titres ; AzuraCast enchaîne la playlist sur
  la seconde 2 h tant que sa file en garde un titre (le cas normal, file de 3), sinon il la
  reprend au début (`shouldPlaylistLoopNow`). Le 2027-03-28, 2 h n'existe pas : l'heure n'est
  pas planifiée, et sa playlist est vidée, car AzuraCast la jouerait quand même une fois à 3 h
  avec la grille d'une autre semaine (2 h et 3 h donnent toutes deux 03:00,
  `StationSchedule::getDateTime`).

**Mesures par titre** (`radio mesures`, depuis le 2026-10-02 ;
`recherches/2026-10-02-mesures-titres.md`). Chaque titre de la table `antenne`, au repos compris
(il reviendra au fond), est mesuré une fois sur son fichier du dossier média d'AzuraCast
(`AZURACAST_MEDIA_DIR`, lu, jamais écrit), dans la table `mesures`, sur la partie jouée,
entre ses points de coupe, dont la durée est celle que la grille compte :

- dansabilité (`danceability-msd-musicnn-1`), arousal et valence DEAM sur [1, 9]
  (`deam-msd-musicnn-2`), sur un seul réseau d'embedding, MSD-MusiCNN ; l'arousal tient lieu
  d'énergie ;
- tempo par TempoCNN (`deeptemp-k16-3`), vote majoritaire ; au début et à la fin, les erreurs
  d'octave (facteur 2 ou 3 à 4 % près) sont ramenées au tempo du titre ;
- chaque valeur sur le titre entier, sur ses 30 premières et sur ses 30 dernières secondes : la
  transition se joue entre la fin d'un titre et le début du suivant ;
- ~17 s par titre sur un fil. Un fichier absent du dossier média est nommé, l'étape échoue, et
  il est retenté à la passe suivante ; un audio illisible est noté `audio_rate`.
- Modèles dans `models/`, à côté d'EffNet, épinglés par SHA-256 (MTG, CC BY-NC-SA 4.0 ;
  TempoCNN, AGPL v3).

## 8. Observabilité

Justification : `recherches/…-observabilite.md` §4.

### 8.1 Rapport de passe

Chaque étape écrit une ligne en base (`rapports`) avec ses compteurs, rattachée à la passe
par `$INVOCATION_ID` de systemd, y compris quand elle échoue : la ligne porte alors l'erreur (le
message de la commande, ou seulement le type d'une exception imprévue, dont le texte peut
contenir une URL signée). `radio rapport` affiche le dernier rapport de chaque étape.

**Suivi des dépôts** (`radio/votes/suivi.py`), dans `radio rapport`, sur la page `/suivi` de la
page de vote :

- le parcours de chaque famille : dépôts accueillis, notés, retenus, à l'antenne ;
- le taux de « oui » à l'examen par famille, avec son intervalle de Wilson ;
- les points à ajuster, chacun avec sa règle : une famille dont l'intervalle reste sous le taux de
  l'autre après 20 votes d'examen.

Seuil : aucune erreur à l'antenne. Les refus de dépôts sont comptés par raison dans le rapport de
`depots`.

`nouveautes`, `favoris`, `mesures` et `grille` sont préfixées de `-` dans l'unité : une source en
panne n'arrête pas la passe. La dernière étape, `radio bilan`, juge la passe entière : une étape en
échec, ou une étape sans ligne de rapport (processus tué), la fait échouer, et l'unité
`radio-passe` est en échec (§8.2).

### 8.2 Pannes

Aucune surveillance externe. Un seul message : un courriel au propriétaire quand `radio-passe`,
`radio-grille` ou `radio-sauvegarde` échoue, sans quoi une passe arrêtée à sa première étape en échec
perdrait la semaine en silence. C'est le mécanisme documenté de systemd : chacune de ces unités
déclare `OnFailure=radio-alerte@%N.service` (`systemd.unit(5)`, « OnFailure= » et « Specifiers »),
et le gabarit `radio-alerte@.service` lance `radio alerte <unité>`, qui envoie par `smtplib` un
courriel en texte brut : l'unité en échec, l'heure et où regarder sur le serveur. Rien du
journal : une erreur peut y écrire une URL signée ou une clé d'API, et le courriel passe par le
relais et la boîte du destinataire. Il passe par le relais SMTP du site, avec ses
`SMTP_*` (TLS implicite sur le port 465, STARTTLS sinon, comme
`site/apps/backend/src/services/mailerService.ts`), vers `ALERT_EMAIL_TO` (`.env.example`).
Sans `SMTP_HOST`, `SMTP_FROM` ou `ALERT_EMAIL_TO`, ou si le relais refuse le courriel,
`radio alerte` échoue (code 2 ou 1) et l'unité d'alerte reste en échec à côté de celle qu'elle
signalait : une alerte qui ne part pas ne doit pas passer pour une alerte envoyée. Le gabarit n'a
pas lui-même d'`OnFailure=`. `radio-page-votes` n'en a pas non plus : avec `Restart=on-failure`, chaque
redémarrage passe par l'état « failed » (`RestartMode=normal`, `systemd.service(5)`), et un
plantage en boucle enverrait un courriel toutes les 10 s ; une page de vote tombée se voit au
vote. Essai d'envoi : `systemctl --user start radio-alerte@essai.service`.

Le reste se lit sur la machine :

- `systemctl --user list-units --failed` : une unité `radio-*`, `aubesonore-*` ou
  `azuracast-backup` en échec (passe hebdomadaire jugée par `radio bilan`, grille du lendemain,
  sauvegardes, déploiement du site) ;
- `.venv/bin/radio rapport` : le dernier rapport de chaque étape et ses lignes `ALERTE`
  (`_status_lines`, `radio/commandes/exploitation.py`) ;
- les journaux : `journalctl --user -u <unité>`.

Angles morts acceptés, qui ne font échouer aucune unité : un flux coupé ou la playlist de secours
à l'antenne, qui se voient à l'écoute ou dans AzuraCast ; un timer qui ne se déclenche plus
(machine éteinte, lingering coupé, unité non reliée), dont `systemctl --user list-timers` donne
le dernier passage.

### 8.3 Non-régression

- **CI GitHub Actions** (`.github/workflows/pipeline.yml` à la racine du dépôt AubeSonore, qui
  réunit depuis le 2026-10-01 le site, le pipeline et la config AzuraCast) : ruff, mypy strict
  et pytest à chaque push et à chaque PR, avec astral-sh/setup-uv. `master` est protégée : rien
  n'y entre sans CI verte, celle du site comprise.
- **Renovate** (configuration à la racine) pour `uv.lock` et les actions GitHub.
  `essentia-tensorflow` en est exclu : ses versions récentes ne publient que des roues
  cp314, et le projet est en Python 3.12.
- **Déploiement** : merger sur `master` suffit. `aubesonore-deploy.timer` avance le checkout
  `~/aubesonore` une fois toutes les vérifications GitHub du commit passées, jamais pendant une passe
  hebdomadaire, et redémarre `radio-page-votes` quand `pipeline/` change : la page de vote garde sinon le
  code de son démarrage (`site/README.md`, « Déploiement »).
- Les tests tournent sans réseau (~12 s). Tout bug corrigé reçoit son test.

## 9. Exploitation

| Quand | Unité systemd utilisateur | Ce qui se passe |
|---|---|---|
| dimanche 03:00 | `radio-passe` | `bibliotheque`, `depots`, `empreintes`, `gout`, `tirage`, `antenne`, `mesures`, `grille --aujourdhui`, `bilan` ; bornée à 12 h |
| chaque jour 23:00 | `radio-grille` | grille du lendemain dans les 24 playlists horaires du jour |
| chaque jour 04:30 | `radio-sauvegarde` | copie de `data/radio.db` (API de sauvegarde SQLite, `integrity_check` vérifié avant d'entrer dans son jour : une copie refusée ne laisse rien) et de `data/models/` dans `RADIO_BACKUP_DIR` (`/media/plex/.backups/radio`, autre disque physique), 14 jours gardés |
| en continu | `radio-page-votes` | page de vote, `127.0.0.1:8040`, publiée sur `votes.aubesonore.fr` |
| à l'échec d'une unité qui le déclare : les trois premières, `aubesonore-backup`, `azuracast-backup` | `radio-alerte@<unité>` | `radio alerte <unité>.service` : courriel à `ALERT_EMAIL_TO`, l'unité et l'heure, rien du journal (§8.2) |

- Pannes : §8.2.
- **Une commande à la fois.** Les commandes qui écrivent la base (les étapes de la passe,
  `grille`), sous systemd comme à la main, prennent un verrou `flock(2)` sur
  `data/radio.lock` et attendent qu'il soit libre, ce que le journal signale : un timer
  `Persistent=true` qui rattrape son heure au démarrage pendant la passe passe entre deux de ses
  étapes au lieu d'écrire en même temps. Attendre plutôt que sauter : une grille sautée laisserait
  au lendemain la grille d'il y a une semaine. Le noyau rend le verrou à la fin du processus,
  même tué. Ne le prennent pas : la page de vote, qui doit toujours répondre (chaque vote est une
  courte transaction, que SQLite sérialise) ; `radio sauvegarde`, dont la copie est cohérente même
  pendant une écriture et qui garde son heure ; `rapport` et `bilan`, qui ne font que lire ;
  `alerte`, qui n'ouvre pas la base.
- **Migrations.** La page de vote et une commande qui démarrent ensemble sur un nouveau code
  ouvrent la base en même temps : chaque migration prend le verrou d'écriture de SQLite
  (`BEGIN IMMEDIATE`) et relit `user_version` dessous, et ne passe qu'une fois.
- Un gros rattrapage de `empreintes` (environ 3 s par titre) ou de `mesures` (environ 17 s par
  titre) se lance à la main, en `nice`, jamais pendant `radio-passe` : il ferait attendre
  l'étape suivante de la passe jusqu'à sa fin.

**Réglages.** Les secrets et les URL sont dans `.env` (modèle : `.env.example`, jamais commité).
Le reste est dans `config/editorial.toml`.

**Installer les unités** : `azuracast/RUNBOOK.md` (le linger en tête, les unités en « 2. Pipeline »).

**Partir d'une base vide**, quand il n'y a pas de copie à restaurer. Le premier modèle attend le
premier dépôt mesuré, son fond (§4) : d'ici là, `gout` et `tirage` le disent sans échouer, et
l'antenne tourne sur ses repères.

```bash
.venv/bin/radio bibliotheque
nice .venv/bin/radio empreintes   # 4,3 s par titre : ~20 h pour 17 312 titres (2026-11-30)
.venv/bin/radio depots            # après le premier dépôt dans RADIO_DEPOTS_DIR
.venv/bin/radio empreintes
.venv/bin/radio gout
```

La passe hebdomadaire prend ensuite le relais.

**Passer au nouveau circuit (une fois, 2026-11-28)**, sur le serveur, dans cet ordre :

1. `.venv/bin/radio sauvegarde` : l'ancienne base, indexée par Deezer, reste dans les
   sauvegardes.
2. Victor vide les dossiers `antenne/` et `repos/` dans le gestionnaire de médias d'AzuraCast :
   les fichiers qui y sont venaient de l'ancien circuit, et le pipeline ne supprime jamais un
   fichier qu'il ne connaît pas (§2).
3. Le déploiement applique la migration 019 (base neuve) au premier démarrage d'une commande.
4. `.venv/bin/radio bibliotheque`, puis la mesure de la bibliothèque. Elle dépasse les 12 h de
   `radio-passe` (un lot EffNet de 64 patches par titre, 4,3 s sur ce CPU,
   `docs/recherches/2026-09-23-essentia-effnet.md` §5.2) : elle tourne une fois dans une unité
   à part, aux plafonds de la passe (`systemd-run --user --unit=radio-reprise`, 2026-11-30,
   après `antenne`, `mesures` et `grille --aujourdhui`) ; chaque passe ne mesure ensuite que les
   nouveaux dépôts.
5. Le premier remplissage de l'antenne par la bibliothèque (~2 000 repères : 8 s de préparation
   et 14 s de mesure chacun, ~13 h) dépasse aussi la passe : `radio antenne`, `radio mesures` et
   `radio grille --aujourdhui` tournent une fois dans une unité à part, aux mêmes plafonds.

**Déposer un titre à la main** (en attendant la page « Proposer un titre » du site) : un dossier
par titre dans `RADIO_DEPOTS_DIR` sur le serveur, avec le fichier et, au besoin, sa `fiche.json`
(§3.1), par `rsync` ou `scp`. Seul un titre dont l'artiste a donné son accord y entre.

**Publier la page de vote** (tableau de bord Cloudflare Zero Trust, dans cet ordre) :

1. Access → Applications → Self-hosted : le sous-domaine, et une politique « Allow » limitée à
   l'adresse de Victor. L'« AUD tag » va dans `CF_ACCESS_AUD`, et
   `<équipe>.cloudflareaccess.com` dans `CF_ACCESS_TEAM_DOMAIN`.
2. Networks → Tunnels → tunnel existant → Public hostname : même sous-domaine, `localhost:8040`.
3. Contrôles : `curl -sI https://<page>` doit rediriger vers Access, et
   `curl -s 127.0.0.1:8040/` doit renvoyer 403.

**Actions de Victor**

- Vérifier que la box ne redirige pas le port 5030 : l'interface de slskd est publiée sur
  toutes les interfaces de la machine, et Docker contourne `ufw`.

## 10. Hors périmètre

- Le site d'écoute, pièce `site/` du même dépôt (`docs/vision.md` à la racine).
- Les likes du site comme signal : cela couplerait le site et le pipeline.
- La sauvegarde des médias de l'antenne, qui n'est pas faite ici : depuis le 2026-10-03, une
  tâche de l'hôte les sauvegarde avec restic (`azuracast/RUNBOOK.md`), car un dépôt publié n'a
  plus d'autre copie. La base du pipeline est sauvegardée chaque jour (§9) : les
  votes ne se reconstituent pas.
