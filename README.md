# Gestion des Congés – API SIRH

Projet pédagogique DevOps réalisé en équipe de deux. L'objectif est de mettre en place le cycle de livraison d'une API Python : versionnement du code, intégration continue, construction d'une image Docker, publication dans AWS ECR, puis déploiement manuel sur une instance EC2.

Ce projet permet de comprendre concrètement comment une application passe du dépôt GitHub à un conteneur exécuté dans le cloud, ainsi que les mécanismes d'authentification et les contrôles réseau associés.

## 1. Présentation du projet

L'application est une API REST de gestion des congés développée avec **Python**, **FastAPI** et **Uvicorn**. Le travail réalisé porte principalement sur son industrialisation et son exploitation, et non sur l'ajout de fonctionnalités métier.

Fonctionnalités exposées par l'API :

| Méthode | Endpoint | Rôle |
| --- | --- | --- |
| GET | `/health` | Vérifier l'état de l'API |
| POST | `/conges` | Créer une demande de congé |
| GET | `/conges` | Lister les demandes |
| PATCH | `/conges/{demande_id}/decision` | Approuver ou refuser une demande |
| GET | `/employes/{employe_id}/solde` | Consulter le solde d'un employé |

La documentation interactive est fournie par FastAPI sur `/docs`.

> **Limite actuelle de l'application :** les données sont stockées en mémoire. Elles ne sont donc pas persistées après le redémarrage de l'application ou du conteneur.

## 2. Architecture et flux de livraison

### Architecture mise en place

```text
Développeur
    |
    | git push / Pull Request
    v
GitHub - dépôt source
    |
    v
GitHub Actions
    |
    +--> Job CI
    |      - checkout du code
    |      - installation Python 3.12
    |      - installation des dépendances
    |      - vérification syntaxique Python
    |      - construction de l'image Docker
    |
    +--> Job publish-ecr (push sur main uniquement)
           - authentification AWS par OIDC
           - connexion à Amazon ECR
           - build et push de l'image
                    |
                    v
             Amazon ECR
             Image taguée avec le SHA Git
                    |
                    | récupération manuelle de l'image
                    v
             Instance Amazon EC2
                    |
                    +--> Docker
                    +--> Conteneur FastAPI
                    +--> Port 8000
```

**Important :** la validation CI et la publication dans ECR sont automatisées par GitHub Actions. En revanche, le déploiement sur EC2 est actuellement réalisé manuellement avec AWS CLI et Docker. Le déploiement automatique sur EC2 constitue une évolution possible, mais ne fait pas partie de ce qui est déjà mis en place.

## 3. Intégration continue et publication ECR

Le workflow est défini dans :

`/.github/workflows/ci-cd.yml`

### Déclencheurs

- À chaque `push` sur une branche : exécution du job `ci`.
- Lors d'une Pull Request vers `main` : exécution du job `ci`.
- Lors d'un `push` sur `main), après réussite de `ci) : exécution du job `publish-ecr`.

### Job CI

Le job `ci` effectue les contrôles suivants :

1. Récupération du dépôt avec `actions/checkout`.
2. Installation de Python 3.12.
3. Installation des dépendances depuis `requirements.txt`.
4. Vérification de la syntaxe de `app.py` avec `python -m py_compile app.py`.
5. Construction de l'image Docker avec `docker build`.

### Job de publication

Le job `publish-ecr` dépend de la réussite du job CI et ne s'exécute que pour un push sur `main`.

L'image publiée est identifiée par le SHA du commit :

```yaml
IMAGE_TAG: ${{ github.sha }}
```

Cela permet de relier une image Docker à la version précise du code qui l'a produite, et d'éviter de dépendre uniquement d'un tag mutable comme `latest`.

## 4. Sécurité et authentification AWS

Deux mécanismes IAM distincts sont utilisés : l'un pour GitHub Actions, l'autre pour l'instance EC2.

### GitHub Actions vers AWS : OIDC

GitHub Actions assume le rôle IAM `GitHubActionsGestionCongesECRRole` grâce à **OpenID Connect (OIDC)**.

Principes travaillés :

- GitHub Actions obtient un jeton OIDC.
- AWS STS valide ce jeton et autorise l'assumption du rôle IAM si les conditions de confiance sont satisfaites.
- Le workflow reçoit des identifiants AWS temporaires.
- Les permissions du rôle déterminent les opérations AWS autorisées, notamment la publication dans ECR.

Cette approche évite de stocker des clés d'accès AWS permanentes dans les secrets GitHub.

Le workflow utilise notamment les variables de dépôt `AWS_ROLE_ARN` et `AWS_REGION`.

### Instance EC2 vers AWS : rôle IAM

