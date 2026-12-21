# Gestion des Congés – API SIRH

Projet pédagogique DevOps réalisé en équipe de deux. L'objectif est d'industrialiser la livraison d'une API Python : versionnement du code, intégration continue, construction d'une image Docker, publication dans Amazon ECR et déploiement automatisé sur une instance EC2 via AWS Systems Manager (SSM).

Le projet met en pratique le parcours complet entre un commit GitHub et une application conteneurisée accessible sur une instance cloud.

## 1. Présentation de l'application

L'application est une API REST de gestion des congés développée avec **Python**, **FastAPI** et **Uvicorn**.

| Méthode | Endpoint | Rôle |
| --- | --- | --- |
| GET | `/health` | Vérifier l'état de l'API |
| POST | `/conges` | Créer une demande de congé |
| GET | `/conges` | Lister les demandes |
| PATCH | `/conges/{demande_id}/decision` | Approuver ou refuser une demande |
| GET | `/employes/{employe_id}/solde` | Consulter le solde d'un employé |

La documentation interactive FastAPI est disponible sur `/docs`.

> **Limite actuelle :** les données sont stockées en mémoire. Elles ne sont pas persistées après le redémarrage de l'application ou du conteneur.

## 2. Architecture cible mise en œuvre

```text
Développeur
    |
    | git push / Pull Request
    v
GitHub - gestion-conges-api
    |
    v
GitHub Actions
    |
    +--> Job ci
    |      - checkout
    |      - installation Python 3.12 et dépendances
    |      - vérification syntaxique de app.py
    |      - build Docker de validation
    |
    +--> Job publish-ecr (push sur main uniquement)
    |      - authentification AWS par OIDC
    |      - connexion à Amazon ECR
    |      - build et push de l'image taguée avec le SHA Git
    |                    |
    |                    v
    |              Amazon ECR
    |
    +--> Job deploy (après publish-ecr, push sur main uniquement)
           - authentification AWS par OIDC
           - recherche de l'instance EC2 par son tag Name
           - envoi de commandes à l'instance avec SSM SendCommand
                            |
                            v
                      Instance EC2
                      - rôle IAM ec_ecr_role
                      - authentification à ECR
                      - docker pull de l'image
                      - arrêt/suppression de l'ancien conteneur
                      - démarrage du nouveau conteneur
                      - test HTTP local sur /health
```

Le déploiement est déclenché automatiquement par un push sur `main`, après la réussite des jobs précédents. Le job `deploy` envoie les commandes à EC2 avec SSM. Le contrôle manuel réalisé sur l'instance a confirmé que le conteneur était actif et que `/health` renvoyait `{"status":"ok","service":"gestion-conges-api"}`.

**Point d'amélioration :** le workflow actuel envoie la commande SSM, mais ne contient pas encore d'étape de polling de `get-command-invocation` pour attendre et vérifier explicitement le statut final de l'exécution SSM dans GitHub Actions.

## 3. Workflow GitHub Actions

Fichier : `.github/workflows/ci-cd.yml`

### Déclencheurs

- `push` sur n'importe quelle branche : exécution du job `ci`.
- Pull Request vers `main` : exécution du job `ci`.
- `push` sur `main) : exécution de `ci), puis `publish-ecr), puis `deploy`.

### Job `ci`

1. Récupère le code avec `actions/checkout`.
2. Installe Python 3.12.
3. Installe les dépendances depuis `requirements.txt`.
4. Vérifie la syntaxe de `app.py` avec `python -m py_compile app.py`.
5. Construit une image Docker de validation.

### Job `publish-ecr`

Ce job dépend de `ci` et ne s'exécute que lors d'un push sur `main`.

- Configure les identifiants AWS temporaires via OIDC.
- Se connecte à ECR avec `aws-actions/amazon-ecr-login@v2`.
- Construit l'image et la pousse dans le dépôt `gestion-conges-api).
- Utilise le SHA du commit comme tag d'image : `${{ github.sha }}`.

Le SHA permet de retrouver précisément le commit à l'origine d'une image.

### Job `deploy`

Ce job dépend de `publish-ecr` et s'exécute uniquement sur un push vers `main`.

1. S'authentifie auprès d'AWS via le rôle GitHub Actions.
2. Recherche une instance EC2 en état `running` portant le tag `Name=gestion-conges-api-ec2`.
3. Construit le JSON des commandes avec `jq`.
4. Appelle `aws ssm send-command` avec le document `AWS-RunShellScript`.
5. Sur EC2, les commandes :
   - s'authentifient à ECR avec le rôle de l'instance ;
   - téléchargent l'image correspondant au SHA du commit ;
   - arrêtent et suppriment l'ancien conteneur si présent ;
   - démarrent le nouveau conteneur avec le port hôte 8000 relié au port conteneur 8000 ;
   - testent `http://localhost:8000/health` jusqu'à 12 fois, avec une pause de 5 secondes entre les tentatives.

