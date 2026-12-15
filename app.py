from datetime import date, timedelta
from typing import Dict, List, Literal, Optional
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, Field, model_validator

app = FastAPI(
    title="API Gestion des Congés (SIRH)",
    description="Service métier de demande, validation et suivi des soldes de congés.",
    version="1.0.0",
)

StatutConge = Literal["en_attente", "approuve", "refuse"]


class DemandeCongeCreate(BaseModel):
    employe_id: str = Field(..., min_length=2, max_length=50, examples=["EMP-001"])
    nom_employe: str = Field(..., min_length=2, max_length=100, examples=["Camille Laurent"])
    departement: str = Field(..., min_length=2, max_length=50, examples=["Backend"])
    date_debut: date = Field(..., examples=["2026-07-06"])
    date_fin: date = Field(..., examples=["2026-07-10"])
    motif: Optional[str] = Field(default="Congés payés", max_length=200)

    @model_validator(mode="after")
    def verifier_dates(self) -> "DemandeCongeCreate":
        if self.date_fin < self.date_debut:
            raise ValueError("La date de fin doit être supérieure ou égale à la date de début.")
        return self


class DecisionConge(BaseModel):
    statut: Literal["approuve", "refuse"]
    commentaire_manager: Optional[str] = Field(default=None, max_length=200)


class DemandeConge(BaseModel):
    id: str
    employe_id: str
    nom_employe: str
    departement: str
    date_debut: date
    date_fin: date
    jours_ouvres: int
    motif: Optional[str]
    statut: StatutConge
    commentaire_manager: Optional[str] = None


# Stockage en mémoire pour démarrer rapidement (à remplacer par PostgreSQL ensuite)
SOLDE_ANNUEL_DEFAUT = 25
soldes_employes: Dict[str, int] = {}
demandes_db: Dict[str, DemandeConge] = {}


def calculer_jours_ouvres(debut: date, fin: date) -> int:
    """Calcule le nombre de jours ouvrés (lundi à vendredi) inclus."""
    jours = 0
    courant = debut
    while courant <= fin:
        if courant.weekday() < 5:  # 0=lundi ... 4=vendredi
            jours += 1
        courant += timedelta(days=1)
    return jours


def get_solde_restant(employe_id: str) -> int:
    """Retourne le solde de congés restant pour un employé."""
    if employe_id not in soldes_employes:
        soldes_employes[employe_id] = SOLDE_ANNUEL_DEFAUT

    jours_approuves = sum(
        d.jours_ouvres
        for d in demandes_db.values()
        if d.employe_id == employe_id and d.statut == "approuve"
    )
    return soldes_employes[employe_id] - jours_approuves


def a_chevauchement(employe_id: str, debut: date, fin: date) -> bool:
    """Vérifie si une nouvelle demande chevauche une demande existante non refusée."""
    for d in demandes_db.values():
        if d.employe_id == employe_id and d.statut != "refuse":
            if debut <= d.date_fin and fin >= d.date_debut:
                return True
    return False


@app.get("/health", tags=["Technique"])
def healthcheck() -> dict:
    return {"status": "ok", "service": "gestion-conges-api"}


@app.post("/conges", response_model=DemandeConge, status_code=201, tags=["Congés"])
def creer_demande_conge(payload: DemandeCongeCreate) -> DemandeConge:
    jours = calculer_jours_ouvres(payload.date_debut, payload.date_fin)
    if jours <= 0:
        raise HTTPException(
            status_code=400,
            detail="La période sélectionnée ne contient aucun jour ouvré (lundi-vendredi).",
        )

    if a_chevauchement(payload.employe_id, payload.date_debut, payload.date_fin):
        raise HTTPException(
            status_code=409,
            detail="Une demande de congé existe déjà sur cette période pour cet employé.",
        )

    solde_dispo = get_solde_restant(payload.employe_id)
    if jours > solde_dispo:
        raise HTTPException(
            status_code=400,
            detail=f"Solde insuffisant : {jours} jour(s) demandé(s) pour {solde_dispo} jour(s) disponible(s).",
        )

    demande = DemandeConge(
        id=str(uuid4())[:8],
        employe_id=payload.employe_id,
        nom_employe=payload.nom_employe,
        departement=payload.departement,
        date_debut=payload.date_debut,
        date_fin=payload.date_fin,
        jours_ouvres=jours,
        motif=payload.motif,
        statut="en_attente",
    )
    demandes_db[demande.id] = demande
    return demande


@app.get("/conges", response_model=List[DemandeConge], tags=["Congés"])
def lister_demandes(
    employe_id: Optional[str] = Query(default=None),
    statut: Optional[StatutConge] = Query(default=None),
) -> List[DemandeConge]:
    resultats = list(demandes_db.values())
    if employe_id:
        resultats = [d for d in resultats if d.employe_id == employe_id]
    if statut:
        resultats = [d for d in resultats if d.statut == statut]
    return resultats


@app.patch("/conges/{demande_id}/decision", response_model=DemandeConge, tags=["Validation"])
def traiter_demande(demande_id: str, decision: DecisionConge) -> DemandeConge:
    demande = demandes_db.get(demande_id)
    if not demande:
        raise HTTPException(status_code=404, detail="Demande de congé introuvable.")

    if demande.statut != "en_attente":
        raise HTTPException(
            status_code=400,
            detail=f"Cette demande a déjà été traitée (statut actuel : {demande.statut}).",
        )

    if decision.statut == "approuve":
        solde_dispo = get_solde_restant(demande.employe_id)
        if demande.jours_ouvres > solde_dispo:
            raise HTTPException(
                status_code=400,
                detail="Solde insuffisant au moment de l'approbation.",
            )

    demande.statut = decision.statut
    demande.commentaire_manager = decision.commentaire_manager
    return demande


@app.get("/employes/{employe_id}/solde", tags=["Employés"])
def consulter_solde(employe_id: str) -> dict:
    solde_restant = get_solde_restant(employe_id)
    solde_initial = soldes_employes[employe_id]
    return {
        "employe_id": employe_id,
        "solde_initial": solde_initial,
        "jours_consommes": solde_initial - solde_restant,
        "solde_restant": solde_restant,
    }
