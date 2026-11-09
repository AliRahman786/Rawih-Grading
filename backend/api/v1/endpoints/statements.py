from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.schemas.statement import (
    ScholarlyStatementRead,
    ScholarlyStatementUpdate,
)
from backend.services.statement_extractor import ScholarlyStatementExtractionService

router = APIRouter()


@router.get(
    "/pending-review",
    response_model=List[ScholarlyStatementRead],
    summary="List Statements Awaiting Review",
    description="Retrieves scholarly statements extracted from book pages awaiting administrator verification."
)
def list_pending_statements(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db)
):
    return ScholarlyStatementExtractionService.list_pending_review(db, skip=skip, limit=limit)


@router.post(
    "/extract/{page_id}",
    response_model=List[ScholarlyStatementRead],
    status_code=status.HTTP_201_CREATED,
    summary="Trigger Extraction for a Book Page",
    description="Analyzes an indexed BookPage, extracts candidate scholarly assessments, classifies attribution, and stores draft statements."
)
def extract_page_statements(
    page_id: str,
    narrator_id: str = Query(..., description="Target Narrator ID being evaluated on this page"),
    db: Session = Depends(get_db)
):
    try:
        return ScholarlyStatementExtractionService.index_page_statements(
            db=db,
            page_id=page_id,
            narrator_id=narrator_id
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.patch(
    "/{statement_id}",
    response_model=ScholarlyStatementRead,
    summary="Administrator Review & Correction",
    description="Applies human scholarly corrections or updates the verification status ('verified', 'corrected', 'rejected') of an extracted statement."
)
def review_scholarly_statement(
    statement_id: str,
    update_in: ScholarlyStatementUpdate,
    db: Session = Depends(get_db)
):
    try:
        return ScholarlyStatementExtractionService.review_statement(
            db=db,
            statement_id=statement_id,
            update_in=update_in
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.post(
    "/citations/{citation_id}/verify",
    summary="Verify Citation Against Source Page",
    description="Performs the 7-point technical verification check confirming book, volume, physical PDF page, passage, narrator, and scholar attribution."
)
def verify_citation_endpoint(
    citation_id: str,
    db: Session = Depends(get_db)
):
    from backend.services.citation_verifier import CitationVerificationService
    try:
        return CitationVerificationService.verify_citation(db, citation_id=citation_id)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.post(
    "/{statement_id}/verify-citations",
    summary="Verify All Citations For a Statement",
    description="Audits all citations linked to a scholarly statement against indexed source pages."
)
def verify_statement_citations_endpoint(
    statement_id: str,
    db: Session = Depends(get_db)
):
    from backend.services.citation_verifier import CitationVerificationService
    return CitationVerificationService.verify_statement_citations(db, statement_id=statement_id)
