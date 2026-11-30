# AubeSonore — vision produit et architecture

Ce document fixe la direction de ce qui traverse les pièces : les produits, qui possède quoi,
comment les pièces se parlent. Chaque pièce garde sa conception propre
(`pipeline/docs/conception.md`, `site/README.md`, `azuracast/RUNBOOK.md`, `musilogy/docs/conception.md`)
et ne doit pas le contredire. C'est une direction, pas un règlement : une règle se rediscute quand
l'usage ou une mesure la contredit, et quand le système réel contredit ce document, le système a
raison et le document se corrige.

## 1. Une radio et une encyclopédie

**AubeSonore** est une webradio de découverte dans la couleur de Victor : des titres qu'on ne
connaît pas, qu'il aurait pu choisir. Son goût (Plex) et ses votes (page privée) décident de ce
qui passe ; les auditeurs écoutent, gardent, apprennent qui joue.

**Musilogy** est une encyclopédie de la musique, faite pour découvrir des artistes (§2) : une page
par artiste qui a un MBID, qui répond à *qui est-ce ?* et *où aller ensuite ?*, et une page par
courant, qui répond à *d'où vient ce son ?* ; la recherche y entre par un nom. La radio et
l'encyclopédie se nourrissent : le titre en cours mène à la page de son artiste, et une page mène
à d'autres.

Tout fonctionne sans compte ; le compte personnalise (les titres gardés), il ne débloque rien.

### 1.1 Le parcours

| Geste | Question | Surface | Ce qui y répond |
|---|---|---|---|
| **Écouter** | « Qu'est-ce qui passe ? » | accueil | le direct, ce qui vient de passer, les plus gardés |
| **Garder** | « Je ne veux pas le perdre » | bibliothèque, compte | aimer, retrouver |
| **Savoir** | « Qui est-ce ? » | page artiste | portrait, quelques lignes sur lui, où l'écouter, ses albums et EP, vos titres gardés |
| **Découvrir** | « Où aller ensuite ? » | la même page ; la recherche pour y entrer par un nom | ses artistes proches, de toutes les époques : le même son, le même public, la filiation |
| **Comprendre** | « D'où vient ce son ? » | page de courant | les courants dont il est né, ceux qu'il a engendrés, ses artistes époque par époque |

Les gestes se bouclent : le titre en cours mène à sa page, et chaque artiste cité sur une page
mène à la sienne. Avoir été joué ajoute des sections à une page (vos titres gardés), pas une autre
page. Une section n'apparaît que si elle a quelque chose à montrer, et chaque page garde le lecteur
du direct.

### 1.2 Ce que les produits ne sont pas

- **Pas un service à la demande.** On écoute le direct ; pour un titre précis, le site mène à une
  plateforme par un lien réel, jamais par une recherche déguisée.
- **Pas une affirmation sans preuve.** Un artiste similaire ou une filiation entre sur une preuve
  mesurée, que les données gardent ; une absence reste une absence, et la page ne propose rien plutôt que du bruit.
- **Pas de mécanique à l'écran.** Les pages parlent à des auditeurs, avec leurs mots : pas de
  jargon, pas de nom d'outil ni de base de données, pas de licence. Un texte tient en une phrase,
  du point de vue de l'auditeur, et le mène au geste suivant (écouter, garder, aller à l'artiste)
  sans énumérer ce que la page contient. Les sources et leurs licences
  sont créditées dans les Mentions légales ; la provenance reste dans les données. Dire d'où vient
  une information en mots simples reste possible quand ça aide à lui faire confiance (« les
  auditeurs de X écoutent aussi »). Un extrait de Wikipédia renvoie à son article, comme sa licence
  l'exige.
- **Pas une boucle de goût.** Ce que les auditeurs gardent ne nourrit pas l'antenne : la radio est
  dans la couleur de Victor, pas dans celle de son audience.
- **Pas une page pour n'importe quel nom.** Une page existe pour un artiste qui a un MBID, ou que
  l'antenne a joué ; jamais pour un nom tapé dans une adresse ou une API.

## 2. Musilogy : une encyclopédie pour découvrir

### 2.1 Le but

**Mieux comprendre la musique et son évolution, en partant d'un artiste.** Musilogy répond à deux
questions, chacune avec sa méthode et ses preuves :

1. **Qui est proche de lui ?** Ceux qui font la même musique, ceux que le même public écoute,
   ceux avec qui il a joué, de toutes les époques : de quoi découvrir des artistes qu'on ne
   connaît pas (§2.2).
2. **D'où vient son son, où est-il allé ?** La généalogie de ses courants, chacun sa page : d'où
   il est né, ce qu'il a engendré, ses artistes époque par époque (§2.3).

