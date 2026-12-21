# Guide Jira — CI/CD Gestion des Congés

## Objectif
Industrialiser la livraison de l'API FastAPI : CI, image Docker, publication ECR, déploiement EC2 via SSM, puis validation HTTP.

Créer une Epic : **Industrialiser le déploiement de l'API Gestion des Congés sur AWS**.

Les statuts ci-dessous sont des propositions : ne marquer comme terminés que les éléments effectivement vérifiés.

## Tickets à créer

### SIRH-01 — Vérifier l'API et son endpoint de santé
**Type :** Task | **Priorité :** High | **État :** Réalisé

**Description :** vérifier le démarrage FastAPI, les endpoints et le endpoint `GET /health`.

**Sous-tâches**
- Vérifier les dépendances et le démarrage Uvicorn.
- Tester les endpoints existants.
- Vérifier que `/health` renvoie HTTP 200.

**Critères d'acceptation**
- L'API démarre sans erreur.
- `GET /health` renvoie `{"status":"ok","service":"gestion-conges-api"}`.
- Swagger est disponible sur `/docs`.

### SIRH-02 — Conteneuriser l'API avec Docker
**Type :** Task | **Priorité :** High | **État :** Réalisé

**Description :** construire et exécuter l'API dans un conteneur Docker.

**Sous-tâches**
- Vérifier le Dockerfile et l'image Python.
- Faire écouter Uvicorn sur `0.0.0.0:8000`.
- Construire l'image, démarrer le conteneur et publier le port 8000.

**Critères d'acceptation**
- Le build Docker réussit.
- Le conteneur démarre.
- Le health check local répond correctement.

### SIRH-03 — Mettre en place le workflow CI GitHub Actions
**Type :** Task | **Priorité :** High | **État :** Réalisé

**Description :** exécuter les contrôles du code automatiquement sur push et Pull Request vers main.

**Sous-tâches**
- Ajouter le workflow `.github/workflows/ci-cd.yml`.
- Checkout du code.
- Installer Python 3.12 et les dépendances.
- Exécuter `python -m py_compile app.py`.
- Construire l'image Docker de validation.

**Critères d'acceptation**
- Le job CI est déclenché sur push et Pull Request vers main.
- Une erreur de syntaxe ou de build fait échouer le job.

### SIRH-04 — Configurer OIDC entre GitHub Actions et AWS
**Type :** Task | **Priorité :** High | **État :** Réalisé

**Description :** permettre au runner GitHub d'assumer le rôle IAM AWS sans clé permanente.

**Sous-tâches**
- Vérifier le fournisseur OIDC GitHub dans IAM.
- Configurer la relation de confiance de `GitHubActionsGestionCongesECRRole`.
- Définir `AWS_ROLE_ARN` et `AWS_REGION` dans les variables GitHub.
- Activer `id-token: write` dans le workflow.
- Tester `configure-aws-credentials`.

**Critères d'acceptation**
- Le runner assume le rôle via OIDC.
- AWS fournit des identifiants temporaires.
- Aucune clé AWS permanente n'est stockée dans GitHub.

### SIRH-05 — Créer le dépôt ECR et publier l'image
**Type :** Task | **Priorité :** High | **État :** Réalisé

**Description :** publier l'image dans le dépôt ECR `gestion-conges-api` en région `eu-west-3`.

**Sous-tâches**
- Créer le dépôt ECR.
- Configurer les permissions ECR du rôle GitHub.
- Se connecter avec `aws-actions/amazon-ecr-login@v2`.
- Construire et pousser l'image avec le SHA Git comme tag.
- Vérifier le tag dans ECR.

**Critères d'acceptation**
- `publish-ecr` s'exécute après CI et uniquement sur push vers main.
- L'image est visible dans ECR.
- Le tag correspond au SHA du commit.

### SIRH-06 — Préparer EC2 et installer Docker
**Type :** Task | **Priorité :** High | **État :** Réalisé

