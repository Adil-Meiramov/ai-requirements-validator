from typing import List, Optional, Dict
from pydantic import BaseModel, Field

class CriterionResult(BaseModel):
    criterion: str
    score: int = Field(ge=0, le=10, description="Оценка от 0 до 10")
    status: str = Field(description="PASS, WARN, FAIL")
    explanation: str
    standard_reference: Optional[str] = "ISO/IEC/IEEE 29148:2018"

class RequirementItem(BaseModel):
    id: str
    original_id: Optional[str] = None
    section: str
    text: str
    summary: str
    req_type: str = "functional"  # functional, non_functional, api_contract, data_model, process

class Defect(BaseModel):
    defect_id: str
    requirement_id: str
    severity: str  # CRITICAL, MAJOR, MINOR
    criterion: str
    standard_reference: str
    quote: str
    description: str
    recommendation: str
    proposed_fix: Optional[str] = None

class Contradiction(BaseModel):
    req_a_id: str
    req_b_id: str
    quote_a: str
    quote_b: str
    description: str
    recommendation: str

class RequirementValidationResult(BaseModel):
    requirement_id: str
    original_id: Optional[str] = None
    summary: str
    status: str  # PASS, WARN, FAIL
    overall_score: float
    criteria: List[CriterionResult] = []
    defects: List[Defect] = []
    bdd_scenarios: List[str] = []

class RunPassport(BaseModel):
    document_name: str
    run_date: str
    agent_version: str
    primary_model: str
    secondary_model: Optional[str] = None
    consensus_mode: str = "Dual-Agent Consensus (QA + Architecture + Arbiter)"

class ValidationSummary(BaseModel):
    total_requirements: int
    passed_requirements: int
    warning_requirements: int
    failed_requirements: int
    total_defects: int
    critical_defects: int
    major_defects: int
    minor_defects: int
    rqi_score: float  # Requirements Quality Index (0-100)
    verdict: str  # "BLOCKED / НЕ ГОТОВО К РАЗРАБОТКЕ", "CONDITIONAL PASS", "READY"
    go_no_go_reasoning: str
    top_priority_fixes: List[str]

class FullReport(BaseModel):
    passport: RunPassport
    registry: List[RequirementItem]
    item_results: List[RequirementValidationResult]
    contradictions: List[Contradiction] = []
    systemic_defects: List[Defect] = []
    summary: ValidationSummary