Les deux valent pour tous les artistes, anciens comme récents, connus comme confidentiels, et
Musilogy cherche à être **le plus complet possible**. C'est une référence factuelle : ce qui y fait
foi est ce que les données et les sources qui décrivent la musique établissent (écoutes
publiques, classements des styles, encyclopédies, critiques), jamais un goût, pas même celui de
la radio. Là où aucune preuve fiable ne parle d'un artiste, la page ne propose rien plutôt que du
bruit.

Les deux questions ne se mélangent pas. L'écoute dit qui plaît aux mêmes gens aujourd'hui, pas
qui a engendré qui : elle relie surtout des artistes de la même époque et de la même popularité
(Celma, 2008). La généalogie se lit dans les classements des courants et dans les faits écrits,
comme le font les musicologues et les ouvrages de référence. Le dossier qui fonde ces choix :
`musilogy/docs/research/2026-10-09-similarite-genealogie.md`.

### 2.2 Les artistes proches : trois onglets

**Trois questions, trois onglets**, chacun avec sa source et sa méthode, sans qu'aucun ne filtre
l'autre. Une seule liste qui voulait dire à la fois le même son, la même scène et le même public
empilait des portes : le canon grand public pour les stars (Daft Punk → Madonna), rien pour les
petits artistes que Discogs n'atteint pas (2026-10-21).

- **Même son** : qui fait la même musique, à toute époque, quel que soit son public ? Daft Punk y
  trouve la French touch (Cassius, Bob Sinclar, Superfunk). Un artiste sans Discogs n'a pas de
  « même son ».
- **Écoutés ensemble** : qui le même public écoute-t-il, sur toutes les écoutes publiques de
  ListenBrainz ? C'est le public, pas le son, et l'onglet le dit : il mêle ce qu'écoutent les
  auditeurs éclectiques.
- **Filiation** : avec qui a-t-il fait de la musique ? Des faits, sans score : ses membres, ses
  groupes, les autres groupes de ses membres et ses autres noms, puis les artistes crédités avec
  lui sur ses disques, du plus de disques communs au moins.

La méthode de chaque onglet, ses sources et ses références : `musilogy/docs/conception.md` §3.

Chaque onglet montre ses premiers voisins, dans l'ordre de son propre score ; la filiation montre
ses faits, repliés au-delà des premiers. Un onglet vide ne s'affiche pas. Jamais la popularité ni
l'époque ne classent.

**Ce qui n'en est pas une preuve** : le label (mesuré : 26 % de bons), une influence déclarée, la
popularité, l'époque. Le service des artistes similaires de ListenBrainz est parti, remplacé par
notre co-écoute (#459, 2026-10-10).

**La couverture.** Toutes les écoutes (2,86 milliards au 2026-10-01, 87 % rapprochées d'un
artiste) donnent au moins 3 auditeurs, le seuil de la co-écoute, à 899 265 artistes, contre
371 602 avec l'export des statistiques, qui ne garde que les 1 000 artistes les plus écoutés de
chaque utilisateur : 48 % des artistes de 1 à 19 auditeurs au lieu de 5 %, 77 % des artistes
apparus dans les années 2020 au lieu de 42 %. Un artiste sans auditeur n'a pas de voisins
« écoutés ensemble » ; sa couleur et sa filiation le situent.

**Toutes les écoutes de chaque auditeur comptent**, même au-delà de ses artistes favoris : ce
sont elles qui portent les artistes confidentiels. Le calcul croît comme le carré du nombre
d'artistes de chaque auditeur, et quelques comptes en ont des dizaines de milliers (jusqu'à
145 531) : 10 h hors ligne, une fois par dump. Ne garder que les 5 000 artistes les plus écoutés
de chacun le diviserait par trois, mais retirerait 176 070 artistes (899 265 → 723 195), sans
mesure qui montre que ces écoutes nuisent ; une bibliothèque de produit matriciel creux plus
rapide n'a rien gagné (mesuré le 2026-10-10).

**La mesure.** Pas de juges : leur coût en quota a arrêté le banc (2026-10-22). Ce qu'un onglet
livre se mesure par sa couverture, la part des artistes qui y ont au moins un voisin. Au banc, la
couleur seule tenait 77 % de bons voisins parmi ses paires jugées, presque toutes (2026-10-21).
Les clics des auditeurs départageront plus tard deux réglages, sans jamais nourrir la similarité,
ce qui ferait boucle.

**L'audio**, la couleur du son elle-même, n'est pas une source pour tous : les extraits Deezer
sont exclus par leurs conditions (§2.5), AcousticBrainz est mesuré trop faible (AUC 0,65). Les
fichiers de la bibliothèque Plex sont la seule source légale : une piste pour les artistes de la
bibliothèque, plus tard.