**Description :** préparer l'instance Amazon Linux 2023 à héberger l'API.

**Sous-tâches**
- Vérifier l'instance EC2 et son état running.
- Ajouter le tag `Name=gestion-conges-api-ec2`.
- Installer et activer Docker.
- Tester avec `sudo docker run hello-world`.

**Critères d'acceptation**
- EC2 est running et identifiée par son tag.
- Docker est actif et peut démarrer un conteneur.

### SIRH-07 — Configurer le rôle IAM EC2 et Systems Manager
**Type :** Task | **Priorité :** High | **État :** Réalisé

**Description :** permettre à EC2 de télécharger les images ECR et d'être administrée via SSM.

**Sous-tâches**
- Associer `ec_ecr_role` à l'instance.
- Attacher `AmazonEC2ContainerRegistryReadOnly`.
- Attacher `AmazonSSMManagedInstanceCore`.
- Vérifier l'état Managed Node Online.
- Tester Session Manager et `aws sts get-caller-identity`.

**Critères d'acceptation**
- EC2 apparaît Online dans Systems Manager.
- Session Manager ouvre une session.
- L'identité STS correspond au rôle EC2 attendu.

### SIRH-08 — Autoriser le rôle GitHub à piloter EC2 via SSM
**Type :** Task | **Priorité :** High | **État :** Réalisé

**Description :** configurer les permissions du rôle `GitHubActionsGestionCongesECRRole`.

**Sous-tâches**
- Autoriser `ec2:DescribeInstances` (Resource `*`).
- Autoriser `ssm:SendCommand` sur l'instance cible et le document `AWS-RunShellScript`.
- Autoriser `ssm:GetCommandInvocation` pour le contrôle du résultat.
- Vérifier que les permissions sont attachées au rôle GitHub, pas seulement au rôle EC2.

**Critères d'acceptation**
- Le workflow identifie l'instance par son tag.
- L'appel SSM n'est plus refusé par IAM.

### SIRH-09 — Déployer l'image ECR sur EC2 avec SSM
**Type :** Task | **Priorité :** Highest | **État :** Réalisé, à revalider dans le workflow

**Description :** envoyer les commandes de déploiement depuis GitHub Actions à EC2 avec `aws ssm send-command`.

**Sous-tâches**
- Transmettre registry et image tag depuis le job ECR.
- Identifier EC2 avec `describe-instances`.
- Construire les paramètres JSON avec `jq`.
- Envoyer le document `AWS-RunShellScript`.
- Sur EC2 : login ECR, pull de l'image, arrêt/suppression de l'ancien conteneur, démarrage du nouveau.
- Exécuter le health check local.

**Critères d'acceptation**
- Le job deploy dépend de publish-ecr et s'exécute sur push vers main.
- SSM exécute les commandes sur la bonne instance.
- Le conteneur est actif et `curl http://127.0.0.1:8000/health` renvoie HTTP 200.

### SIRH-10 — Attendre et vérifier le résultat SSM dans GitHub Actions
**Type :** Task | **Priorité :** High | **État :** À faire

**Description :** le workflow envoie actuellement la commande SSM ; ajouter une vérification explicite de son résultat final.

**Sous-tâches**
- Récupérer et conserver le `CommandId`.
- Interroger `aws ssm get-command-invocation` à intervalles réguliers.
- Gérer les statuts Pending, InProgress et Delayed.
- Terminer avec succès uniquement sur Success.
- Sur Failed, Cancelled ou TimedOut, afficher stdout/stderr et faire échouer le job.
- Prévoir un délai maximal.

**Critères d'acceptation**
- Le job GitHub passe au vert uniquement si l'exécution distante réussit.
- Une erreur d'une commande sur EC2 fait échouer le job.
- Les logs SSM sont consultables dans les logs GitHub Actions.

### SIRH-11 — Vérifier l'accès HTTP depuis Internet
**Type :** Task | **Priorité :** High | **État :** Réalisé