## 4. Authentification et autorisations AWS

Deux rôles IAM distincts sont utilisés. Ils ne doivent pas être confondus.

### 4.1 GitHub Actions : `GitHubActionsGestionCongesECRRole`

GitHub Actions assume ce rôle via **OpenID Connect (OIDC)**.

Fonctionnement :

1. GitHub Actions demande un jeton OIDC.
2. AWS vérifie le fournisseur OIDC et les conditions de confiance du rôle.
3. AWS STS fournit des identifiants temporaires.
4. Le workflow utilise ces identifiants selon les permissions attachées au rôle.

Cela évite de stocker des clés d'accès AWS permanentes dans les secrets GitHub.

Autorisations nécessaires pour les opérations réalisées par le workflow :

- opérations ECR nécessaires à la publication de l'image ;
- `ec2:DescribeInstances` pour rechercher l'instance ;
- `ssm:SendCommand` sur l'instance cible et le document `AWS-RunShellScript` ;
- `ssm:GetCommandInvocation` si l'étape de vérification du statut SSM est ajoutée.

Les autorisations doivent être limitées aux ressources nécessaires lorsque le service AWS le permet. Certaines actions de description, comme `ec2:DescribeInstances`, nécessitent `Resource: "*"`.

Variables GitHub Actions utilisées :

| Variable | Rôle |
| --- | --- |
| `AWS_ROLE_ARN` | ARN du rôle assumé par GitHub Actions |
| `AWS_REGION` | Région AWS, ici `eu-west-3` |

### 4.2 EC2 : `ec_ecr_role`

L'instance EC2 utilise son propre rôle IAM via son instance profile.

Politiques attachées :

- `AmazonEC2ContainerRegistryReadOnly` : lecture et téléchargement des images ECR ;
- `AmazonSSMManagedInstanceCore` : communication avec Systems Manager.

Depuis EC2, la commande suivante permet de vérifier l'identité utilisée :

```bash
aws sts get-caller-identity
```

L'authentification ECR depuis EC2 utilise les identifiants temporaires de ce rôle :

```bash
aws ecr get-login-password --region eu-west-3 | \
  sudo docker login --username AWS --password-stdin \
  865859654274.dkr.ecr.eu-west-3.amazonaws.com
```

Le runner GitHub et EC2 utilisent donc deux identités différentes : le premier publie l'image et pilote le déploiement ; la seconde télécharge l'image et exécute le conteneur.

## 5. Infrastructure AWS

| Élément | Configuration |
| --- | --- |
| Région | `eu-west-3` (Paris) |
| Service de registre | Amazon ECR |
| Dépôt ECR | `gestion-conges-api` |
| Instance | Amazon EC2 `t3.small` |
| Système | Amazon Linux 2023 |
| Administration | AWS Systems Manager – Session Manager |
| Rôle IAM EC2 | `ec_ecr_role` |
| Port applicatif | TCP 8000 |

L'instance est administrée avec Session Manager, sans nécessiter de port SSH entrant pour les opérations du projet.

### Security Group et accès réseau

Une règle entrante TCP sur le port 8000 permet l'accès HTTP à l'application depuis l'extérieur de l'instance.

Une règle `0.0.0.0/0` autorise toutes les adresses IPv4 : elle a été utilisée pour le test, mais ne doit pas être conservée sans raison. Pour un accès de test privé, limiter la source à l'adresse IP publique autorisée au format `/32`. Pour une exposition publique durable, prévoir une architecture adaptée (par exemple un reverse proxy, TLS et des contrôles d'accès).

L'IP privée `172.31.12.202` n'est pas directement joignable depuis Internet. Depuis un navigateur externe, utiliser l'adresse IPv4 publique de l'instance :

```text
http://<IP_PUBLIQUE_EC2>:8000/health
http://<IP_PUBLIQUE_EC2>:8000/docs
```

## 6. Docker et application

Le Dockerfile utilise Python 3.12 slim, installe les dépendances, copie le code et démarre Uvicorn.

L'application doit écouter sur toutes les interfaces du conteneur :

```dockerfile
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000"]
```

Commandes utiles sur EC2 :

```bash
sudo docker ps
sudo docker images
sudo docker logs gestion-conges-api
sudo docker inspect gestion-conges-api
curl http://127.0.0.1:8000/health
```

Le compte de session utilisé sur Amazon Linux peut nécessiter `sudo` pour communiquer avec le socket Docker. Le workflow SSM exécute les commandes du document `AWS-RunShellScript` avec les privilèges système de l'agent.

## 7. Dépannage rencontré pendant le projet