**La popularité ne s'affiche pas.** Le nombre d'auditeurs que donne ListenBrainz (ses propres
écoutes et celles de MLHD+, un historique de Last.fm) sert à deux choses techniques : classer la
recherche (« The Beatles » de Liverpool avant le groupe doo-wop de Philadelphie) et borner les
relevés longs, que les limites des API (une requête par seconde) rendent impossibles sur les 2,98
millions d'artistes. Il ne choisit aucun voisin.

### 2.3 La généalogie : les pages de courant

**Une page par courant.** La généalogie se lit à l'échelle des courants, comme chez les
musicologues, dans les cartes de genres (Musicmap) et dans les encyclopédies (« origines
stylistiques », « formes dérivées ») ; c'est aussi l'échelle à laquelle se mesure l'évolution de
la musique (Mauch et al., 2015 ; Klimek et al., 2019). Chaque courant a sa page : ses dates, les
courants dont il est né, ceux qu'il a engendrés, et ses artistes, époque par époque, ceux dont il
fait une grande part de l'œuvre. Krautrock, 1967 : né du rock psychédélique et du rock
expérimental, il a engendré l'ambient, la techno, le post-punk, le post-rock ; Can, Neu! et Faust
au début des années 70, Kosmischer Läufer dans les années 2010.

**Pourquoi sur le courant et pas sur l'artiste.** La généalogie du post-punk est la même pour les
milliers de groupes post-punk : recopiée sur chacune de leurs pages, elle ne dirait rien de plus à
l'auditeur, et Google traite comme abus les « pages substantiellement similaires » et le contenu
« assemblé d'autres pages sans valeur ajoutée », quand il recommande « une hiérarchie clairement
définie et navigable » (règles anti-spam de Google Search, lues le 2026-10-10). La page artiste
mène à ses courants par sa ligne de styles ; un artiste sans un seul auditeur y est relié par ses
styles.

**Les sources.** Les liens entre genres de Wikidata et de MusicBrainz (CC0) et les infobox de
Wikipédia (CC BY-SA), reliés aux styles Discogs par Wikidata (753 sur 756). Aucune ne suffit
seule (le lien krautrock → post-punk n'est que dans Wikipédia), et l'infobox de Wikipédia est
inflationniste (réciproque à 10 % seulement) : un lien n'entre que mesuré, source par source, sur
un échantillon jugé contre des références. Les dates d'un courant viennent de Wikidata (P571) et
de ses premiers disques dans Discogs.

**Plus tard, sur mesure : les liens écrits entre artistes** (une influence citée, une reprise, un
échantillon). DBpedia n'en porte aucun entre musiciens (vérifié le 2026-10-10 : l'infobox des
musiciens n'a pas de champ d'influences) et Wikidata très peu (2 426 entités musicales) : il
faudrait les extraire du texte des articles, un chantier dont la justesse reste à prouver, contre
les 28 filiations établies depuis des sources pour 30 artistes joués
(`~/musilogy-data/study/lineage/documented/`). Une filiation ne s'affirme que quand un fait et
une ressemblance s'accordent (Burkholder, 2018).

### 2.4 La page

Un ordre de départ, chaque section seulement quand elle a quelque chose à montrer :

1. **Qui** : le portrait, une ligne de faits au-dessus du nom, le nom, une ligne de styles dessous
   (les styles Discogs de ses disques, les plus portés d'abord), chacun menant à sa page de
   courant (§2.3), l'ouverture de Wikipédia ou, sans
   article, les faits dits en une phrase ; puis où l'écouter ailleurs (Deezer, Spotify, Bandcamp,
   site officiel…), un bouton par plateforme.
2. **Vos titres gardés**, pour un auditeur connecté qui en a gardé, chacun avec l'album d'où il
   vient : ce que la page a de plus personnel, juste sous le haut de page.
