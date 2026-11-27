# Projet TinyInsta

## 1. Montage

Information sur le déploiement sur google cloud :

- projet : `tinyinsta-ugo`
- région : europe-west
- url : https://tinyinsta-ugo.ew.r.appspot.com
- version = 20261013t135912
- date de déploiement = 13/10/2026 à 14:00 UTC
- client : Locust 2.46.7, depuis Cloud Shell

Les mesures sont orchestrées par le `Snakefile`, et toutes les figures se régénèrent en une commande avec `python analysis/make_figures.py`.

## 2. Résultats

### Partie 1 — Coût d’une requête

#### I) Question et hypothèse

**Question : de quoi dépend le temps de traitement d'une timeline ?**

Pour construire une timeline, `get_timeline()` (dans `main.py`) fait deux choses :

1. elle récupère la liste des followees d'un utilisateur à partir de sa clé ;
2. elle récupère les posts dont l'auteur fait partie de cette liste (plus l'utilisateur lui-même), triés du plus récent au plus ancien, limités à 20. Cette requête s'appuie sur l'index `Post(author, created desc)`.

Mes hypothèses :
- U (nombre d'utilisateurs) : temps constant. L'index permet d'aller directement aux posts des auteurs demandés, quelle que soit la taille de la base.
- P (posts par utilisateur) : temps constant. L'index est trié par date et la requête s'arrête aux 20 premiers résultats, le nombre de posts n'importe donc pas.
- F (followes) : légère hausse. le filtre `IN` est exécuté par le Datastore comme une recherche par auteur de la liste, dont les résultats sont ensuite fusionnés. Plus F est grand, plus il y a de recherches à fusionner : le temps devrait augmenter un peu, mais rester du même ordre.

#### II) Mesures

Pour effectuer nos tests, nous allons faire varier chacune de nos 3 variables, les 2 autres restant fixes :

- U (nombre d'utilisateurs) ∈ {100, 1000, 10 000}, avec P = 20 et F = 20 ;
- P (posts par utilisateur) ∈ {10, 20, 100, 1000}, avec U = 100 et F = 20 ;
- F (comptes suivis par utilisateur) ∈ {5, 10, 15, …, 100}, avec U = 120 et P = 20.

Les valeurs de base sont U = 1000, P = 20 et F = 20. Les 26 jeux ont été générés avec le script fourni `bench/seed_exact.py`.

La génération du plus gros jeu (`u10000`, 210 000 entités) échouait avec des erreurs `DeadlineExceeded` : le script envoyait les entités par paquets de 500, et ces envois devenaient trop longs pour le Datastore. J'ai réduit la taille des paquets à 100 dans `seed_exact.py`, ce qui a supprimé les erreurs. J'ai donc pu générer `u10000` de nouveau après l'avoir purgé.

J'utilise pour ces mesures une version de l'application avec exactement une instance et sans autoscaling (`fixed1`) : je sais ainsi qu'un seul serveur répond. Locust simule un seul utilisateur, qui envoie une requête de timeline, attend la réponse, puis renvoie aussitôt la suivante, pendant 30 secondes pour chaque jeu. Comme il n'y a jamais deux requêtes en même temps, il n'y a ni file d'attente ni concurrence : je mesure le coût d'une requête seule. Avant chaque série de mesures, je lance 10 secondes de requêtes dont je ne garde pas les résultats (échauffement, `raw/warmup/`) : la version vient d'être démarrée et ses premières réponses sont plus lentes, ce qui fausserait la première mesure.

Pour chaque requête, je relève deux temps :
- la latence client mesurée par Locust : le temps total entre l'envoi de la requête et la réception de la réponse.
- le temps serveur renvoyé par l'application dans l'en-tête `Server-Timing` : le temps passé dans `get_timeline` uniquement.

Les mesures brutes sont dans `raw/p1/<jeu>.csv` (une ligne par requête). Pour chaque jeu de données, je calcule la médiane de ces deux temps (sur les requêtes réussies).

![Fig. 1a](figures/fig1a.png)
![Fig. 1b](figures/fig1b.png)

#### III) Interprétation

**Les hypothèses sont-elles confirmées ?**

- U : oui. Le temps serveur reste autour de 21 ms même lorsque les données sont multipliées par 100.
- P : oui. Environ 21 ms quel que soit P (20,7 ms pour P = 10, 21,2 ms pour P = 1000).
- F : seulement jusqu'à F = 25. Il y a bien une légère hausse au départ (de 18,5 ms à F = 5 à 22,4 ms à F = 25), mais le temps saute ensuite à 454 ms à F = 30 (environ 20 fois plus), puis augmente avec F jusqu'à 1589 ms à F = 100.

Après recherches, il s'avère que l'opérateur `IN` du Datastore accepte au maximum 30 valeurs. Puisque la liste contient les F comptes suivis plus l'utilisateur lui-même alors dès F = 30, elle a 31 valeurs et le Datastore refuse la requête. Dans `get_timeline()`, cette erreur est attrapée par un `try/except` qui va, en cas d'erreur, passer à une requête par auteur, l'une après l'autre, avec un tri en Python. Le temps devient alors proportionnel au nombre d'auteurs : environ 15 ms par requête (454 ms / 31 ≈ 14,6 ms à F = 30, 1589 ms / 101 ≈ 15,7 ms à F = 100).

**Quelle part de la latence client est due au réseau ?**

La différence entre latence client et temps serveur est d'environ 15 ms (entre 12 et 24 ms selon le jeu), à peu près constante. Pour le jeu `base`, cela représente environ 37 % de la latence (12,7 ms sur 34,2 ms) ; à F = 100, moins de 1 %. Cette différence contient le trajet réseau entre Cloud Shell et l'instance, mais aussi le travail de l'application en dehors de `get_timeline()`.

**Combien d’entités Datastore une timeline lit-elle, selon U, P et F ? Déduisez-en le coût de 1 million de timelines dans chaque cas (grille tarifaire de Datastore)**

- Pour F < 30 : 1 utilisateur + 20 posts = 21 lectures, quels que soient U et P.
- Pour F ≥ 30 : 1 utilisateur + 20 posts par auteur = 1 + (F + 1) × 20 lectures, soit 621 à F = 30 et 2021 à F = 100.

Au tarif de 0,06 $ pour 100 000 lectures, 1 million de timelines coûte :

| Cas | Lectures par timeline | Coût pour 1 M de timelines |
|---|---|---|
| F < 30 | 21 | 12,60 $ |
| F = 30 | 621 | 372,60 $ |
| F = 100 | 2021 | 1212,60 $ |

Afficher 20 posts coûte donc significativement plus cher quand l'utilisateur suit beaucoup de comptes.

### Partie 2 — Capacité
 
#### I) Question et hypothèse
 
**Question : combien de timelines par seconde une instance peut-elle servir ? Le débit maximal est-il proportionnel au nombre d’instances ?**
 
Le code de `main.py` ne contient ni thread ni mécanisme de parallélisme ce qui signifie donc que le nombre de requêtes qu'une instance traite en simultané dépend du serveur qui exécute l'application et de la façon dont il est lancé. Dans `deploy_fixed.sh`, la commande de lancement d'une instance est `gunicorn -b :$PORT main:app`. D'après la documentation de gunicorn, sans option `--workers` ni `--threads`, il utilise ses valeurs par défaut : 1 worker (de type synchrone) et 1 thread.

Mes hypothèses :
- Une instance ne traite donc qu'une requête à la fois : quand plusieurs utilisateurs envoient des requêtes en même temps, elles font la queue. Le débit d'une instance devrait donc cesser d'augmenter dès 2 utilisateurs simultanés. Comme une requête prend environ 34 ms (latence client mesurée en partie 1) et qu'elles sont traitées l'une après l'autre, une instance devrait servir au plus 1000 ms / 34 ms ≈ 29 timelines par seconde.
- Au-delà de ce maximum, ajouter des utilisateurs n'augmente plus le débit mais allonge la file d'attente : la latence devrait augmenter avec C (loi de Little : latence ≈ C / débit).
- Avec N instances, le débit maximal devrait être multiplié par N, à condition que les requêtes soient bien réparties entre les instances. Cette répartition est faite par App Engine et non par l'application : elle n'apparaît pas dans le code, mais je pourrai la vérifier grâce à l'en-tête `X-Instance`.

#### II) Mesures

Pour effectuer nos tests, nous allons faire varier 2 variables :

- N (nombre d'instances) ∈ {1, 2, 4}, avec les versions `fixed1`, `fixed2` et `fixed4`.
- C (nombre d'utilisateurs Locust simultanés) ∈ {1, 2, 4, 8, 16, 32, 64}.

Le jeu de données reste toujours le même : `base` (U = 1000, P = 20, F = 20).

Pour chaque version, je mesure les 7 valeurs de C, pendant 45 secondes chacune. Chaque utilisateur Locust demande la timeline d'un utilisateur en boucle : il y a donc toujours exactement C requêtes en cours. Une seule version tourne à la fois : je la démarre, je fais un échauffement de 15 secondes, ses 7 mesures, puis je l'arrête.

Pour chaque mesure, je calcule :
- le débit : nombre de requêtes réussies (code 200) divisé par 45 secondes ;
- la latence médiane des requêtes réussies ;
- la prédiction de la loi de Little : C / débit.

Grâce à l'en-tête `X-Instance`, je vérifie aussi combien d'instances ont réellement répondu à chaque mesure, et comment les requêtes se répartissent entre elles. Les mesures brutes sont dans `raw/p2/n<N>_c<C>.csv`.
 
![Fig. 2a](figures/fig2a.png)
![Fig. 2b](figures/fig2b.png)
 
#### III) Interprétation
 
**Où se situe le point de saturation pour chaque N ? Quelle est la capacité d’une instance, et qu’est-ce qui la limite ?**
 
- N = 1 : la saturation arrive dès C = 2, comme prévu. Le débit atteint 29 requêtes par seconde puis stagne (entre 28 et 30 jusqu'à C = 64).
- N = 2 : le débit augmente lentement et atteint son maximum, 40 à 42 requêtes par seconde, à partir de C = 16.
- N = 4 : le débit augmente jusqu'à C = 64 (111 requêtes par seconde) sans maximum : le point de saturation n'est pas atteint dans la plage mesurée.

La capacité d'une instance est donc d'environ 29 requêtes par seconde, comme prévu : chaque requête occupe l'instance environ 34 ms (1000 / 29). Ce qui limite une instance, c'est donc bien la façon dont l'application est lancée : gunicorn avec un seul worker synchrone traite les requêtes une par une, donc une instance ne peut pas dépasser 1 requête toutes les 34 ms.
 
**La loi de Little est-elle vérifiée au-delà de la saturation ?**

Pour N = 1, oui : la latence mesurée suit la prédiction C / débit. Par exemple, à C = 8, la latence médiane est de 264 ms pour 273 ms prédits. En effet, avec une seule instance qui traite les requêtes une par une, chaque utilisateur attend que les 7 autres passent avant lui, soit environ 8 × 34 ms ≈ 272 ms.

Le seul point qui s'écarte pour N = 1 est C = 16 (359 ms mesurés pour 528 ms prédits). Pendant cette mesure, quelques requêtes ont échoué après une longue attente : les utilisateurs concernés étaient bloqués et ne faisaient plus la queue, donc les autres ont attendu moins longtemps que prévu.

Pour N = 2 et N = 4, la latence médiane est en dessous de la prédiction. La loi de Little porte cependant sur la latence moyenne, et non sur la médiane. Or, avec plusieurs instances, la plupart des requêtes sont rapides, mais quelques-unes sont très lentes : elles font monter la moyenne, mais pas la médiane. En recalculant avec la latence moyenne de toutes les requêtes, la prédiction et la mesure ne diffèrent presque plus (par exemple 1479 ms mesurés pour 1530 ms prédits à N = 2 et C = 64). La loi de Little est donc bien vérifiée, y compris au-delà de la saturation.
 
**Passer de 1 à 4 instances multiplie-t-il le débit maximal par 4 ? Sinon, où est le goulot ?**

Avec quatre instances, le débit atteint 111 requêtes par seconde pour C = 64, soit environ 3,8 fois celui d'une instance (29).

Sur l'ensemble d'une mesure, les requêtes ne sont pas partagées tout à fait également : à C = 64, l'instance la plus chargée en reçoit 31% et les autres entre 22% et 24% (d'après `X-Instance`), et le temps passé sur chaque requête reste similaire. La petite perte vient probablement de la répartition : App Engine n'envoie pas les requêtes à tour de rôle, donc une instance peut rester inoccupée pendant qu'une autre a une file d'attente.

Ajouter des instances fonctionne donc bien pour augmenter le débit. Cependant, pour améliorer le débit sans ajouter d'instances, on pourrait permettre à chaque instance de traiter plusieurs requêtes en même temps, au lieu d'une seule aujourd'hui : c'est ce que nous allons essayer dans la partie 3.

### Partie 3 — Corriger et re-mesurer
 
#### I) Goulot choisi et hypothèse
 
**Goulot choisi : une instance ne traite qu'une requête à la fois (partie 2).**
 
J'ai choisi ce goulot plutôt que celui de la partie 1 (la limite de 30 valeurs du `IN`), car il concerne toutes les requêtes, et pas seulement celles des utilisateurs qui suivent beaucoup de comptes. De plus, il se corrige sans toucher au code de l'application : seule la commande de lancement change.
 
Je vais donc lancer la commande gunicorn avec 8 threads au lieu d'un seul (`gunicorn -b :$PORT --workers 1 --threads 8 main:app`).
 
Mon hypothèse : 
Avec 8 threads, l'instance devrait donc pouvoir traiter jusqu'à 8 requêtes en même temps. Pendant qu'une requête attend la réponse du Datastore, une autre peut avancer. Le débit d'une instance devrait donc nettement dépasser les 29 requêtes par seconde de la partie 2.
 
#### II) Mesures

J'ai donc créé un script `deploy_fixed_threads.sh` qui est une copie de `deploy_fixed.sh` où seul la ligne de la commande gunicorn change. Ce script déploie la version `fixed1t`, sans lui envoyer le trafic de l'application (`--no-promote`).
 
Je refais exactement le protocole de la partie 2 avec une seule instance : jeu `base`, C ∈ {1, 2, 4, 8, 16, 32, 64}, 45 secondes par mesure, après un échauffement de 15 secondes. Je compare ensuite ces mesures à celles de `fixed1` en partie 2. Les mesures brutes sont dans `raw/p3/n1t_c<C>.csv`.
 
![Fig. 3](figures/fig3.png)
 
#### III) Interprétation
 
**Quel gain ?**
 
Aucun, le débit baisse : `fixed1t` sert entre 18 et 21 requêtes par seconde, contre 28 à 30 pour `fixed1`. Chaque requête est aussi plus lente : à C = 1, 44 ms au lieu de 34 ms. Mon hypothèse est donc réfutée.
 
**Pourquoi ?**

Si l'instance traitait vraiment plusieurs requêtes en même temps, elles se partageraient le même processeur, et chacune prendrait de plus en plus de temps quand C augmente. Or, avec `fixed1t`, le temps passé pour l'exécution de `get_timeline()` reste à peu près le même de C = 1 à C = 64 (entre 29 et 35 ms). Les requêtes ne sont donc pas traitées en parallèle : malgré les 8 threads, l'instance continue à les traiter une par une.

Les threads n'ont donc apporté aucun parallélisme, et leur gestion rend chaque requête un peu plus lente, d'où la baisse du débit.

Deux causes sont possibles, sans que ces mesures permettent de trancher :
- Les requêtes sont peut-être transmises une par une à l'instance par App Engine.
- En Python, un seul thread peut exécuter du code à un instant donné : les threads ne vont plus vite que lorsqu'ils attendent (par exemple la réponse du Datastore). Si une requête passe surtout son temps à calculer, les 8 threads vont se relayer entre eux au lieu d'avancer en parallèle.

Pour trancher, il faudrait tester plusieurs processus au lieu de plusieurs threads (`--workers 2`).

**Ce que coûte la correction**

- Complexité : très faible à mettre en place (une seule ligne de configuration, sans toucher au code). En revanche, le code devient concurrent : plusieurs requêtes peuvent s'exécuter en même temps dans le même programme, donc tout ce qui est partagé entre elles doit le supporter.
- Argent : même nombre d'instances, donc même prix par heure. Cependant, puisqu'on sert moins de requêtes, chaque requête revient plus cher.
- Cohérence des données : aucun effet.

## 3. Tableau des verdicts
 
| Dimension | Passe à l'échelle ? | Jusqu'où ? | Pourquoi (mécanisme) | Preuve |
|---|---|---|---|---|
| Utilisateurs (U) | Oui | Testé jusqu'à U = 10 000 : temps constant (~21 ms) | L'index permet d'aller directement aux posts des auteurs demandés, quelle que soit la taille de la base | Fig. 1a |
| Posts par utilisateur (P) | Oui | Testé jusqu'à P = 1000 : temps constant (~21 ms) | L'index est trié par date et la requête s'arrête aux 20 premiers posts | Fig. 1a |
| Followees (F) | Non, au-delà de F = 29 | Jusqu'à F = 29 (environ 15 ms de plus au délà pour chaque follow supplémentaire) | Le `IN` est limité à 30 valeurs. Au-délà, une requête par auteur, l'une après l'autre | Fig. 1b |
| Instances (N) | Presque | ×3,8 avec N = 4 | Les instances sont indépendantes, mais chacune ne traite qu'une requête à la fois (et les threads n'y changent rien) | Fig. 2a, Fig. 3 |
 
## 4. Validité
 
**Combien d’instances ont réellement servi chacune de vos mesures ? Est-ce celles que vous attendiez ?**
 
Oui. D'après l'en-tête `X-Instance`, une seule instance a répondu en partie 1 et pour `fixed1t`, 2 pour `fixed2` et 4 pour `fixed4`.
 
**Vos runs sont-ils indépendants ? L'ordre dans lequel vous avez enchaîné les mesures influence-t-il les résultats ?**

Une seule version tournait à la fois, et chaque série commençait par un échauffement, pour ne pas mesurer le démarrage de l'instance. En revanche, je n'ai fait qu'une mesure par point, il pourrait donc y avoir des variations de la plateforme d'une mesure à l'autre.

**Quelle part de la latence est due au réseau ?**
 
Voire partie 1 : environ 15 ms d'écart entre latence client et temps serveur, qui contiennent le trajet réseau mais aussi le travail de l'application en dehors de `get_timeline()`.
Le trajet réseau lui-même est court, car le client tourne dans la même région que l'application (`europe-west1`).
 
**Qu'avez-vous compté comme un échec ? Quels codes HTTP avez-vous observés ?**

J'ai compté comme échec toute requête qui n'a pas reçu de code 200. Elles ne sont pas prises en compte dans le calcul du débit ou de la latence.

Pendant les mesures, les seuls échecs sont des requêtes sans aucune réponse HTTP. Ils viennent du client, pas de l'application : soit Cloud Shell n'a pas réussi à trouver l'adresse du serveur (`gaierror`), soit la connexion a été refusée (`ConnectionRefusedError`). Ils n'apparaissent qu'avec beaucoup d'utilisateurs simultanés (à partir de C = 16 principalement) et restent rares.
 
**Avez-vous vérifié que votre mesure exerce bien le chemin de code que vous croyez ?**
 
Oui, de différentes façons :
- Pour F, l'augmentation du temps de réponse s'est déroulé à F = 30, c'est-à-dire quand la liste dépasse les 30 valeurs autorisées par le `IN` d'après la documentation du Datastore, et c'est donc bien le bloc `except` (une requête par auteur dans un `for`) qui est exécuté au-delà.
- Pour la partie 3, les journaux de l'instance confirment que `fixed1t` utilise bien le worker à threads de gunicorn (`gthread`), contrairement à `fixed1` (`sync`).
- Les en-têtes `X-Instance` et `Server-Timing` des réponses permettent de s'assurer que les mesures ont bien été réalisées par la version voulue.

## 5. Coût de la campagne

D'après la page Facturation, la campagne a coûté environ 2,48$.

Répartition :
- écritures : 770 300, soit 1,35$ ;
- lectures : 1 918 750, soit 1,09$ ;
- suppressions : 155 500, soit 0,03$ ;
- heures d'instance App Engine : 5,78h pour les versions à instances fixes (B1) et 0,36h pour la version par défaut, à 0$.

Le sujet estimait moins de 1$ pour les données et 2$ à 5$ pour les mesures. Pour moi, c'est l'inverse : les données ont coûté plus, car `u10000` (210 000 entités) a été généré plusieurs fois à cause des erreurs, et les mesures moins, car elles sont courtes.