| Symptôme | Cause identifiée | Correction / apprentissage |
| --- | --- | --- |
| ECR indique que le dépôt n'existe pas | Le dépôt `gestion-conges-api` n'avait pas encore été créé dans le compte/région ciblés | Créer le dépôt dans ECR, dans `eu-west-3`, puis relancer le push |
| `ec2:DescribeInstances` refusé | Le rôle qui exécutait la commande ne possédait pas cette autorisation | Ajouter l'autorisation au rôle qui effectue réellement l'appel ; distinguer le rôle GitHub du rôle EC2 |
| Erreur `jq: syntax error` | Une apostrophe dans la commande Health Check fermait prématurément le filtre jq | Passer la commande séparément avec `--arg health "$HEALTH_CHECK"` et insérer `$health` dans le tableau |
| `ssm:SendCommand` refusé | Le rôle GitHub Actions ne pouvait pas envoyer de commande à l'instance et au document SSM | Ajouter une politique IAM ciblant l'instance EC2 et `AWS-RunShellScript` |
| `docker ps` renvoie permission denied sur EC2 | L'utilisateur de session n'a pas accès au socket Docker | Utiliser `sudo docker ps` ou gérer soigneusement l'appartenance au groupe Docker |
| API inaccessible avec l'IP privée | L'adresse `172.31.12.202` est une adresse privée du VPC | Utiliser l'IP publique depuis Internet et vérifier le Security Group |
| API locale répond, mais navigateur inaccessible | Le test local ne valide pas à lui seul le chemin réseau externe | Vérifier IP publique, Security Group, routage et port publié |

## 8. Procédure de vérification après déploiement

Sur EC2, ouvrir une session avec Session Manager puis exécuter :

```bash
sudo docker ps
sudo docker logs --tail 100 gestion-conges-api
curl -i http://127.0.0.1:8000/health
```

Résultat attendu pour le Health Check :

```json
{
  "status": "ok",
  "service": "gestion-conges-api"
}
```

Depuis un navigateur externe, tester :

- `http://<IP_PUBLIQUE_EC2>:8000/health`
- `http://<IP_PUBLIQUE_EC2>:8000/docs`

Le test externe nécessite une IP publique, un routage Internet valide et une règle Security Group autorisant le port TCP 8000 depuis la source prévue.

## 9. Compétences acquises

### Git et GitHub
- Branches locales et distantes, commits, push et Pull Requests.
- Gestion d'un rejet `non-fast-forward` et intégration des changements distants sans forcer le push.
- Déclencheurs GitHub Actions et lecture des logs.
- Utilisation du SHA Git comme tag d'image.

### GitHub Actions et CI/CD
- Structure YAML : workflow, jobs, steps, `needs`, `if`, `env` et outputs.
- Différence entre validation CI, publication d'artefact et déploiement.
- Transmission de données entre jobs.
- Construction et publication d'une image Docker.

### Docker
- Différence entre image et conteneur.
- Build, tag, pull, run, stop, rm, logs et ps.
- Publication de port avec `-p 8000:8000`.
- Diagnostic des permissions sur le socket Docker.

### AWS
- IAM : rôles, politiques, actions, ressources et moindre privilège.
- OIDC et AWS STS pour les identifiants temporaires de GitHub Actions.
- ECR comme registre d'images.
- EC2 comme hôte du conteneur.
- Instance profile et rôle IAM EC2.
- Systems Manager, Session Manager et Run Command.
- Security Groups, IP privées/publiques et accès réseau.

### Diagnostic
- Lecture des erreurs AWS AccessDenied.
- Différenciation de l'identité réellement utilisée pour un appel AWS.
- Construction de JSON avec jq et transmission de paramètres à SSM.
- Vérification d'un service par logs et endpoint HTTP de santé.

## 10. Améliorations à planifier

1. Ajouter au workflow une étape qui attend le résultat de SSM avec `aws ssm get-command-invocation` et fait échouer le job si l'exécution distante échoue.
2. Ajouter des tests unitaires et fonctionnels de l'API dans le job CI.
3. Restreindre le Security Group et envisager HTTPS/reverse proxy pour un accès durable.
4. Ajouter un stockage persistant pour les données métier.
5. Mettre en place une stratégie de rollback vers la précédente image ECR.
6. Étudier l'Infrastructure as Code avec Terraform.
7. Ajouter des contrôles de sécurité de l'image et des dépendances.

## 11. Jira et ressources

Le suivi des tâches est organisé dans Jira, projet **SIRH – Gestion des Congés**.

- Dépôt GitHub : https://github.com/kiyanhamz-bli/gestion-conges-api
- Tableau Jira : https://gophishgophish00.atlassian.net/jira/software/projects/SIRH/boards/2
- Guide de découpage Jira : [docs/JIRA-PLAN.md](docs/JIRA-PLAN.md)

---

Projet pédagogique DevOps – SIRH Gestion des Congés.