3. **Albums et EP**, avec pochette et année, du plus récent au plus ancien : ce que l'artiste a
   voulu sortir. Les albums (studio, bandes originales qu'il a composées, remix) et les EP ; pas
   les singles, compilations, lives, démos ni bootlegs, qui noient l'œuvre dans le catalogue. Une
   longue liste d'EP se replie. Ce qui définit précisément un disque gardé est une règle de
   musilogy (`musilogy/README.md`, `22_releases`), mesurée sur les artistes joués : elle s'ajuste
   quand un cas réel la contredit. Le 2026-10-05, Protomartyr, Bloc Party ou Can gardent leur
   discographie entière, les Beatles s'arrêtent en 1970.
4. **Où aller ensuite** : les artistes proches (§2.2), en trois onglets, Même son, Écoutés
   ensemble et Filiation, chaque nom menant à sa page. La filiation dit les groupes et projets en
   rubriques plutôt que les douze types de relation de MusicBrainz :
   - **Membres** d'un groupe, avec leurs années, chacun suivi de ses autres groupes et projets
     solo (« aussi dans … »), seulement ceux qui ont un disque, pour que chaque lien mène à de la
     musique, du plus ancien au plus récent ; les membres repliés au-delà d'une douzaine. Les
     ouvrages de référence rattachent ainsi les groupes d'un musicien au musicien (« In Groups »
     de Discogs, « Member of » de Rate Your Music et d'AllMusic), jamais en liste à part
     (2026-10-12). Les **Groupes** d'une personne, ou les projets communs d'un groupe, sur une ligne,
     avec leurs années ;
   - **Autres noms**, sur une ligne : pseudonymes et changements de nom ;
   - **Crédités ensemble**, sur une ligne : les artistes qui partagent ses disques, avec leur
     nombre.

   Les relations qui parlent de la vie plutôt que de la musique (famille, professeur, musicien de
   tournée, groupe hommage) restent hors de la page, comme les labels.

**Le portrait**, seulement sous une licence connue (§2.5), puisqu'aucune source ne couvre tous
les artistes : la photo de l'élément Wikidata sur Wikimedia Commons, sinon la pochette du premier
album, ou du premier EP (Cover Art Archive), sinon l'aube de l'artiste, que le site dessine depuis
son identifiant : toujours la même pour lui. L'une ou l'autre image existe pour 95,7 % des artistes
joués et 60,3 % de 300 artistes tirés parmi les proches que les pages montrent (2026-10-11) ; la
photo Deezer, 96,2 % des joués, est partie avec sa licence d'usage privé. Chaque page a une image,
toutes ne sont pas des photos. L'image garde sa forme, jamais recadrée : à la largeur de sa colonne,
une photo haute plus étroite et un panorama plus bas, comme les encyclopédies présentent les leurs
(Wikipédia, MOS:IMAGES ; AllMusic, Discogs), où seuls les services d'écoute recadrent, sur des
images faites pour l'emplacement (2026-10-12). Un clic ouvre l'image en grand ; une photo y porte
le crédit que sa licence demande (auteur, licence, page source, chacun un lien), et un petit « © » sur la vignette
dit qu'elle en a un : la licence demande un crédit « reasonable to the medium », sans fixer sa place
(CC BY-SA 2.0 §4c ; Creative Commons, *Recommended practices for attribution*). Une photo ne sert
pas d'image de partage, qu'un aperçu de lien montrerait sans son crédit.

**Indexée quand elle est riche** : une page n'est proposée aux moteurs de recherche qu'au-delà
d'un seuil de contenu ; en deçà, elle existe sans être listée. La page d'un artiste joué l'est
toujours ; celle d'un artiste jamais joué, quand au moins 2 pages d'artistes joués y mènent,
qu'elle a un élément Wikidata (le chemin vers son article Wikipédia) et au moins 3 albums ou EP
(`site/apps/backend/src/services/discoveredArtists.ts` ; 507 pages le 2026-10-13, et les 25
d'un échantillon tiré parmi celles à 2 liens exactement avaient toutes leur ouverture Wikipédia).
La règle tient ces pages dans le graphe de la radio : Google traite comme abus les pages
assemblées en masse depuis d'autres sources (règles anti-spam de Google Search), et Musilogy est
une encyclopédie, pas un moyen d'attirer du trafic. Leur sitemap propre,
`sitemap-artists-discovered.xml`, laisse suivre leur sort dans la Search Console : le seuil ne
se revoit qu'avec ses chiffres, pas avant fin novembre 2026.

### 2.5 Les licences

Revue du 2026-10-06, textes lus ce jour-là ; ce n'est pas un avis juridique.

| Source | Pour nous | Ce qui le dit |
|---|---|---|
| dumps MusicBrainz (données de base), Discogs, Wikidata | libres (CC0) | data.discogs.com : « made available under the CC0 No Rights Reserved license » |
| genres et tags MusicBrainz (données supplémentaires) | non commercial (CC BY-NC-SA 3.0), non utilisés | musicbrainz.org/doc/MusicBrainz_Database : les « tags (including genre associations) » sont sous CC BY-NC-SA 3.0 ; Musilogy ne les lit plus depuis le 2026-10-17, ses sources sont toutes CC0 (`musilogy/LICENSE-DATA`) |
| écoutes ListenBrainz : export des statistiques, écoutes complètes (notre co-écoute) | libre (CC0) | metabrainz.org/datasets/postgres-dumps : les données ListenBrainz sont publiées en CC0 ; elles remplacent le service des artistes similaires, dont la licence n'était pas affichée |
| Wikipédia (faits écrits, ouverture de l'article) | CC BY-SA | la page renvoie à l'article et les Mentions légales créditent la licence ; on n'en garde que des liens entre artistes, jamais le texte |
| MLHD+ (historiques Last.fm, 583 000 utilisateurs) | exclu | aucune licence affichée (wiki MusicBrainz, 2026-10-09) ; tiré de données Last.fm réservées au non-commercial |
| API Discogs | pas pour ce qui est publié | ses conditions imposent fraîcheur et mention de Discogs : tout ce que la page montre vient des dumps |
| API Deezer | usage privé seulement | developers.deezer.com/termsofuse §IV : « The use of the Content is limited to a strictly private use within a family scope », pas de « data » générée, pas d'association à une marque. Les extraits ne servent donc pas au son publié ; le portrait Deezer a été remplacé par une photo Commons ou une pochette (§2.4, 2026-10-11) ; l'identité des artistes joués ne la consulte plus (§4.4) ; les pochettes des titres que le site affiche restent à régulariser par un accord écrit (§IX) ou à remplacer par des images sous licence connue |
| pochettes du Cover Art Archive | copiées et gardées par le site dans sa réserve de pochettes (décisions du propriétaire, 2026-10-12 et 2026-10-27) | coverartarchive.org : « All images are copyrighted by their respective copyright owners » ; ni le Cover Art Archive ni Internet Archive n'autorisent ou n'interdisent le cache ; une copie n'est pas un lien (CJUE C-161/17, Renckhoff) : les Mentions légales créditent l'archive et la copie est retirée sur demande |
| photos Wikimedia Commons | libres sous leur licence (CC BY-SA, CC BY…) | creativecommons.org/licenses/by-sa/4.0 §2(a)(1), §3(a) : copie permise, l'auteur, la licence et la page nommés quand la photo s'ouvre en grand |
| Spotify, Apple, YouTube, SoundCloud | exclus | analyse ou copie du contenu interdites par leurs conditions |
| modèle Discogs-EffNet (pipeline) | non commercial | essentia.upf.edu : CC BY-NC-SA ou BY-NC-ND selon la page ; tient tant qu'AubeSonore n'a aucun revenu |

### 2.6 Naviguer et chercher

Une encyclopédie pour découvrir se parcourt plus qu'elle ne se consulte : on y entre par un nom,
on suit un lien, puis un autre, et l'on apprend en chemin. C'est la recherche exploratoire
(Marchionini, *Communications of the ACM*, 2006), qui avance par cueillettes successives plutôt
que par une requête unique (Bates, 1989). Elle demande :

- **Chaque nom est un lien**, sur toutes les pages : un artiste similaire, un membre, un projet,
  un courant, un artiste d'un courant. On ne bute jamais sur un nom mort.
- **Deux sortes d'entrées qui se répondent** : la page artiste mène à ses courants et à ses
  similaires ; la page de courant mène à ses parents, à ses enfants et à ses artistes. On passe
  d'un artiste à l'histoire de son son, et de là à d'autres artistes.
- **Une recherche qui pardonne** : par artiste et par courant, dès les premières lettres, sans
  accents ni majuscules (« bjork » trouve Björk), chaque homonyme dit qui il est (pays, années,
  précision MusicBrainz). La popularité départage les homonymes, rien d'autre.
- **Le chemin parcouru reste visible** et le retour du navigateur ramène où l'on était ; une
  adresse stable par page, à partager ou à retrouver.
- **Rapide et lisible partout** : la page arrive dessinée par le serveur, se lit sur un téléphone
  sans défilement horizontal, et chaque liste longue montre d'abord l'essentiel, le reste en
  dépliant.

Chaque surface s'essaie dans le navigateur, sur ordinateur et sur téléphone, avant d'être en
ligne.

## 3. Principes communs

1. **Le flux d'abord.** Rien (tâche lourde, déploiement, sauvegarde) ne doit couper l'antenne ;
   AzuraCast est prioritaire sur le CPU, chaque conteneur a un plafond de mémoire.
2. **Rien n'est affirmé sans source.** Une valeur dérivée voyage avec sa provenance, une absence
   reste une absence (`null`, jamais zéro), et le texte du site ne promet rien que le système ne
   fasse.
3. **Identifier, ne pas deviner.** Un titre et un artiste se reconnaissent par un identifiant
   standard (ISRC, MBID, identifiant Deezer) ; le nom ne sert qu'en dernier recours, lié à un
   titre joué (§4.4).
4. **Une donnée, un propriétaire ; un fait, une source** (§4.1, §4.5).
5. **Ne pas réinventer.** Un outil existant, maintenu, vérifié le jour du choix ; le code maison est
   la colle.
6. **Chaque information sert la découverte.** Ce qu'une page montre répond à une question
   d'auditeur et mène à de la musique ; ce qui n'aide pas (rééditions, vie privée, fiches de base
   de données) reste dans les sources, rechargeable. Une fonction, du code ou une architecture qui
   ne prouvent pas leur utilité ne sont pas construits, ou sont retirés.
7. **Les données déclarées d'abord, les heuristiques assumées.** Une règle sur un fait (une date,
   un type, une appartenance) s'appuie de préférence sur ce que des humains ont déclaré (types et
   statuts MusicBrainz, natures Wikidata). Un artiste similaire ou une filiation, eux, entrent sur
   des preuves mesurées (§2.2, §2.3). Une
   heuristique est permise quand elle est mesurée, documentée et dite comme telle : la popularité
   classe la recherche et borne les relevés, un seuil choisit qui est relevé. Le profil par défaut
   de Lidarr fait les mêmes choix sur MusicBrainz (albums sans type secondaire, statut officiel).
8. **Mesurer avant de décider, et revenir sur une décision quand la mesure change.** Une règle se
   mesure sur les artistes joués, avec des exemples gardés et écartés ; la mesure s'écrit là où la
   décision est prise.
9. **Un seul style, de jour comme de nuit**, sobre et doux, en français et en anglais : la nuit
   change la lumière, pas le dessin ; aucune interface expliquée par une légende. Ses valeurs sont
   dans `site/apps/frontend/src/design/tokens.css`.

## 4. Architecture

### 4.1 Les pièces et ce qu'elles possèdent

| Pièce | Rôle | Possède (seule à écrire) | Lit |
|---|---|---|---|
| `azuracast/` | diffuser | l'antenne : médias et leurs métadonnées, playlists, historique de diffusion | — |
| `pipeline/` | choisir ce qui passe | le goût (modèle, votes, notes des dépôts) et la bibliothèque d'antenne, qu'il publie par l'API d'AzuraCast avec l'ISRC de chaque titre | Plex, section « Musique » (lecture seule) ; le dossier `depots/`, les titres reçus avec l'accord de leurs artistes |
| `site/` | l'expérience de l'auditeur | comptes, titres gardés, identité des artistes joués, ce que les sources en direct disent d'un artiste (portrait, ouverture de Wikipédia), journal de diffusion | AzuraCast (lecture seule), Deezer (liens d'écoute de la page de partage), MusicBrainz (identifier un titre joué), Wikipédia, Wikimedia Commons, le schéma `musilogy` |
| `musilogy/` | ce qui se sait d'un artiste, hors ligne | ses tables, produites depuis des sources épinglées et datées, et le schéma `musilogy` de la base du site, qu'il remplace en bloc à chaque `musilogy load` | dumps MusicBrainz et Discogs, relevés MusicBrainz, ListenBrainz et Wikidata |

