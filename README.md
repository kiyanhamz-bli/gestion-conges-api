# Gestion des Congés – API SIRH

Projet pédagogique réalisé à deux pour mettre en pratique une démarche **DevOps**, de l'intégration continue au déploiement d'une application sur AWS.

Le dépôt contient une API REST de gestion des congés développée avec **Python** et **FastAPI**. Le travail DevOps consiste à prendre en charge cette application côté infrastructure et automatisation : la tester, la conteneuriser, construire et publier son image, puis automatiser son déploiement.

> **Périmètre du projet :** l'API représente l'application fournie par l'équipe de développement. Notre objectif principal est de mettre en place son cycle de livraison et d'exploitation, et non de développer de nouvelles fonctionnalités métier.

## Objectifs DevOps

- Comprendre le cycle de vie d'une application après un push Git.
- Conteneuriser l'API avec Docker.
- Mettre en place une intégration continue avec GitHub Actions.
- Construire et publier une image Docker dans Amazon Elastic Container Registry (ECR).
- Sécuriser l'accès de GitHub Actions à AWS avec OpenID Connect (OIDC), sans stocker de clés AWS permanentes dans GitHub.
- Préparer une instance Amazon EC2 pour héberger l'application.
- Automatiser le déploiement de la nouvelle version et vérifier son état avec le endpoint `/health`.

## Architecture cible

Le flux de livraison visé est le suivant :

```text
Développeur
    |
    | git push / Pull Request
    v
GitHub (code source)
    |
    v
GitHub Actions
    |  - contrôles et validation
    |  - construction de l'image Docker
    |
    v
Amazon ECR
    |  image Docker versionnée
    v
Amazon EC2
    |  - récupération de l'image
    |  - lancement du conteneur
    v
API FastAPI
    |
    v
Vérification de santé : GET /health
```

Cette architecture décrit la **cible du projet**. Les composants et automatisations seront ajoutés progressivement ; leur présence dans ce schéma ne signifie pas qu'ils sont déjà déployés.

## Application

L'API expose notamment les opérations suivantes :

| Méthode | Endpoint | Description |
| --- | --- | --- |
| GET | `/health` | Vérifier que le service répond |
| POST | `/conges` | Créer une demande de congé |
| GET | `/conges` | Lister les demandes, avec filtres facultatifs |
| PATCH | `/conges/{demande_id}/decision` | Approuver ou refuser une demande |
| GET | `/employes/{employe_id}/solde` | Consulter le solde d'un employé |

La documentation interactive FastAPI sera disponible à l'adresse `/docs` lorsque l'API sera lancée.

### État actuel de l'application

- Framework : FastAPI.
- Langage : Python.
- Dépendances : `requirements.txt`.
- Point d'entrée ASGI : `app:app` dans `app.py`.
- **Stockage temporaire en mémoire :** les demandes et soldes sont perdus au redémarrage du processus. Une base de données pourra être étudiée dans une évolution ultérieure.

## Lancer l'API en local

Prérequis : Python installé.

1. Cloner le dépôt :

   ```bash
   git clone https://github.com/kiyanhamz-bli/gestion-conges-api.git
   cd gestion-conges-api
   ```

2. Créer et activer un environnement virtuel :

   **Windows PowerShell**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

   **Linux / macOS**
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```

3. Installer les dépendances et démarrer l'API :

   ```bash
   pip install -r requirements.txt
   uvicorn app:app --reload
   ```

4. Accéder aux interfaces :

   - API : http://127.0.0.1:8000
   - Documentation interactive : http://127.0.0.1:8000/docs
   - Contrôle de santé : http://127.0.0.1:8000/health

## Organisation du travail

Le projet est suivi dans Jira, dans le projet **SIRH – Gestion des Congés**.

| Sprint | Thème | Travaux prévus |
| --- | --- | --- |
| Sprint 1 | Conteneurisation et CI | Docker, workflow GitHub Actions, contrôles sur push et Pull Request |
| Sprint 2 | Registre et infrastructure AWS | Amazon ECR, authentification OIDC, préparation d'une instance EC2 sécurisée |
| Sprint 3 | Déploiement continu | Déploiement automatisé sur EC2 et vérification de santé |

Le contenu des sprints correspond à la feuille de route : les tâches sont à valider au fur et à mesure de leur réalisation.

## Technologies

- **Application :** Python, FastAPI, Uvicorn, Pydantic
- **Versionnement :** Git, GitHub
- **Conteneurisation :** Docker
- **CI/CD :** GitHub Actions
- **Cloud cible :** AWS (ECR, EC2, IAM / OIDC)

## Suivi

- Dépôt GitHub : https://github.com/kiyanhamz-bli/gestion-conges-api
- Tableau Jira : https://gophishgophish00.atlassian.net/jira/software/projects/SIRH/boards/2

---

Projet d'apprentissage DevOps – SIRH Gestion des Congés.