**Description :** vérifier l'accès navigateur via l'IP publique EC2.

**Sous-tâches**
- Relever l'IPv4 publique de l'instance.
- Vérifier le Security Group associé.
- Autoriser TCP 8000 depuis la source de test prévue.
- Tester `/health` et `/docs` depuis un navigateur.

**Critères d'acceptation**
- L'URL `http://<IP_PUBLIQUE_EC2>:8000/health` renvoie le JSON attendu.
- Swagger est accessible sur `/docs`.
- La règle réseau est limitée à la source nécessaire.

### SIRH-12 — Renforcer la sécurité réseau
**Type :** Task | **Priorité :** High | **État :** À faire

**Description :** réduire l'exposition du port applicatif et documenter les flux.

**Sous-tâches**
- Remplacer `0.0.0.0/0` par une IP autorisée au format `/32` si l'accès est réservé aux tests.
- Vérifier les règles entrantes et le Security Group attaché.
- Étudier reverse proxy et HTTPS pour un accès durable.

**Critères d'acceptation**
- Seules les sources prévues accèdent au port 8000.
- Les règles réseau sont documentées.

### SIRH-13 — Ajouter des tests automatisés API
**Type :** Task | **Priorité :** Medium | **État :** À faire

**Description :** compléter la vérification syntaxique avec des tests fonctionnels.

**Sous-tâches**
- Choisir le framework de test.
- Tester `/health` et les principaux scénarios métier.
- Exécuter les tests dans le job CI.

**Critères d'acceptation**
- Les tests s'exécutent automatiquement.
- Un test en échec bloque la publication ECR.

### SIRH-14 — Définir une stratégie de rollback
**Type :** Task | **Priorité :** Medium | **État :** À faire

**Description :** pouvoir redéployer une image précédente si une nouvelle version est défaillante.

**Sous-tâches**
- Conserver les tags SHA.
- Identifier une version connue comme fonctionnelle.
- Documenter et tester le retour à cette image.

**Critères d'acceptation**
- Une version précédente peut être redéployée avec son SHA.
- Le health check valide la version restaurée.

### SIRH-15 — Étudier Terraform pour l'Infrastructure as Code
**Type :** Task | **Priorité :** Low | **État :** À faire

**Description :** décrire les ressources AWS du laboratoire avec Terraform.

**Sous-tâches**
- Définir les ressources : ECR, EC2, IAM et Security Group.
- Écrire les fichiers Terraform et variables.
- Examiner `terraform plan` avant `terraform apply`.
- Documenter la destruction des ressources de laboratoire.

**Critères d'acceptation**
- Les ressources ciblées sont décrites en code.
- Le plan est vérifié avant application.
- Le laboratoire peut être recréé de façon reproductible.

## Découpage suggéré en sprints

| Sprint | Objectif | Tickets |
| --- | --- | --- |
| Sprint 1 | API, Docker et CI | SIRH-01 à SIRH-03 |
| Sprint 2 | OIDC, ECR, EC2, IAM et SSM | SIRH-04 à SIRH-08 |
| Sprint 3 | Déploiement et test externe | SIRH-09 à SIRH-11 |
| Sprint 4 | Vérification SSM, sécurité, tests et rollback | SIRH-10, SIRH-12 à SIRH-14 |
| Sprint 5 | Infrastructure as Code | SIRH-15 |

Les identifiants SIRH-01 à SIRH-15 sont des repères de ce guide, pas des clés Jira déjà créées. Créer les tickets dans le projet Jira puis remplacer ces repères par les clés réellement attribuées.

## Liens
- GitHub : https://github.com/kiyanhamz-bli/gestion-conges-api
- Workflow : https://github.com/kiyanhamz-bli/gestion-conges-api/blob/main/.github/workflows/ci-cd.yml
- Tableau Jira : https://gophishgophish00.atlassian.net/jira/software/projects/SIRH/boards/2