### 4.2 Les flux

```
 Plex ──lecture──► pipeline ──API : fichier + ISRC──► AzuraCast ──flux MP3──► auditeur
 depots/ ─────────────►▲                                   │
         votes de Victor (page privée)       now-playing (ISRC compris), historique
                                                           ▼
 dumps et relevés                                        site ◄──── auditeur
 MusicBrainz, Discogs,      ──► musilogy ──musilogy load──► schéma `musilogy` (base du site)
 ListenBrainz, Wikidata
```

### 4.3 Les contrats

| Entre | Contrat | Où il est écrit |
|---|---|---|
| pipeline → AzuraCast | API AzuraCast, dossier `antenne/` ; l'ISRC de chaque titre écrit dans le fichier (trame ID3 `TSRC`), qu'AzuraCast range dans le champ `isrc` du média ; jamais de `PUT /file/{id}`, qui réécrit et supprime les balises | `pipeline/docs/conception.md` §6 et §7.2 |
| dépôts → pipeline | le dossier `depots/<id>/` : un fichier audio et sa `fiche.json` (artiste, titre, ISRC, famille, licence acceptée et sa date, déclaration IA) ; le pipeline seul y lit, le dépose et l'efface ; un refus part dans `depots/refuses/<id>/` avec sa raison. Aujourd'hui rempli à la main ; demain par la page « Proposer un titre » du site, seul lien permis entre le site et le pipeline | `pipeline/docs/conception.md` §3 |
| site ← AzuraCast | now-playing en lecture, dont `song.isrc` | `site/apps/backend/src/services/nowPlaying.ts` |
| site ← musilogy | les fonctions SQL de `musilogy/src/musilogy/pg/90_*.sql` : le site n'appelle qu'elles, jamais les tables | `musilogy/docs/conception.md` §4 |
| site ← Deezer, Wikipédia, Wikimedia Commons | chacun isolé, autorisé à tomber seul, son dernier résultat gardé en base (§4.6) ; MusicBrainz n'est appelé en direct que pour identifier un titre joué (§4.4) | `site/apps/backend/src/services/deezerService.ts`, `wikipediaService.ts`, `commonsService.ts`, `artistResolver.ts` |