L'instance EC2 utilise le rôle IAM `ec_ecr_role`, associé à un profil d'instance.

Politiques attachées :

- `AmazonEC2ContainerRegistryReadOnly` : autorise la lecture et le téléchargement des images ECR.
- `AmazonSSMManagedInstanceCore` : permet la gestion de l'instance avec AWS Systems Manager.

Les identifiants temporaires du rôle sont fournis à l'instance par le mécanisme de rôle EC2. Aucune clé AWS permanente n'est configurée dans le serveur.

La commande suivante a permis de vérifier l'identité AWS utilisée depuis EC2 :

```bash
aws sts get-caller-identity
```

## 5. Infrastructure AWS utilisée

| Élément | Configuration |
| --- | --- |
| Région AWS | `eu-west-3` (Paris) |
| Registre | Amazon Elastic Container Registry (ECR) |
| Dépôt ECR | `gestion-conges-api` |
| Instance | Amazon EC2 `t3.small` |
| Système | Amazon Linux 2023 |
| Accès d'administration | AWS Systems Manager – Session Manager |
| Rôle IAM EC2 | `ec_ecr_role` |
| Port applicatif | TCP 8000 |

L'instance est administrée avec Session Manager, sans dépendre d'une connexion SSH entrante pour les opérations réalisées dans ce projet.

### Security Group

Une règle entrante TCP sur le port 8000 est nécessaire pour accéder à l'API depuis l'extérieur de l'instance.

Pour un test temporaire, une source `0.0.0.0/0` autorise toutes les adresses IPv4 à tenter une connexion. Ce réglage est trop ouvert pour un usage durable : il est préférable de limiter la source à l'adresse IP publique autorisée, au format `/32`, ou de placer l'application derrière une architecture réseau adaptée.

## 6. Conteneurisation avec Docker

Le `Dockerfile` utilise l'image de base `python:3.12-slim), installe les dépendances, copie `app.py` et démarre Uvicorn.

La configuration réseau du serveur est importante :

```dockerfile
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000"]
```

L'écoute sur `0.0.0.0` permet au service d'être joignable depuis l'interface réseau du conteneur. Le port 8000 est exposé par Docker.

## 7. Procédure de déploiement manuel sur EC2

Les étapes ci-dessous décrivent le déploiement effectivement réalisé.

### 7.1 Installer et démarrer Docker

Sur Amazon Linux 2023 :

```bash
sudo dnf update -y
sudo dnf install docker -y
sudo systemctl start docker
sudo systemctl enable docker
```

Vérifier l'installation :

```bash
sudo docker run hello-world
sudo docker version
```

### 7.2 S'authentifier auprès d'ECR

Depuis la session EC2 :

```bash
aws ecr get-login-password --region eu-west-3 | \
  sudo docker login --username AWS --password-stdin \
  865859654274.dkr.ecr.eu-west-3.amazonaws.com
```

AWS CLI récupère un jeton d'authentification ECR en utilisant les permissions du rôle IAM de l'instance. Docker utilise ensuite ce jeton pour se connecter au registre.

### 7.3 Identifier et télécharger l'image

Lister les tags disponibles :

```bash
aws ecr list-images \
  --repository-name gestion-conges-api \
  --region eu-west-3 \
  --query 'imageIds[*].{Tag:imageTag,Digest:imageDigest}' \
  --output table
```

Télécharger l'image en utilisant le tag SHA du commit publié :

```bash
sudo docker pull 865859654274.dkr.ecr.eu-west-3.amazonaws.com/gestion-conges-api:<GIT_SHA>
```

Remplacer `<GIT_SHA>` par le tag réellement présent dans ECR.

### 7.4 Ajouter un tag local plus simple

```bash
sudo docker tag \
  865859654274.dkr.ecr.eu-west-3.amazonaws.com/gestion-conges-api:<GIT_SHA> \
  gestion-conges-api:latest
```

La commande `docker tag` ajoute un nom local à la même image. Elle ne reconstruit pas l'image et ne modifie pas son contenu.

### 7.5 Démarrer le conteneur

```bash
sudo docker run -d \
  --name gestion-conges-api \
  -p 8000:8000 \
  gestion-conges-api:latest
``

La publication `-p 8000:8000` relie le port 8000 de l'hôte au port 8000 du conteneur.

### 7.6 Vérifier le fonctionnement

```bash
sudo docker ps
sudo docker logs gestion-conges-api
curl http://localhost:8000/docs
``

- `docker ps` permet de vérifier que le conteneur est actif.
- `docker logs` permet de consulter les journaux Uvicorn.
- `curl` permet de tester l'accès HTTP depuis l'instance.