**Couplages interdits** :

- **pipeline ↔ site** : l'antenne ne dépend pas du site, le site ne pilote pas l'antenne ; tout
  passe par AzuraCast, ISRC compris. Seule exception, le dossier `depots/` (§4.3), qui ne porte
  que des dépôts et dont le pipeline décide seul.
- **site → musilogy à l'exécution** : le site lit une copie chargée, jamais le pipeline de
  données ; musilogy peut être en panne, en travaux ou absent sans que le site tombe. Sans copie
  chargée, la page d'un artiste joué garde ce que l'antenne et les sources en direct en savent ;
  celle d'un artiste jamais joué répond qu'elle n'est pas disponible.

### 4.4 L'identité d'un titre et d'un artiste

Le titre se reconnaît par son **ISRC**, l'artiste par son **MBID** (le pivot vers musilogy). Le
pipeline écrit l'ISRC de chaque titre qu'il publie dans le fichier, où AzuraCast le lit. Le site
identifie l'artiste dans MusicBrainz seul, dans cet ordre :

1. **ISRC → MusicBrainz** (`/ws/2/isrc/{isrc}?inc=artist-credits`) : l'artiste crédité qui porte le
   nom joué, sur un enregistrement du titre joué. 32 des 40 titres de l'antenne tirés au hasard y
   sont reconnus (2026-10-04).
2. **Le titre joué, exactement, crédité au nom joué** : la recherche d'enregistrements de
   MusicBrainz, retenue seulement quand un seul artiste de ce nom a enregistré ce titre. Jamais le
   nom seul : sans titre, pas de recherche.
3. **Rien d'autre.** Un artiste non identifié a sa page avec ce que l'antenne en sait ; l'absence se
   corrige à la source (MusicBrainz), pas par une devinette.

L'API Deezer n'identifie plus personne (décision du 2026-10-27) : ses conditions ne permettent qu'un
usage privé et interdisent d'en tirer des « data » (§2.5). L'**identifiant Deezer** d'un artiste, qui
donne le lien « Écouter sur Deezer » de sa page, est le lien Deezer que sa page MusicBrainz déclare
(CC0), quand elle en déclare un seul.

**Un ISRC ne suffit pas seul** : un code peut être déposé sur un autre enregistrement ou crédité à
un autre artiste (en production, le 2026-10-04 : Paul McCartney crédité à Wings, Daniel Avery
déposé sur un titre d'ANNA). Une réponse ISRC n'est retenue que si le titre et l'un des noms
crédités sont ceux joués, une fois normalisés.

Un titre gardé enregistre l'ISRC de son passage à l'antenne, jamais celui d'un appelant, et
l'artiste qu'il désigne : c'est ce qui permet à la page de
montrer « vos titres gardés ». Un featuring crédite plusieurs artistes : la page est celle de
l'artiste principal, chaque crédité est relié.

### 4.5 Un fait, une source

| Fait | Source | Pourquoi |
|---|---|---|
| ce que l'antenne a joué | `radio_play` (site) | aucune source externe ne le sait |
| ce que l'auditeur a gardé | `liked_tracks` (site) | idem |
| portrait | Wikimedia Commons (photo créditée), puis une pochette, puis l'aube de l'artiste (§2.4) | l'image de l'artiste exact sous une licence connue |
| faits (type, lieu, années), liens d'écoute, albums et EP | le dump MusicBrainz, via musilogy | une seule source pour toute page, reproductible |
| ouverture de l'article | Wikipédia (CC BY-SA), via l'identifiant Wikidata du dump | — |
| artistes proches (même son, même public, filiation), généalogie (courants, faits écrits) | musilogy, datés de leurs dumps et relevés | reproductibles, avec leur provenance |

Un artiste plus récent que le dump épinglé n'a pas de faits jusqu'au suivant (§7, étape 3).

### 4.6 Une page artiste qui répond toujours

- **Chaque source tombe seule** : une panne de Deezer ou de Wikipédia vide sa section, jamais la
  page.
- **Le dernier état connu est gardé en base**, pas en mémoire : un redémarrage ou un déploiement ne
  fait pas tout réinterroger, et la page sert le profil connu pendant qu'il se rafraîchit.
- **Jamais de page vide** : l'ouverture de Wikipédia quand l'article existe (FR ou EN : 136 des 149
  artistes joués identifiés, 2026-10-04) ; sinon les faits en une phrase ; sinon le nom et ce que
  l'antenne en a joué.

### 4.7 L'exécution

Une seule machine, partagée avec d'autres services (victorserv, 16 Go). Faute de budget, c'est un
choix assumé, et il impose :

- **des plafonds de mémoire** sur chaque conteneur, `systemd-oomd` sur les tâches de l'utilisateur,
  un chien de garde matériel ;
- **les tâches lourdes plafonnées** (`systemd-run --scope`, `.claude/rules/musilogy.md`) ;
- **le déploiement par fusion sur `master`**, tiré par un timer, jamais pendant la passe
  hebdomadaire ;
- **des sauvegardes sur un disque distinct**, dont les médias de l'antenne (restic, quotidien) ;
- **aucune surveillance externe ni notification** : une panne se lit sur la machine
  (`pipeline/docs/conception.md` §8.2).

Risques acceptés tant que leur déclencheur ne s'est pas produit :

| Risque | Déclencheur de révision |
|---|---|
| le flux passe par Cloudflare Tunnel, contre ses conditions CDN (audio « disproportionné ») | un avis de Cloudflare, ou le palier P2 de `site/docs/scaling-roadmap.md` |
| aucune copie hors de la maison | dès qu'un stockage gratuit (B2 ou R2, 10 Go) est ouvert |
| une seule machine : si elle tombe, la radio se tait | un budget d'hébergement (≈ 12 € HT/mois au 2026-10-03) |

## 5. Les surfaces

| Surface | Route | Indexée | Geste |
|---|---|---|---|
| Accueil | `/`, `/en` | oui, pré-rendue | Écouter |
| Page artiste | `/artiste/:slug` (`/en/artist/:slug`), `/artiste/:mbid` en 301 vers le slug. Un slug par page, le même processus pour tout artiste, joué ou non : il naît la première fois que le site publie l'adresse, ne change plus et n'est jamais réattribué (« Cool URIs don't change », W3C) ; parmi des homonymes, le plus écouté prend le nom seul (`site/apps/backend/src/services/artistSlugs.ts`) | au-delà d'un seuil de contenu (§2.4) | Savoir, Découvrir |
| Page de courant | à créer (§2.3) | quand elle est riche | Comprendre, Découvrir |
| Musilogy | `/musilogy` (recherche) ; `/musilogy/:mbid/…` mène à la page artiste | non | Découvrir |
| Connexion | `/connexion`, `/en/sign-in` | non | Garder |
| Bibliothèque, compte | panneau et menu de l'en-tête | non | Garder |

## 6. Écarts actuels

1. **Les pages de courant n'existent pas encore** (§2.3).
2. **Statut officiel incomplet** : la page écarte les disques que MusicBrainz ne montre pas
   comme l'œuvre de l'artiste (476 des 4 980 disques des artistes joués, 2026-10-06) ; seuls les
   artistes d'au moins 500 auditeurs sont interrogés.
3. **Identité incomplète** : identifiés par MusicBrainz seul, 26 des 678 artistes joués d'une copie
   de la base n'ont pas de MBID (2026-10-27 ; 21 quand l'API Deezer y aidait), ce qui se corrige à
   la source (MusicBrainz) ; 20 des 109 titres gardés ne sont reliés à aucun artiste (2026-10-13),
   faute d'avoir retrouvé leur passage.
4. **Les featurings ne relient que l'artiste principal** (§4.4).
5. **Licences à régulariser** : les pochettes Deezer des titres (§2.5). Depuis le nouveau circuit
   du pipeline (2026-11-28), la pochette d'un titre à l'antenne est celle de son propre fichier,
   dépôt ou bibliothèque ; les titres publiés avant gardent la leur jusqu'à leur sortie.
6. **Aucune copie hors de la maison** (§4.7).

## 7. Feuille de route

Dans cet ordre, en PR courtes fusionnées une à une, chacune avec sa mesure. Le site n'a pas
encore de public : chaque PR remplace pour de bon et retire ce qu'elle rend inutile. Les étapes
faites (la vision, l'identité par ISRC, la page artiste, musilogy refondu, la population
complète, Discogs, notre co-écoute, « Même son » lu par la page et le service ListenBrainz parti,
la co-écoute sur toutes les écoutes dans les deux sens et la couleur toutes époques, et leur mesure) sont dans
l'historique git.

1. **Les pages de courant** (écart 1) : un relevé daté des liens entre genres (Wikidata,
   MusicBrainz, Wikipédia), épinglé, mesuré source par source ; les artistes de chaque courant par
   époque ; la page, reliée depuis la ligne de styles.
2. **Naviguer et chercher** (§2.6) : la recherche par artiste et par courant, le chemin
   parcouru, essayés sur ordinateur et sur téléphone.
3. **Les données à jour** : un dump MusicBrainz plus récent, le dump Discogs mensuel, les écoutes
   et les relevés rapides refaits par un timer.
4. **À décider sur mesure** : relier plus d'artistes à Discogs par les sorties que MusicBrainz y
   relie (adopté seulement à 99 % de justesse mesurée) ; les liens écrits entre artistes (§2.3) ;
   les liens d'œuvre (featurings, remixes, producteurs) ; l'audio pour les artistes de la
   bibliothèque.

En parallèle : la copie hors site dès qu'un compte de stockage existe.