Depuis un navigateur externe, l'URL de documentation suit ce format :

`http://<IP_PUBLIQUE_EC2>:8000/docs`

L'accès externe dépend également du Security Group et de la configuration réseau de l'instance.

## 8. Compétences et notions travaillées

### Git, GitHub et gestion du code
- Utilisation de Git et GitHub pour versionner le code.
- Compréhension des opérations `push) et Pull Request.
- Différence entre branche locale et branche distante.
- Lecture des exécutions GitHub Actions et des logs d'un workflow.
- Utilisation du SHA d'un commit pour identifier une version livrée.

### CI/CD avec GitHub Actions
- Structure d'un workflow YAML.
- Déclencheurs `push` et `pull_request`.
- Organisation en jobs et steps.
- Dépendance entre jobs avec `needs`.
- Conditions d'exécution avec `if`.
- Variables de workflow et variables de dépôt.
- Contrôles de code et build Docker automatisé.
- Publication conditionnelle de l'image après validation.

### Docker
- Différence entre image et conteneur.
- Lecture et compréhension d'un Dockerfile.
- Construction d'une image avec `docker build`.
- Téléchargement d'une image avec `docker pull`.
- Gestion des tags avec `docker tag).
- Démarrage d'un conteneur avec `docker run).
- Publication des ports hôte/conteneur.
- Diagnostic avec `docker ps), `docker images) et `docker logs).

### AWS – IAM et sécurité
- Rôles IAM et politiques IAM.
- Différence entre identité, action autorisée et ressource ciblée.
- Principe du moindre privilège.
- Rôle IAM associé à une instance EC2.
- Identifiants temporaires fournis à une instance.
- Authentification OIDC entre GitHub Actions et AWS.
- Rôle d'AWS STS dans l'obtention d'identifiants temporaires.
- Différence entre les droits de publication ECR depuis GitHub et les droits de lecture ECR depuis EC2.

### AWS – Services et infrastructure
- Amazon ECR comme registre d'images Docker.
- Amazon EC2 comme machine virtuelle hébergeant le conteneur.
- Amazon Linux 2023 et installation de Docker.
- AWS Systems Manager / Session Manager pour administrer l'instance.
- Security Groups, règles entrantes et ports réseau.
- Différence entre accès local sur EC2 et accès depuis Internet.

### Exploitation et diagnostic
- Vérification de l'identité AWS avec STS.
- Authentification Docker auprès d'ECR.
- Analyse des erreurs de téléchargement d'image, notamment `manifest unknown` en cas de tag inexistant.
- Vérification de l'état du conteneur et lecture des logs.
- Compréhension de l'écoute Uvicorn sur `0.0.0.0).
- Diagnostic des problèmes d'accès réseau entre conteneur, instance EC2 et client externe.

## 9. État d'avancement

| Élément | État |
| --- | --- |
| API FastAPI et Dockerfile | Réalisé |
| Workflow CI GitHub Actions | Réalisé |
| Build Docker dans le workflow | Réalisé |
| Authentification GitHub Actions vers AWS par OIDC | Configurée et utilisée par le workflow |
| Publication de l'image dans ECR | Réalisée |
| Instance EC2 Amazon Linux 2023 | Créée |
| Rôle IAM EC2 et accès Session Manager | Configurés |
| Installation de Docker sur EC2 | Réalisée |
| Authentification EC2 vers ECR | Réalisée |
| Pull de l'image ECR sur EC2 | Réalisé |
| Lancement du conteneur FastAPI | Réalisé |
| Vérification des logs Uvicorn | Réalisée |
| Test HTTP local et accès Swagger depuis Internet | À confirmer / finaliser |
| Déploiement automatique sur EC2 | Non réalisé – évolution possible |

## 10. Pistes d'amélioration

- Finaliser et documenter le test HTTP local et l'accès externe à `/docs`.
- Restreindre la règle entrante du Security Group.
- Mettre en place une stratégie de remplacement du conteneur lors d'une nouvelle version.
- Ajouter un stockage persistant pour les données métier.
- Ajouter des tests automatisés fonctionnels à la CI.
- Étudier ultérieurement l'automatisation du déploiement sur EC2 ou l'infrastructure as code avec Terraform.

## 11. Organisation du projet

Le suivi des tâches est réalisé dans Jira, dans le projet **SIRH – Gestion des Congés**.

- Dépôt GitHub : https://github.com/kiyanhamz-bli/gestion-conges-api
- Tableau Jira : https://gophishgophish00.atlassian.net/jira/software/projects/SIRH/boards/2

---

Projet pédagogique d'apprentissage DevOps – SIRH Gestion des Congés.
